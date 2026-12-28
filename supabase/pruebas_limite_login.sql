-- Pruebas del límite de login. Ejecutar en el SQL Editor después de
-- limite_login.sql. Todo se deshace al final (rollback). Si algo falla,
-- aparece un error "FALLO: ...".

begin;

-- 1. La clave pública no puede tocar la tabla ------------------------------
set local role anon;

do $$ begin
  perform 1 from privado.intentos_login;
  raise exception 'FALLO: anon puede leer los intentos';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  insert into privado.intentos_login (clave) values (repeat('a', 64));
  raise exception 'FALLO: anon puede escribir intentos';
exception when insufficient_privilege then null;
end $$;

do $$ begin
  delete from privado.intentos_login;
  raise exception 'FALLO: anon puede borrar intentos';
exception when insufficient_privilege then null;
end $$;

-- 2. Con las funciones: 5 intentos y el sexto se bloquea -------------------
do $$
declare
  clave text := repeat('a', 64);
  ultimo bigint;
begin
  for i in 1..5 loop
    ultimo := public.login_intento(clave);
    if ultimo = 0 then raise exception 'FALLO: bloquea antes de tiempo'; end if;
  end loop;
  if public.login_intento(clave) <> 0 then
    raise exception 'FALLO: el sexto intento no se bloquea';
  end if;

  perform public.login_descartar(clave, ultimo);
  if public.login_intento(clave) = 0 then
    raise exception 'FALLO: descartar no libera el intento';
  end if;

  perform public.login_acierto(clave);
  if public.login_intento(clave) = 0 then
    raise exception 'FALLO: el acierto no pone la cuenta a cero';
  end if;
end $$;

do $$ begin
  perform public.login_intento('ana@example.com');
  raise exception 'FALLO: se admite una clave que no es un HMAC';
exception when check_violation then null;
end $$;

-- 3. Usuario con sesión: no puede ejecutar las funciones -------------------
reset role;
set local role authenticated;

do $$ begin
  perform public.login_acierto(repeat('a', 64));
  raise exception 'FALLO: authenticated puede borrar intentos';
exception when insufficient_privilege then null;
end $$;

-- 4. Las filas viejas se borran solas --------------------------------------
reset role;
insert into privado.intentos_login (clave, momento)
select repeat('b', 64), now() - interval '16 minutes'
from generate_series(1, 5);

set local role anon;
do $$ begin
  if public.login_intento(repeat('b', 64)) = 0 then
    raise exception 'FALLO: cuentan intentos de hace más de 15 minutos';
  end if;
end $$;

reset role;
do $$ begin
  if exists (select 1 from privado.intentos_login
             where momento <= now() - interval '15 minutes') then
    raise exception 'FALLO: quedan filas viejas';
  end if;
end $$;

select 'Pruebas del límite de login superadas' as resultado;

rollback;
