-- GenLab: data warehouse (modelo estrella) para el tablero de gerencia.
-- Ejecutar en el SQL Editor de Supabase después de schema.sql. Se puede volver a ejecutar.
--
-- Grano de fact_study: una fila por estudio.
-- Se carga con `select dw.refresh();` (borra y recarga todo desde public.*).
--
-- Para leerlo desde el backend (supabase-py, `.schema("dw")`): Project Settings > API >
-- "Exposed schemas" y agregar `dw`.

create schema if not exists dw;

-- ============================================================================
-- 1. Dimensiones
-- ============================================================================

create table if not exists dw.dim_date (
    date_key   integer primary key,          -- YYYYMMDD
    full_date  date     not null unique,
    year       smallint not null,
    quarter    smallint not null,
    month      smallint not null,
    month_name text     not null,
    year_month text     not null              -- YYYY-MM, para ordenar y agrupar
);

insert into dw.dim_date (date_key, full_date, year, quarter, month, month_name, year_month)
select
    to_char(d, 'YYYYMMDD')::integer,
    d::date,
    extract(year    from d)::smallint,
    extract(quarter from d)::smallint,
    extract(month   from d)::smallint,
    (array['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto',
           'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'])[extract(month from d)::int],
    to_char(d, 'YYYY-MM')
from generate_series('2024-01-01'::date, '2030-12-31'::date, interval '1 day') as g(d)
on conflict (date_key) do nothing;

create table if not exists dw.dim_patient (
    patient_key serial primary key,
    patient_id  uuid not null unique,         -- clave natural (public.patients.id)
    full_name   text not null,
    sex         text not null,
    age_group   text not null                 -- grupo al momento de la carga
);

create table if not exists dw.dim_doctor (
    doctor_key serial primary key,
    user_id    uuid not null unique,          -- clave natural (public.users.id)
    full_name  text not null,
    province   text not null
);

create table if not exists dw.dim_pathology (
    pathology_key serial primary key,
    pathology_id  integer not null unique,    -- clave natural (public.pathologies.id)
    code          text,
    name          text not null
);

create table if not exists dw.dim_insurer (
    insurer_key serial primary key,
    name        text not null unique          -- 'Particular' cuando no hay obra social
);

create table if not exists dw.dim_state (
    state_key   serial primary key,
    state       text    not null unique,
    state_order integer not null
);

insert into dw.dim_state (state, state_order) values
    ('Creado', 1), ('Pagado', 2), ('Autorizado', 3), ('Rechazado', 4), ('TurnoSacado', 5),
    ('ListoParaRetirar', 6), ('EnCaminoAlLaboratorioCentral', 7), ('EnLaboratorioCentral', 8),
    ('EnViajeACorea', 9), ('EnElAreaDeBioinformatica', 10),
    ('EnAnalisisPorUnBioinformatico', 11), ('ResultadoDisponible', 12)
on conflict (state) do nothing;

insert into dw.dim_insurer (name) values ('Particular') on conflict (name) do nothing;


-- ============================================================================
-- 2. Hecho y tabla puente
-- ============================================================================

create table if not exists dw.fact_study (
    study_id               integer primary key,   -- dimensión degenerada (public.studies.id)
    request_date_key       integer not null references dw.dim_date (date_key),
    result_date_key        integer references dw.dim_date (date_key),   -- null si no hay resultado
    patient_key            integer not null references dw.dim_patient (patient_key),
    doctor_key             integer not null references dw.dim_doctor (doctor_key),
    insurer_key            integer not null references dw.dim_insurer (insurer_key),
    state_key              integer not null references dw.dim_state (state_key),
    -- métricas
    study_count            integer       not null default 1,
    budget_usd             numeric(10, 2) not null default 0,
    collected_usd          numeric(10, 2) not null default 0,
    coupon_discount_usd    numeric(10, 2) not null default 0,
    gene_count             integer,               -- null si el estudio no tiene presupuesto
    days_request_to_result numeric(8, 2),         -- null si no hay resultado
    is_pompe_urgent        integer       not null default 0,
    was_rejected           integer       not null default 0,
    had_resampling         integer       not null default 0
);

-- Si el hecho ya existía con gene_count not null default 0, se corrige.
alter table dw.fact_study alter column gene_count drop not null;
alter table dw.fact_study alter column gene_count drop default;

create index if not exists fact_study_request_date_idx on dw.fact_study (request_date_key);
create index if not exists fact_study_patient_idx      on dw.fact_study (patient_key);
create index if not exists fact_study_doctor_idx       on dw.fact_study (doctor_key);
create index if not exists fact_study_insurer_idx      on dw.fact_study (insurer_key);
create index if not exists fact_study_state_idx        on dw.fact_study (state_key);

-- Un estudio puede tener varias patologías: al agrupar por patología, un estudio cuenta una vez
-- en cada una (la suma de las patologías puede superar el total de estudios).
create table if not exists dw.bridge_study_pathology (
    study_id      integer not null references dw.fact_study (study_id) on delete cascade,
    pathology_key integer not null references dw.dim_pathology (pathology_key),
    primary key (study_id, pathology_key)
);

create index if not exists bridge_pathology_idx on dw.bridge_study_pathology (pathology_key);

-- Una fila por cada carga de dw.refresh(): el tablero muestra la fecha de la última.
create table if not exists dw.load_log (
    id          serial primary key,
    loaded_at   timestamptz not null default now(),
    study_count integer     not null
);


-- ============================================================================
-- 3. ETL: public.* -> dw.*
-- ============================================================================

create or replace function dw.refresh() returns void
language plpgsql
as $$
begin
    -- Dimensiones: se agregan o actualizan, sin borrar (los hechos las referencian)
    insert into dw.dim_patient (patient_id, full_name, sex, age_group)
    select
        p.id,
        p.first_name || ' ' || p.last_name,
        coalesce(p.sex, 'sin_dato'),
        case
            when age(p.birth_date) < interval '1 year'   then '0-1'
            when age(p.birth_date) < interval '18 years' then '1-17'
            when age(p.birth_date) < interval '40 years' then '18-39'
            when age(p.birth_date) < interval '65 years' then '40-64'
            else '65+'
        end
    from public.patients p
    on conflict (patient_id) do update
        set full_name = excluded.full_name, sex = excluded.sex, age_group = excluded.age_group;

    insert into dw.dim_doctor (user_id, full_name, province)
    select u.id, u.first_name || ' ' || u.last_name, coalesce(u.province, 'sin_dato')
    from public.users u
    where u.id in (select requested_by from public.studies)
    on conflict (user_id) do update
        set full_name = excluded.full_name, province = excluded.province;

    insert into dw.dim_pathology (pathology_id, code, name)
    select id, code, name from public.pathologies
    on conflict (pathology_id) do update set code = excluded.code, name = excluded.name;

    insert into dw.dim_insurer (name)
    select distinct insurance_name from public.authorizations
    on conflict (name) do nothing;

    -- Hechos: se recargan completos
    truncate dw.bridge_study_pathology, dw.fact_study;

    insert into dw.fact_study (
        study_id, request_date_key, result_date_key, patient_key, doctor_key, insurer_key,
        state_key, budget_usd, collected_usd, coupon_discount_usd, gene_count,
        days_request_to_result, is_pompe_urgent, was_rejected, had_resampling
    )
    select
        s.id,
        to_char(s.created_at at time zone 'America/Argentina/Buenos_Aires', 'YYYYMMDD')::integer,
        case when r.result_at is not null then
            to_char(r.result_at at time zone 'America/Argentina/Buenos_Aires', 'YYYYMMDD')::integer
        end,
        dp.patient_key,
        dd.doctor_key,
        di.insurer_key,
        ds.state_key,
        coalesce(b.amount_usd, 0),
        coalesce(c.collected, 0),
        case when c.used_coupon then greatest(coalesce(b.amount_usd, 0) - coalesce(c.collected, 0), 0)
             else 0 end,
        b.gene_count,
        case when r.result_at is not null then
            round(extract(epoch from (r.result_at - s.created_at)) / 86400.0, 2)
        end,
        case when s.pompe_urgent then 1 else 0 end,
        case when la.status = 'Rechazado' then 1 else 0 end,
        case when exists (
            select 1 from public.resamplings rs where rs.study_id = s.id
        ) then 1 else 0 end
    from public.studies s
    join dw.dim_patient dp on dp.patient_id = s.patient_id
    join dw.dim_doctor  dd on dd.user_id = s.requested_by
    join dw.dim_state   ds on ds.state = s.state
    left join public.budgets b on b.study_id = s.id
    -- Caja: solo pagos reales; los asientos "obra_social (...)" son facturación, no cobro
    left join lateral (
        select sum(p.amount_usd) as collected,
               bool_or(p.coupon_id is not null or p.coupon_code is not null) as used_coupon
        from public.payments p
        where p.study_id = s.id and p.method not like 'obra_social%'
    ) c on true
    left join lateral (
        select max(h.changed_at) as result_at
        from public.study_state_history h
        where h.study_id = s.id and h.to_state = 'ResultadoDisponible'
    ) r on true
    -- Obra social y rechazo: los de la autorización más reciente; sin autorización es 'Particular'.
    -- Un estudio rechazado por una obra social y autorizado después por otra no cuenta como rechazado.
    left join lateral (
        select a.insurance_name, a.status
        from public.authorizations a
        where a.study_id = s.id
        order by a.created_at desc, a.id desc
        limit 1
    ) la on true
    join dw.dim_insurer di on di.name = coalesce(la.insurance_name, 'Particular');

    insert into dw.bridge_study_pathology (study_id, pathology_key)
    select sp.study_id, dpa.pathology_key
    from public.study_pathologies sp
    join dw.dim_pathology dpa on dpa.pathology_id = sp.pathology_id
    where sp.study_id in (select study_id from dw.fact_study);

    if (select count(*) from dw.fact_study) <> (select count(*) from public.studies) then
        raise exception 'dw.refresh: fact_study (%) no coincide con studies (%)',
            (select count(*) from dw.fact_study), (select count(*) from public.studies);
    end if;

    insert into dw.load_log (study_count) select count(*) from dw.fact_study;
end;
$$;


-- ============================================================================
-- 3b. Vista de lectura para el backend
-- ============================================================================
-- Un estudio por fila, con las dimensiones ya unidas y las patologías en listas. El backend
-- solo lee esta vista y las dimensiones del filtro; no cambia el modelo ni la carga.

create or replace view dw.v_study as
select
    f.study_id,
    d.full_date  as request_date,
    d.year,
    d.quarter,
    d.month,
    d.year_month,
    rd.full_date as result_date,
    p.full_name  as patient,
    p.sex,
    p.age_group,
    dr.user_id   as doctor_id,
    dr.full_name as doctor,
    dr.province,
    i.name       as insurer,
    s.state,
    s.state_order,
    f.study_count,
    f.budget_usd,
    f.collected_usd,
    f.coupon_discount_usd,
    f.gene_count,
    f.days_request_to_result,
    f.is_pompe_urgent,
    f.was_rejected,
    f.had_resampling,
    coalesce(pa.pathology_ids, '{}'::integer[])  as pathology_ids,
    coalesce(pa.pathology_names, '{}'::text[])   as pathology_names
from dw.fact_study f
join dw.dim_date    d  on d.date_key = f.request_date_key
left join dw.dim_date rd on rd.date_key = f.result_date_key
join dw.dim_patient p  on p.patient_key = f.patient_key
join dw.dim_doctor  dr on dr.doctor_key = f.doctor_key
join dw.dim_insurer i  on i.insurer_key = f.insurer_key
join dw.dim_state   s  on s.state_key = f.state_key
left join lateral (
    select array_agg(dp.pathology_id order by dp.pathology_id) as pathology_ids,
           array_agg(dp.name order by dp.pathology_id)         as pathology_names
    from dw.bridge_study_pathology b
    join dw.dim_pathology dp on dp.pathology_key = b.pathology_key
    where b.study_id = f.study_id
) pa on true;


-- ============================================================================
-- 4. Permisos: solo el backend (service role) lee el warehouse
-- ============================================================================

revoke all on schema dw from anon, authenticated;
revoke all on all tables in schema dw from anon, authenticated;
revoke all on function dw.refresh() from anon, authenticated, public;

grant usage on schema dw to service_role;
grant all on all tables in schema dw to service_role;
grant all on all sequences in schema dw to service_role;
grant execute on function dw.refresh() to service_role;
