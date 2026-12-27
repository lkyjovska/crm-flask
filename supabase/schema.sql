-- CRM Clínica Veterinaria Huellas: tablas, permisos y Row Level Security.
-- Ejecutar una sola vez en el SQL Editor de Supabase.

begin;

create table public.personal (
  user_id   uuid primary key references auth.users(id) on delete cascade,
  nombre    text not null,
  creado_en timestamptz not null default now()
);

create table public.clientes (
  id        uuid primary key default gen_random_uuid(),
  nombre    text not null check (char_length(btrim(nombre)) between 1 and 100),
  email     text unique check (char_length(email) <= 254 and position('@' in email) > 1),
  telefono  text check (char_length(telefono) <= 30),
  empresa   text check (char_length(empresa) <= 100),
  estado    text not null default 'lead' check (estado in ('lead','activo','inactivo')),
  creado_en timestamptz not null default now()
);

create table public.notas (
  id         bigint generated always as identity primary key,
  cliente_id uuid not null references public.clientes(id) on delete cascade,
  texto      text not null check (char_length(btrim(texto)) between 1 and 2000),
  creado_en  timestamptz not null default now()
);

create index notas_cliente_idx on public.notas (cliente_id, creado_en desc);
create index clientes_creado_idx on public.clientes (creado_en desc);

alter table public.personal enable row level security;
alter table public.clientes enable row level security;
alter table public.notas    enable row level security;

-- Permisos de tabla: RLS filtra filas, pero además hace falta GRANT.
revoke all on public.personal, public.clientes, public.notas from anon, authenticated;
grant select on public.personal to authenticated;
grant select, delete on public.clientes to authenticated;
grant insert (nombre, email, telefono, empresa, estado),
      update (nombre, email, telefono, empresa, estado)
  on public.clientes to authenticated;
grant select on public.notas to authenticated;
grant insert (cliente_id, texto) on public.notas to authenticated;

-- Cada cuenta solo puede ver su propia fila de personal.
create policy personal_ver_propia on public.personal
  for select to authenticated
  using (user_id = (select auth.uid()));

create function public.es_personal() returns boolean
language sql stable security invoker set search_path = ''
as $$
  select exists (select 1 from public.personal where user_id = (select auth.uid()))
$$;
revoke execute on function public.es_personal() from public, anon;
grant execute on function public.es_personal() to authenticated;

create policy clientes_ver on public.clientes
  for select to authenticated using ((select public.es_personal()));
create policy clientes_alta on public.clientes
  for insert to authenticated with check ((select public.es_personal()));
create policy clientes_edicion on public.clientes
  for update to authenticated
  using ((select public.es_personal())) with check ((select public.es_personal()));
create policy clientes_baja on public.clientes
  for delete to authenticated using ((select public.es_personal()));

create policy notas_ver on public.notas
  for select to authenticated using ((select public.es_personal()));
create policy notas_alta on public.notas
  for insert to authenticated with check ((select public.es_personal()));

commit;

-- Alta de personal: desactiva el registro público, crea el usuario en
-- Authentication > Users y ejecuta (con su correo):
--
--   insert into public.personal (user_id, nombre)
--   select id, 'Ana Prueba' from auth.users where email = 'ana@huellas.example';
