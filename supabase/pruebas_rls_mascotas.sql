-- Pruebas RLS de mascotas. Ejecutar en el SQL Editor después de mascotas.sql.
-- Todo ocurre dentro de una transacción que se deshace al final (rollback):
-- no deja usuarios ni datos. Si algo falla, aparece un error "FALLO: ...".

begin;

-- Preparación (como postgres, sin RLS) -------------------------------------
insert into auth.users (id, email) values
  ('00000000-0000-4000-8000-000000000001', 'rls-personal@example.com'),
  ('00000000-0000-4000-8000-000000000002', 'rls-ajeno@example.com');

insert into public.personal (user_id, nombre)
values ('00000000-0000-4000-8000-000000000001', 'Personal de prueba');

insert into public.clientes (id, nombre)
values ('00000000-0000-4000-8000-0000000000c1', 'Cliente RLS');

insert into public.mascotas (cliente_id, nombre, especie)
values ('00000000-0000-4000-8000-0000000000c1', 'Mascota RLS', 'gato');

-- 1. Sin sesión (anon): ningún acceso --------------------------------------
set local role anon;
select set_config('request.jwt.claims', '{"role":"anon"}', true);

do $$ begin
  perform 1 from public.mascotas;
  raise exception 'FALLO: anon puede leer mascotas';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  insert into public.mascotas (cliente_id, nombre, especie)
  values ('00000000-0000-4000-8000-0000000000c1', 'Intrusa', 'perro');
  raise exception 'FALLO: anon puede añadir mascotas';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  perform public.nombres_mascotas(null::public.clientes);
  raise exception 'FALLO: anon puede ejecutar nombres_mascotas';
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
  select count(*) into n from public.mascotas;
  if n <> 0 then raise exception 'FALLO: un ajeno ve mascotas'; end if;

  update public.mascotas set nombre = 'Cambiada';
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FALLO: un ajeno edita mascotas'; end if;

  delete from public.mascotas;
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FALLO: un ajeno quita mascotas'; end if;
end $$;

do $$ begin
  insert into public.mascotas (cliente_id, nombre, especie)
  values ('00000000-0000-4000-8000-0000000000c1', 'Intrusa', 'perro');
  raise exception 'FALLO: un ajeno puede añadir mascotas';
exception when insufficient_privilege then null;
end $$;

-- 3. Personal autorizado ----------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"00000000-0000-4000-8000-000000000001","role":"authenticated"}', true);

do $$
declare
  n bigint;
  nueva bigint;
  nombres text;
begin
  insert into public.mascotas (cliente_id, nombre, especie)
  values ('00000000-0000-4000-8000-0000000000c1', 'Alta RLS', 'ave')
  returning id into nueva;

  select public.nombres_mascotas(c) into nombres from public.clientes c
  where c.id = '00000000-0000-4000-8000-0000000000c1';
  if nombres is distinct from 'Alta RLS, Mascota RLS' then
    raise exception 'FALLO: nombres_mascotas devuelve %', nombres;
  end if;

  update public.mascotas set especie = 'otro' where id = nueva;
  get diagnostics n = row_count;
  if n <> 1 then raise exception 'FALLO: el personal no puede editar'; end if;

  delete from public.mascotas where id = nueva;
  get diagnostics n = row_count;
  if n <> 1 then raise exception 'FALLO: el personal no puede quitar'; end if;
end $$;

do $$ begin
  insert into public.mascotas (cliente_id, nombre, especie)
  values ('00000000-0000-4000-8000-0000000000c1', 'Rara', 'dragón');
  raise exception 'FALLO: se admite una especie desconocida';
exception when check_violation then null;
end $$;

do $$ begin
  update public.mascotas set cliente_id = cliente_id;
  raise exception 'FALLO: se puede cambiar el dueño';
exception when insufficient_privilege then null;
end $$;

do $$
declare n bigint;
begin
  delete from public.clientes where id = '00000000-0000-4000-8000-0000000000c1';
  select count(*) into n from public.mascotas
  where cliente_id = '00000000-0000-4000-8000-0000000000c1';
  if n <> 0 then raise exception 'FALLO: las mascotas no se borran en cascada'; end if;
end $$;

reset role;
rollback;

select 'Pruebas RLS de mascotas superadas' as resultado;
