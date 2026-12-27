-- Pruebas de las políticas RLS. Ejecutar en el SQL Editor después de schema.sql.
-- Todo ocurre dentro de una transacción que se deshace al final (rollback):
-- no deja usuarios ni datos. Si algo falla, aparece un error "FALLO: ...".

begin;

-- Preparación (como postgres, sin RLS) -------------------------------------
insert into auth.users (id, email) values
  ('00000000-0000-4000-8000-000000000001', 'rls-personal@example.com'),
  ('00000000-0000-4000-8000-000000000002', 'rls-ajeno@example.com');

insert into public.personal (user_id, nombre)
values ('00000000-0000-4000-8000-000000000001', 'Personal de prueba');

insert into public.clientes (id, nombre, email)
values ('00000000-0000-4000-8000-0000000000c1', 'Cliente RLS', 'rls-cliente@example.com');

insert into public.notas (cliente_id, texto)
values ('00000000-0000-4000-8000-0000000000c1', 'Nota de prueba');

-- 1. Sin sesión (anon): ningún acceso --------------------------------------
set local role anon;
select set_config('request.jwt.claims', '{"role":"anon"}', true);

do $$ begin
  perform 1 from public.clientes;
  raise exception 'FALLO: anon puede leer clientes';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  perform 1 from public.notas;
  raise exception 'FALLO: anon puede leer notas';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  perform 1 from public.personal;
  raise exception 'FALLO: anon puede leer personal';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  insert into public.clientes (nombre) values ('Intruso');
  raise exception 'FALLO: anon puede dar de alta';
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
  select count(*) into n from public.clientes;
  if n <> 0 then raise exception 'FALLO: un ajeno ve clientes'; end if;

  select count(*) into n from public.notas;
  if n <> 0 then raise exception 'FALLO: un ajeno ve notas'; end if;

  select count(*) into n from public.personal;
  if n <> 0 then raise exception 'FALLO: un ajeno ve al personal'; end if;

  update public.clientes set nombre = 'Cambiado';
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FALLO: un ajeno edita clientes'; end if;

  delete from public.clientes;
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FALLO: un ajeno da de baja clientes'; end if;
end $$;

do $$ begin
  insert into public.clientes (nombre) values ('Intruso');
  raise exception 'FALLO: un ajeno puede dar de alta';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  insert into public.notas (cliente_id, texto)
  values ('00000000-0000-4000-8000-0000000000c1', 'Intrusa');
  raise exception 'FALLO: un ajeno puede añadir notas';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  insert into public.personal (user_id, nombre)
  values ('00000000-0000-4000-8000-000000000002', 'Intruso');
  raise exception 'FALLO: un ajeno puede autorizarse';
exception when insufficient_privilege then null;
end $$;

-- 3. Personal autorizado ----------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"00000000-0000-4000-8000-000000000001","role":"authenticated"}', true);

do $$
declare
  n bigint;
  nuevo uuid;
begin
  select count(*) into n from public.personal;
  if n <> 1 then raise exception 'FALLO: el personal debe ver solo su fila'; end if;

  select count(*) into n from public.clientes
  where id = '00000000-0000-4000-8000-0000000000c1';
  if n <> 1 then raise exception 'FALLO: el personal no ve clientes'; end if;

  insert into public.clientes (nombre) values ('Alta RLS') returning id into nuevo;
  insert into public.notas (cliente_id, texto) values (nuevo, 'Primera nota');

  update public.clientes set estado = 'activo' where id = nuevo;
  get diagnostics n = row_count;
  if n <> 1 then raise exception 'FALLO: el personal no puede editar'; end if;

  delete from public.clientes where id = nuevo;
  get diagnostics n = row_count;
  if n <> 1 then raise exception 'FALLO: el personal no puede dar de baja'; end if;

  select count(*) into n from public.notas where cliente_id = nuevo;
  if n <> 0 then raise exception 'FALLO: las notas no se borran en cascada'; end if;
end $$;

do $$ begin
  insert into public.clientes (nombre, email)
  values ('Repetido', 'rls-cliente@example.com');
  raise exception 'FALLO: se admite un correo repetido';
exception when unique_violation then null;
end $$;

do $$ begin
  delete from public.notas;
  raise exception 'FALLO: se pueden borrar notas sueltas';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  update public.clientes set creado_en = now();
  raise exception 'FALLO: se puede cambiar creado_en';
exception when insufficient_privilege then null;
end $$;

reset role;
rollback;

select 'Pruebas RLS superadas' as resultado;
