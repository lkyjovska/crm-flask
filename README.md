# CRM Clínica Veterinaria Huellas

CRM con Flask 3, Supabase y Vercel. **Proyecto educativo: la clínica es ficticia y
todos los datos son inventados.**

Permite entrar con usuario y contraseña, listar y buscar clientes, darlos de alta,
editarlos y darlos de baja, y añadir notas, mascotas y citas a cada uno. El buscador
también encuentra clientes por el nombre de sus mascotas, y un panel muestra las
cifras de clientes, activos, leads, mascotas y notas.

Si el formulario de entrada se envía dos veces (un doble toque en el móvil), el
segundo envío se rechaza por CSRF y la app lleva a la lista si ya hay sesión, o
de vuelta a la entrada con un aviso.

## Citas

En la ficha de cada cliente se añaden citas y se marcan como confirmadas,
realizadas, canceladas o «no vino». **Deshacer** devuelve una cita cerrada a
pendiente. «Realizada» y «no vino» solo se pueden marcar cuando ya ha pasado la
fecha y hora de la cita. Las citas no se borran desde la app. El recordatorio se anota a mano:
la app no envía nada.

Si el cliente contesta a un recordatorio, pulsa «Ha contestado» **antes** de
cancelar; si no, la cancelación cuenta como recordatorio sin confirmar.

### Definición de los números

Los calcula la vista `resumen_citas` (`supabase/citas.sql`); nadie los escribe a
mano. Cualquier otro uso, como un modelo de predicción, debe leerlos de esa vista.

| Número | Columna | Cómo se cuenta |
|---|---|---|
| Visitas del último año | `visitas_ultimo_anio` | Citas `realizada`, con fecha ya pasada, de los últimos 12 meses y motivo distinto de `pregunta_precio` |
| Visitas del año anterior | `visitas_anio_anterior` | Lo mismo, entre hace 24 y hace 12 meses |
| Días desde la última visita | `dias_sin_venir` | Días naturales desde la última visita (mismas reglas, sin límite de años). Vacío si no hay ninguna |
| Canceladas | `canceladas` | Citas `cancelada` de los últimos 12 meses, salvo las que tienen recordatorio enviado y sin contestar |
| Faltas sin avisar | `faltas_sin_avisar` | Citas `no_vino` de los últimos 12 meses |
| Recordatorios sin confirmar | `recordatorios_sin_confirmar` | Citas de los últimos 12 meses con recordatorio enviado y sin contestar que estén `cancelada`, `no_vino`, o abiertas (`pendiente` o `confirmada`) con la fecha ya pasada |

- «Los últimos 12 meses» mira la **fecha de la cita**, no la del cambio de estado.
  Incluye las citas futuras ya canceladas.
- Una cita futura que sigue abierta no cuenta como sin confirmar.
- Una cita `no_vino` sin contestar cuenta en faltas y en sin confirmar.
- Las horas son las de España (`Europe/Madrid`).

## Riesgo de abandono

La ficha pregunta a una API externa (`POST {RIESGO_URL}/predecir`, con
`Authorization: Bearer {RIESGO_TOKEN}`) y muestra el porcentaje, el nivel, los
motivos y lo que se recomienda; la versión del modelo queda en el desplegable
«Detalles técnicos». Es una estimación para ayudar: decide siempre una persona.

Solo se envían ocho números: mascotas, notas y los de la vista `resumen_citas`.
Nunca nombre, correo, teléfono ni identificador. Un cliente sin ninguna visita no
se consulta. Si la API falla, tarda más de 2 segundos, responde algo que no se
entiende o faltan las variables, la ficha se abre igual con «Riesgo no disponible
ahora» y en el registro queda solo el tipo de fallo.

La dirección tiene que ser `https://`, porque por `http://` la clave viaja sin
cifrar. `http://` solo se admite con `localhost` y `127.0.0.1`; con cualquier otra
dirección no se envía nada. Cuando la ficha se repinta porque un formulario tiene
errores, no se consulta la API ni sale el recuadro.

## Seguridad: login y Row Level Security

La app solo usa la clave **publishable**, que identifica el proyecto pero no a
ninguna persona. Tras el login, cada consulta lleva el token del usuario y las
políticas RLS de la base de datos deciden qué puede hacer. Solo accede a los datos
quien tenga una fila en la tabla `personal`; tener una cuenta en Supabase no basta.

El token se guarda en la cookie de sesión de Flask, que va **firmada pero no
cifrada**: no se puede falsificar, pero quien tenga la cookie puede leer su
contenido.

La app envía `Content-Security-Policy` (sin `unsafe-inline`, así que no admite
estilos ni scripts en línea), `X-Frame-Options` y `X-Content-Type-Options`.

### Límite de intentos de login

Tras 5 fallos en 15 minutos desde la misma IP (en IPv6, el mismo bloque `/64`) con
el mismo correo, la app responde 429 sin llamar a Supabase Auth. Entrar bien pone
la cuenta a cero. Solo se guarda un HMAC de la pareja; si el contador falla, se
deja entrar y queda un aviso en el registro.

Este límite no para a quien llame directamente a Supabase Auth con la clave
publishable, ni ataques repartidos entre muchas IP o que prueben muchos correos
desde una sola. Tampoco para contraseñas robadas que aciertan a la primera, ni
nada mientras el contador esté fallando.

## Diseño

Paleta frambuesa y menta, definida al principio de `public/css/huellas.css`;
`tests/test_contraste.py` comprueba que las parejas de colores cumplen AA. Pico.css
2.1.1 (licencia MIT) se sirve desde el proyecto, sin CDN. Los estáticos van en
`public/`: en Vercel los sirve su CDN, con las cabeceras de `vercel.json`, y en
local los sirve Flask en las mismas rutas.

## Preparar Supabase

1. Crea un proyecto en Supabase.
2. En el SQL Editor, ejecuta en este orden:
   - `supabase/schema.sql`: tablas, permisos y políticas (una sola vez).
   - `supabase/pruebas_rls.sql`: debe devolver `Pruebas RLS superadas`. El editor
     puede avisar de operaciones destructivas; todo se deshace con `rollback`.
   - `supabase/datos_demo.sql` (opcional): 8 clientes inventados con sus notas.
   - `supabase/mascotas.sql` (**obligatorio**): tabla de mascotas, permisos,
     búsqueda y mascotas inventadas para los clientes de demostración. Se puede
     repetir.
   - `supabase/pruebas_rls_mascotas.sql`: debe devolver
     `Pruebas RLS de mascotas superadas`; también termina en `rollback`.
   - `supabase/citas.sql` (**obligatorio**): tabla de citas, permisos y vista
     `resumen_citas`. Se puede repetir.
   - `supabase/pruebas_rls_citas.sql`: comprueba permisos y definiciones; debe
     devolver `Pruebas de citas superadas`; también termina en `rollback`.
   - `supabase/citas_demo.sql` (opcional): citas inventadas, con fechas relativas
     al día en que se ejecuta.
   - `supabase/limite_login.sql`: contador del límite de login. Se puede repetir.
   - `supabase/pruebas_limite_login.sql`: debe devolver
     `Pruebas del límite de login superadas`; también termina en `rollback`.

   Al actualizar una instalación anterior, ejecuta `mascotas.sql` y `citas.sql`
   **antes** de desplegar: sin ellos, la lista y la ficha de clientes dan error.
3. En Authentication, **desactiva el registro público**.
4. En Authentication > Users, crea cada usuario del equipo.
5. Autoriza a cada uno, cambiando el nombre y el correo:

   ```sql
   insert into public.personal (user_id, nombre)
   select id, 'Ana Prueba' from auth.users where email = 'ana@huellas.example';
   ```

Para retirar el acceso a alguien, borra su fila de `personal`.

## Variables de entorno

| Variable | Obligatoria | Contenido |
|---|---|---|
| `SUPABASE_URL` | Sí | URL del proyecto |
| `SUPABASE_KEY` | Sí | Clave publishable (`sb_publishable_...`) |
| `FLASK_SECRET_KEY` | Sí | Cadena aleatoria para firmar la sesión, de 32 caracteres o más |
| `COOKIE_SECURE` | No | `true` por defecto. `false` solo en local por HTTP |
| `PROXY_DE_CONFIANZA` | No | `true` solo en Docker detrás de Caddy, para leer la IP de `X-Forwarded-For`. En Vercel no hace falta |
| `RIESGO_URL` | No | Dirección de la API de riesgo de abandono, sin `/predecir` |
| `RIESGO_TOKEN` | No | Clave de esa API. Sin las dos, la ficha dice «Riesgo no disponible ahora» |

En Docker, `compose.yaml` pasa estas variables al contenedor junto con las demás.
Dentro del contenedor, `localhost` es el propio contenedor: si la API corre en tu
equipo, el contenedor solo puede llegar a ella si la API ofrece `https://`
(`host.docker.internal` por `http://` no está permitido).

La app no arranca si falta una obligatoria, si la clave no es la publishable o si
`FLASK_SECRET_KEY` tiene menos de 32 caracteres.

Para generar `FLASK_SECRET_KEY`:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

## Arrancar en local (Windows, PowerShell)

```powershell
python -m venv venv                 # solo si no existe
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env         # solo si no tienes .env
```

Rellena `.env` y pon `COOKIE_SECURE=false`. Después:

```powershell
.\venv\Scripts\python.exe -m flask run
```

Abre <http://127.0.0.1:5000>. `flask run` carga `.env` automáticamente. No subas
ese archivo a git.

`GET /salud` responde `{"estado":"ok"}` sin login. Solo indica que la app está
arrancada; no comprueba la conexión con Supabase.

`GET /salud/datos`, también sin login, pide a la base de datos como mucho un `id`
de `clientes` sin sesión, con 3 segundos de espera y sin reintentos. Responde
`{"estado":"ok"}` (200) o `{"estado":"error"}` (503), nunca datos. Como `anon` no
tiene permiso, cada comprobación correcta puede dejar un «permission denied» en
los registros de Postgres de Supabase.

## Tests

```powershell
.\venv\Scripts\python.exe -m pytest
```

No usan red ni tu proyecto: emplean un Supabase simulado
(`tests/fake_supabase.py`) y la librería real contra un servidor HTTP falso.
El simulado **no prueba las políticas RLS**; para eso está
`supabase/pruebas_rls.sql`.

## Desplegar en Vercel

1. Importa el repositorio en Vercel. Detecta Flask a partir de `requirements.txt`
   y usa `app` de `app.py`.
2. En Settings > Environment Variables, añade `SUPABASE_URL`, `SUPABASE_KEY` y
   `FLASK_SECRET_KEY`. Para ver el riesgo de abandono, añade también `RIESGO_URL`
   y `RIESGO_TOKEN`. No definas `COOKIE_SECURE`.
3. Despliega y comprueba `/salud` y el login.

La versión de Python la fija `.python-version` (3.12). En local se ha probado con
3.15, así que prueba primero un despliegue de vista previa.

## Estructura

```
app.py                   punto de entrada y páginas de error
crm/config.py            variables de entorno
crm/db.py                un cliente de Supabase por petición
crm/auth.py              login, logout y renovación de la sesión
crm/clientes.py          clientes y notas
crm/mascotas.py          mascotas de cada cliente
crm/forms_mascotas.py    formulario de mascotas
crm/citas.py             citas de cada cliente
crm/forms_citas.py       formulario de citas
crm/riesgo.py            consulta a la API de riesgo de abandono
crm/forms.py             formulario de login
crm/forms_clientes.py    formularios de clientes y notas
templates/               plantillas Jinja con Pico.css
public/                  hojas de estilo y logo
supabase/                esquema, pruebas RLS y datos de demostración
tests/                   tests con pytest
```
