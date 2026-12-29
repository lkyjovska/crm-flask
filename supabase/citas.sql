-- Citas de los clientes. Ejecutar en el SQL Editor DESPUÉS de mascotas.sql.
-- Se puede repetir: no duplica la tabla, las políticas ni la vista.

begin;

-- Permite exigir que la mascota de una cita sea del cliente de la cita.
create unique index if not exists mascotas_id_cliente_idx
  on public.mascotas (id, cliente_id);

create table if not exists public.citas (
  id         bigint generated always as identity primary key,
  cliente_id uuid not null references public.clientes(id) on delete cascade,
  mascota_id bigint,
  -- Hora de la clínica (España), sin zona horaria.
  fecha_hora timestamp not null,
  motivo     text not null check (motivo in
             ('vacuna','revision','consulta','cirugia','pregunta_precio')),
  estado     text not null default 'pendiente' check (estado in
             ('pendiente','confirmada','realizada','cancelada','no_vino')),
  recordatorio_enviado boolean not null default false,
  contesto             boolean not null default false,
  creado_en  timestamptz not null default now(),
  check (recordatorio_enviado or not contesto),
  -- Al quitar la mascota, la cita se queda sin mascota.
  foreign key (mascota_id, cliente_id)
    references public.mascotas (id, cliente_id) on delete set null (mascota_id)
);

create index if not exists citas_cliente_idx
  on public.citas (cliente_id, fecha_hora desc);

alter table public.citas enable row level security;

-- Mismo modelo que clientes: solo el personal autorizado. Sin DELETE: una cita
-- se cancela, no se borra.
revoke all on public.citas from anon, authenticated;
grant select on public.citas to authenticated;
grant insert (cliente_id, mascota_id, fecha_hora, motivo),
      update (estado, recordatorio_enviado, contesto)
  on public.citas to authenticated;

drop policy if exists citas_ver on public.citas;
create policy citas_ver on public.citas
  for select to authenticated using ((select public.es_personal()));
drop policy if exists citas_alta on public.citas;
create policy citas_alta on public.citas
  for insert to authenticated with check ((select public.es_personal()));
drop policy if exists citas_edicion on public.citas;
create policy citas_edicion on public.citas
  for update to authenticated
  using ((select public.es_personal())) with check ((select public.es_personal()));

-- Números por cliente. Las definiciones están en la tabla del README y las
-- comprueba pruebas_rls_citas.sql: si cambian, cambian en los tres sitios.
-- `security_invoker`: se aplica la RLS de quien consulta.
create or replace view public.resumen_citas
with (security_invoker = true) as
with ahora as (
  select now() at time zone 'Europe/Madrid' as ya
),
marcadas as (
  select
    c.id as cliente_id,
    a.ya,
    x.fecha_hora,
    x.estado,
    x.fecha_hora > a.ya - interval '12 months' as reciente,
    x.estado = 'realizada' and x.motivo <> 'pregunta_precio'
      and x.fecha_hora <= a.ya as es_visita,
    x.recordatorio_enviado and not x.contesto as sin_contestar
  from public.clientes c
  cross join ahora a
  left join public.citas x on x.cliente_id = c.id
)
select
  cliente_id,
  count(*) filter (where es_visita and reciente) as visitas_ultimo_anio,
  count(*) filter (
    where es_visita and not reciente and fecha_hora > ya - interval '24 months'
  ) as visitas_anio_anterior,
  ya::date - (max(fecha_hora) filter (where es_visita))::date as dias_sin_venir,
  count(*) filter (
    where estado = 'cancelada' and reciente and not sin_contestar
  ) as canceladas,
  count(*) filter (where estado = 'no_vino' and reciente) as faltas_sin_avisar,
  count(*) filter (
    where sin_contestar and reciente
      and (estado in ('cancelada','no_vino')
           or (estado in ('pendiente','confirmada') and fecha_hora <= ya))
  ) as recordatorios_sin_confirmar
from marcadas
group by cliente_id, ya;

revoke all on public.resumen_citas from anon, authenticated;
grant select on public.resumen_citas to authenticated;

-- Que la API de Supabase vea la tabla y la vista sin esperar.
notify pgrst, 'reload schema';

commit;
