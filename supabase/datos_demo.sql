-- Datos inventados para probar el CRM. Ejecutar después de schema.sql.
-- Se puede repetir: los clientes que ya existen (mismo correo) se omiten y sus
-- notas no se duplican.

with datos (nombre, email, telefono, empresa, estado) as (
  values
    ('Lucía Ferrer',   'lucia.ferrer@example.com',   '600 000 001', null,                        'activo'),
    ('Marcos Ibáñez',  'marcos.ibanez@example.com',  '600 000 002', 'Granja Los Olivos',         'activo'),
    ('Nerea Salas',    'nerea.salas@example.com',    '600 000 003', null,                        'lead'),
    ('Iván Cortés',    'ivan.cortes@example.com',    '600 000 004', 'Protectora Patitas',        'activo'),
    ('Paula Medina',   'paula.medina@example.com',   null,          null,                        'inactivo'),
    ('Hugo Navarro',   'hugo.navarro@example.com',   '600 000 006', 'Hípica El Robledal',        'lead'),
    ('Sara Quintana',  'sara.quintana@example.com',  '600 000 007', null,                        'activo'),
    ('Diego Robles',   'diego.robles@example.com',   '600 000 008', 'Criadero Monte Claro',      'inactivo')
),
nuevos as (
  insert into public.clientes (nombre, email, telefono, empresa, estado)
  select nombre, email, telefono, empresa, estado from datos
  on conflict (email) do nothing
  returning id, email
),
textos (email, texto) as (
  values
    ('lucia.ferrer@example.com',  'Perra Nala, 4 años. Vacunación anual al día.'),
    ('lucia.ferrer@example.com',  'Pide cita para revisión dental.'),
    ('marcos.ibanez@example.com', 'Revisión trimestral del rebaño acordada.'),
    ('nerea.salas@example.com',   'Preguntó por precios de esterilización para un gato.'),
    ('ivan.cortes@example.com',   'Trae tres cachorros para la primera vacuna.'),
    ('ivan.cortes@example.com',   'Solicita factura mensual agrupada.'),
    ('paula.medina@example.com',  'Se mudó a otra ciudad.'),
    ('hugo.navarro@example.com',  'Interesado en visitas a domicilio para caballos.'),
    ('sara.quintana@example.com', 'Conejo Pipo en tratamiento; revisar en dos semanas.'),
    ('diego.robles@example.com',  'Sin actividad desde la última campaña.')
)
insert into public.notas (cliente_id, texto)
select nuevos.id, textos.texto
from nuevos
join textos on textos.email = nuevos.email;
