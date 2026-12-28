-- Límite de intentos de inicio de sesión: 5 fallos en 15 minutos.
-- Ejecutar en el SQL Editor de Supabase. Se puede repetir.
--
-- La tabla solo guarda un HMAC de IP + correo que calcula la app, y la hora.
-- Está en un esquema que la API no publica y nadie la toca directamente: solo
-- las tres funciones de abajo, que la clave pública (anon) puede ejecutar.

begin;

create schema if not exists privado;
revoke all on schema privado from public, anon, authenticated;

create table if not exists privado.intentos_login (
  id      bigint generated always as identity primary key,
  clave   text not null check (clave ~ '^[0-9a-f]{64}$'),
  momento timestamptz not null default now()
);
create index if not exists intentos_login_clave_idx
  on privado.intentos_login (clave, momento);
create index if not exists intentos_login_momento_idx
  on privado.intentos_login (momento);

alter table privado.intentos_login enable row level security;
revoke all on privado.intentos_login from public, anon, authenticated;

-- Devuelve 0 si está bloqueado; si no, apunta el intento y devuelve su número.
create or replace function public.login_intento(p_clave text) returns bigint
language plpgsql volatile security definer set search_path = ''
as $$
declare
  nuevo bigint;
begin
  -- Borra las filas viejas. `skip locked` evita esperas entre peticiones.
  delete from privado.intentos_login where id in (
    select id from privado.intentos_login
    where momento <= now() - interval '15 minutes'
    for update skip locked
  );

  -- Las peticiones simultáneas de la misma clave pasan de una en una.
  perform pg_advisory_xact_lock(hashtextextended(p_clave, 0));

  if (select count(*) from privado.intentos_login
      where clave = p_clave
        and momento > now() - interval '15 minutes') >= 5 then
    return 0;
  end if;

  insert into privado.intentos_login (clave) values (p_clave)
  returning id into nuevo;
  return nuevo;
end
$$;

-- Entrada correcta: la cuenta vuelve a cero.
create or replace function public.login_acierto(p_clave text) returns void
language sql volatile security definer set search_path = ''
as $$
  delete from privado.intentos_login where clave = p_clave
$$;

-- Intento que no llegó a comprobar la contraseña (Supabase Auth caído).
create or replace function public.login_descartar(p_clave text, p_id bigint)
returns void
language sql volatile security definer set search_path = ''
as $$
  delete from privado.intentos_login where clave = p_clave and id = p_id
$$;

revoke execute on function
  public.login_intento(text),
  public.login_acierto(text),
  public.login_descartar(text, bigint)
  from public, anon, authenticated;
grant execute on function
  public.login_intento(text),
  public.login_acierto(text),
  public.login_descartar(text, bigint)
  to anon;

commit;
