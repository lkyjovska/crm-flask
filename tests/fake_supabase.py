"""Supabase simulado en memoria.

Imita lo que la app usa de Auth y PostgREST, incluidos sus errores. NO prueba
las políticas RLS reales: para eso está supabase/pruebas_rls.sql.
"""

import re
import time
import uuid
from types import SimpleNamespace

from postgrest.exceptions import APIError
from supabase_auth.errors import AuthApiError

CLAVE = "contrasena-de-prueba"


def error_api(codigo):
    return APIError({"code": codigo, "message": "simulado", "details": "", "hint": ""})


CONDICION = re.compile(r'(\w+)\.ilike\."((?:\\.|[^"\\])*)"(,|$)')


CAMPOS_CLIENTE = {"nombre", "email", "telefono", "empresa", "estado"}
# Los mismos permisos por operación y columna que los GRANT del SQL.
COLUMNAS_ESCRIBIBLES = {
    ("clientes", "insert"): CAMPOS_CLIENTE,
    ("clientes", "update"): CAMPOS_CLIENTE,
    ("clientes", "delete"): set(),
    ("notas", "insert"): {"cliente_id", "texto"},
    ("mascotas", "insert"): {"cliente_id", "nombre", "especie", "raza"},
    ("mascotas", "update"): {"nombre", "especie", "raza"},
    ("mascotas", "delete"): set(),
    ("citas", "insert"): {"cliente_id", "mascota_id", "fecha_hora", "motivo"},
    ("citas", "update"): {"estado", "recordatorio_enviado", "contesto"},
}


def patron_like(patron):
    """Traduce un patrón ILIKE de PostgREST a una expresión regular."""
    partes = []
    for escapado, simple in re.findall(r"\\(.)|(.)", patron, re.DOTALL):
        if simple in ("%", "*"):
            partes.append(".*")
        elif simple == "_":
            partes.append(".")
        else:
            partes.append(re.escape(escapado or simple))
    return re.compile("".join(partes), re.IGNORECASE | re.DOTALL)


class FakeSupabase:
    """El «servidor»: datos compartidos por todos los clientes creados."""

    def __init__(self):
        self.usuarios = {}
        self.tokens = {}
        self.refrescos = {}
        self.revocados = []
        self.tablas = {
            "personal": [],
            "clientes": [],
            "notas": [],
            "mascotas": [],
            "citas": [],
            # Vista de supabase/citas.sql: aquí no se calcula, la fija cada test.
            "resumen_citas": [],
        }
        self.ultimo_id = 0
        self.clientes_creados = []
        self.fallo = None
        self.llamadas_login = 0
        # Lo que hacen las funciones de supabase/limite_login.sql.
        self.intentos = {}  # clave -> [(id, momento)]
        self.adelanto = 0
        self.fallo_contador = None
        self.crear_usuario("ana@example.com", personal=True)
        self.crear_usuario("ajeno@example.com", personal=False)

    def avanzar(self, segundos):
        self.adelanto += segundos

    def login_intento(self, p_clave):
        ahora = time.time() + self.adelanto
        recientes = [
            (i, momento)
            for i, momento in self.intentos.get(p_clave, [])
            if momento > ahora - 15 * 60
        ]
        self.intentos[p_clave] = recientes
        if len(recientes) >= 5:
            return 0
        self.ultimo_id += 1
        recientes.append((self.ultimo_id, ahora))
        return self.ultimo_id

    def login_acierto(self, p_clave):
        self.intentos.pop(p_clave, None)

    def login_descartar(self, p_clave, p_id):
        self.intentos[p_clave] = [
            fila for fila in self.intentos.get(p_clave, []) if fila[0] != p_id
        ]

    def crear_usuario(self, email, personal):
        user_id = str(uuid.uuid4())
        self.usuarios[email] = user_id
        if personal:
            self.tablas["personal"].append({"user_id": user_id, "nombre": "Prueba"})

    def crear_fila_cliente(self, **campos):
        numero = len(self.tablas["clientes"])
        fila = {
            "id": str(uuid.uuid4()),
            "nombre": f"Cliente {numero:03d}",
            "email": None,
            "telefono": None,
            "empresa": None,
            "estado": "lead",
            "creado_en": "2026-01-01T10:00:00+00:00",
            **campos,
        }
        self.tablas["clientes"].append(fila)
        return fila

    def crear_fila_mascota(self, cliente_id, **campos):
        self.ultimo_id += 1
        fila = {
            "id": self.ultimo_id,
            "cliente_id": cliente_id,
            "nombre": "Nala",
            "especie": "perro",
            "raza": None,
            "creado_en": "2026-03-01T10:00:00+00:00",
            **campos,
        }
        self.tablas["mascotas"].append(fila)
        return fila

    def crear_fila_cita(self, cliente_id, **campos):
        self.ultimo_id += 1
        fila = {
            "id": self.ultimo_id,
            "cliente_id": cliente_id,
            "mascota_id": None,
            "fecha_hora": "2020-01-15T10:30:00",
            "motivo": "consulta",
            "estado": "pendiente",
            "recordatorio_enviado": False,
            "contesto": False,
            **campos,
        }
        self.tablas["citas"].append(fila)
        return fila

    def crear_resumen(self, cliente_id, **campos):
        fila = {
            "cliente_id": cliente_id,
            "visitas_ultimo_anio": 0,
            "visitas_anio_anterior": 0,
            "dias_sin_venir": None,
            "canceladas": 0,
            "faltas_sin_avisar": 0,
            "recordatorios_sin_confirmar": 0,
            **campos,
        }
        self.tablas["resumen_citas"].append(fila)
        return fila

    def factory(self, url, key, options=None):
        cliente = FakeClient(self)
        self.clientes_creados.append(cliente)
        return cliente

    def nueva_sesion(self, user_id, duracion=3600):
        token = f"token-{uuid.uuid4()}"
        refresco = f"refresco-{uuid.uuid4()}"
        self.tokens[token] = user_id
        self.refrescos[refresco] = user_id
        sesion = SimpleNamespace(
            access_token=token,
            refresh_token=refresco,
            expires_at=int(time.time()) + duracion,
        )
        email = next(e for e, u in self.usuarios.items() if u == user_id)
        return SimpleNamespace(
            session=sesion, user=SimpleNamespace(id=user_id, email=email)
        )


class FakeClient:
    def __init__(self, servidor):
        self.servidor = servidor
        self.token = None
        self.auth = FakeAuth(servidor)
        self.postgrest = SimpleNamespace(auth=self._usar_token)

    def _usar_token(self, token):
        self.token = token

    def table(self, nombre):
        return FakeQuery(self.servidor, self.token, nombre)

    def rpc(self, funcion, parametros):
        return FakeRpc(self.servidor, funcion, parametros)


class FakeRpc:
    def __init__(self, servidor, funcion, parametros):
        self.servidor = servidor
        self.funcion = funcion
        self.parametros = parametros

    def retry(self, enabled):
        return self

    def execute(self):
        if self.servidor.fallo_contador:
            raise self.servidor.fallo_contador
        datos = getattr(self.servidor, self.funcion)(**self.parametros)
        return SimpleNamespace(data=datos)


class FakeAuth:
    def __init__(self, servidor):
        self.servidor = servidor
        self.admin = SimpleNamespace(sign_out=self._sign_out)

    def _comprobar_fallo(self):
        if self.servidor.fallo:
            raise self.servidor.fallo

    def sign_in_with_password(self, datos):
        self.servidor.llamadas_login += 1
        self._comprobar_fallo()
        user_id = self.servidor.usuarios.get(datos["email"])
        if user_id is None or datos["password"] != CLAVE:
            raise AuthApiError("Invalid login credentials", 400, "invalid_credentials")
        return self.servidor.nueva_sesion(user_id)

    def refresh_session(self, refresco):
        self._comprobar_fallo()
        user_id = self.servidor.refrescos.pop(refresco, None)
        if user_id is None:
            raise AuthApiError("Invalid Refresh Token", 400, "refresh_token_not_found")
        return self.servidor.nueva_sesion(user_id)

    def _sign_out(self, token, scope="global"):
        self.servidor.revocados.append(token)
        self.servidor.tokens.pop(token, None)


class FakeQuery:
    def __init__(self, servidor, token, tabla):
        self.servidor = servidor
        self.token = token
        self.tabla = tabla
        self.filtros = []
        self.orden = []
        self.tramo = None
        self.operacion = "select"
        self.cambios = None
        self.contar = False
        self.total = None
        self.con_mascotas = False

    def select(self, columnas="*", count=None):
        self.contar = count == "exact"
        self.con_mascotas = "mascotas(nombre)" in columnas
        return self

    def insert(self, datos):
        self.operacion, self.cambios = "insert", datos
        return self

    def update(self, datos):
        self.operacion, self.cambios = "update", datos
        return self

    def delete(self):
        self.operacion = "delete"
        return self

    def eq(self, columna, valor):
        if columna == "id" and isinstance(valor, int) and valor >= 2**63:
            raise error_api("22003")  # no cabe en bigint
        self.filtros.append(lambda fila: str(fila.get(columna)) == str(valor))
        return self

    def lte(self, columna, valor):
        self.filtros.append(lambda fila: str(fila.get(columna)) <= str(valor))
        return self

    def in_(self, columna, valores):
        admitidos = {str(v) for v in valores}
        self.filtros.append(lambda fila: str(fila.get(columna)) in admitidos)
        return self

    def or_(self, filtro):
        condiciones, posicion = [], 0
        while posicion < len(filtro):
            trozo = CONDICION.match(filtro, posicion)
            if not trozo:
                raise error_api("PGRST100")  # filtro mal formado
            valor = re.sub(r"\\(.)", r"\1", trozo[2])
            condiciones.append((trozo[1], patron_like(valor)))
            posicion = trozo.end()
        def cumple(fila):
            for columna, patron in condiciones:
                valor = self._valor(fila, columna)
                if valor is not None and patron.fullmatch(valor):
                    return True
            return False

        self.filtros.append(cumple)
        return self

    def _mascotas_de(self, fila):
        return sorted(
            m["nombre"]
            for m in self.servidor.tablas["mascotas"]
            if m["cliente_id"] == fila["id"]
        )

    def _valor(self, fila, columna):
        if columna == "nombres_mascotas":  # campo calculado del SQL
            return ", ".join(self._mascotas_de(fila)) or None
        return fila.get(columna)

    def order(self, columna, desc=False):
        self.orden.append((columna, desc))
        return self

    def range(self, inicio, fin):
        self.tramo = (inicio, fin)
        return self

    def limit(self, maximo):
        return self.range(0, maximo - 1)

    def execute(self):
        if self.servidor.fallo:
            raise self.servidor.fallo
        if self.token is None:
            raise error_api("42501")  # anon no tiene ningún permiso
        user_id = self.servidor.tokens.get(self.token)
        if user_id is None:
            raise error_api("PGRST303")
        datos = self._resultado(user_id)
        return SimpleNamespace(data=datos, count=self.total)

    def _resultado(self, user_id):
        personal = self.servidor.tablas["personal"]
        es_personal = any(p["user_id"] == user_id for p in personal)
        filas = self.servidor.tablas[self.tabla]
        if self.operacion != "select":
            self._comprobar_escritura()
        if self.operacion == "insert":
            if not es_personal:
                raise error_api("42501")
            return [dict(self._insertar())]
        if self.tabla == "personal":
            filas = [f for f in filas if f["user_id"] == user_id]
        elif not es_personal:
            filas = []
        filas = [f for f in filas if all(filtro(f) for filtro in self.filtros)]
        for columna, desc in reversed(self.orden):
            filas = sorted(filas, key=lambda f: f[columna], reverse=desc)
        if self.contar:
            self.total = len(filas)  # antes de recortar, como PostgREST
        if self.tramo:
            filas = filas[self.tramo[0] : self.tramo[1] + 1]
        if self.operacion == "update":
            for fila in filas:
                self._comprobar_correo(fila)
                fila.update(self.cambios)
        if self.operacion == "delete":
            self._borrar(filas)
        if self.con_mascotas:
            return [
                {**f, "mascotas": [{"nombre": n} for n in self._mascotas_de(f)]}
                for f in filas
            ]
        return [dict(f) for f in filas]

    def _comprobar_escritura(self):
        permitidas = COLUMNAS_ESCRIBIBLES.get((self.tabla, self.operacion))
        if permitidas is None or not set(self.cambios or ()) <= permitidas:
            raise error_api("42501")

    def _comprobar_correo(self, propia=None):
        if self.tabla != "clientes" or self.cambios.get("email") is None:
            return
        for fila in self.servidor.tablas["clientes"]:
            if fila is not propia and fila["email"] == self.cambios["email"]:
                raise error_api("23505")

    def _insertar(self):
        if self.tabla in ("notas", "mascotas", "citas"):
            clientes = self.servidor.tablas["clientes"]
            if all(c["id"] != self.cambios["cliente_id"] for c in clientes):
                raise error_api("23503")
        if self.tabla == "citas":
            mascota_id = self.cambios.get("mascota_id")
            if mascota_id is not None and not any(
                m["id"] == mascota_id and m["cliente_id"] == self.cambios["cliente_id"]
                for m in self.servidor.tablas["mascotas"]
            ):
                raise error_api("23503")
            return self.servidor.crear_fila_cita(**self.cambios)
        if self.tabla == "mascotas":
            return self.servidor.crear_fila_mascota(**self.cambios)
        if self.tabla == "notas":
            notas = self.servidor.tablas["notas"]
            nota = {
                "id": len(notas) + 1,
                "creado_en": "2026-02-03T10:00:00+00:00",
                **self.cambios,
            }
            notas.append(nota)
            return nota
        self._comprobar_correo()
        return self.servidor.crear_fila_cliente(**self.cambios)

    def _borrar(self, filas):
        ids = {f["id"] for f in filas}
        tablas = self.servidor.tablas
        tablas[self.tabla] = [f for f in tablas[self.tabla] if f["id"] not in ids]
        if self.tabla == "clientes":  # borrado en cascada
            for hija in ("notas", "mascotas", "citas"):
                tablas[hija] = [f for f in tablas[hija] if f["cliente_id"] not in ids]
        if self.tabla == "mascotas":  # on delete set null
            for cita in tablas["citas"]:
                if cita["mascota_id"] in ids:
                    cita["mascota_id"] = None
