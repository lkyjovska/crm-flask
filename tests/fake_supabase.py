"""Supabase simulado en memoria.

Imita lo que la app usa de Auth y PostgREST, incluidos sus errores. NO prueba
las políticas RLS reales: para eso está supabase/pruebas_rls.sql.
"""

import time
import uuid
from types import SimpleNamespace

from postgrest.exceptions import APIError
from supabase_auth.errors import AuthApiError

CLAVE = "contrasena-de-prueba"


def error_api(codigo):
    return APIError({"code": codigo, "message": "simulado", "details": "", "hint": ""})


class FakeSupabase:
    """El «servidor»: datos compartidos por todos los clientes creados."""

    def __init__(self):
        self.usuarios = {}
        self.tokens = {}
        self.refrescos = {}
        self.revocados = []
        self.tablas = {"personal": [], "clientes": [], "notas": []}
        self.clientes_creados = []
        self.fallo = None
        self.crear_usuario("ana@example.com", personal=True)
        self.crear_usuario("ajeno@example.com", personal=False)

    def crear_usuario(self, email, personal):
        user_id = str(uuid.uuid4())
        self.usuarios[email] = user_id
        if personal:
            self.tablas["personal"].append({"user_id": user_id, "nombre": "Prueba"})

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


class FakeAuth:
    def __init__(self, servidor):
        self.servidor = servidor
        self.admin = SimpleNamespace(sign_out=self._sign_out)

    def _comprobar_fallo(self):
        if self.servidor.fallo:
            raise self.servidor.fallo

    def sign_in_with_password(self, datos):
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
        self.tramo = None

    def select(self, columnas="*"):
        return self

    def eq(self, columna, valor):
        self.filtros.append(lambda fila: str(fila.get(columna)) == str(valor))
        return self

    def limit(self, maximo):
        self.tramo = (0, maximo - 1)
        return self

    def execute(self):
        if self.servidor.fallo:
            raise self.servidor.fallo
        if self.token is None:
            raise error_api("42501")  # anon no tiene ningún permiso
        user_id = self.servidor.tokens.get(self.token)
        if user_id is None:
            raise error_api("PGRST303")
        return SimpleNamespace(data=self._resultado(user_id))

    def _resultado(self, user_id):
        personal = self.servidor.tablas["personal"]
        es_personal = any(p["user_id"] == user_id for p in personal)
        filas = self.servidor.tablas[self.tabla]
        if self.tabla == "personal":
            filas = [f for f in filas if f["user_id"] == user_id]
        elif not es_personal:
            filas = []
        filas = [f for f in filas if all(filtro(f) for filtro in self.filtros)]
        if self.tramo:
            filas = filas[self.tramo[0] : self.tramo[1] + 1]
        return [dict(f) for f in filas]
