-- Mascotas de los clientes. Ejecutar en el SQL Editor DESPUÉS de schema.sql.
-- Se puede repetir: no duplica la tabla, las políticas ni los datos.

begin;

create table if not exists public.mascotas (
  id         bigint generated always as identity primary key,
  cliente_id uuid not null references public.clientes(id) on delete cascade,
  nombre     text not null check (char_length(btrim(nombre)) between 1 and 60),
  especie    text not null
             check (especie in ('perro','gato','ave','conejo','reptil','otro')),
  raza       text check (char_length(raza) <= 60),
  creado_en  timestamptz not null default now()
);

create index if not exists mascotas_cliente_idx
  on public.mascotas (cliente_id, nombre);

alter table public.mascotas enable row level security;

-- Mismo modelo que clientes: solo el personal autorizado.
revoke all on public.mascotas from anon, authenticated;
grant select, delete on public.mascotas to authenticated;
grant insert (cliente_id, nombre, especie, raza),
      update (nombre, especie, raza)
  on public.mascotas to authenticated;

drop policy if exists mascotas_ver on public.mascotas;
create policy mascotas_ver on public.mascotas
  for select to authenticated using ((select public.es_personal()));
drop policy if exists mascotas_alta on public.mascotas;
create policy mascotas_alta on public.mascotas
  for insert to authenticated with check ((select public.es_personal()));
drop policy if exists mascotas_edicion on public.mascotas;
create policy mascotas_edicion on public.mascotas
  for update to authenticated
  using ((select public.es_personal())) with check ((select public.es_personal()));
drop policy if exists mascotas_baja on public.mascotas;
create policy mascotas_baja on public.mascotas
  for delete to authenticated using ((select public.es_personal()));

-- Campo calculado de PostgREST: permite buscar clientes por el nombre de sus
-- mascotas. `security invoker`: se le aplica la misma RLS que a la tabla.
create or replace function public.nombres_mascotas(public.clientes) returns text
language sql stable security invoker set search_path = ''
as $$
  select string_agg(nombre, ', ' order by nombre)
  from public.mascotas where cliente_id = $1.id
$$;
revoke execute on function public.nombres_mascotas(public.clientes) from public, anon;
grant execute on function public.nombres_mascotas(public.clientes) to authenticated;

-- Datos inventados para los 8 clientes de demostración.
insert into public.mascotas (cliente_id, nombre, especie, raza)
select c.id, d.nombre, d.especie, d.raza
from (values
  ('lucia.ferrer@example.com',  'Nala',   'perro',  'Labrador'),
  ('lucia.ferrer@example.com',  'Misu',   'gato',   null),
  ('marcos.ibanez@example.com', 'Trufa',  'perro',  'Mastín'),
  ('nerea.salas@example.com',   'Sombra', 'gato',   'Siamés'),
  ('ivan.cortes@example.com',   'Toby',   'perro',  null),
  ('ivan.cortes@example.com',   'Kira',   'perro',  'Podenco'),
  ('paula.medina@example.com',  'Kiwi',   'ave',    'Periquito'),
  ('hugo.navarro@example.com',  'Draco',  'reptil', 'Gecko'),
  ('sara.quintana@example.com', 'Pipo',   'conejo', 'Enano'),
  ('diego.robles@example.com',  'Canela', 'otro',   'Hurón')
) as d (email, nombre, especie, raza)
join public.clientes c on c.email = d.email
where not exists (
  select 1 from public.mascotas m
  where m.cliente_id = c.id and m.nombre = d.nombre
);

-- Que la API de Supabase vea la tabla y la función sin esperar.
notify pgrst, 'reload schema';

commit;
