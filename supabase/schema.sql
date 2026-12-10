-- GenLab: esquema completo de la base. Ejecutar de una vez en el SQL Editor de Supabase
-- (pegar todo el archivo y "Run"). Se puede volver a ejecutar sin romper nada: todo es
-- "if not exists" / "on conflict do nothing".
--
-- Las contraseñas y los códigos por mail los maneja Supabase Auth (auth.users).
-- El backend usa la service role key, que no pasa por RLS: por eso RLS queda activada y sin
-- políticas en todas las tablas, y se le quitan los permisos a la anon key (que es pública).
--
-- Qué es definición del equipo y qué es propuesta (a confirmar con quien tenga cada módulo):
--   * Propuestas: los valores de estado de `batches`, `authorizations`, `appointments`,
--     `analyses` y `coupons`, el origen de `study_genes`, y que una cuenta (`users`) pueda tener
--     varios pacientes (hermanos menores con el mismo mail de los padres). Son columnas de texto
--     con CHECK: cambiar los valores es editar el CHECK, no migrar datos.
--   * Los estados del estudio son los de `EstadoEstudio` (backend/app/core/enums.py). No se
--     agregan ni se cambian sin avisar al equipo; `tests/test_schema.py` verifica que coincidan.
--     "Pompe urgente" es una marca (`studies.pompe_urgent`), no un estado.
--   * Pendientes de la especificación que NO se resuelven acá: P1, P2, P3, P4, P5, P6, P7, P8,
--     P11, P12, P13, P14, P15 y P16.
--
-- Primer administrador general (no se puede crear desde la aplicación):
--   1. Authentication > Users > "Add user" (con "Auto Confirm User"), con su mail y contraseña.
--   2. Copiar el UUID del usuario creado y ejecutar, completando los datos:
--        insert into public.users (id, email, first_name, last_name, phone, role)
--        values ('<UUID>', '<mail en minúsculas>', '<nombre>', '<apellido>', '<teléfono>',
--                'administrador_general');
--
-- Desbloquear una cuenta a mano, si hiciera falta (la aplicación tiene el botón del administrador):
--   update public.users set blocked = false, failed_attempts = 0 where email = '<mail>';


-- ============================================================================
-- 1. Acceso (M1)
-- ============================================================================

create table if not exists public.specialties (
    id   serial primary key,
    name text not null unique
);

create table if not exists public.users (
    id                   uuid primary key references auth.users (id) on delete cascade,
    email                text not null unique,
    first_name           text not null,
    last_name            text not null,
    phone                text not null,
    role                 text not null check (role in (
        'administrador_general', 'gerente_medico', 'medico_tratante', 'paciente',
        'administrativo_laboratorio', 'transportista', 'bioinformatico'
    )),
    province             text,
    license_number       text,
    must_change_password boolean not null default false,
    failed_attempts      integer not null default 0,
    blocked              boolean not null default false,
    created_at           timestamptz not null default now()
);

-- Las cuentas de autoalta quedan en false hasta que el administrador general las aprueba. Las
-- que ya existían y las que crea el administrador nacen aprobadas.
alter table public.users add column if not exists approved boolean not null default true;

-- M1-RF5: un solo transportista por provincia
create unique index if not exists users_one_carrier_per_province
    on public.users (province) where role = 'transportista';

create table if not exists public.user_specialties (
    user_id      uuid    not null references public.users (id) on delete cascade,
    specialty_id integer not null references public.specialties (id),
    primary key (user_id, specialty_id)
);

-- M1-RF8: dispositivos desde los que ya se verificó un código. Se guarda el hash (sha256) del
-- identificador del navegador, nunca el identificador.
create table if not exists public.trusted_devices (
    user_id     uuid        not null references public.users (id) on delete cascade,
    device_hash text        not null,
    created_at  timestamptz not null default now(),
    primary key (user_id, device_hash)
);

-- Catálogo de ejemplo: ajustarlo con el que defina la cátedra
insert into public.specialties (name) values
    ('Genética médica'), ('Pediatría'), ('Neurología'), ('Cardiología'),
    ('Nefrología'), ('Hematología'), ('Endocrinología'), ('Clínica médica')
on conflict (name) do nothing;


-- ============================================================================
-- 2. Configuración médica (M2) y pacientes (M3)
-- ============================================================================

create table if not exists public.pathologies (
    id         serial primary key,
    name       text        not null,
    created_at timestamptz not null default now()
);

-- M2-RF3: no se puede duplicar una patología (sin distinguir mayúsculas)
create unique index if not exists pathologies_name_unique
    on public.pathologies (lower(name));

-- Código de la patología en Apigen y en el CDSS (por ejemplo FABRY o POMPE). Las filas anteriores
-- quedan en null hasta que se les cargue a mano; la API lo exige en las nuevas.
alter table public.pathologies add column if not exists code text;

create unique index if not exists pathologies_code_unique
    on public.pathologies (upper(code));

-- Síntomas elegidos con el buscador de SNOMED (MA2): se guarda el código y el término
create table if not exists public.symptoms (
    code text primary key,
    term text not null
);

create table if not exists public.pathology_symptoms (
    pathology_id integer not null references public.pathologies (id) on delete cascade,
    symptom_code text    not null references public.symptoms (code),
    is_cardinal  boolean not null default false,
    primary key (pathology_id, symptom_code)
);

-- M2-RF1: cada patología tiene un solo síntoma cardinal
create unique index if not exists pathology_one_cardinal
    on public.pathology_symptoms (pathology_id) where is_cardinal;

-- Configuración general. Hoy guarda la estrategia del CDSS (M2-RF5): quién la cambia (el gerente
-- médico) y el valor por defecto son la propuesta para la decisión 4, a confirmar.
create table if not exists public.app_settings (
    key        text primary key,
    value      text        not null,
    updated_by uuid references public.users (id),
    updated_at timestamptz not null default now(),
    constraint cdss_strategy_valid check (key <> 'cdss_strategy' or value in (
        'sintomas_coincidentes', 'sintomas_cardinales_coincidentes', 'menor_diferencia'
    ))
);

insert into public.app_settings (key, value) values
    ('cdss_strategy', 'sintomas_cardinales_coincidentes')
on conflict (key) do nothing;

-- Un paciente tiene su propia identidad (DNI, nombre, fecha de nacimiento) y una cuenta de
-- acceso (`account_user_id`): la suya, o la de su padre o madre si es menor. Así dos hermanos
-- comparten el mail de los padres (M3-RF2) sin chocar con el mail único de Auth.
create table if not exists public.patients (
    id               uuid primary key default gen_random_uuid(),
    account_user_id  uuid        not null references public.users (id),
    dni              text        not null unique,
    first_name       text        not null,
    last_name        text        not null,
    birth_date       date        not null,
    phone            text        not null,
    clinical_summary text        not null,
    suspicion_type   text        not null check (suspicion_type in ('clinica', 'familiar')),
    family_tree_path text,
    registered_by    uuid        not null references public.users (id),
    created_at       timestamptz not null default now()
);

create index if not exists patients_account_idx on public.patients (account_user_id);

-- Sexo del paciente, que pide el módulo de familiograma. Los pacientes cargados antes quedan en
-- null; la API lo exige en las altas nuevas.
alter table public.patients add column if not exists sex text;

alter table public.patients drop constraint if exists patients_sex_check;
alter table public.patients
    add constraint patients_sex_check check (sex in ('hombre', 'mujer', 'no_identificado'));

-- Historia clínica con médicos autorizados: además de quien dio de alta al paciente, la cuenta del
-- paciente puede autorizar a otros médicos tratantes a leer el resumen de historia clínica. Quién
-- autorizó y cuándo queda en `audit_log`.
create table if not exists public.clinical_record_access (
    patient_id uuid        not null references public.patients (id) on delete cascade,
    doctor_id  uuid        not null references public.users (id),
    granted_at timestamptz not null default now(),
    primary key (patient_id, doctor_id)
);

-- Diagnósticos presuntivos (M3-RF3)
create table if not exists public.patient_pathologies (
    patient_id   uuid    not null references public.patients (id) on delete cascade,
    pathology_id integer not null references public.pathologies (id),
    primary key (patient_id, pathology_id)
);

-- Síntomas del paciente. Son independientes de los de la patología: modificar una patología
-- no cambia lo ya registrado (P13).
create table if not exists public.patient_symptoms (
    patient_id   uuid not null references public.patients (id) on delete cascade,
    symptom_code text not null references public.symptoms (code),
    primary key (patient_id, symptom_code)
);

-- Familiares para el familiograma (M3-RF9)
create table if not exists public.relatives (
    id         serial primary key,
    patient_id uuid        not null references public.patients (id) on delete cascade,
    kinship    text        not null,
    name       text        not null,
    diagnosis  text,
    created_at timestamptz not null default now()
);

create index if not exists relatives_patient_idx on public.relatives (patient_id);

-- Datos que pide el módulo de familiograma. `name` es el nombre de pila y el parentesco se
-- guarda por su id del módulo, así que `kinship` (texto) ya no se usa. Los síntomas y los
-- diagnósticos se guardan como lista de {codigo, nombre}, tal como los recibe el módulo.
-- `diagnosis` y `relative_symptoms` quedan sin uso.
alter table public.relatives alter column kinship drop not null;
alter table public.relatives add column if not exists kinship_id integer;
alter table public.relatives add column if not exists last_name text;
alter table public.relatives add column if not exists sex text;
alter table public.relatives add column if not exists age numeric;
alter table public.relatives add column if not exists deceased boolean not null default false;
alter table public.relatives add column if not exists symptoms jsonb not null default '[]';
alter table public.relatives add column if not exists diagnoses jsonb not null default '[]';

alter table public.relatives drop constraint if exists relatives_sex_check;
alter table public.relatives
    add constraint relatives_sex_check check (sex in ('hombre', 'mujer', 'no_identificado'));

alter table public.relatives drop constraint if exists relatives_age_check;
alter table public.relatives add constraint relatives_age_check check (age >= 0);

-- DNI opcional del familiar. No es único: dos hermanos pueden declarar a la misma madre. El
-- vínculo con el paciente que tiene ese DNI no se guarda: se calcula al leer, así sigue
-- bien aunque se reemplace la lista de familiares.
alter table public.relatives add column if not exists dni text;

create index if not exists relatives_dni_idx on public.relatives (dni) where dni is not null;

create table if not exists public.relative_symptoms (
    relative_id  integer not null references public.relatives (id) on delete cascade,
    symptom_code text    not null references public.symptoms (code),
    primary key (relative_id, symptom_code)
);


-- ============================================================================
-- 3. Laboratorios de extracción y lotes (M6 y M7)
-- ============================================================================

create table if not exists public.extraction_labs (
    id         serial primary key,
    name       text        not null,
    address    text        not null,
    province   text        not null,
    latitude   numeric(9, 6),
    longitude  numeric(9, 6),
    created_at timestamptz not null default now()
);

create index if not exists extraction_labs_province_idx on public.extraction_labs (province);

-- Estados del lote (propuesta): Abierto > Cerrado (10 estudios o Pompe urgente) > Autorizado
-- (permiso del Ministerio de Salud) > RetiroProgramado (FedEx) > EnViajeACorea (sellado)
create table if not exists public.batches (
    id              serial primary key,
    state           text        not null default 'Abierto' check (state in (
        'Abierto', 'Cerrado', 'Autorizado', 'RetiroProgramado', 'EnViajeACorea'
    )),
    permit_pdf_path text,
    fedex_url       text,
    pickup_at       timestamptz,
    closed_at       timestamptz,
    created_at      timestamptz not null default now()
);

-- M7-RF6 y RF7: hay un solo lote abierto a la vez
create unique index if not exists batches_one_open
    on public.batches ((true)) where state = 'Abierto';


-- ============================================================================
-- 4. Estudios (M3, M4 y siguientes)
-- ============================================================================

create table if not exists public.studies (
    id                 serial primary key,
    patient_id         uuid    not null references public.patients (id),
    requested_by       uuid    not null references public.users (id),
    state              text    not null default 'Creado' check (state in (
        'Creado', 'Pagado', 'Autorizado', 'Rechazado', 'TurnoSacado', 'ListoParaRetirar',
        'EnCaminoAlLaboratorioCentral', 'EnLaboratorioCentral', 'EnViajeACorea',
        'EnElAreaDeBioinformatica', 'EnAnalisisPorUnBioinformatico', 'ResultadoDisponible'
    )),
    pompe_urgent       boolean not null default false,
    secondary_findings boolean not null default false,
    batch_id           integer references public.batches (id),
    created_at         timestamptz not null default now(),
    state_changed_at   timestamptz not null default now()
);

create index if not exists studies_state_idx        on public.studies (state);
create index if not exists studies_patient_idx      on public.studies (patient_id);
create index if not exists studies_batch_idx        on public.studies (batch_id);
create index if not exists studies_requested_by_idx on public.studies (requested_by);

-- Patologías sospechadas del estudio (M3-RF10). De acá sale la marca Pompe urgente.
create table if not exists public.study_pathologies (
    study_id     integer not null references public.studies (id) on delete cascade,
    pathology_id integer not null references public.pathologies (id),
    primary key (study_id, pathology_id)
);

-- Historial de cambios de estado: orden de llegada (M7-RF5 y M8-RF2), estado previo al cancelar
-- un turno (M6-RF7) y registro de quién hizo cada cambio. `changed_by` queda vacío cuando
-- cambia por una señal externa (laboratorio de extracción, FedEx).
create table if not exists public.study_state_history (
    id         bigserial primary key,
    study_id   integer     not null references public.studies (id) on delete cascade,
    from_state text check (from_state in (
        'Creado', 'Pagado', 'Autorizado', 'Rechazado', 'TurnoSacado', 'ListoParaRetirar',
        'EnCaminoAlLaboratorioCentral', 'EnLaboratorioCentral', 'EnViajeACorea',
        'EnElAreaDeBioinformatica', 'EnAnalisisPorUnBioinformatico', 'ResultadoDisponible'
    )),
    to_state   text        not null check (to_state in (
        'Creado', 'Pagado', 'Autorizado', 'Rechazado', 'TurnoSacado', 'ListoParaRetirar',
        'EnCaminoAlLaboratorioCentral', 'EnLaboratorioCentral', 'EnViajeACorea',
        'EnElAreaDeBioinformatica', 'EnAnalisisPorUnBioinformatico', 'ResultadoDisponible'
    )),
    changed_by uuid references public.users (id),
    changed_at timestamptz not null default now()
);

create index if not exists study_state_history_study_idx
    on public.study_state_history (study_id, changed_at);

-- Auditoría de modificaciones: quién cambió qué y cuándo. `entity` es el tipo ('paciente',
-- 'familiares'; los lotes los suma quien los guarde), `entity_id` el id de la entidad y `details`
-- lo que cambió, ya resumido (sin el resumen clínico). Solo se inserta; nunca se edita ni se borra.
create table if not exists public.audit_log (
    id         bigserial primary key,
    entity     text        not null,
    entity_id  text        not null,
    action     text        not null,
    changed_by uuid references public.users (id),
    changed_at timestamptz not null default now(),
    details    jsonb       not null default '{}'
);

create index if not exists audit_log_entity_idx on public.audit_log (entity, entity_id, changed_at);

-- Avisos dentro de la plataforma (M9). Organización, lectura y baja: pendiente P16.
create table if not exists public.notifications (
    id         serial primary key,
    user_id    uuid        not null references public.users (id) on delete cascade,
    study_id   integer references public.studies (id) on delete set null,
    message    text        not null,
    is_read    boolean     not null default false,
    created_at timestamptz not null default now()
);

create index if not exists notifications_user_idx on public.notifications (user_id, is_read);


-- ============================================================================
-- 5. Presupuesto, cobertura, pago y cupones (M4 y M5)
-- ============================================================================

-- M4-RF1: importe fijo según la cantidad de genes (USD 500 hasta 5, más USD 30 por cada uno)
create table if not exists public.budgets (
    id         serial primary key,
    study_id   integer       not null unique references public.studies (id) on delete cascade,
    gene_count integer       not null check (gene_count >= 0),
    amount_usd numeric(10, 2) not null check (amount_usd >= 0),
    issued_by  uuid          not null references public.users (id),
    issued_at  timestamptz   not null default now()
);

-- Respuesta de la obra social (M4-RF3, RF7 y RF8). Un estudio puede tener más de una si se
-- pide la reautorización con una demanda.
create table if not exists public.authorizations (
    id               serial primary key,
    study_id         integer     not null references public.studies (id) on delete cascade,
    insurance_name   text        not null,
    coverage_pct     integer     not null check (coverage_pct between 0 and 100),
    status           text        not null default 'Pendiente' check (status in (
        'Pendiente', 'Autorizado', 'Rechazado'
    )),
    rejection_reason text,
    demand_pdf_path  text,
    registered_by    uuid references public.users (id),
    created_at       timestamptz not null default now(),
    resolved_at      timestamptz
);

create index if not exists authorizations_study_idx on public.authorizations (study_id);

-- Los cupones los crea y valida el módulo MA3: acá solo los asignados (M5-RF2 y RF3)
create table if not exists public.coupons (
    id           serial primary key,
    code         text        not null unique,
    discount_pct integer     not null check (discount_pct between 1 and 100),
    status       text        not null default 'Vigente' check (status in (
        'Vigente', 'Usado', 'Vencido'
    )),
    doctor_id    uuid references public.users (id),
    patient_id   uuid references public.patients (id),
    created_at   timestamptz not null default now()
);

-- Registro financiero del pago particular simulado (M4-RF5)
create table if not exists public.payments (
    id         serial primary key,
    study_id   integer        not null references public.studies (id),
    amount_usd numeric(10, 2) not null check (amount_usd >= 0),
    coupon_id  integer references public.coupons (id),
    paid_at    timestamptz    not null default now()
);

create index if not exists payments_study_idx on public.payments (study_id);

-- Factura electrónica simulada (ARCA, issue #93): un pago, una factura. Si ARCA falla el pago
-- queda firme y la factura queda Pendiente (sin número ni CAE) hasta que se pueda emitir.
create table if not exists public.invoices (
    id            serial primary key,
    study_id      integer        not null references public.studies (id),
    payment_id    integer        not null unique references public.payments (id),
    status        text           not null default 'Emitida' check (status in ('Emitida', 'Pendiente')),
    invoice_type  text           not null default 'Factura C',
    point_of_sale integer        not null default 1,
    number        integer,
    cae           text           check (cae ~ '^[0-9]{14}$'),
    cae_due_date  date,
    amount        numeric(14, 2) not null check (amount >= 0),
    currency      text           not null default 'ARS',
    issuer_cuit   text,
    error         text,
    simulated     boolean        not null default true,
    created_at    timestamptz    not null default now(),
    check (status = 'Pendiente' or (number is not null and cae is not null and cae_due_date is not null))
);

create index if not exists invoices_study_idx on public.invoices (study_id);
create unique index if not exists invoices_number_idx
    on public.invoices (point_of_sale, number) where number is not null;


-- ============================================================================
-- 6. Turnos, extracción y orden del día (M6 y M7)
-- ============================================================================

-- Los turnos libres se generan por regla (15 minutos, lunes a viernes de 9 a 18); acá solo
-- están los reservados. Estados (propuesta): Programado, Cancelado, Ausente, Realizado.
create table if not exists public.appointments (
    id         serial primary key,
    study_id   integer     not null references public.studies (id),
    lab_id     integer     not null references public.extraction_labs (id),
    starts_at  timestamptz not null,
    status     text        not null default 'Programado' check (status in (
        'Programado', 'Cancelado', 'Ausente', 'Realizado'
    )),
    created_at timestamptz not null default now()
);

-- M6-RF5: un turno no se puede reservar dos veces; un estudio tiene un solo turno vigente
create unique index if not exists appointments_one_per_slot
    on public.appointments (lab_id, starts_at) where status <> 'Cancelado';
create unique index if not exists appointments_one_active_per_study
    on public.appointments (study_id) where status = 'Programado';
create index if not exists appointments_study_idx on public.appointments (study_id);

-- Muestra de sangre informada por el laboratorio de extracción (M6-RF9). El volumen solo se registra.
create table if not exists public.samples (
    id         serial primary key,
    study_id   integer       not null references public.studies (id),
    volume_ml  numeric(5, 2) not null check (volume_ml > 0),
    taken_at   timestamptz   not null,
    created_at timestamptz   not null default now()
);

create index if not exists samples_study_idx on public.samples (study_id);

-- Remuestreo (M6-RF10, N5): se pide otra muestra del mismo estudio, sin costo. Lo pide el
-- administrativo cuando la muestra llega a Corea con mala calidad (`reason` = 'mala_calidad_de_muestra'
-- y `detail` = el motivo que escribió) o el bioinformático por ADN insuficiente
-- ('adn_desnaturalizado'). Queda pendiente (`resolved_at` vacío) hasta que el paciente reserva el
-- nuevo turno. `requested_by` es el usuario que lo pidió.
create table if not exists public.resamplings (
    id           serial primary key,
    study_id     integer     not null references public.studies (id),
    reason       text        not null check (reason in ('mala_calidad_de_muestra', 'adn_desnaturalizado')),
    detail       text        not null default '',
    requested_by uuid references public.users (id),
    created_at   timestamptz not null default now(),
    resolved_at  timestamptz
);

create index if not exists resamplings_study_idx on public.resamplings (study_id);
create index if not exists resamplings_pending_idx
    on public.resamplings (study_id) where resolved_at is null;

-- Orden del día del transportista (M7-RF1). `arrived_at` es la llegada al laboratorio central.
create table if not exists public.daily_routes (
    id         serial primary key,
    carrier_id uuid        not null references public.users (id),
    day        date        not null,
    province   text        not null,
    arrived_at timestamptz,
    created_at timestamptz not null default now(),
    unique (carrier_id, day)
);

create table if not exists public.route_stops (
    route_id     integer not null references public.daily_routes (id) on delete cascade,
    lab_id       integer not null references public.extraction_labs (id),
    position     integer not null check (position > 0),
    picked_up_at timestamptz,
    primary key (route_id, lab_id),
    unique (route_id, position)
);


-- ============================================================================
-- 7. Bioinformática y resultados (M8)
-- ============================================================================

create table if not exists public.raw_data (
    id          serial primary key,
    study_id    integer     not null references public.studies (id),
    file_path   text        not null,
    attached_by uuid        not null references public.users (id),
    created_at  timestamptz not null default now()
);

create index if not exists raw_data_study_idx on public.raw_data (study_id);

-- Un reanálisis agrega un análisis nuevo al mismo estudio (M8-RF8).
-- Resultado (propuesta): Negativo, ConVariantes o ADNInsuficiente (M6-RF10).
create table if not exists public.analyses (
    id                  serial primary key,
    study_id            integer     not null references public.studies (id),
    bioinformatician_id uuid        not null references public.users (id),
    outcome             text check (outcome in ('Negativo', 'ConVariantes', 'ADNInsuficiente')),
    result_pdf_path     text,
    started_at          timestamptz not null default now(),
    finished_at         timestamptz
);

-- M8-RF3: un estudio tiene un solo análisis abierto; si otro lo tomó antes, falla el segundo
create unique index if not exists analyses_one_open_per_study
    on public.analyses (study_id) where finished_at is null;
create index if not exists analyses_study_idx on public.analyses (study_id);

-- La clasificación la informa Apigen y no se edita (M8-RF4). P5: cómo se informa una VUS.
create table if not exists public.variants (
    id             serial primary key,
    analysis_id    integer not null references public.analyses (id) on delete cascade,
    gene           text    not null,
    variant        text    not null,
    classification text    not null check (classification in ('Patogénica', 'Benigna', 'VUS'))
);

create index if not exists variants_analysis_idx on public.variants (analysis_id);

-- Genes del estudio (M3-RF10 y RF11). Origen (propuesta): de la patología, hallazgo secundario
-- o agregado a mano por el médico. `analysis_id` marca qué análisis ya los cubrió, para que un
-- reanálisis solo tome los genes todavía no analizados (P6, P15).
create table if not exists public.study_genes (
    study_id    integer not null references public.studies (id) on delete cascade,
    gene        text    not null,
    origin      text    not null default 'patologia' check (origin in (
        'patologia', 'hallazgo_secundario', 'manual'
    )),
    analysis_id integer references public.analyses (id),
    primary key (study_id, gene)
);


-- ============================================================================
-- Seguridad: RLS activada y sin políticas en todas las tablas (solo entra el backend con la
-- service role key), y sin permisos para la anon key ni para los usuarios de Auth.
-- ============================================================================

alter table public.specialties          enable row level security;
alter table public.users                enable row level security;
alter table public.user_specialties     enable row level security;
alter table public.trusted_devices      enable row level security;
alter table public.pathologies          enable row level security;
alter table public.symptoms             enable row level security;
alter table public.pathology_symptoms   enable row level security;
alter table public.app_settings         enable row level security;
alter table public.patients             enable row level security;
alter table public.patient_pathologies  enable row level security;
alter table public.clinical_record_access enable row level security;
alter table public.patient_symptoms     enable row level security;
alter table public.relatives            enable row level security;
alter table public.relative_symptoms    enable row level security;
alter table public.extraction_labs      enable row level security;
alter table public.batches              enable row level security;
alter table public.studies              enable row level security;
alter table public.study_pathologies    enable row level security;
alter table public.study_state_history  enable row level security;
alter table public.audit_log           enable row level security;
alter table public.notifications        enable row level security;
alter table public.budgets              enable row level security;
alter table public.authorizations       enable row level security;
alter table public.coupons              enable row level security;
alter table public.payments             enable row level security;
alter table public.invoices             enable row level security;
alter table public.appointments         enable row level security;
alter table public.samples              enable row level security;
alter table public.resamplings          enable row level security;
alter table public.daily_routes         enable row level security;
alter table public.route_stops          enable row level security;
alter table public.raw_data             enable row level security;
alter table public.analyses             enable row level security;
alter table public.variants             enable row level security;
alter table public.study_genes          enable row level security;

revoke all on all tables    in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
alter default privileges in schema public revoke all on tables    from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;


-- ============================================================
-- M7 - Logística
-- Asociación de muestras con turnos y recorridos diarios.
-- ============================================================

-- Permite identificar el turno exacto en el que se tomó
-- cada muestra, incluso cuando existen remuestreos.

ALTER TABLE public.samples
ADD COLUMN IF NOT EXISTS appointment_id integer;

-- Garantiza que el turno y la muestra correspondan
-- al mismo estudio.

CREATE UNIQUE INDEX IF NOT EXISTS appointments_id_study_idx
ON public.appointments (id, study_id);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'samples_appointment_study_fkey'
          AND conrelid = 'public.samples'::regclass
    ) THEN
        ALTER TABLE public.samples
        ADD CONSTRAINT samples_appointment_study_fkey
        FOREIGN KEY (appointment_id, study_id)
        REFERENCES public.appointments (id, study_id);
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS samples_appointment_idx
ON public.samples (appointment_id);


-- Muestras asignadas a cada parada de un recorrido.

CREATE TABLE IF NOT EXISTS public.route_stop_samples (
    route_id integer NOT NULL,
    lab_id integer NOT NULL,
    sample_id integer NOT NULL,

    PRIMARY KEY (route_id, lab_id, sample_id),

    CONSTRAINT route_stop_samples_stop_fkey
        FOREIGN KEY (route_id, lab_id)
        REFERENCES public.route_stops (route_id, lab_id)
        ON DELETE CASCADE,

    CONSTRAINT route_stop_samples_sample_fkey
        FOREIGN KEY (sample_id)
        REFERENCES public.samples (id),

    CONSTRAINT route_stop_samples_one_stop_per_route
        UNIQUE (route_id, sample_id)
);

CREATE INDEX IF NOT EXISTS route_stop_samples_sample_idx
ON public.route_stop_samples (sample_id);


-- Acceso desde el backend de GenLab.

ALTER TABLE public.route_stop_samples
ENABLE ROW LEVEL SECURITY;

GRANT SELECT, INSERT, UPDATE, DELETE
ON TABLE public.route_stop_samples
TO service_role;


-- ============================================================
-- M7 - Generación atómica de recorridos diarios.
-- ============================================================

CREATE OR REPLACE FUNCTION public.create_daily_route(
    p_carrier_id uuid,
    p_day date,
    p_province text,
    p_stops jsonb
)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
    v_route_id integer;
    v_stop jsonb;
    v_sample jsonb;
    v_lab_id integer;
    v_sample_id integer;
    v_position integer := 0;
BEGIN
    -- Validar transportista y provincia.
    IF NOT EXISTS (
        SELECT 1
        FROM public.users
        WHERE id = p_carrier_id
          AND role = 'transportista'
          AND province = p_province
          AND blocked = false
    ) THEN
        RAISE EXCEPTION 'Transportista o provincia inválidos';
    END IF;

    -- No generar recorridos durante fines de semana.
    IF EXTRACT(ISODOW FROM p_day) IN (6, 7) THEN
        RAISE EXCEPTION 'No se generan recorridos los fines de semana';
    END IF;

    -- Validar estructura de las paradas.
    IF p_stops IS NULL
       OR jsonb_typeof(p_stops) <> 'array' THEN
        RAISE EXCEPTION 'Las paradas deben ser un arreglo';
    END IF;

    -- Crear un único recorrido por transportista y fecha.
    INSERT INTO public.daily_routes (
        carrier_id,
        day,
        province
    )
    VALUES (
        p_carrier_id,
        p_day,
        p_province
    )
    ON CONFLICT (carrier_id, day)
    DO NOTHING
    RETURNING id INTO v_route_id;

    -- Si ya existe, devolverlo sin modificar su contenido.
    IF v_route_id IS NULL THEN
        SELECT id
        INTO v_route_id
        FROM public.daily_routes
        WHERE carrier_id = p_carrier_id
          AND day = p_day;

        RETURN v_route_id;
    END IF;

    -- Crear las paradas respetando el orden recibido.
    FOR v_stop IN
        SELECT value
        FROM jsonb_array_elements(p_stops)
    LOOP
        v_lab_id := (v_stop ->> 'lab_id')::integer;
        v_position := v_position + 1;

        -- Verificar que el laboratorio pertenezca a la provincia.
        IF NOT EXISTS (
            SELECT 1
            FROM public.extraction_labs
            WHERE id = v_lab_id
              AND province = p_province
        ) THEN
            RAISE EXCEPTION
                'Laboratorio inválido para el recorrido: %',
                v_lab_id;
        END IF;

        IF jsonb_typeof(v_stop -> 'sample_ids')
            IS DISTINCT FROM 'array' THEN
            RAISE EXCEPTION
                'Las muestras deben ser un arreglo';
        END IF;

        IF jsonb_array_length(v_stop -> 'sample_ids') = 0 THEN
            RAISE EXCEPTION
                'Una parada debe tener al menos una muestra';
        END IF;

        INSERT INTO public.route_stops (
            route_id,
            lab_id,
            position
        )
        VALUES (
            v_route_id,
            v_lab_id,
            v_position
        );

        -- Asociar las muestras correspondientes.
        FOR v_sample IN
            SELECT value
            FROM jsonb_array_elements(v_stop -> 'sample_ids')
        LOOP
            v_sample_id := (v_sample #>> '{}')::integer;

            -- Validar estado del estudio y laboratorio de extracción.
            IF NOT EXISTS (
                SELECT 1
                FROM public.samples s
                INNER JOIN public.studies e
                    ON e.id = s.study_id
                INNER JOIN public.appointments a
                    ON a.id = s.appointment_id
                    AND a.study_id = s.study_id
                WHERE s.id = v_sample_id
                  AND e.state = 'ListoParaRetirar'
                  AND a.status = 'Realizado'
                  AND a.lab_id = v_lab_id
            ) THEN
                RAISE EXCEPTION
                    'Muestra inválida para la parada: %',
                    v_sample_id;
            END IF;

            INSERT INTO public.route_stop_samples (
                route_id,
                lab_id,
                sample_id
            )
            VALUES (
                v_route_id,
                v_lab_id,
                v_sample_id
            );
        END LOOP;
    END LOOP;

    RETURN v_route_id;
END;
$$;

REVOKE ALL
ON FUNCTION public.create_daily_route(uuid, date, text, jsonb)
FROM PUBLIC, anon, authenticated;

GRANT EXECUTE
ON FUNCTION public.create_daily_route(uuid, date, text, jsonb)
TO service_role;
-- ============================================================================
-- MIGRACIÓN N1 (issue #86): persistir presupuesto, cobertura, pago y cupones
-- ============================================================================
-- Bloque para copiar y ejecutar a mano en el SQL Editor de Supabase, antes de mergear el PR.
-- Es idempotente: `add column if not exists`, y las restricciones se sueltan con
-- `drop constraint if exists` antes de volver a crearlas, así que correrlo dos veces no rompe
-- nada. Va en una transacción: o se aplica entero o no se aplica. Las bases nuevas lo ejecutan
-- como parte de este mismo archivo.
begin;

-- Cobertura (`authorizations`): lo que el módulo de obras sociales devolvió al dar de alta el
-- estudio, cuándo la eligió el paciente y la demanda judicial adjunta (M4-RF8).
-- (`registered_by`, el usuario que registra la respuesta, ya existía en la tabla.)
alter table public.authorizations add column if not exists external_id text;           -- id que devuelve el módulo de obras sociales
alter table public.authorizations add column if not exists chosen_at   timestamptz;    -- cuándo eligió la cobertura el paciente
alter table public.authorizations add column if not exists demand_name text;           -- nombre del PDF de la demanda
alter table public.authorizations add column if not exists demand_at   timestamptz;    -- cuándo se adjuntó
alter table public.authorizations add column if not exists demand_pdf  bytea;          -- el PDF; los listados NO lo piden (columnas explícitas)

-- Presupuesto (`budgets`): el cupón que el paciente aplicó antes de pagar. Se guarda el código y
-- el porcentaje porque el cupón puede venir del módulo MA3 y no estar en `coupons`.
alter table public.budgets add column if not exists applied_coupon_code text;
alter table public.budgets add column if not exists applied_coupon_pct  integer;
alter table public.budgets drop constraint if exists budgets_applied_coupon_pct_check;
alter table public.budgets add constraint budgets_applied_coupon_pct_check
    check (applied_coupon_pct is null or applied_coupon_pct between 1 and 100);

-- Registro financiero (`payments`): método de pago (o "obra_social (nombre)") y código del cupón
-- usado. `coupon_id` queda para los cupones que están en nuestra tabla.
alter table public.payments add column if not exists method      text not null default 'simulado';
alter table public.payments add column if not exists coupon_code text;

-- Cupones (`coupons`): el estado de un cupón usado es "Usado", como lo informa el módulo MA3.
-- El orden importa: primero se suelta el CHECK viejo (que no admite "Usado"), después se pasan
-- las filas "Utilizado" a "Usado" y recién entonces se crea el CHECK nuevo, que ya no admitiría
-- "Utilizado".
alter table public.coupons drop constraint if exists coupons_status_check;
update public.coupons set status = 'Usado' where status = 'Utilizado';
alter table public.coupons add constraint coupons_status_check
    check (status in ('Vigente', 'Usado', 'Vencido'));

commit;
-- FIN DE LA MIGRACIÓN N1


-- ============================================================================
-- MIGRACIÓN N3 y N4 (issues #88 y #89): pago con Mercado Pago, con cuotas
-- ============================================================================
-- Bloque para copiar y ejecutar a mano en el SQL Editor de Supabase, antes de mergear el PR.
-- Es idempotente (`add column if not exists`, `create unique index if not exists`) y va en una
-- transacción: o se aplica entero o no se aplica. Las bases nuevas lo ejecutan como parte de
-- este mismo archivo.
--
-- Las cuotas las maneja Mercado Pago: la plataforma recibe UN pago aprobado y guarda el plan que
-- eligió el paciente. No hay un estado por cuota.
begin;

-- Registro financiero (`payments`): cuántas cuotas eligió el paciente, el valor de cada una (en
-- la moneda del cobro de Mercado Pago, MERCADOPAGO_CURRENCY_ID, no en USD) y el id del pago en
-- Mercado Pago. El id es único: confirmar dos veces el mismo pago no lo registra dos veces.
alter table public.payments add column if not exists installments       integer
    check (installments is null or installments >= 1);
alter table public.payments add column if not exists installment_amount numeric(10, 2)
    check (installment_amount is null or installment_amount >= 0);
alter table public.payments add column if not exists mp_payment_id      text;

create unique index if not exists payments_mp_payment_idx
    on public.payments (mp_payment_id) where mp_payment_id is not null;

commit;
-- FIN DE LA MIGRACIÓN N3 y N4


-- ============================================================================
-- MIGRACIÓN N2 (issue #87): turnos y muestras de sangre en Supabase
-- ============================================================================
-- Bloque para copiar y ejecutar a mano en el SQL Editor de Supabase, antes de mergear el PR.
-- Es idempotente (`add column if not exists`, `on conflict do nothing`) y va en una
-- transacción: o se aplica entero o no se aplica. Las bases nuevas lo ejecutan como parte de
-- este mismo archivo.
begin;

-- Turnos (`appointments`): el recordatorio por mail que se programa con cada reserva (M6-RF4).
-- `reminder_at` es cuándo sale; `reminder_cancelled` se marca al cancelar el turno, al registrar
-- la inasistencia o al recibir la muestra de sangre, para que el recordatorio no salga.
alter table public.appointments add column if not exists reminder_at        timestamptz;
alter table public.appointments add column if not exists reminder_cancelled boolean not null default false;

-- Laboratorios de extracción (M6-RF1): los 100 del país, los mismos que genera el modo
-- `DEV_AUTH` (`laboratorios_de_ejemplo` en turnos/repositorio_memoria.py). Si ya están, no se
-- tocan. Las cargas posteriores siguen la serie desde el 101.
insert into public.extraction_labs (id, name, address, province, latitude, longitude) values
    (1, 'Laboratorio de extracción Buenos Aires 1', 'Av. San Martín 100, Buenos Aires', 'Buenos Aires', -36.6, -60.0),
    (2, 'Laboratorio de extracción Catamarca 1', 'Av. San Martín 100, Catamarca', 'Catamarca', -28.47, -65.78),
    (3, 'Laboratorio de extracción Chaco 1', 'Av. San Martín 100, Chaco', 'Chaco', -27.45, -58.99),
    (4, 'Laboratorio de extracción Chubut 1', 'Av. San Martín 100, Chubut', 'Chubut', -43.3, -65.1),
    (5, 'Laboratorio de extracción Ciudad Autónoma de Buenos Aires 1', 'Av. San Martín 100, Ciudad Autónoma de Buenos Aires', 'Ciudad Autónoma de Buenos Aires', -34.6, -58.38),
    (6, 'Laboratorio de extracción Córdoba 1', 'Av. San Martín 100, Córdoba', 'Córdoba', -31.42, -64.18),
    (7, 'Laboratorio de extracción Corrientes 1', 'Av. San Martín 100, Corrientes', 'Corrientes', -27.47, -58.83),
    (8, 'Laboratorio de extracción Entre Ríos 1', 'Av. San Martín 100, Entre Ríos', 'Entre Ríos', -31.73, -60.53),
    (9, 'Laboratorio de extracción Formosa 1', 'Av. San Martín 100, Formosa', 'Formosa', -26.18, -58.17),
    (10, 'Laboratorio de extracción Jujuy 1', 'Av. San Martín 100, Jujuy', 'Jujuy', -24.19, -65.3),
    (11, 'Laboratorio de extracción La Pampa 1', 'Av. San Martín 100, La Pampa', 'La Pampa', -36.62, -64.29),
    (12, 'Laboratorio de extracción La Rioja 1', 'Av. San Martín 100, La Rioja', 'La Rioja', -29.41, -66.86),
    (13, 'Laboratorio de extracción Mendoza 1', 'Av. San Martín 100, Mendoza', 'Mendoza', -32.89, -68.84),
    (14, 'Laboratorio de extracción Misiones 1', 'Av. San Martín 100, Misiones', 'Misiones', -27.37, -55.9),
    (15, 'Laboratorio de extracción Neuquén 1', 'Av. San Martín 100, Neuquén', 'Neuquén', -38.95, -68.06),
    (16, 'Laboratorio de extracción Río Negro 1', 'Av. San Martín 100, Río Negro', 'Río Negro', -40.8, -63.0),
    (17, 'Laboratorio de extracción Salta 1', 'Av. San Martín 100, Salta', 'Salta', -24.78, -65.41),
    (18, 'Laboratorio de extracción San Juan 1', 'Av. San Martín 100, San Juan', 'San Juan', -31.54, -68.54),
    (19, 'Laboratorio de extracción San Luis 1', 'Av. San Martín 100, San Luis', 'San Luis', -33.3, -66.34),
    (20, 'Laboratorio de extracción Santa Cruz 1', 'Av. San Martín 100, Santa Cruz', 'Santa Cruz', -51.62, -69.22),
    (21, 'Laboratorio de extracción Santa Fe 1', 'Av. San Martín 100, Santa Fe', 'Santa Fe', -31.63, -60.7),
    (22, 'Laboratorio de extracción Santiago del Estero 1', 'Av. San Martín 100, Santiago del Estero', 'Santiago del Estero', -27.78, -64.26),
    (23, 'Laboratorio de extracción Tierra del Fuego 1', 'Av. San Martín 100, Tierra del Fuego', 'Tierra del Fuego', -54.8, -68.3),
    (24, 'Laboratorio de extracción Tucumán 1', 'Av. San Martín 100, Tucumán', 'Tucumán', -26.82, -65.22),
    (25, 'Laboratorio de extracción Buenos Aires 2', 'Av. San Martín 200, Buenos Aires', 'Buenos Aires', -36.48, -59.9),
    (26, 'Laboratorio de extracción Catamarca 2', 'Av. San Martín 200, Catamarca', 'Catamarca', -28.35, -65.68),
    (27, 'Laboratorio de extracción Chaco 2', 'Av. San Martín 200, Chaco', 'Chaco', -27.33, -58.89),
    (28, 'Laboratorio de extracción Chubut 2', 'Av. San Martín 200, Chubut', 'Chubut', -43.18, -65.0),
    (29, 'Laboratorio de extracción Ciudad Autónoma de Buenos Aires 2', 'Av. San Martín 200, Ciudad Autónoma de Buenos Aires', 'Ciudad Autónoma de Buenos Aires', -34.48, -58.28),
    (30, 'Laboratorio de extracción Córdoba 2', 'Av. San Martín 200, Córdoba', 'Córdoba', -31.3, -64.08),
    (31, 'Laboratorio de extracción Corrientes 2', 'Av. San Martín 200, Corrientes', 'Corrientes', -27.35, -58.73),
    (32, 'Laboratorio de extracción Entre Ríos 2', 'Av. San Martín 200, Entre Ríos', 'Entre Ríos', -31.61, -60.43),
    (33, 'Laboratorio de extracción Formosa 2', 'Av. San Martín 200, Formosa', 'Formosa', -26.06, -58.07),
    (34, 'Laboratorio de extracción Jujuy 2', 'Av. San Martín 200, Jujuy', 'Jujuy', -24.07, -65.2),
    (35, 'Laboratorio de extracción La Pampa 2', 'Av. San Martín 200, La Pampa', 'La Pampa', -36.5, -64.19),
    (36, 'Laboratorio de extracción La Rioja 2', 'Av. San Martín 200, La Rioja', 'La Rioja', -29.29, -66.76),
    (37, 'Laboratorio de extracción Mendoza 2', 'Av. San Martín 200, Mendoza', 'Mendoza', -32.77, -68.74),
    (38, 'Laboratorio de extracción Misiones 2', 'Av. San Martín 200, Misiones', 'Misiones', -27.25, -55.8),
    (39, 'Laboratorio de extracción Neuquén 2', 'Av. San Martín 200, Neuquén', 'Neuquén', -38.83, -67.96),
    (40, 'Laboratorio de extracción Río Negro 2', 'Av. San Martín 200, Río Negro', 'Río Negro', -40.68, -62.9),
    (41, 'Laboratorio de extracción Salta 2', 'Av. San Martín 200, Salta', 'Salta', -24.66, -65.31),
    (42, 'Laboratorio de extracción San Juan 2', 'Av. San Martín 200, San Juan', 'San Juan', -31.42, -68.44),
    (43, 'Laboratorio de extracción San Luis 2', 'Av. San Martín 200, San Luis', 'San Luis', -33.18, -66.24),
    (44, 'Laboratorio de extracción Santa Cruz 2', 'Av. San Martín 200, Santa Cruz', 'Santa Cruz', -51.5, -69.12),
    (45, 'Laboratorio de extracción Santa Fe 2', 'Av. San Martín 200, Santa Fe', 'Santa Fe', -31.51, -60.6),
    (46, 'Laboratorio de extracción Santiago del Estero 2', 'Av. San Martín 200, Santiago del Estero', 'Santiago del Estero', -27.66, -64.16),
    (47, 'Laboratorio de extracción Tierra del Fuego 2', 'Av. San Martín 200, Tierra del Fuego', 'Tierra del Fuego', -54.68, -68.2),
    (48, 'Laboratorio de extracción Tucumán 2', 'Av. San Martín 200, Tucumán', 'Tucumán', -26.7, -65.12),
    (49, 'Laboratorio de extracción Buenos Aires 3', 'Av. San Martín 300, Buenos Aires', 'Buenos Aires', -36.7, -59.85),
    (50, 'Laboratorio de extracción Catamarca 3', 'Av. San Martín 300, Catamarca', 'Catamarca', -28.57, -65.63),
    (51, 'Laboratorio de extracción Chaco 3', 'Av. San Martín 300, Chaco', 'Chaco', -27.55, -58.84),
    (52, 'Laboratorio de extracción Chubut 3', 'Av. San Martín 300, Chubut', 'Chubut', -43.4, -64.95),
    (53, 'Laboratorio de extracción Ciudad Autónoma de Buenos Aires 3', 'Av. San Martín 300, Ciudad Autónoma de Buenos Aires', 'Ciudad Autónoma de Buenos Aires', -34.7, -58.23),
    (54, 'Laboratorio de extracción Córdoba 3', 'Av. San Martín 300, Córdoba', 'Córdoba', -31.52, -64.03),
    (55, 'Laboratorio de extracción Corrientes 3', 'Av. San Martín 300, Corrientes', 'Corrientes', -27.57, -58.68),
    (56, 'Laboratorio de extracción Entre Ríos 3', 'Av. San Martín 300, Entre Ríos', 'Entre Ríos', -31.83, -60.38),
    (57, 'Laboratorio de extracción Formosa 3', 'Av. San Martín 300, Formosa', 'Formosa', -26.28, -58.02),
    (58, 'Laboratorio de extracción Jujuy 3', 'Av. San Martín 300, Jujuy', 'Jujuy', -24.29, -65.15),
    (59, 'Laboratorio de extracción La Pampa 3', 'Av. San Martín 300, La Pampa', 'La Pampa', -36.72, -64.14),
    (60, 'Laboratorio de extracción La Rioja 3', 'Av. San Martín 300, La Rioja', 'La Rioja', -29.51, -66.71),
    (61, 'Laboratorio de extracción Mendoza 3', 'Av. San Martín 300, Mendoza', 'Mendoza', -32.99, -68.69),
    (62, 'Laboratorio de extracción Misiones 3', 'Av. San Martín 300, Misiones', 'Misiones', -27.47, -55.75),
    (63, 'Laboratorio de extracción Neuquén 3', 'Av. San Martín 300, Neuquén', 'Neuquén', -39.05, -67.91),
    (64, 'Laboratorio de extracción Río Negro 3', 'Av. San Martín 300, Río Negro', 'Río Negro', -40.9, -62.85),
    (65, 'Laboratorio de extracción Salta 3', 'Av. San Martín 300, Salta', 'Salta', -24.88, -65.26),
    (66, 'Laboratorio de extracción San Juan 3', 'Av. San Martín 300, San Juan', 'San Juan', -31.64, -68.39),
    (67, 'Laboratorio de extracción San Luis 3', 'Av. San Martín 300, San Luis', 'San Luis', -33.4, -66.19),
    (68, 'Laboratorio de extracción Santa Cruz 3', 'Av. San Martín 300, Santa Cruz', 'Santa Cruz', -51.72, -69.07),
    (69, 'Laboratorio de extracción Santa Fe 3', 'Av. San Martín 300, Santa Fe', 'Santa Fe', -31.73, -60.55),
    (70, 'Laboratorio de extracción Santiago del Estero 3', 'Av. San Martín 300, Santiago del Estero', 'Santiago del Estero', -27.88, -64.11),
    (71, 'Laboratorio de extracción Tierra del Fuego 3', 'Av. San Martín 300, Tierra del Fuego', 'Tierra del Fuego', -54.9, -68.15),
    (72, 'Laboratorio de extracción Tucumán 3', 'Av. San Martín 300, Tucumán', 'Tucumán', -26.92, -65.07),
    (73, 'Laboratorio de extracción Buenos Aires 4', 'Av. San Martín 400, Buenos Aires', 'Buenos Aires', -36.52, -60.12),
    (74, 'Laboratorio de extracción Catamarca 4', 'Av. San Martín 400, Catamarca', 'Catamarca', -28.39, -65.9),
    (75, 'Laboratorio de extracción Chaco 4', 'Av. San Martín 400, Chaco', 'Chaco', -27.37, -59.11),
    (76, 'Laboratorio de extracción Chubut 4', 'Av. San Martín 400, Chubut', 'Chubut', -43.22, -65.22),
    (77, 'Laboratorio de extracción Ciudad Autónoma de Buenos Aires 4', 'Av. San Martín 400, Ciudad Autónoma de Buenos Aires', 'Ciudad Autónoma de Buenos Aires', -34.52, -58.5),
    (78, 'Laboratorio de extracción Córdoba 4', 'Av. San Martín 400, Córdoba', 'Córdoba', -31.34, -64.3),
    (79, 'Laboratorio de extracción Corrientes 4', 'Av. San Martín 400, Corrientes', 'Corrientes', -27.39, -58.95),
    (80, 'Laboratorio de extracción Entre Ríos 4', 'Av. San Martín 400, Entre Ríos', 'Entre Ríos', -31.65, -60.65),
    (81, 'Laboratorio de extracción Formosa 4', 'Av. San Martín 400, Formosa', 'Formosa', -26.1, -58.29),
    (82, 'Laboratorio de extracción Jujuy 4', 'Av. San Martín 400, Jujuy', 'Jujuy', -24.11, -65.42),
    (83, 'Laboratorio de extracción La Pampa 4', 'Av. San Martín 400, La Pampa', 'La Pampa', -36.54, -64.41),
    (84, 'Laboratorio de extracción La Rioja 4', 'Av. San Martín 400, La Rioja', 'La Rioja', -29.33, -66.98),
    (85, 'Laboratorio de extracción Mendoza 4', 'Av. San Martín 400, Mendoza', 'Mendoza', -32.81, -68.96),
    (86, 'Laboratorio de extracción Misiones 4', 'Av. San Martín 400, Misiones', 'Misiones', -27.29, -56.02),
    (87, 'Laboratorio de extracción Neuquén 4', 'Av. San Martín 400, Neuquén', 'Neuquén', -38.87, -68.18),
    (88, 'Laboratorio de extracción Río Negro 4', 'Av. San Martín 400, Río Negro', 'Río Negro', -40.72, -63.12),
    (89, 'Laboratorio de extracción Salta 4', 'Av. San Martín 400, Salta', 'Salta', -24.7, -65.53),
    (90, 'Laboratorio de extracción San Juan 4', 'Av. San Martín 400, San Juan', 'San Juan', -31.46, -68.66),
    (91, 'Laboratorio de extracción San Luis 4', 'Av. San Martín 400, San Luis', 'San Luis', -33.22, -66.46),
    (92, 'Laboratorio de extracción Santa Cruz 4', 'Av. San Martín 400, Santa Cruz', 'Santa Cruz', -51.54, -69.34),
    (93, 'Laboratorio de extracción Santa Fe 4', 'Av. San Martín 400, Santa Fe', 'Santa Fe', -31.55, -60.82),
    (94, 'Laboratorio de extracción Santiago del Estero 4', 'Av. San Martín 400, Santiago del Estero', 'Santiago del Estero', -27.7, -64.38),
    (95, 'Laboratorio de extracción Tierra del Fuego 4', 'Av. San Martín 400, Tierra del Fuego', 'Tierra del Fuego', -54.72, -68.42),
    (96, 'Laboratorio de extracción Tucumán 4', 'Av. San Martín 400, Tucumán', 'Tucumán', -26.74, -65.34),
    (97, 'Laboratorio de extracción Buenos Aires 5', 'Av. San Martín 500, Buenos Aires', 'Buenos Aires', -36.74, -60.08),
    (98, 'Laboratorio de extracción Catamarca 5', 'Av. San Martín 500, Catamarca', 'Catamarca', -28.61, -65.86),
    (99, 'Laboratorio de extracción Chaco 5', 'Av. San Martín 500, Chaco', 'Chaco', -27.59, -59.07),
    (100, 'Laboratorio de extracción Chubut 5', 'Av. San Martín 500, Chubut', 'Chubut', -43.44, -65.18)
on conflict (id) do nothing;

select setval(
    pg_get_serial_sequence('public.extraction_labs', 'id'),
    greatest((select max(id) from public.extraction_labs), 100)
);

commit;
-- FIN DE LA MIGRACIÓN N2


-- ============================================================================
-- MIGRACIÓN obras sociales (cliente real)
-- ============================================================================
-- Bloque para copiar y ejecutar a mano en el SQL Editor de Supabase, antes de mergear el PR.
-- Solo agrega columnas (add column if not exists) y va en una transaccion: o se aplica entero o
-- no se aplica. Las bases nuevas lo ejecutan como parte de este mismo archivo.
--
-- El modulo de obras sociales identifica cada obra social por su id y resuelve cada solicitud
-- con dos direcciones. El token de cada direccion es la unica credencial de esa llamada: son
-- secretos. El backend las guarda aca y nunca las devuelve en su API ni las escribe en los logs.
begin;

alter table public.authorizations add column if not exists insurance_id  text;
alter table public.authorizations add column if not exists authorize_url text;
alter table public.authorizations add column if not exists reject_url    text;

commit;
-- FIN DE LA MIGRACION obras sociales (cliente real)


-- ============================================================
-- M9 / MA7 - Seguimiento persistente de envios externos
-- ============================================================

CREATE TABLE IF NOT EXISTS public.notification_deliveries (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),

    notification_id integer
        REFERENCES public.notifications(id)
        ON DELETE SET NULL,

    idempotency_key text NOT NULL UNIQUE,

    external_notice_id uuid UNIQUE,

    recipient_email text NOT NULL,

    subject text NOT NULL,

    status text NOT NULL DEFAULT 'registrado',

    external_status_code integer,

    created_at timestamptz NOT NULL DEFAULT now(),

    updated_at timestamptz NOT NULL DEFAULT now(),

    last_checked_at timestamptz,

    CONSTRAINT notification_deliveries_status_check
        CHECK (
            status IN (
                'registrado',
                'incierto',
                'rechazado',
                'pendiente',
                'enviado',
                'parcial',
                'fallido'
            )
        ),

    CONSTRAINT notification_deliveries_key_check
        CHECK (
            char_length(idempotency_key)
                BETWEEN 1 AND 200
            AND btrim(idempotency_key) <> ''
        ),

    CONSTRAINT notification_deliveries_email_check
        CHECK (
            char_length(recipient_email)
                BETWEEN 1 AND 320
            AND btrim(recipient_email) <> ''
        ),

    CONSTRAINT notification_deliveries_subject_check
        CHECK (
            char_length(subject)
                BETWEEN 1 AND 200
            AND btrim(subject) <> ''
        ),

    CONSTRAINT notification_deliveries_http_status_check
        CHECK (
            external_status_code IS NULL
            OR external_status_code BETWEEN 100 AND 599
        ),

    CONSTRAINT notification_deliveries_external_id_check
        CHECK (
            status NOT IN (
                'pendiente',
                'enviado',
                'parcial',
                'fallido'
            )
            OR external_notice_id IS NOT NULL
        )
);


-- Busqueda de envios asociados a un aviso interno.

CREATE INDEX IF NOT EXISTS
    notification_deliveries_notification_idx
ON public.notification_deliveries (
    notification_id
);


-- Busqueda de solicitudes pendientes de seguimiento.

CREATE INDEX IF NOT EXISTS
    notification_deliveries_tracking_idx
ON public.notification_deliveries (
    status,
    last_checked_at
)
WHERE status IN (
    'registrado',
    'incierto',
    'pendiente'
);


-- Actualizacion automatica de updated_at.

CREATE OR REPLACE FUNCTION
    public.update_notification_delivery_timestamp()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;


DROP TRIGGER IF EXISTS
    notification_deliveries_updated_at
ON public.notification_deliveries;


CREATE TRIGGER notification_deliveries_updated_at
BEFORE UPDATE
ON public.notification_deliveries
FOR EACH ROW
EXECUTE FUNCTION
    public.update_notification_delivery_timestamp();


-- Seguridad: acceso exclusivo desde el backend.

ALTER TABLE public.notification_deliveries
ENABLE ROW LEVEL SECURITY;


REVOKE ALL
ON TABLE public.notification_deliveries
FROM PUBLIC, anon, authenticated;


GRANT SELECT, INSERT, UPDATE, DELETE
ON TABLE public.notification_deliveries
TO service_role;


REVOKE ALL
ON FUNCTION public.update_notification_delivery_timestamp()
FROM PUBLIC, anon, authenticated;


GRANT EXECUTE
ON FUNCTION public.update_notification_delivery_timestamp()
TO service_role;

-- ============================================================================
-- LOGISTICS MIGRATION: CURRENT SAMPLE ELIGIBILITY AND DAILY ROUTE VALIDATION
-- ============================================================================

BEGIN;

CREATE OR REPLACE FUNCTION public.create_daily_route(
    p_carrier_id uuid,
    p_day date,
    p_province text,
    p_stops jsonb
)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
    v_route_id integer;
    v_stop jsonb;
    v_sample jsonb;
    v_lab_id integer;
    v_sample_id integer;
    v_position integer := 0;
BEGIN
    -- Validate the carrier and province.
    IF NOT EXISTS (
        SELECT 1
        FROM public.users
        WHERE id = p_carrier_id
            AND role = 'transportista'
            AND province = p_province
            AND approved = true
            AND blocked = false
            AND btrim(province) <> ''
    ) THEN
        RAISE EXCEPTION 'Invalid carrier or province';
    END IF;

    -- Validate the route date.
    IF p_day IS NULL THEN
        RAISE EXCEPTION 'Route date is required';
    END IF;

    IF EXTRACT(ISODOW FROM p_day) IN (6, 7) THEN
        RAISE EXCEPTION
            'Routes cannot be generated on weekends';
    END IF;

    -- Validate the stops structure.
    IF p_stops IS NULL
       OR jsonb_typeof(p_stops) <> 'array' THEN
        RAISE EXCEPTION 'Stops must be an array';
    END IF;

    -- Serialize route creation transactions.
    PERFORM pg_advisory_xact_lock(74001, 1);

    -- Preserve an existing route without modifying it.
    SELECT id
    INTO v_route_id
    FROM public.daily_routes
    WHERE carrier_id = p_carrier_id
      AND day = p_day;

    IF FOUND THEN
        RETURN v_route_id;
    END IF;

    -- Create the route.
    INSERT INTO public.daily_routes (
        carrier_id,
        day,
        province
    )
    VALUES (
        p_carrier_id,
        p_day,
        p_province
    )
    ON CONFLICT (carrier_id, day)
    DO NOTHING
    RETURNING id INTO v_route_id;

    IF v_route_id IS NULL THEN
        SELECT id
        INTO v_route_id
        FROM public.daily_routes
        WHERE carrier_id = p_carrier_id
          AND day = p_day;

        RETURN v_route_id;
    END IF;

    -- Create stops in the received order.
    FOR v_stop IN
        SELECT value
        FROM jsonb_array_elements(p_stops)
    LOOP
        v_lab_id := (v_stop ->> 'lab_id')::integer;
        v_position := v_position + 1;

        IF NOT EXISTS (
            SELECT 1
            FROM public.extraction_labs
            WHERE id = v_lab_id
              AND province = p_province
        ) THEN
            RAISE EXCEPTION
                'Invalid laboratory for route: %',
                v_lab_id;
        END IF;

        IF jsonb_typeof(v_stop -> 'sample_ids')
            IS DISTINCT FROM 'array' THEN
            RAISE EXCEPTION
                'Sample IDs must be an array';
        END IF;

        IF jsonb_array_length(
            v_stop -> 'sample_ids'
        ) = 0 THEN
            RAISE EXCEPTION
                'A stop must contain at least one sample';
        END IF;

        INSERT INTO public.route_stops (
            route_id,
            lab_id,
            position
        )
        VALUES (
            v_route_id,
            v_lab_id,
            v_position
        );

        -- Validate and associate each sample.
        FOR v_sample IN
            SELECT value
            FROM jsonb_array_elements(
                v_stop -> 'sample_ids'
            )
        LOOP
            v_sample_id := (
                v_sample #>> '{}'
            )::integer;

            -- Lock the study during route persistence.
            PERFORM e.id
            FROM public.studies e
            INNER JOIN public.samples s
                ON s.study_id = e.id
            WHERE s.id = v_sample_id
            FOR UPDATE OF e;

            -- Revalidate eligibility using the shared function.
            IF NOT EXISTS (
                SELECT 1
                FROM public.get_pending_samples(
                    p_province,
                    p_day
                ) AS pending(sample)
                WHERE (
                    pending.sample ->> 'id'
                )::integer = v_sample_id
                  AND (
                      pending.sample
                      -> 'appointments'
                      ->> 'lab_id'
                  )::integer = v_lab_id
            ) THEN
                RAISE EXCEPTION
                    'Sample is no longer eligible: %',
                    v_sample_id;
            END IF;

            INSERT INTO public.route_stop_samples (
                route_id,
                lab_id,
                sample_id
            )
            VALUES (
                v_route_id,
                v_lab_id,
                v_sample_id
            );
        END LOOP;
    END LOOP;

    RETURN v_route_id;
END;
$$;

REVOKE ALL
ON FUNCTION public.create_daily_route(
    uuid,
    date,
    text,
    jsonb
)
FROM PUBLIC, anon, authenticated;

GRANT EXECUTE
ON FUNCTION public.create_daily_route(
    uuid,
    date,
    text,
    jsonb
)
TO service_role;

COMMIT;

BEGIN;

CREATE OR REPLACE FUNCTION public.get_pending_samples(
    p_province text,
    p_day date
)
RETURNS SETOF jsonb
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
    WITH latest_resampling AS (
        SELECT DISTINCT ON (r.study_id)
            r.study_id,
            r.created_at,
            r.resolved_at
        FROM public.resamplings r
        ORDER BY
            r.study_id,
            r.created_at DESC,
            r.id DESC
    ),
    latest_completed_appointment AS (
        SELECT DISTINCT ON (a.study_id)
            a.id,
            a.study_id,
            a.lab_id,
            a.status,
            a.created_at
        FROM public.appointments a
        WHERE a.status = 'Realizado'
        ORDER BY
            a.study_id,
            a.created_at DESC,
            a.id DESC
    ),
    current_sample AS (
        SELECT DISTINCT ON (s.study_id)
            s.id,
            s.study_id,
            s.volume_ml,
            s.taken_at,
            s.appointment_id
        FROM public.samples s
        INNER JOIN latest_completed_appointment a
            ON a.id = s.appointment_id
            AND a.study_id = s.study_id
        ORDER BY
            s.study_id,
            s.taken_at DESC,
            s.id DESC
    )
    SELECT jsonb_build_object(
        'id', s.id,
        'study_id', s.study_id,
        'volume_ml', s.volume_ml,
        'taken_at', s.taken_at,
        'appointment_id', s.appointment_id,
        'studies', jsonb_build_object(
            'id', e.id,
            'state', e.state
        ),
        'appointments', jsonb_build_object(
            'id', a.id,
            'status', a.status,
            'lab_id', a.lab_id,
            'extraction_labs', jsonb_build_object(
                'id', l.id,
                'name', l.name,
                'address', l.address,
                'province', l.province,
                'latitude', l.latitude,
                'longitude', l.longitude
            )
        )
    )
    FROM current_sample s
    INNER JOIN public.studies e
        ON e.id = s.study_id
    INNER JOIN latest_completed_appointment a
        ON a.id = s.appointment_id
        AND a.study_id = s.study_id
    INNER JOIN public.extraction_labs l
        ON l.id = a.lab_id
    LEFT JOIN latest_resampling r
        ON r.study_id = s.study_id
    WHERE e.state = 'ListoParaRetirar'
      AND l.province = p_province
      AND (
          r.study_id IS NULL
          OR (
              r.resolved_at IS NOT NULL
              AND a.created_at >= r.created_at
              AND s.taken_at >= r.created_at
          )
      )
      AND NOT EXISTS (
          SELECT 1
          FROM public.resamplings pending
          WHERE pending.study_id = s.study_id
            AND pending.resolved_at IS NULL
      )
      AND NOT EXISTS (
          SELECT 1
          FROM public.route_stop_samples rss
          INNER JOIN public.route_stops rs
              ON rs.route_id = rss.route_id
              AND rs.lab_id = rss.lab_id
          INNER JOIN public.daily_routes dr
              ON dr.id = rss.route_id
          WHERE rss.sample_id = s.id
            AND (
                rs.picked_up_at IS NOT NULL
                OR dr.day >= p_day
            )
      )
    ORDER BY s.id;
$$;

REVOKE ALL
ON FUNCTION public.get_pending_samples(text, date)
FROM PUBLIC, anon, authenticated;

GRANT EXECUTE
ON FUNCTION public.get_pending_samples(text, date)
TO service_role;

COMMIT;


BEGIN;

CREATE OR REPLACE FUNCTION public.change_study_state_atomic(
    p_study_id integer,
    p_from_state text,
    p_to_state text,
    p_changed_by uuid
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_study public.studies%ROWTYPE;
    v_changed_at timestamptz;
BEGIN
    -- Validate required parameters.
    IF p_study_id IS NULL OR p_study_id <= 0 THEN
        RAISE EXCEPTION 'Invalid study ID';
    END IF;

    IF p_from_state IS NULL OR p_to_state IS NULL THEN
        RAISE EXCEPTION 'Study states are required';
    END IF;

    -- Validate the study lifecycle transition.
    IF NOT (
        CASE p_from_state
            WHEN 'Creado' THEN
                p_to_state IN (
                    'Pagado',
                    'Autorizado',
                    'Rechazado'
                )

            WHEN 'Rechazado' THEN
                p_to_state = 'Autorizado'

            WHEN 'Pagado' THEN
                p_to_state = 'TurnoSacado'

            WHEN 'Autorizado' THEN
                p_to_state = 'TurnoSacado'

            WHEN 'TurnoSacado' THEN
                p_to_state IN (
                    'Pagado',
                    'Autorizado',
                    'ListoParaRetirar',
                    'TurnoSacado'
                )

            WHEN 'ListoParaRetirar' THEN
                p_to_state = 'EnCaminoAlLaboratorioCentral'

            WHEN 'EnCaminoAlLaboratorioCentral' THEN
                p_to_state = 'EnLaboratorioCentral'

            WHEN 'EnLaboratorioCentral' THEN
                p_to_state = 'EnViajeACorea'

            WHEN 'EnViajeACorea' THEN
                p_to_state IN (
                    'EnElAreaDeBioinformatica',
                    'TurnoSacado'
                )

            WHEN 'EnElAreaDeBioinformatica' THEN
                p_to_state IN (
                    'EnAnalisisPorUnBioinformatico',
                    'TurnoSacado'
                )

            WHEN 'EnAnalisisPorUnBioinformatico' THEN
                p_to_state IN (
                    'ResultadoDisponible',
                    'TurnoSacado'
                )

            ELSE false
        END
    ) THEN
        RAISE EXCEPTION
            'Invalid study state transition: % -> %',
            p_from_state,
            p_to_state;
    END IF;

    -- Use the same timestamp for the study and its history.
    v_changed_at := clock_timestamp();

    -- Update only if the expected state is still current.
    UPDATE public.studies
    SET
        state = p_to_state,
        state_changed_at = v_changed_at
    WHERE id = p_study_id
      AND state = p_from_state
    RETURNING *
    INTO v_study;

    -- Preserve the existing optimistic concurrency contract.
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;

    -- Record the transition in the same transaction.
    INSERT INTO public.study_state_history (
        study_id,
        from_state,
        to_state,
        changed_by,
        changed_at
    )
    VALUES (
        p_study_id,
        p_from_state,
        p_to_state,
        p_changed_by,
        v_changed_at
    );

    RETURN to_jsonb(v_study);
END;
$function$;

REVOKE ALL ON FUNCTION public.change_study_state_atomic(
    integer,
    text,
    text,
    uuid
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.change_study_state_atomic(
    integer,
    text,
    text,
    uuid
) TO service_role;

COMMIT;

BEGIN;

CREATE OR REPLACE FUNCTION public.register_route_pickup(
    p_carrier_id uuid,
    p_day date,
    p_lab_id integer
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_route public.daily_routes%ROWTYPE;
    v_stop public.route_stops%ROWTYPE;
    v_carrier_province text;
    v_sample record;
    v_study_id integer;
    v_updated_study jsonb;
    v_picked_up_at timestamptz;
    v_sample_count integer;
BEGIN
    -- Validate required parameters.
    IF p_carrier_id IS NULL
       OR p_day IS NULL
       OR p_lab_id IS NULL
       OR p_lab_id <= 0 THEN
        RAISE EXCEPTION 'Invalid pickup parameters';
    END IF;

    -- Serialize pickup and route generation operations.
    PERFORM pg_advisory_xact_lock(74001, 1);

    -- Validate and lock the carrier's authorization record.
    SELECT province
    INTO v_carrier_province
    FROM public.users
    WHERE id = p_carrier_id
    AND role = 'transportista'
    AND approved = true
    AND blocked = false
    AND province IS NOT NULL
    AND btrim(province) <> ''
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Carrier is not authorized';
    END IF;

    -- Find and lock the carrier's daily route.
    SELECT *
    INTO v_route
    FROM public.daily_routes
    WHERE carrier_id = p_carrier_id
      AND day = p_day
      AND province = v_carrier_province
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Daily route not found';
    END IF;

    -- Prevent pickup confirmation for outdated routes.
    IF p_day <> (
        clock_timestamp()
        AT TIME ZONE 'America/Argentina/Buenos_Aires'
    )::date THEN
        RAISE EXCEPTION 'Pickup requires the current daily route';
    END IF;

    -- Reject routes already delivered to the central laboratory.
    IF v_route.arrived_at IS NOT NULL THEN
        RAISE EXCEPTION 'Daily route has already been delivered';
    END IF;

    -- Find and lock the requested collection stop.
    SELECT *
    INTO v_stop
    FROM public.route_stops
    WHERE route_id = v_route.id
      AND lab_id = p_lab_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Collection stop not found';
    END IF;

    -- Prevent duplicate pickup confirmation.
    IF v_stop.picked_up_at IS NOT NULL THEN
        RAISE EXCEPTION 'Pickup has already been confirmed';
    END IF;

    -- Enforce the original collection order.
    IF EXISTS (
        SELECT 1
        FROM public.route_stops
        WHERE route_id = v_route.id
          AND position < v_stop.position
          AND picked_up_at IS NULL
    ) THEN
        RAISE EXCEPTION 'Previous collection stops are pending';
    END IF;

    -- Ensure the stop has assigned samples.
    SELECT COUNT(*)
    INTO v_sample_count
    FROM public.route_stop_samples
    WHERE route_id = v_route.id
      AND lab_id = p_lab_id;

    IF v_sample_count = 0 THEN
        RAISE EXCEPTION 'Collection stop has no assigned samples';
    END IF;

    -- Lock all associated studies in a deterministic order.
    PERFORM st.id
    FROM public.studies st
    WHERE st.id IN (
        SELECT s.study_id
        FROM public.route_stop_samples rss
        JOIN public.samples s
            ON s.id = rss.sample_id
        WHERE rss.route_id = v_route.id
          AND rss.lab_id = p_lab_id
    )
    ORDER BY st.id
    FOR UPDATE;

    -- Validate every assigned sample before changing any state.
    FOR v_sample IN
        SELECT
            s.id AS sample_id,
            s.study_id,
            s.appointment_id,
            s.taken_at,
            st.state AS study_state,
            a.lab_id AS appointment_lab_id,
            a.status AS appointment_status,
            a.created_at AS appointment_created_at
        FROM public.route_stop_samples rss
        JOIN public.samples s
            ON s.id = rss.sample_id
        JOIN public.studies st
            ON st.id = s.study_id
        LEFT JOIN public.appointments a
            ON a.id = s.appointment_id
           AND a.study_id = s.study_id
        WHERE rss.route_id = v_route.id
          AND rss.lab_id = p_lab_id
        ORDER BY s.id
    LOOP
        -- Validate the current study state.
        IF v_sample.study_state
           IS DISTINCT FROM 'ListoParaRetirar' THEN
            RAISE EXCEPTION
                'Study is not ready for pickup: %',
                v_sample.study_id;
        END IF;

        -- Validate sample provenance.
        IF v_sample.appointment_id IS NULL
           OR v_sample.appointment_lab_id
              IS DISTINCT FROM p_lab_id
           OR v_sample.appointment_status
              IS DISTINCT FROM 'Realizado' THEN
            RAISE EXCEPTION
                'Invalid sample appointment: %',
                v_sample.sample_id;
        END IF;

        -- Validate laboratory province.
        IF NOT EXISTS (
            SELECT 1
            FROM public.extraction_labs
            WHERE id = p_lab_id
              AND province = v_route.province
        ) THEN
            RAISE EXCEPTION
                'Laboratory does not belong to route province';
        END IF;

        -- Reject samples already collected or assigned
        -- to a newer daily route.
        IF EXISTS (
            SELECT 1
            FROM public.route_stop_samples other_sample
            JOIN public.route_stops other_stop
                ON other_stop.route_id = other_sample.route_id
               AND other_stop.lab_id = other_sample.lab_id
            JOIN public.daily_routes other_route
                ON other_route.id = other_sample.route_id
            WHERE other_sample.sample_id = v_sample.sample_id
              AND other_sample.route_id <> v_route.id
              AND (
                  other_stop.picked_up_at IS NOT NULL
                  OR other_route.day >= v_route.day
              )
        ) THEN
            RAISE EXCEPTION
                'Sample already collected or reassigned: %',
                v_sample.sample_id;
        END IF;

        -- Reject samples replaced by a newer completed appointment.
        IF EXISTS (
            SELECT 1
            FROM public.appointments newer_appointment
            WHERE newer_appointment.study_id = v_sample.study_id
              AND newer_appointment.status = 'Realizado'
              AND (
                  newer_appointment.created_at,
                  newer_appointment.id
              ) > (
                  v_sample.appointment_created_at,
                  v_sample.appointment_id
              )
        ) THEN
            RAISE EXCEPTION
                'Sample appointment has been superseded: %',
                v_sample.sample_id;
        END IF;

        -- Reject samples replaced within the same appointment.
        IF EXISTS (
            SELECT 1
            FROM public.samples newer_sample
            WHERE newer_sample.study_id = v_sample.study_id
              AND newer_sample.appointment_id =
                  v_sample.appointment_id
              AND (
                  newer_sample.taken_at,
                  newer_sample.id
              ) > (
                  v_sample.taken_at,
                  v_sample.sample_id
              )
        ) THEN
            RAISE EXCEPTION
                'Sample has been superseded: %',
                v_sample.sample_id;
        END IF;
        -- Reject studies with any unresolved resampling request.
        IF EXISTS (
            SELECT 1
            FROM public.resamplings
            WHERE study_id = v_sample.study_id
            AND resolved_at IS NULL
        ) THEN
            RAISE EXCEPTION
                'Study has unresolved resampling: %',
                v_sample.study_id;
        END IF;
        -- Reject samples incompatible with the latest resampling.
        IF EXISTS (
            SELECT 1
            FROM (
                SELECT
                    created_at,
                    resolved_at
                FROM public.resamplings
                WHERE study_id = v_sample.study_id
                ORDER BY created_at DESC, id DESC
                LIMIT 1
            ) latest_resampling
            WHERE latest_resampling.resolved_at IS NULL
               OR v_sample.appointment_created_at <
                  latest_resampling.created_at
               OR v_sample.taken_at <
                  latest_resampling.created_at
        ) THEN
            RAISE EXCEPTION
                'Sample is incompatible with resampling: %',
                v_sample.sample_id;
        END IF;
    END LOOP;

    -- Update each associated study exactly once.
    FOR v_study_id IN
        SELECT DISTINCT s.study_id
        FROM public.route_stop_samples rss
        JOIN public.samples s
            ON s.id = rss.sample_id
        WHERE rss.route_id = v_route.id
          AND rss.lab_id = p_lab_id
        ORDER BY s.study_id
    LOOP
        v_updated_study := public.change_study_state_atomic(
            v_study_id,
            'ListoParaRetirar',
            'EnCaminoAlLaboratorioCentral',
            p_carrier_id
        );

        IF v_updated_study IS NULL THEN
            RAISE EXCEPTION
                'Concurrent study state change: %',
                v_study_id;
        END IF;
    END LOOP;

    -- Register the effective pickup timestamp.
    v_picked_up_at := clock_timestamp();

    UPDATE public.route_stops
    SET picked_up_at = v_picked_up_at
    WHERE route_id = v_route.id
      AND lab_id = p_lab_id
      AND picked_up_at IS NULL;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Concurrent pickup confirmation';
    END IF;

    -- Preserve the existing frontend response contract.
    RETURN jsonb_build_object(
        'laboratory_id', p_lab_id,
        'picked_up_at', v_picked_up_at,
        'status', 'Completed'
    );
END;
$function$;

REVOKE ALL ON FUNCTION public.register_route_pickup(
    uuid,
    date,
    integer
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.register_route_pickup(
    uuid,
    date,
    integer
) TO service_role;

COMMIT;

-- ============================================================
-- M7.5, M7.6 and M7.7: Central laboratory delivery and batches
-- ============================================================

-- Preserve the reason why a batch was closed.
ALTER TABLE public.batches
ADD COLUMN IF NOT EXISTS closure_reason text;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'batches_closure_reason_check'
          AND conrelid = 'public.batches'::regclass
    ) THEN
        ALTER TABLE public.batches
        ADD CONSTRAINT batches_closure_reason_check
        CHECK (
            closure_reason IS NULL
            OR closure_reason IN (
                'capacity',
                'pompe_urgent'
            )
        );
    END IF;
END;
$$;


CREATE OR REPLACE FUNCTION public.register_route_delivery(
    p_carrier_id uuid,
    p_route_date date
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_carrier public.users%ROWTYPE;
    v_route public.daily_routes%ROWTYPE;
    v_batch public.batches%ROWTYPE;
    v_study public.studies%ROWTYPE;

    v_delivery_item record;
    v_transition jsonb;

    v_delivered_at timestamptz;
    v_operational_date date;

    v_study_count integer := 0;
    v_batch_study_count integer;
    v_batch_ids integer[] := ARRAY[]::integer[];

    v_batch_capacity constant integer := 10;
BEGIN
    -- Validate required parameters.
    IF p_carrier_id IS NULL
       OR p_route_date IS NULL THEN
        RAISE EXCEPTION 'Invalid delivery parameters';
    END IF;

    -- Serialize logistics operations and batch assignments.
    PERFORM pg_advisory_xact_lock(74001, 1);

    -- Validate the carrier.
    SELECT *
    INTO v_carrier
    FROM public.users
    WHERE id = p_carrier_id
      AND role = 'transportista'
      AND approved = true
      AND blocked = false
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Carrier is not authorized';
    END IF;

    -- Retrieve and lock the assigned route.
    SELECT *
    INTO v_route
    FROM public.daily_routes
    WHERE carrier_id = p_carrier_id
      AND day = p_route_date
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Daily route not found';
    END IF;

    IF v_route.arrived_at IS NOT NULL THEN
        RAISE EXCEPTION 'Daily route has already been delivered';
    END IF;

    -- Future routes cannot be delivered.
    v_operational_date := (
        clock_timestamp()
        AT TIME ZONE 'America/Argentina/Buenos_Aires'
    )::date;

    IF p_route_date > v_operational_date THEN
        RAISE EXCEPTION 'Future route cannot be delivered';
    END IF;

    -- Lock route stops before validating their completion.
    PERFORM rs.lab_id
    FROM public.route_stops AS rs
    WHERE rs.route_id = v_route.id
    ORDER BY rs.position
    FOR UPDATE;

    IF NOT EXISTS (
        SELECT 1
        FROM public.route_stops
        WHERE route_id = v_route.id
    ) THEN
        RAISE EXCEPTION 'Daily route has no stops';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.route_stops
        WHERE route_id = v_route.id
          AND picked_up_at IS NULL
    ) THEN
        RAISE EXCEPTION 'Route pickups are pending';
    END IF;

    -- Every completed stop must contain assigned samples.
    IF EXISTS (
        SELECT 1
        FROM public.route_stops AS rs
        WHERE rs.route_id = v_route.id
          AND NOT EXISTS (
              SELECT 1
              FROM public.route_stop_samples AS rss
              WHERE rss.route_id = rs.route_id
                AND rss.lab_id = rs.lab_id
          )
    ) THEN
        RAISE EXCEPTION 'Collection stop has no assigned samples';
    END IF;

    -- Reject inconsistent routes containing multiple samples
    -- for the same study.
    IF EXISTS (
        SELECT s.study_id
        FROM public.route_stop_samples AS rss
        JOIN public.samples AS s
            ON s.id = rss.sample_id
        WHERE rss.route_id = v_route.id
        GROUP BY s.study_id
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate study samples in daily route';
    END IF;

    -- Lock all affected studies in a deterministic order.
    PERFORM st.id
    FROM public.studies AS st
    WHERE st.id IN (
        SELECT s.study_id
        FROM public.route_stop_samples AS rss
        JOIN public.samples AS s
            ON s.id = rss.sample_id
        WHERE rss.route_id = v_route.id
    )
    ORDER BY st.id
    FOR UPDATE;

    -- Validate all studies before performing any changes.
    IF EXISTS (
        SELECT 1
        FROM public.route_stop_samples AS rss
        JOIN public.samples AS s
            ON s.id = rss.sample_id
        JOIN public.studies AS st
            ON st.id = s.study_id
        WHERE rss.route_id = v_route.id
          AND st.state <> 'EnCaminoAlLaboratorioCentral'
    ) THEN
        RAISE EXCEPTION 'Study is not ready for delivery';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.route_stop_samples AS rss
        JOIN public.samples AS s
            ON s.id = rss.sample_id
        JOIN public.studies AS st
            ON st.id = s.study_id
        WHERE rss.route_id = v_route.id
          AND st.batch_id IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Study already belongs to a batch';
    END IF;

    -- Reject samples already collected through another route.
    IF EXISTS (
        SELECT 1
        FROM public.route_stop_samples AS current_sample
        JOIN public.route_stop_samples AS other_sample
            ON other_sample.sample_id = current_sample.sample_id
           AND other_sample.route_id <> current_sample.route_id
        JOIN public.route_stops AS other_stop
            ON other_stop.route_id = other_sample.route_id
           AND other_stop.lab_id = other_sample.lab_id
        WHERE current_sample.route_id = v_route.id
          AND other_stop.picked_up_at IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Sample already collected through another route';
    END IF;

    v_delivered_at := clock_timestamp();

    -- Process studies in route order.
    FOR v_delivery_item IN
        SELECT
            s.study_id,
            s.id AS sample_id,
            rs.position
        FROM public.route_stop_samples AS rss
        JOIN public.route_stops AS rs
            ON rs.route_id = rss.route_id
           AND rs.lab_id = rss.lab_id
        JOIN public.samples AS s
            ON s.id = rss.sample_id
        WHERE rss.route_id = v_route.id
        ORDER BY rs.position, s.taken_at, s.id
    LOOP
        SELECT *
        INTO STRICT v_study
        FROM public.studies
        WHERE id = v_delivery_item.study_id;

        -- Retrieve the single open batch.
        SELECT *
        INTO v_batch
        FROM public.batches
        WHERE state = 'Abierto'
        FOR UPDATE;

        -- Create a batch only when a study needs one.
        IF NOT FOUND THEN
            INSERT INTO public.batches (
                state
            )
            VALUES (
                'Abierto'
            )
            RETURNING *
            INTO v_batch;
        END IF;

        SELECT COUNT(*)
        INTO v_batch_study_count
        FROM public.studies
        WHERE batch_id = v_batch.id;

        IF v_batch_study_count >= v_batch_capacity THEN
            RAISE EXCEPTION 'Open batch has reached its capacity';
        END IF;

        -- Use the shared state transition mechanism.
        v_transition := public.change_study_state_atomic(
            v_study.id,
            'EnCaminoAlLaboratorioCentral',
            'EnLaboratorioCentral',
            p_carrier_id
        );

        IF v_transition IS NULL THEN
            RAISE EXCEPTION 'Concurrent study state change';
        END IF;

        -- Assign the study to the open batch.
        UPDATE public.studies
        SET batch_id = v_batch.id
        WHERE id = v_study.id
          AND batch_id IS NULL;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Concurrent study batch assignment';
        END IF;

        v_study_count := v_study_count + 1;
        v_batch_study_count := v_batch_study_count + 1;

        IF NOT (v_batch.id = ANY(v_batch_ids)) THEN
            v_batch_ids := array_append(
                v_batch_ids,
                v_batch.id
            );
        END IF;

        -- Urgent Pompe studies close the current batch immediately.
        IF v_study.pompe_urgent THEN
            UPDATE public.batches
            SET
                state = 'Cerrado',
                closed_at = clock_timestamp(),
                closure_reason = 'pompe_urgent'
            WHERE id = v_batch.id
              AND state = 'Abierto';

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Concurrent batch state change';
            END IF;

        -- Regular batches close when they reach ten studies.
        ELSIF v_batch_study_count = v_batch_capacity THEN
            UPDATE public.batches
            SET
                state = 'Cerrado',
                closed_at = clock_timestamp(),
                closure_reason = 'capacity'
            WHERE id = v_batch.id
              AND state = 'Abierto';

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Concurrent batch state change';
            END IF;
        END IF;
    END LOOP;

    IF v_study_count = 0 THEN
        RAISE EXCEPTION 'Daily route has no samples';
    END IF;

    -- Complete the delivery only after all studies are processed.
    UPDATE public.daily_routes
    SET arrived_at = v_delivered_at
    WHERE id = v_route.id
      AND arrived_at IS NULL;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Concurrent delivery confirmation';
    END IF;

    RETURN jsonb_build_object(
        'route_id', v_route.id,
        'date', v_route.day,
        'delivered_at', v_delivered_at,
        'study_count', v_study_count,
        'batch_ids', to_jsonb(v_batch_ids)
    );
END;
$function$;


-- Restrict delivery operations to the backend service role.
REVOKE ALL
ON FUNCTION public.register_route_delivery(uuid, date)
FROM PUBLIC, anon, authenticated;

GRANT EXECUTE
ON FUNCTION public.register_route_delivery(uuid, date)
TO service_role;

CREATE OR REPLACE FUNCTION public.register_study_resampling_atomic(
    p_study_id integer,
    p_reason text,
    p_detail text,
    p_requested_by uuid
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_study public.studies%ROWTYPE;
    v_batch public.batches%ROWTYPE;
    v_resampling public.resamplings%ROWTYPE;
    v_changed_study jsonb;
    v_previous_batch_id integer;
    v_created_at timestamptz;
BEGIN
    IF p_study_id IS NULL OR p_study_id <= 0 THEN
        RAISE EXCEPTION 'Invalid study ID';
    END IF;

    IF p_reason IS NULL OR p_reason NOT IN (
        'mala_calidad_de_muestra',
        'adn_desnaturalizado'
    ) THEN
        RAISE EXCEPTION 'Invalid resampling reason';
    END IF;

    -- Serialize batch membership changes.
    PERFORM pg_advisory_xact_lock(74001, 1);

    SELECT *
    INTO v_study
    FROM public.studies
    WHERE id = p_study_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Study not found';
    END IF;

    IF v_study.state NOT IN (
        'EnViajeACorea',
        'EnElAreaDeBioinformatica',
        'EnAnalisisPorUnBioinformatico'
    ) THEN
        RAISE EXCEPTION 'Study is not eligible for resampling';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.resamplings
        WHERE study_id = p_study_id
          AND resolved_at IS NULL
    ) THEN
        RAISE EXCEPTION 'Study already has a pending resampling';
    END IF;

    v_previous_batch_id := v_study.batch_id;

    IF v_previous_batch_id IS NOT NULL THEN
        SELECT *
        INTO v_batch
        FROM public.batches
        WHERE id = v_previous_batch_id
        FOR UPDATE;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Associated batch not found';
        END IF;

        IF v_batch.state <> 'EnViajeACorea' THEN
            RAISE EXCEPTION 'Study and batch states are inconsistent';
        END IF;
    END IF;

    -- Preserve the centralized study lifecycle and history.
    v_changed_study := public.change_study_state_atomic(
        p_study_id,
        v_study.state,
        'TurnoSacado',
        p_requested_by
    );

    IF v_changed_study IS NULL THEN
        RAISE EXCEPTION 'Concurrent study state change';
    END IF;

    v_created_at :=
        (v_changed_study ->> 'state_changed_at')::timestamptz;

    -- Detach the study from its previous shipment.
    IF v_previous_batch_id IS NOT NULL THEN
        UPDATE public.studies
        SET batch_id = NULL
        WHERE id = p_study_id;
    END IF;

    -- Register the resampling using the existing table.
    INSERT INTO public.resamplings (
        study_id,
        reason,
        detail,
        requested_by,
        created_at
    )
    VALUES (
        p_study_id,
        p_reason,
        COALESCE(p_detail, ''),
        p_requested_by,
        v_created_at
    )
    RETURNING *
    INTO v_resampling;

    -- Preserve the historical batch membership in the existing audit log.
    IF v_previous_batch_id IS NOT NULL THEN
        INSERT INTO public.audit_log (
            entity,
            entity_id,
            action,
            changed_by,
            changed_at,
            details
        )
        VALUES (
            'lote',
            v_previous_batch_id::text,
            'modificacion',
            p_requested_by,
            v_created_at,
            jsonb_build_object(
                'operation', 'study_detached_for_resampling',
                'study_id', p_study_id,
                'resampling_id', v_resampling.id,
                'previous_batch_id', v_previous_batch_id,
                'new_batch_id', NULL,
                'previous_batch_state', v_batch.state,
                'new_batch_state', v_batch.state,
                'reason', p_reason
            )
        );
    END IF;

    RETURN to_jsonb(v_resampling);
END;
$function$;

REVOKE ALL ON FUNCTION public.register_study_resampling_atomic(
    integer,
    text,
    text,
    uuid
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.register_study_resampling_atomic(
    integer,
    text,
    text,
    uuid
) TO service_role;

CREATE OR REPLACE FUNCTION public.begin_fedex_pickup_request(
    p_batch_id integer,
    p_pickup_at timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_batch public.batches%ROWTYPE;
    v_local_pickup timestamp;
BEGIN
    IF p_batch_id IS NULL OR p_batch_id <= 0 THEN
        RAISE EXCEPTION 'Invalid batch ID';
    END IF;

    IF p_pickup_at IS NULL OR p_pickup_at <= now() THEN
        RAISE EXCEPTION 'Pickup must be scheduled in the future';
    END IF;

    v_local_pickup :=
        p_pickup_at AT TIME ZONE 'America/Argentina/Buenos_Aires';

    IF EXTRACT(ISODOW FROM v_local_pickup) NOT BETWEEN 1 AND 5 THEN
        RAISE EXCEPTION 'Pickup must be scheduled on a business day';
    END IF;

    IF v_local_pickup::time < TIME '09:00'
       OR v_local_pickup::time > TIME '18:00' THEN
        RAISE EXCEPTION 'Pickup time is outside the allowed range';
    END IF;

    SELECT *
    INTO v_batch
    FROM public.batches
    WHERE id = p_batch_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Batch not found';
    END IF;

    IF v_batch.state <> 'Autorizado' THEN
        RAISE EXCEPTION 'Batch is not authorized';
    END IF;

    IF v_batch.permit_pdf_path IS NULL
       OR btrim(v_batch.permit_pdf_path) = '' THEN
        RAISE EXCEPTION 'Batch does not have an authorization permit';
    END IF;

    IF v_batch.fedex_pickup_id IS NOT NULL
       OR v_batch.fedex_url IS NOT NULL THEN
        RAISE EXCEPTION 'Batch already has a FedEx pickup';
    END IF;

    IF v_batch.fedex_request_status IN (
        'requesting',
        'uncertain',
        'confirmed'
    ) THEN
        RAISE EXCEPTION 'Batch already has an active FedEx request';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.studies
        WHERE batch_id = p_batch_id
    ) THEN
        RAISE EXCEPTION 'Batch does not contain studies';
    END IF;

    UPDATE public.batches
    SET
        pickup_at = p_pickup_at,
        fedex_request_status = 'requesting',
        fedex_request_started_at = clock_timestamp(),
        fedex_request_error = NULL
    WHERE id = p_batch_id
    RETURNING *
    INTO v_batch;

    RETURN to_jsonb(v_batch);
END;
$function$;

CREATE OR REPLACE FUNCTION public.complete_fedex_pickup_request(
    p_batch_id integer,
    p_request_started_at timestamptz,
    p_pickup_id uuid,
    p_tracking_url text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_batch public.batches%ROWTYPE;
BEGIN
    IF p_pickup_id IS NULL THEN
        RAISE EXCEPTION 'FedEx pickup ID is required';
    END IF;

    IF p_tracking_url IS NULL
       OR btrim(p_tracking_url) = '' THEN
        RAISE EXCEPTION 'FedEx tracking URL is required';
    END IF;

    UPDATE public.batches
    SET
        state = 'RetiroProgramado',
        fedex_pickup_id = p_pickup_id,
        fedex_url = p_tracking_url,
        fedex_request_status = 'confirmed',
        fedex_request_error = NULL
    WHERE id = p_batch_id
      AND state = 'Autorizado'
      AND fedex_request_status = 'requesting'
      AND fedex_request_started_at = p_request_started_at
    RETURNING *
    INTO v_batch;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Active FedEx request not found';
    END IF;

    RETURN to_jsonb(v_batch);
END;
$function$;

CREATE OR REPLACE FUNCTION public.fail_fedex_pickup_request(
    p_batch_id integer,
    p_request_started_at timestamptz,
    p_request_status text,
    p_error text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_batch public.batches%ROWTYPE;
BEGIN
    IF p_request_status IS NULL
       OR p_request_status NOT IN (
           'rejected',
           'uncertain'
       ) THEN
        RAISE EXCEPTION 'Invalid FedEx failure status';
    END IF;

    UPDATE public.batches
    SET
        fedex_request_status = p_request_status,
        fedex_request_error = left(
            COALESCE(p_error, 'Unknown FedEx error'),
            1000
        ),
        pickup_at = CASE
            WHEN p_request_status = 'rejected'
                THEN NULL
            ELSE pickup_at
        END
    WHERE id = p_batch_id
      AND state = 'Autorizado'
      AND fedex_request_status = 'requesting'
      AND fedex_request_started_at = p_request_started_at
    RETURNING *
    INTO v_batch;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Active FedEx request not found';
    END IF;

    RETURN to_jsonb(v_batch);
END;
$function$;

CREATE OR REPLACE FUNCTION public.confirm_fedex_collection(
    p_batch_id integer,
    p_pickup_id uuid,
    p_changed_by uuid DEFAULT NULL
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_batch public.batches%ROWTYPE;
    v_study public.studies%ROWTYPE;
    v_changed_study jsonb;
    v_study_count integer := 0;
    v_collected_at timestamptz;
BEGIN
    PERFORM pg_advisory_xact_lock(74001, 1);

    SELECT *
    INTO v_batch
    FROM public.batches
    WHERE id = p_batch_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Batch not found';
    END IF;

    IF p_pickup_id IS NULL
       OR v_batch.fedex_pickup_id IS DISTINCT FROM p_pickup_id THEN
        RAISE EXCEPTION 'FedEx pickup ID does not match';
    END IF;

    -- Preserve idempotency for previously confirmed collections.
    IF v_batch.state = 'EnViajeACorea'
       AND v_batch.collected_at IS NOT NULL THEN
        RETURN to_jsonb(v_batch);
    END IF;

    IF v_batch.state <> 'RetiroProgramado' THEN
        RAISE EXCEPTION 'Batch does not have a scheduled pickup';
    END IF;

    IF v_batch.fedex_request_status IS DISTINCT FROM 'confirmed' THEN
        RAISE EXCEPTION 'FedEx pickup request is not confirmed';
    END IF;

    IF v_batch.pickup_at IS NULL
       OR v_batch.pickup_at > now() THEN
        RAISE EXCEPTION 'Scheduled pickup time has not been reached';
    END IF;

    IF v_batch.permit_pdf_path IS NULL
       OR btrim(v_batch.permit_pdf_path) = '' THEN
        RAISE EXCEPTION 'Batch does not have an authorization permit';
    END IF;

    v_collected_at := clock_timestamp();

    FOR v_study IN
        SELECT *
        FROM public.studies
        WHERE batch_id = p_batch_id
        ORDER BY id
        FOR UPDATE
    LOOP
        IF v_study.state <> 'EnLaboratorioCentral' THEN
            RAISE EXCEPTION
                'Study % is not ready for shipment',
                v_study.id;
        END IF;

        v_changed_study := public.change_study_state_atomic(
            v_study.id,
            'EnLaboratorioCentral',
            'EnViajeACorea',
            p_changed_by
        );

        IF v_changed_study IS NULL THEN
            RAISE EXCEPTION
                'Concurrent state change for study %',
                v_study.id;
        END IF;

        v_study_count := v_study_count + 1;
    END LOOP;

    IF v_study_count = 0 THEN
        RAISE EXCEPTION 'Batch does not contain studies';
    END IF;

    UPDATE public.batches
    SET
        state = 'EnViajeACorea',
        collected_at = v_collected_at
    WHERE id = p_batch_id
    RETURNING *
    INTO v_batch;

    RETURN to_jsonb(v_batch);
END;
$function$;

REVOKE ALL ON FUNCTION public.begin_fedex_pickup_request(
    integer, timestamptz
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.begin_fedex_pickup_request(
    integer, timestamptz
) TO service_role;


REVOKE ALL ON FUNCTION public.complete_fedex_pickup_request(
    integer, timestamptz, uuid, text
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.complete_fedex_pickup_request(
    integer, timestamptz, uuid, text
) TO service_role;


REVOKE ALL ON FUNCTION public.fail_fedex_pickup_request(
    integer, timestamptz, text, text
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.fail_fedex_pickup_request(
    integer, timestamptz, text, text
) TO service_role;


REVOKE ALL ON FUNCTION public.confirm_fedex_collection(
    integer, uuid, uuid
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.confirm_fedex_collection(
    integer, uuid, uuid
) TO service_role;

-- M8: Private storage for bioinformatics files.

insert into storage.buckets (
    id,
    name,
    public
)
values
    (
        'study-raw-data',
        'study-raw-data',
        false
    ),
    (
        'study-results',
        'study-results',
        false
    )
on conflict (id) do nothing;

BEGIN;

ALTER TABLE public.variants
ADD COLUMN IF NOT EXISTS copies integer NOT NULL DEFAULT 1;

ALTER TABLE public.variants
DROP CONSTRAINT IF EXISTS variants_copies_check;

ALTER TABLE public.variants
ADD CONSTRAINT variants_copies_check
CHECK (copies IN (1, 2));

ALTER TABLE public.variants
DROP CONSTRAINT IF EXISTS variants_classification_check;

ALTER TABLE public.variants
ADD CONSTRAINT variants_classification_check
CHECK (
    classification IN (
        'Patogénica',
        'Probablemente patogénica',
        'Benigna',
        'VUS'
    )
);

COMMIT;

BEGIN;

-- ============================================================
-- REGISTER ANALYSIS VARIANT
-- ============================================================

DROP FUNCTION IF EXISTS public.register_analysis_variant(
    integer,
    uuid,
    text,
    text,
    text
);

CREATE OR REPLACE FUNCTION public.register_analysis_variant(
    p_analysis_id integer,
    p_bioinformatician_id uuid,
    p_gene text,
    p_variant text,
    p_classification text,
    p_copies integer DEFAULT 1
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_analysis public.analyses%ROWTYPE;
    v_variant public.variants%ROWTYPE;
    v_study_state text;
BEGIN
    PERFORM pg_advisory_xact_lock(74001, 1);

    IF p_gene IS NULL OR btrim(p_gene) = '' THEN
        RAISE EXCEPTION 'Gene is required';
    END IF;

    IF p_variant IS NULL OR btrim(p_variant) = '' THEN
        RAISE EXCEPTION 'Variant is required';
    END IF;

    IF p_classification IS NULL
       OR p_classification NOT IN (
           'Patogénica',
           'Probablemente patogénica',
           'Benigna',
           'VUS'
       ) THEN
        RAISE EXCEPTION 'Invalid variant classification';
    END IF;

    IF p_copies IS NULL OR p_copies NOT IN (1, 2) THEN
        RAISE EXCEPTION 'Invalid variant copy count';
    END IF;

    SELECT *
    INTO v_analysis
    FROM public.analyses
    WHERE id = p_analysis_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Analysis not found';
    END IF;

    IF p_bioinformatician_id IS NULL
       OR v_analysis.bioinformatician_id
          IS DISTINCT FROM p_bioinformatician_id THEN
        RAISE EXCEPTION
            'Analysis does not belong to this bioinformatician';
    END IF;

    IF v_analysis.finished_at IS NOT NULL THEN
        RAISE EXCEPTION 'Analysis is already finished';
    END IF;

    SELECT state
    INTO v_study_state
    FROM public.studies
    WHERE id = v_analysis.study_id
    FOR UPDATE;

    IF v_study_state IS DISTINCT FROM
       'EnAnalisisPorUnBioinformatico' THEN
        RAISE EXCEPTION 'Study is not being analyzed';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.study_genes
        WHERE study_id = v_analysis.study_id
          AND gene = btrim(p_gene)
    ) THEN
        RAISE EXCEPTION
            'Gene does not belong to this study';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.variants
        WHERE analysis_id = p_analysis_id
          AND gene = btrim(p_gene)
          AND variant = btrim(p_variant)
    ) THEN
        RAISE EXCEPTION 'Variant already registered';
    END IF;

    INSERT INTO public.variants (
        analysis_id,
        gene,
        variant,
        classification,
        copies
    )
    VALUES (
        p_analysis_id,
        btrim(p_gene),
        btrim(p_variant),
        p_classification,
        p_copies
    )
    RETURNING *
    INTO v_variant;

    RETURN to_jsonb(v_variant);
END;
$function$;


-- ============================================================
-- REMOVE ANALYSIS VARIANT
-- ============================================================

CREATE OR REPLACE FUNCTION public.remove_analysis_variant(
    p_analysis_id integer,
    p_variant_id integer,
    p_bioinformatician_id uuid
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_analysis public.analyses%ROWTYPE;
    v_variant public.variants%ROWTYPE;
    v_study_state text;
BEGIN
    PERFORM pg_advisory_xact_lock(74001, 1);

    SELECT *
    INTO v_analysis
    FROM public.analyses
    WHERE id = p_analysis_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Analysis not found';
    END IF;

    IF p_bioinformatician_id IS NULL
       OR v_analysis.bioinformatician_id
          IS DISTINCT FROM p_bioinformatician_id THEN
        RAISE EXCEPTION
            'Analysis does not belong to this bioinformatician';
    END IF;

    IF v_analysis.finished_at IS NOT NULL THEN
        RAISE EXCEPTION 'Analysis is already finished';
    END IF;

    SELECT state
    INTO v_study_state
    FROM public.studies
    WHERE id = v_analysis.study_id
    FOR UPDATE;

    IF v_study_state IS DISTINCT FROM
       'EnAnalisisPorUnBioinformatico' THEN
        RAISE EXCEPTION 'Study is not being analyzed';
    END IF;

    DELETE FROM public.variants
    WHERE id = p_variant_id
      AND analysis_id = p_analysis_id
    RETURNING *
    INTO v_variant;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Variant not found';
    END IF;

    RETURN to_jsonb(v_variant);
END;
$function$;


-- ============================================================
-- ASSIGN STUDY ANALYSIS
-- ============================================================

CREATE OR REPLACE FUNCTION public.assign_study_analysis(
    p_study_id integer,
    p_bioinformatician_id uuid
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_study public.studies%ROWTYPE;
    v_analysis public.analyses%ROWTYPE;
    v_changed_study jsonb;
BEGIN
    PERFORM pg_advisory_xact_lock(74001, 1);

    IF p_bioinformatician_id IS NULL THEN
        RAISE EXCEPTION 'Bioinformatician is required';
    END IF;

    SELECT *
    INTO v_study
    FROM public.studies
    WHERE id = p_study_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Study not found';
    END IF;

    IF v_study.state <> 'EnElAreaDeBioinformatica' THEN
        RAISE EXCEPTION
            'Study is not available for analysis';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.resamplings
        WHERE study_id = p_study_id
          AND resolved_at IS NULL
    ) THEN
        RAISE EXCEPTION
            'Study has a pending resampling';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.raw_data rd
        WHERE rd.study_id = p_study_id
          AND NOT EXISTS (
              SELECT 1
              FROM public.resamplings r
              WHERE r.study_id = p_study_id
                AND r.created_at >= rd.created_at
          )
    ) THEN
        RAISE EXCEPTION
            'Study does not have current raw data';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.analyses
        WHERE study_id = p_study_id
          AND finished_at IS NULL
    ) THEN
        RAISE EXCEPTION
            'Study already has an open analysis';
    END IF;

    INSERT INTO public.analyses (
        study_id,
        bioinformatician_id
    )
    VALUES (
        p_study_id,
        p_bioinformatician_id
    )
    RETURNING *
    INTO v_analysis;

    v_changed_study := public.change_study_state_atomic(
        p_study_id,
        'EnElAreaDeBioinformatica',
        'EnAnalisisPorUnBioinformatico',
        p_bioinformatician_id
    );

    IF v_changed_study IS NULL THEN
        RAISE EXCEPTION 'Concurrent study state change';
    END IF;

    RETURN jsonb_build_object(
        'analysis', to_jsonb(v_analysis),
        'study', v_changed_study
    );
END;
$function$;

-- ============================================================
-- ATTACH STUDY RAW DATA
-- Versionado de lo ya aplicado en la base compartida: no se modificó.
-- ============================================================

CREATE OR REPLACE FUNCTION public.attach_study_raw_data(p_study_id integer, p_file_path text, p_attached_by uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
DECLARE
    v_study public.studies%ROWTYPE;
    v_raw_data public.raw_data%ROWTYPE;
    v_changed_study jsonb;
BEGIN
    PERFORM pg_advisory_xact_lock(74001, 1);

    IF p_file_path IS NULL
       OR btrim(p_file_path) = '' THEN
        RAISE EXCEPTION 'Raw data file is required';
    END IF;

    IF p_attached_by IS NULL THEN
        RAISE EXCEPTION 'User is required';
    END IF;

    SELECT *
    INTO v_study
    FROM public.studies
    WHERE id = p_study_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Study not found';
    END IF;

    IF v_study.state <> 'EnViajeACorea' THEN
        RAISE EXCEPTION 'Study is not ready for raw data attachment';
    END IF;

    INSERT INTO public.raw_data (
        study_id,
        file_path,
        attached_by
    )
    VALUES (
        p_study_id,
        p_file_path,
        p_attached_by
    )
    RETURNING *
    INTO v_raw_data;

    v_changed_study := public.change_study_state_atomic(
        p_study_id,
        'EnViajeACorea',
        'EnElAreaDeBioinformatica',
        p_attached_by
    );

    IF v_changed_study IS NULL THEN
        RAISE EXCEPTION 'Concurrent study state change';
    END IF;

    RETURN jsonb_build_object(
        'raw_data', to_jsonb(v_raw_data),
        'study', v_changed_study
    );
END;
$function$;


-- ============================================================
-- COMPLETE STUDY ANALYSIS
-- Versionado de lo ya aplicado en la base compartida: no se modificó.
-- ============================================================

CREATE OR REPLACE FUNCTION public.complete_study_analysis(p_analysis_id integer, p_bioinformatician_id uuid, p_result_pdf_path text, p_expected_variants jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
DECLARE
    v_analysis public.analyses%ROWTYPE;
    v_study public.studies%ROWTYPE;
    v_variants jsonb;
    v_outcome text;
    v_changed_study jsonb;
    v_finished_at timestamptz;
BEGIN
    PERFORM pg_advisory_xact_lock(74001, 1);

    IF p_bioinformatician_id IS NULL THEN
        RAISE EXCEPTION 'Bioinformatician is required';
    END IF;

    IF p_result_pdf_path IS NULL
       OR btrim(p_result_pdf_path) = '' THEN
        RAISE EXCEPTION 'Result PDF is required';
    END IF;

    IF p_expected_variants IS NULL
       OR jsonb_typeof(p_expected_variants) <> 'array' THEN
        RAISE EXCEPTION 'Invalid variant snapshot';
    END IF;

    SELECT *
    INTO v_analysis
    FROM public.analyses
    WHERE id = p_analysis_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Analysis not found';
    END IF;

    IF v_analysis.bioinformatician_id
       IS DISTINCT FROM p_bioinformatician_id THEN
        RAISE EXCEPTION
            'Analysis does not belong to this bioinformatician';
    END IF;

    IF v_analysis.finished_at IS NOT NULL THEN
        RAISE EXCEPTION 'Analysis is already finished';
    END IF;

    SELECT *
    INTO v_study
    FROM public.studies
    WHERE id = v_analysis.study_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Study not found';
    END IF;

    IF v_study.state IS DISTINCT FROM
       'EnAnalisisPorUnBioinformatico' THEN
        RAISE EXCEPTION 'Study is not being analyzed';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.resamplings
        WHERE study_id = v_study.id
          AND resolved_at IS NULL
    ) THEN
        RAISE EXCEPTION
            'Study has a pending resampling';
    END IF;

    SELECT COALESCE(
        jsonb_agg(
            jsonb_build_object(
                'id', id,
                'gene', gene,
                'variant', variant,
                'classification', classification,
                'copies', copies
            )
            ORDER BY id
        ),
        '[]'::jsonb
    )
    INTO v_variants
    FROM public.variants
    WHERE analysis_id = p_analysis_id;

    IF v_variants IS DISTINCT FROM p_expected_variants THEN
        RAISE EXCEPTION
            'Variants changed during analysis completion';
    END IF;

    IF jsonb_array_length(v_variants) = 0 THEN
        v_outcome := 'Negativo';
    ELSE
        v_outcome := 'ConVariantes';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM storage.objects
        WHERE bucket_id = 'study-results'
          AND name = p_result_pdf_path
    ) THEN
        RAISE EXCEPTION 'Result PDF does not exist';
    END IF;

    v_changed_study := public.change_study_state_atomic(
        v_study.id,
        'EnAnalisisPorUnBioinformatico',
        'ResultadoDisponible',
        p_bioinformatician_id
    );

    IF v_changed_study IS NULL THEN
        RAISE EXCEPTION 'Concurrent study state change';
    END IF;

    v_finished_at := (
        v_changed_study ->> 'state_changed_at'
    )::timestamptz;

    UPDATE public.analyses
    SET
        outcome = v_outcome,
        result_pdf_path = p_result_pdf_path,
        finished_at = v_finished_at
    WHERE id = p_analysis_id
    RETURNING *
    INTO v_analysis;

    RETURN jsonb_build_object(
        'analysis', to_jsonb(v_analysis),
        'study', v_changed_study
    );
END;
$function$;


-- ============================================================
-- FUNCTION PERMISSIONS
-- ============================================================

REVOKE ALL ON FUNCTION public.register_analysis_variant(
    integer, uuid, text, text, text, integer
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.register_analysis_variant(
    integer, uuid, text, text, text, integer
) TO service_role;


REVOKE ALL ON FUNCTION public.remove_analysis_variant(
    integer, integer, uuid
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.remove_analysis_variant(
    integer, integer, uuid
) TO service_role;


REVOKE ALL ON FUNCTION public.assign_study_analysis(
    integer, uuid
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.assign_study_analysis(
    integer, uuid
) TO service_role;

COMMIT;

NOTIFY pgrst, 'reload schema';

BEGIN;

CREATE OR REPLACE FUNCTION public.register_study_resampling_atomic(
    p_study_id integer,
    p_reason text,
    p_detail text,
    p_requested_by uuid
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_study public.studies%ROWTYPE;
    v_batch public.batches%ROWTYPE;
    v_resampling public.resamplings%ROWTYPE;
    v_analysis public.analyses%ROWTYPE;
    v_changed_study jsonb;
    v_previous_batch_id integer;
    v_created_at timestamptz;
    v_analysis_id integer;
BEGIN
    IF p_study_id IS NULL OR p_study_id <= 0 THEN
        RAISE EXCEPTION 'Invalid study ID';
    END IF;

    IF p_reason IS NULL OR p_reason NOT IN (
        'mala_calidad_de_muestra',
        'adn_desnaturalizado'
    ) THEN
        RAISE EXCEPTION 'Invalid resampling reason';
    END IF;

    PERFORM pg_advisory_xact_lock(74001, 1);

    SELECT *
    INTO v_study
    FROM public.studies
    WHERE id = p_study_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Study not found';
    END IF;

    IF v_study.state NOT IN (
        'EnViajeACorea',
        'EnElAreaDeBioinformatica',
        'EnAnalisisPorUnBioinformatico'
    ) THEN
        RAISE EXCEPTION
            'Study is not eligible for resampling';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.resamplings
        WHERE study_id = p_study_id
          AND resolved_at IS NULL
    ) THEN
        RAISE EXCEPTION
            'Study already has a pending resampling';
    END IF;

    -- Validate and identify the open analysis when applicable.
    IF v_study.state = 'EnAnalisisPorUnBioinformatico' THEN

        IF p_reason <> 'adn_desnaturalizado' THEN
            RAISE EXCEPTION
                'Invalid resampling reason during analysis';
        END IF;

        SELECT *
        INTO v_analysis
        FROM public.analyses
        WHERE study_id = p_study_id
          AND finished_at IS NULL
        FOR UPDATE;

        IF NOT FOUND THEN
            RAISE EXCEPTION
                'Study does not have an open analysis';
        END IF;

        IF p_requested_by IS NULL
           OR v_analysis.bioinformatician_id
              IS DISTINCT FROM p_requested_by THEN
            RAISE EXCEPTION
                'Analysis does not belong to this bioinformatician';
        END IF;

        v_analysis_id := v_analysis.id;

    ELSE

        -- Administrative resampling must not leave an open analysis.
        IF EXISTS (
            SELECT 1
            FROM public.analyses
            WHERE study_id = p_study_id
              AND finished_at IS NULL
        ) THEN
            RAISE EXCEPTION
                'Study has an inconsistent open analysis';
        END IF;

    END IF;

    v_previous_batch_id := v_study.batch_id;

    IF v_previous_batch_id IS NOT NULL THEN

        SELECT *
        INTO v_batch
        FROM public.batches
        WHERE id = v_previous_batch_id
        FOR UPDATE;

        IF NOT FOUND THEN
            RAISE EXCEPTION
                'Associated batch not found';
        END IF;

        IF v_batch.state <> 'EnViajeACorea' THEN
            RAISE EXCEPTION
                'Study and batch states are inconsistent';
        END IF;

    END IF;

    -- Preserve the centralized study lifecycle and history.
    v_changed_study := public.change_study_state_atomic(
        p_study_id,
        v_study.state,
        'TurnoSacado',
        p_requested_by
    );

    IF v_changed_study IS NULL THEN
        RAISE EXCEPTION 'Concurrent study state change';
    END IF;

    v_created_at := (
        v_changed_study ->> 'state_changed_at'
    )::timestamptz;

    -- Close the interrupted analysis without a definitive report.
    IF v_analysis_id IS NOT NULL THEN

        UPDATE public.analyses
        SET
            outcome = 'ADNInsuficiente',
            finished_at = v_created_at,
            result_pdf_path = NULL
        WHERE id = v_analysis_id
          AND finished_at IS NULL;

        IF NOT FOUND THEN
            RAISE EXCEPTION
                'Concurrent analysis completion';
        END IF;

    END IF;

    -- Detach the study from its previous shipment.
    IF v_previous_batch_id IS NOT NULL THEN

        UPDATE public.studies
        SET batch_id = NULL
        WHERE id = p_study_id;

    END IF;

    -- Register the resampling using the existing table.
    INSERT INTO public.resamplings (
        study_id,
        reason,
        detail,
        requested_by,
        created_at
    )
    VALUES (
        p_study_id,
        p_reason,
        COALESCE(p_detail, ''),
        p_requested_by,
        v_created_at
    )
    RETURNING *
    INTO v_resampling;

    -- Preserve the historical batch membership.
    IF v_previous_batch_id IS NOT NULL THEN

        INSERT INTO public.audit_log (
            entity,
            entity_id,
            action,
            changed_by,
            changed_at,
            details
        )
        VALUES (
            'lote',
            v_previous_batch_id::text,
            'modificacion',
            p_requested_by,
            v_created_at,
            jsonb_build_object(
                'operation',
                'study_detached_for_resampling',
                'study_id',
                p_study_id,
                'resampling_id',
                v_resampling.id,
                'previous_batch_id',
                v_previous_batch_id,
                'new_batch_id',
                NULL,
                'previous_batch_state',
                v_batch.state,
                'new_batch_state',
                v_batch.state,
                'reason',
                p_reason
            )
        );

    END IF;

    RETURN to_jsonb(v_resampling);
END;
$function$;

REVOKE ALL ON FUNCTION public.register_study_resampling_atomic(
    integer,
    text,
    text,
    uuid
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.register_study_resampling_atomic(
    integer,
    text,
    text,
    uuid
) TO service_role;

COMMIT;

NOTIFY pgrst, 'reload schema';

BEGIN;

CREATE TABLE IF NOT EXISTS public.analysis_genes (
    analysis_id integer NOT NULL
        REFERENCES public.analyses(id)
        ON DELETE CASCADE,

    gene text NOT NULL,

    PRIMARY KEY (analysis_id, gene),

    CONSTRAINT analysis_genes_gene_check
        CHECK (btrim(gene) <> '')
);

CREATE TABLE IF NOT EXISTS public.reanalysis_requests (
    id integer GENERATED BY DEFAULT AS IDENTITY
        PRIMARY KEY,

    study_id integer NOT NULL
        REFERENCES public.studies(id),

    original_analysis_id integer NOT NULL
        REFERENCES public.analyses(id),

    requested_by uuid NOT NULL
        REFERENCES public.users(id),

    pathology_code text NOT NULL,

    pathology_name text NOT NULL,

    candidate_genes text[] NOT NULL,

    excluded_genes text[] NOT NULL
        DEFAULT ARRAY[]::text[],

    pending_genes text[] NOT NULL,

    status text NOT NULL
        DEFAULT 'PendingDefinition',

    requested_at timestamptz NOT NULL
        DEFAULT now(),

    CONSTRAINT reanalysis_pathology_code_check
        CHECK (btrim(pathology_code) <> ''),

    CONSTRAINT reanalysis_pathology_name_check
        CHECK (btrim(pathology_name) <> ''),

    CONSTRAINT reanalysis_pending_genes_check
        CHECK (cardinality(pending_genes) > 0),

    CONSTRAINT reanalysis_status_check
        CHECK (status = 'PendingDefinition')
);

CREATE INDEX IF NOT EXISTS reanalysis_requests_study_idx
ON public.reanalysis_requests(study_id);

CREATE UNIQUE INDEX IF NOT EXISTS
    reanalysis_one_pending_per_study
ON public.reanalysis_requests(study_id)
WHERE status = 'PendingDefinition';

ALTER TABLE public.analysis_genes
ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.reanalysis_requests
ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.analysis_genes
FROM PUBLIC, anon, authenticated;

REVOKE ALL ON TABLE public.reanalysis_requests
FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE
ON TABLE public.analysis_genes
TO service_role;

GRANT SELECT, INSERT, UPDATE, DELETE
ON TABLE public.reanalysis_requests
TO service_role;

GRANT USAGE, SELECT
ON SEQUENCE public.reanalysis_requests_id_seq
TO service_role;

COMMIT;

NOTIFY pgrst, 'reload schema';

BEGIN;

CREATE OR REPLACE FUNCTION
public.record_completed_analysis_genes()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
BEGIN
    IF OLD.finished_at IS NULL
       AND NEW.finished_at IS NOT NULL
       AND NEW.outcome IN (
           'Negativo',
           'ConVariantes'
       )
       AND NEW.result_pdf_path IS NOT NULL
    THEN

        INSERT INTO public.analysis_genes (
            analysis_id,
            gene
        )
        SELECT
            NEW.id,
            sg.gene
        FROM public.study_genes sg
        WHERE sg.study_id = NEW.study_id
        ON CONFLICT (analysis_id, gene)
        DO NOTHING;

    END IF;

    RETURN NEW;
END;
$function$;

DROP TRIGGER IF EXISTS
    record_completed_analysis_genes_trigger
ON public.analyses;

CREATE TRIGGER record_completed_analysis_genes_trigger
AFTER UPDATE OF finished_at
ON public.analyses
FOR EACH ROW
EXECUTE FUNCTION
    public.record_completed_analysis_genes();

REVOKE ALL ON FUNCTION
    public.record_completed_analysis_genes()
FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION
    public.record_completed_analysis_genes()
TO service_role;

COMMIT;

BEGIN;

CREATE OR REPLACE FUNCTION public.request_study_reanalysis(
    p_study_id integer,
    p_requested_by uuid,
    p_pathology_code text,
    p_pathology_name text,
    p_candidate_genes text[]
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_study public.studies%ROWTYPE;
    v_analysis public.analyses%ROWTYPE;
    v_request public.reanalysis_requests%ROWTYPE;
    v_candidate_genes text[];
    v_analyzed_genes text[];
    v_pending_genes text[];
    v_excluded_genes text[];
BEGIN
    IF p_requested_by IS NULL THEN
        RAISE EXCEPTION 'Invalid requesting physician';
    END IF;

    IF p_pathology_code IS NULL
       OR btrim(p_pathology_code) = ''
       OR p_pathology_name IS NULL
       OR btrim(p_pathology_name) = ''
    THEN
        RAISE EXCEPTION 'Invalid pathology';
    END IF;

    PERFORM pg_advisory_xact_lock(74001, 1);

    SELECT *
    INTO v_study
    FROM public.studies
    WHERE id = p_study_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Study not found';
    END IF;

    IF v_study.requested_by
       IS DISTINCT FROM p_requested_by
    THEN
        RAISE EXCEPTION 'Study not found';
    END IF;

    IF v_study.state <> 'ResultadoDisponible' THEN
        RAISE EXCEPTION 'Study result is not available';
    END IF;

    SELECT *
    INTO v_analysis
    FROM public.analyses
    WHERE study_id = p_study_id
      AND finished_at IS NOT NULL
      AND result_pdf_path IS NOT NULL
      AND outcome IN ('Negativo', 'ConVariantes')
    ORDER BY finished_at DESC, id DESC
    LIMIT 1;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Completed analysis not found';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.analyses
        WHERE study_id = p_study_id
          AND finished_at IS NULL
    ) THEN
        RAISE EXCEPTION 'Study has an open analysis';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.raw_data rd
        WHERE rd.study_id = p_study_id
          AND NOT EXISTS (
              SELECT 1
              FROM public.resamplings r
              WHERE r.study_id = p_study_id
                AND (
                    r.resolved_at IS NULL
                    OR r.created_at >= rd.created_at
                )
          )
    ) THEN
        RAISE EXCEPTION 'Current raw data not found';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.study_pathologies sp
        JOIN public.pathologies p
            ON p.id = sp.pathology_id
        WHERE sp.study_id = p_study_id
          AND upper(btrim(p.code)) =
              upper(btrim(p_pathology_code))
    ) THEN
        RAISE EXCEPTION 'Pathology already associated with study';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.reanalysis_requests
        WHERE study_id = p_study_id
          AND status = 'PendingDefinition'
    ) THEN
        RAISE EXCEPTION 'Study already has a pending reanalysis';
    END IF;

    SELECT ARRAY(
        SELECT DISTINCT upper(btrim(gene))
        FROM unnest(p_candidate_genes) AS gene
        WHERE gene IS NOT NULL
          AND btrim(gene) <> ''
        ORDER BY upper(btrim(gene))
    )
    INTO v_candidate_genes;

    IF cardinality(v_candidate_genes) = 0 THEN
        RAISE EXCEPTION 'Pathology does not have associated genes';
    END IF;

    SELECT ARRAY(
        SELECT DISTINCT upper(btrim(ag.gene))
        FROM public.analysis_genes ag
        JOIN public.analyses a
            ON a.id = ag.analysis_id
        WHERE a.study_id = p_study_id
          AND a.finished_at IS NOT NULL
          AND a.outcome IN (
              'Negativo',
              'ConVariantes'
          )
        ORDER BY upper(btrim(ag.gene))
    )
    INTO v_analyzed_genes;

    IF cardinality(v_analyzed_genes) = 0 THEN
        RAISE EXCEPTION 'Analyzed gene history not found';
    END IF;

    SELECT ARRAY(
        SELECT gene
        FROM unnest(v_candidate_genes) AS gene
        WHERE NOT (
            gene = ANY(v_analyzed_genes)
        )
        ORDER BY gene
    )
    INTO v_pending_genes;

    SELECT ARRAY(
        SELECT gene
        FROM unnest(v_candidate_genes) AS gene
        WHERE gene = ANY(v_analyzed_genes)
        ORDER BY gene
    )
    INTO v_excluded_genes;

    IF cardinality(v_pending_genes) = 0 THEN
        RAISE EXCEPTION 'No new genes to analyze';
    END IF;

    INSERT INTO public.reanalysis_requests (
        study_id,
        original_analysis_id,
        requested_by,
        pathology_code,
        pathology_name,
        candidate_genes,
        excluded_genes,
        pending_genes,
        status
    )
    VALUES (
        p_study_id,
        v_analysis.id,
        p_requested_by,
        upper(btrim(p_pathology_code)),
        btrim(p_pathology_name),
        v_candidate_genes,
        v_excluded_genes,
        v_pending_genes,
        'PendingDefinition'
    )
    RETURNING *
    INTO v_request;

    RETURN to_jsonb(v_request);
END;
$function$;

REVOKE ALL ON FUNCTION public.request_study_reanalysis(
    integer,
    uuid,
    text,
    text,
    text[]
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.request_study_reanalysis(
    integer,
    uuid,
    text,
    text,
    text[]
) TO service_role;

COMMIT;

NOTIFY pgrst, 'reload schema';

BEGIN;

CREATE OR REPLACE FUNCTION public.begin_batch_authorization(
    p_batch_id integer
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_batch public.batches%ROWTYPE;
BEGIN
    SELECT *
    INTO v_batch
    FROM public.batches
    WHERE id = p_batch_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Batch not found';
    END IF;

    IF v_batch.state <> 'Cerrado' THEN
        RAISE EXCEPTION 'Batch must be closed';
    END IF;

    IF v_batch.authorized_at IS NOT NULL
       OR v_batch.permit_pdf_path IS NOT NULL THEN
        RAISE EXCEPTION 'Batch already authorized';
    END IF;

    IF v_batch.authorization_started_at IS NOT NULL
       AND v_batch.authorization_started_at
           > clock_timestamp() - interval '120 seconds' THEN
        RAISE EXCEPTION 'Batch authorization already started';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.studies
        WHERE batch_id = p_batch_id
    ) THEN
        RAISE EXCEPTION 'Batch has no studies';
    END IF;

    UPDATE public.batches
    SET
        authorization_started_at = clock_timestamp(),
        authorization_error = NULL
    WHERE id = p_batch_id
    RETURNING *
    INTO v_batch;

    RETURN to_jsonb(v_batch);
END;
$function$;


CREATE OR REPLACE FUNCTION public.authorize_batch_atomic(
    p_batch_id integer,
    p_started_at timestamp with time zone,
    p_csv_path text,
    p_permit_pdf_path text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_batch public.batches%ROWTYPE;
    v_attempt_id text;
    v_document_prefix text;
BEGIN
    SELECT *
    INTO v_batch
    FROM public.batches
    WHERE id = p_batch_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Batch not found';
    END IF;

    IF v_batch.state <> 'Cerrado' THEN
        RAISE EXCEPTION 'Batch must be closed';
    END IF;

    IF v_batch.authorized_at IS NOT NULL
       OR v_batch.permit_pdf_path IS NOT NULL THEN
        RAISE EXCEPTION 'Batch already authorized';
    END IF;

    IF p_started_at IS NULL
       OR v_batch.authorization_started_at
          IS DISTINCT FROM p_started_at THEN
        RAISE EXCEPTION 'Invalid authorization reservation';
    END IF;

    IF p_started_at
       <= clock_timestamp() - interval '120 seconds' THEN
        RAISE EXCEPTION 'Batch authorization reservation expired';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.studies
        WHERE batch_id = p_batch_id
    ) THEN
        RAISE EXCEPTION 'Batch has no studies';
    END IF;

    v_attempt_id := to_char(
        p_started_at AT TIME ZONE 'UTC',
        'YYYYMMDD"T"HH24MISSUS"Z"'
    );

    v_document_prefix := format(
        'batches/%s/attempts/%s',
        p_batch_id,
        v_attempt_id
    );

    IF p_csv_path IS NULL
       OR p_csv_path <>
          v_document_prefix || '/patients.csv' THEN
        RAISE EXCEPTION 'Invalid CSV path';
    END IF;

    IF p_permit_pdf_path IS NULL
       OR p_permit_pdf_path <>
          v_document_prefix || '/permit.pdf' THEN
        RAISE EXCEPTION 'Invalid permit PDF path';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM storage.objects
        WHERE bucket_id = 'logistics-documents'
          AND name = p_csv_path
    ) THEN
        RAISE EXCEPTION 'CSV file not found';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM storage.objects
        WHERE bucket_id = 'logistics-documents'
          AND name = p_permit_pdf_path
    ) THEN
        RAISE EXCEPTION 'Permit PDF file not found';
    END IF;

    UPDATE public.batches
    SET
        state = 'Autorizado',
        csv_path = p_csv_path,
        permit_pdf_path = p_permit_pdf_path,
        authorized_at = clock_timestamp(),
        authorization_started_at = NULL,
        authorization_error = NULL
    WHERE id = p_batch_id
    RETURNING *
    INTO v_batch;

    RETURN to_jsonb(v_batch);
END;
$function$;


CREATE OR REPLACE FUNCTION public.fail_batch_authorization(
    p_batch_id integer,
    p_started_at timestamp with time zone,
    p_error text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_batch public.batches%ROWTYPE;
BEGIN
    UPDATE public.batches
    SET
        authorization_started_at = NULL,
        authorization_error = p_error
    WHERE id = p_batch_id
      AND state = 'Cerrado'
      AND authorized_at IS NULL
      AND authorization_started_at = p_started_at
    RETURNING *
    INTO v_batch;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Batch authorization reservation not found';
    END IF;

    RETURN to_jsonb(v_batch);
END;
$function$;


REVOKE ALL ON FUNCTION public.begin_batch_authorization(
    integer
) FROM PUBLIC, anon, authenticated;

REVOKE ALL ON FUNCTION public.authorize_batch_atomic(
    integer,
    timestamp with time zone,
    text,
    text
) FROM PUBLIC, anon, authenticated;

REVOKE ALL ON FUNCTION public.fail_batch_authorization(
    integer,
    timestamp with time zone,
    text
) FROM PUBLIC, anon, authenticated;


GRANT EXECUTE ON FUNCTION public.begin_batch_authorization(
    integer
) TO service_role;

GRANT EXECUTE ON FUNCTION public.authorize_batch_atomic(
    integer,
    timestamp with time zone,
    text,
    text
) TO service_role;

GRANT EXECUTE ON FUNCTION public.fail_batch_authorization(
    integer,
    timestamp with time zone,
    text
) TO service_role;

COMMIT;

BEGIN;

CREATE OR REPLACE FUNCTION public.register_notification_delivery_atomic(
    p_user_id uuid,
    p_study_id integer,
    p_message text,
    p_idempotency_key text,
    p_recipient_email text,
    p_subject text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $function$
DECLARE
    v_notification public.notifications%ROWTYPE;
    v_delivery public.notification_deliveries%ROWTYPE;
BEGIN
    -- Validate required parameters.
    IF p_user_id IS NULL
       OR p_message IS NULL
       OR btrim(p_message) = ''
       OR p_idempotency_key IS NULL
       OR btrim(p_idempotency_key) = ''
       OR char_length(p_idempotency_key) > 200
       OR p_recipient_email IS NULL
       OR btrim(p_recipient_email) = ''
       OR char_length(p_recipient_email) > 320
       OR p_subject IS NULL
       OR btrim(p_subject) = ''
       OR char_length(p_subject) > 200 THEN
        RAISE EXCEPTION 'Invalid notification parameters';
    END IF;

    -- Serialize concurrent requests for the same event.
    PERFORM pg_advisory_xact_lock(
        74002,
        hashtext(p_idempotency_key)
    );

    -- Retrieve an existing delivery without changing its status.
    SELECT *
    INTO v_delivery
    FROM public.notification_deliveries
    WHERE idempotency_key = p_idempotency_key
    FOR UPDATE;

    IF FOUND THEN
        -- Reject incompatible delivery data.
        IF v_delivery.recipient_email IS DISTINCT FROM p_recipient_email
           OR v_delivery.subject IS DISTINCT FROM p_subject THEN
            RAISE EXCEPTION 'Notification idempotency conflict';
        END IF;

        -- Preserve notifications deleted by their recipients.
        IF v_delivery.notification_id IS NULL THEN
            RETURN jsonb_build_object(
                'created', false,
                'notification', NULL,
                'delivery', to_jsonb(v_delivery)
            );
        END IF;

        SELECT *
        INTO v_notification
        FROM public.notifications
        WHERE id = v_delivery.notification_id
        FOR SHARE;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Associated notification not found';
        END IF;

        -- Verify that the existing notification matches the event.
        IF v_notification.user_id IS DISTINCT FROM p_user_id
           OR v_notification.study_id IS DISTINCT FROM p_study_id
           OR v_notification.message IS DISTINCT FROM p_message THEN
            RAISE EXCEPTION 'Notification idempotency conflict';
        END IF;

        RETURN jsonb_build_object(
            'created', false,
            'notification', to_jsonb(v_notification),
            'delivery', to_jsonb(v_delivery)
        );
    END IF;

    -- Create the internal notification.
    INSERT INTO public.notifications (
        user_id,
        study_id,
        message
    )
    VALUES (
        p_user_id,
        p_study_id,
        p_message
    )
    RETURNING *
    INTO v_notification;

    -- Register the associated external delivery.
    INSERT INTO public.notification_deliveries (
        notification_id,
        idempotency_key,
        recipient_email,
        subject
    )
    VALUES (
        v_notification.id,
        p_idempotency_key,
        p_recipient_email,
        p_subject
    )
    RETURNING *
    INTO v_delivery;

    RETURN jsonb_build_object(
        'created', true,
        'notification', to_jsonb(v_notification),
        'delivery', to_jsonb(v_delivery)
    );
END;
$function$;

REVOKE ALL ON FUNCTION
    public.register_notification_delivery_atomic(
        uuid,
        integer,
        text,
        text,
        text,
        text
    )
FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION
    public.register_notification_delivery_atomic(
        uuid,
        integer,
        text,
        text,
        text,
        text
    )
TO service_role;

NOTIFY pgrst, 'reload schema';

COMMIT;