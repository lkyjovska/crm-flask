-- Citas inventadas para tres clientes de demostración. Ejecutar después de
-- citas.sql. Las fechas son relativas al día en que se ejecuta. Se puede
-- repetir: quien ya tiene alguna cita se omite.
--
-- Resultado esperado el día en que se ejecuta:
--   Lucía (fiel):       4 visitas, 2 el año anterior, 30 días sin venir.
--   Marcos (no avisa):  1 visita, 2 faltas, 1 cancelada,
--                       2 recordatorios sin confirmar.
--   Sara (casi un año): 1 visita, 1 el año anterior, 350 días sin venir.

with datos (email, mascota, dias, hora, motivo, estado, enviado, contesto) as (
  values
    ('lucia.ferrer@example.com',  'Nala',   -30, time '10:00', 'revision', 'realizada',  true,  true),
    ('lucia.ferrer@example.com',  'Misu',  -120, time '17:30', 'vacuna',   'realizada',  true,  true),
    ('lucia.ferrer@example.com',  'Nala',  -210, time '11:15', 'consulta', 'realizada',  false, false),
    ('lucia.ferrer@example.com',  'Nala',  -330, time '09:30', 'vacuna',   'realizada',  true,  true),
    ('lucia.ferrer@example.com',  'Misu',  -420, time '12:00', 'revision', 'realizada',  false, false),
    ('lucia.ferrer@example.com',  'Nala',  -560, time '16:00', 'cirugia',  'realizada',  false, false),
    ('lucia.ferrer@example.com',  'Nala',    20, time '10:30', 'vacuna',   'pendiente',  true,  false),
    ('lucia.ferrer@example.com',  'Misu',    45, time '18:00', 'revision', 'confirmada', true,  true),
    ('marcos.ibanez@example.com', 'Trufa',  -40, time '09:00', 'vacuna',   'no_vino',    true,  false),
    ('marcos.ibanez@example.com', 'Trufa',  -90, time '13:00', 'revision', 'cancelada',  true,  false),
    ('marcos.ibanez@example.com', 'Trufa', -150, time '10:45', 'consulta', 'no_vino',    false, false),
    ('marcos.ibanez@example.com', 'Trufa', -200, time '17:00', 'consulta', 'cancelada',  true,  true),
    ('marcos.ibanez@example.com', 'Trufa', -300, time '12:30', 'vacuna',   'realizada',  false, false),
    ('sara.quintana@example.com', 'Pipo',  -350, time '11:00', 'vacuna',   'realizada',  true,  true),
    ('sara.quintana@example.com', 'Pipo',  -500, time '16:30', 'revision', 'realizada',  false, false)
)
insert into public.citas
  (cliente_id, mascota_id, fecha_hora, motivo, estado,
   recordatorio_enviado, contesto)
select
  c.id,
  (select m.id from public.mascotas m
   where m.cliente_id = c.id and m.nombre = d.mascota
   order by m.id limit 1),
  (now() at time zone 'Europe/Madrid')::date + d.dias + d.hora,
  d.motivo, d.estado, d.enviado, d.contesto
from datos d
join public.clientes c on c.email = d.email
where not exists (select 1 from public.citas x where x.cliente_id = c.id);
