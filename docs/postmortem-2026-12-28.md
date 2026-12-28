# Postmortem: la web no podía conectar con Supabase (simulacro)

**Fecha:** 28 de diciembre de 2026. Todas las horas son de Madrid.
**Tipo:** simulacro. **Formato:** sin culpables. Se analiza el sistema, no a las personas.

## Resumen

Durante un simulacro se cambió `SUPABASE_URL`, solo para la rama
`prueba/incidente`, por una dirección que no existe. La vista previa de esa rama
empezó a dar errores 503. Se quitó el cambio, se volvió a desplegar y el servicio
se recuperó a las 12:17.

Mientras la web estaba averiada, `/salud` siguió respondiendo `ok`.

## Impacto

- **Afectado:** solo la vista previa de la rama `prueba/incidente`.
- **Datos:** inventados.
- **Síntoma:** errores 503. El registro decía `Error de conexión con Supabase: ConnectError`.
- **Duración:** unos 8 minutos desde el primer error (12:08:51) hasta la
  recuperación (12:17). Entre la última petición correcta (12:06:36) y la
  recuperación pasaron unos 10 minutos.
- **Peticiones fallidas:** al menos dos con error 503 (12:08:51 y 12:09:27).
- **Aparte:** se vio que las búsquedas quedaban escritas en los registros.

## Cronología

| Hora | Qué pasó |
|---|---|
| 12:06:36 | Última petición correcta. |
| 12:07 | Se cambia `SUPABASE_URL`, solo para la rama, por una dirección que no existe, y se despliega. |
| 12:08:51 | Primer error 503. Registro: `Error de conexión con Supabase: ConnectError`. |
| 12:09 | Lenka nota la avería al abrir la web. |
| 12:09:27 | Otro error 503 en los registros. |
| 12:09:48 | `/salud` responde `ok` con la web averiada. |
| 12:13 | `vercel logs` con `--since 1h` falla: el plan gratuito guarda menos tiempo. Se repite sin `--since`. |
| 12:15 | Análisis con `claude -p`, sin herramientas. Distingue lo demostrado de lo supuesto y sospecha de la conexión con Supabase, pero no puede confirmar la causa. |
| 12:16 | Una persona confirma la causa: la variable se había cambiado 9 minutos antes. Se quita y se vuelve a desplegar. |
| 12:17 | Servicio recuperado, comprobado con los 8 clientes. |
| 12:19 | Hallazgo aparte: las búsquedas quedaban escritas en los registros. |

## Causa raíz

`SUPABASE_URL` apuntaba, en la vista previa de la rama, a una dirección que no
existe. La aplicación no podía conectar con Supabase. El cambio fue intencionado,
como parte del simulacro.

El sistema permitió desplegar ese valor y nada comprobó después que la web
pudiera llegar a la base de datos.

## Por qué no se detectó antes

- `/salud` solo indica que la aplicación está arrancada. No consulta Supabase.
- No había ningún aviso automático.
- El registro solo decía `ConnectError`, sin el tipo de fallo que lo originó.

La avería la notó una persona, Lenka, a las 12:09, al abrir la web.

## Qué fue bien

- El registro indicaba que el problema era la conexión con Supabase.
- El análisis con IA se hizo sin herramientas y separó lo demostrado de lo supuesto.
- Una persona confirmó la causa antes de darla por buena.
- El servicio se recuperó alrededor de un minuto después de confirmarla.
- El fallo estaba limitado a una vista previa con datos inventados.

## Qué fue mal

- `/salud` respondía `ok` con la web averiada.
- El plan gratuito guarda los registros poco tiempo y la primera consulta falló.
- Los registros no bastaban para confirmar la causa.
- Las búsquedas quedaban escritas en los registros.

## Lecciones aprendidas

- **Un resultado vacío solo vale si antes se confirma que la petición está en el
  registro.** Las primeras comprobaciones salieron vacías porque la búsqueda aún
  no se había hecho.

## Corrección

En el momento: se quitó el cambio de `SUPABASE_URL` y se volvió a desplegar.

Después, en la rama `fix/incidente-supabase`, se hicieron las tres primeras
acciones de la tabla. Están en el commit `8ee2fd6` y tienen tests. Además, se
probaron en una vista previa con el Supabase real:

- `/salud/datos` responde `ok`.
- La búsqueda de «Lucía» ya no aparece en los registros de `httpx`.
- El registro del tipo de fallo original **solo se ha probado con tests**.

**Hueco confirmado, sin corregir:** el registro de accesos de Vercel guarda
`GET /?q=Luc%C3%ADa`. La solución prevista es enviar la búsqueda por POST.

## Acciones preventivas

| Acción | Para qué | Estado | Responsable | Plazo |
|---|---|---|---|---|
| Que `httpx` y `httpcore` solo registren advertencias y errores | Que las búsquedas no queden en esos registros | Hecha y probada en vista previa | — | — |
| Ruta `/salud/datos` | Detectar que la base de datos no responde | Hecha y probada en vista previa | — | — |
| Registrar el tipo de fallo original | Diagnosticar antes, sin escribir datos | Hecha, probada con tests | — | — |
| Límite de peticiones | `/salud/datos` es pública y cada visita consulta la base de datos | Pendiente | Lenka | Fase 12 de la práctica |
| Enviar la búsqueda por POST, para quitar `?q=` de la dirección | El registro de accesos de Vercel guarda lo buscado (confirmado) | Pendiente | Lenka | Fase 12 de la práctica |
| Aviso automático que vigile `/salud/datos` | Enterarse sin que alguien tenga que mirar | Pendiente | Lenka | Fase 12 de la práctica |
| Reducir los falsos positivos del hook de secretos | Bloqueó trabajo legítimo al preparar la corrección | Pendiente | Lenka | Fase 12 de la práctica |
