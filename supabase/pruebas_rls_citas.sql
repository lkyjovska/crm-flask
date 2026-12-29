-- Pruebas de permisos y definiciones de las citas. Ejecutar en el SQL Editor
-- después de citas.sql. Todo ocurre dentro de una transacción que se deshace al
-- final (rollback): no deja usuarios ni datos. Si algo falla, aparece un error
-- "FALLO: ...".

begin;

-- Preparación (como postgres, sin RLS) -------------------------------------
insert into auth.users (id, email) values
  ('00000000-0000-4000-8000-000000000001', 'rls-personal@example.com'),
  ('00000000-0000-4000-8000-000000000002', 'rls-ajeno@example.com');

insert into public.personal (user_id, nombre)
values ('00000000-0000-4000-8000-000000000001', 'Personal de prueba');

-- Un cliente por definición, para que un fallo señale cuál es.
insert into public.clientes (id, nombre) values
  ('00000000-0000-4000-8000-0000000000c1', 'Visitas'),
  ('00000000-0000-4000-8000-0000000000c2', 'Canceladas'),
  ('00000000-0000-4000-8000-0000000000c3', 'Faltas'),
  ('00000000-0000-4000-8000-0000000000c4', 'Recordatorios'),
  ('00000000-0000-4000-8000-0000000000c5', 'Sin visitas'),
  ('00000000-0000-4000-8000-0000000000c6', 'Sin citas');

insert into public.mascotas (cliente_id, nombre, especie) values
  ('00000000-0000-4000-8000-0000000000c1', 'Mascota RLS', 'gato'),
  ('00000000-0000-4000-8000-0000000000c2', 'Ajena RLS', 'perro');

-- `cuando` se suma a la hora actual de la clínica.
insert into public.citas
  (cliente_id, fecha_hora, motivo, estado, recordatorio_enviado, contesto)
select
  ('00000000-0000-4000-8000-0000000000' || d.cliente)::uuid,
  (now() at time zone 'Europe/Madrid') + d.cuando::interval,
  d.motivo, d.estado, d.enviado, d.contesto
from (values
  -- Visitas: 2 en el último año y 2 en el anterior. La última, hace 10 días.
  ('c1', '-10 days',   'vacuna',          'realizada',  false, false),
  ('c1', '-11 months', 'revision',        'realizada',  false, false),
  ('c1', '-13 months', 'consulta',        'realizada',  false, false),
  ('c1', '-23 months', 'cirugia',         'realizada',  false, false),
  ('c1', '-25 months', 'vacuna',          'realizada',  false, false),
  -- No son visitas: pregunta de precio, fecha futura y otros estados.
  ('c1', '-1 day',     'pregunta_precio', 'realizada',  false, false),
  ('c1', '-14 months', 'pregunta_precio', 'realizada',  false, false),
  ('c1', '5 days',     'vacuna',          'realizada',  false, false),
  ('c1', '-2 days',    'vacuna',          'confirmada', false, false),
  -- Canceladas: cuentan 3 (una de ellas futura).
  ('c2', '-1 month',   'vacuna',          'cancelada',  false, false),
  ('c2', '-2 months',  'vacuna',          'cancelada',  true,  true),
  ('c2', '1 month',    'vacuna',          'cancelada',  false, false),
  ('c2', '-13 months', 'vacuna',          'cancelada',  false, false),
  -- Con recordatorio sin contestar: no es cancelada, es sin confirmar.
  ('c2', '-3 months',  'vacuna',          'cancelada',  true,  false),
  -- Faltas: cuentan 2.
  ('c3', '-1 month',   'vacuna',          'no_vino',    false, false),
  ('c3', '-11 months', 'vacuna',          'no_vino',    true,  true),
  ('c3', '-13 months', 'vacuna',          'no_vino',    true,  false),
  -- Sin confirmar: cuentan las cuatro primeras.
  ('c4', '-1 day',     'vacuna',          'pendiente',  true,  false),
  ('c4', '-2 days',    'vacuna',          'confirmada', true,  false),
  ('c4', '-3 days',    'vacuna',          'no_vino',    true,  false),
  ('c4', '10 days',    'vacuna',          'cancelada',  true,  false),
  -- Y estas no: futura abierta, contestada, realizada, sin enviar y antigua.
  ('c4', '7 days',     'vacuna',          'pendiente',  true,  false),
  ('c4', '-4 days',    'vacuna',          'pendiente',  true,  true),
  ('c4', '-5 days',    'vacuna',          'realizada',  true,  false),
  ('c4', '-6 days',    'vacuna',          'pendiente',  false, false),
  ('c4', '-13 months', 'vacuna',          'pendiente',  true,  false),
  -- Solo una pregunta de precio: nunca ha venido.
  ('c5', '-1 month',   'pregunta_precio', 'realizada',  false, false)
) as d (cliente, cuando, motivo, estado, enviado, contesto);

-- 1. Sin sesión (anon): ningún acceso --------------------------------------
set local role anon;
select set_config('request.jwt.claims', '{"role":"anon"}', true);

do $$ begin
  perform 1 from public.citas;
  raise exception 'FALLO: anon puede leer citas';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  perform 1 from public.resumen_citas;
  raise exception 'FALLO: anon puede leer resumen_citas';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  insert into public.citas (cliente_id, fecha_hora, motivo)
  values ('00000000-0000-4000-8000-0000000000c1', '2030-01-01 10:00', 'vacuna');
  raise exception 'FALLO: anon puede añadir citas';
exception when insufficient_privilege then null;
end $$;

-- 2. Con sesión pero fuera de `personal` -----------------------------------
reset role;
set local role authenticated;
select set_config('request.jwt.claims',
  '{"sub":"00000000-0000-4000-8000-000000000002","role":"authenticated"}', true);

do $$
declare n bigint;
begin
  select count(*) into n from public.citas;
  if n <> 0 then raise exception 'FALLO: un ajeno ve citas'; end if;

  select count(*) into n from public.resumen_citas;
  if n <> 0 then raise exception 'FALLO: un ajeno ve el resumen'; end if;

  update public.citas set estado = 'cancelada';
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FALLO: un ajeno cambia citas'; end if;
end $$;

do $$ begin
  insert into public.citas (cliente_id, fecha_hora, motivo)
  values ('00000000-0000-4000-8000-0000000000c1', '2030-01-01 10:00', 'vacuna');
  raise exception 'FALLO: un ajeno puede añadir citas';
exception when insufficient_privilege then null;
end $$;

-- 3. Personal autorizado: definiciones --------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"00000000-0000-4000-8000-000000000001","role":"authenticated"}', true);

do $$
declare r public.resumen_citas;
begin
  select * into r from public.resumen_citas
  where cliente_id = '00000000-0000-4000-8000-0000000000c1';
  if r.visitas_ultimo_anio <> 2 then
    raise exception 'FALLO: visitas del último año = %', r.visitas_ultimo_anio;
  end if;
  if r.visitas_anio_anterior <> 2 then
    raise exception 'FALLO: visitas del año anterior = %', r.visitas_anio_anterior;
  end if;
  if r.dias_sin_venir is distinct from 10 then
    raise exception 'FALLO: días desde la última visita = %', r.dias_sin_venir;
  end if;

  select * into r from public.resumen_citas
  where cliente_id = '00000000-0000-4000-8000-0000000000c2';
  if r.canceladas <> 3 then
    raise exception 'FALLO: canceladas = %', r.canceladas;
  end if;
  if r.recordatorios_sin_confirmar <> 1 then
    raise exception 'FALLO: cancelada sin contestar, sin confirmar = %',
      r.recordatorios_sin_confirmar;
  end if;

  select * into r from public.resumen_citas
  where cliente_id = '00000000-0000-4000-8000-0000000000c3';
  if r.faltas_sin_avisar <> 2 then
    raise exception 'FALLO: faltas sin avisar = %', r.faltas_sin_avisar;
  end if;

  select * into r from public.resumen_citas
  where cliente_id = '00000000-0000-4000-8000-0000000000c4';
  if r.recordatorios_sin_confirmar <> 4 then
    raise exception 'FALLO: recordatorios sin confirmar = %',
      r.recordatorios_sin_confirmar;
  end if;

  select * into r from public.resumen_citas
  where cliente_id = '00000000-0000-4000-8000-0000000000c5';
  if r.visitas_ultimo_anio <> 0 or r.dias_sin_venir is not null then
    raise exception 'FALLO: una pregunta de precio cuenta como visita';
  end if;

  select * into r from public.resumen_citas
  where cliente_id = '00000000-0000-4000-8000-0000000000c6';
  if r.cliente_id is null or r.visitas_ultimo_anio + r.visitas_anio_anterior
      + r.canceladas + r.faltas_sin_avisar + r.recordatorios_sin_confirmar <> 0
      or r.dias_sin_venir is not null then
    raise exception 'FALLO: el resumen de un cliente sin citas no está a cero';
  end if;
end $$;

-- 4. Personal autorizado: permisos y reglas ---------------------------------
do $$
declare
  n bigint;
  nueva bigint;
begin
  insert into public.citas (cliente_id, mascota_id, fecha_hora, motivo)
  select cliente_id, id, '2030-01-01 10:00', 'vacuna' from public.mascotas
  where cliente_id = '00000000-0000-4000-8000-0000000000c1'
  returning id into nueva;

  update public.citas set estado = 'confirmada', recordatorio_enviado = true
  where id = nueva;
  get diagnostics n = row_count;
  if n <> 1 then raise exception 'FALLO: el personal no puede cambiar citas'; end if;

  delete from public.mascotas
  where cliente_id = '00000000-0000-4000-8000-0000000000c1';
  select count(*) into n from public.citas where id = nueva and mascota_id is null;
  if n <> 1 then
    raise exception 'FALLO: al quitar la mascota se pierde la cita';
  end if;
end $$;

do $$ begin
  delete from public.citas;
  raise exception 'FALLO: se pueden borrar citas';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  update public.citas set fecha_hora = fecha_hora;
  raise exception 'FALLO: se puede cambiar la fecha';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  insert into public.citas (cliente_id, mascota_id, fecha_hora, motivo)
  select '00000000-0000-4000-8000-0000000000c1', id, '2030-01-01 10:00', 'vacuna'
  from public.mascotas
  where cliente_id = '00000000-0000-4000-8000-0000000000c2';
  raise exception 'FALLO: se admite la mascota de otro cliente';
exception when foreign_key_violation then null;
end $$;

do $$ begin
  insert into public.citas (cliente_id, fecha_hora, motivo)
  values ('00000000-0000-4000-8000-0000000000c1', '2030-01-01 10:00', 'baño');
  raise exception 'FALLO: se admite un motivo desconocido';
exception when check_violation then null;
end $$;

do $$ begin
  update public.citas set contesto = true where not recordatorio_enviado;
  raise exception 'FALLO: se puede contestar sin recordatorio';
exception when check_violation then null;
end $$;

do $$
declare n bigint;
begin
  delete from public.clientes where id = '00000000-0000-4000-8000-0000000000c1';
  select count(*) into n from public.citas
  where cliente_id = '00000000-0000-4000-8000-0000000000c1';
  if n <> 0 then raise exception 'FALLO: las citas no se borran en cascada'; end if;
end $$;

reset role;
rollback;

select 'Pruebas de citas superadas' as resultado;
