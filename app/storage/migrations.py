# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Migraciones y esquema aditivo SQLite WAL para Proyecto Lexai Ultimate (17 tablas)."""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS context_kv (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    source_node TEXT NOT NULL DEFAULT 'local',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_context_kv_scope
    ON context_kv(visibility_scope);

CREATE TABLE IF NOT EXISTS job_locks (
    job_name TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    expires_at_epoch REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS job_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_name TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    duration_ms REAL NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'error', 'skipped')),
    items_processed INTEGER NOT NULL DEFAULT 0,
    error_code TEXT
);

CREATE INDEX IF NOT EXISTS idx_job_runs_name_started
    ON job_runs(job_name, started_at DESC);

CREATE TABLE IF NOT EXISTS request_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    route TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_request_metrics_recorded
    ON request_metrics(recorded_at DESC);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    idem_key TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    response_json TEXT NOT NULL,
    expires_at_epoch REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks_work (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('hogar', 'trabajo', 'amistades', 'conocidos', 'otros')),
    event_type TEXT NOT NULL CHECK (event_type IN ('especial', 'canonico', 'cotidiano')),
    difficulty TEXT NOT NULL CHECK (difficulty IN ('facil', 'dificil', 'complicado', 'incompleto')),
    duration_min INTEGER NOT NULL DEFAULT 0 CHECK (duration_min >= 0),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'done', 'cancelled')),
    is_incident INTEGER NOT NULL DEFAULT 0,
    incident_notes TEXT,
    execution_correct INTEGER,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    source_node TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_work_status_created
    ON tasks_work(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_work_scope
    ON tasks_work(visibility_scope);

CREATE TABLE IF NOT EXISTS daily_checks (
    id TEXT PRIMARY KEY,
    check_type TEXT NOT NULL CHECK (check_type IN ('morning', 'periodic', 'unavailability', 'idle_window')),
    energy_level INTEGER CHECK (energy_level IS NULL OR (energy_level >= 1 AND energy_level <= 10)),
    unavailable_min INTEGER NOT NULL DEFAULT 0 CHECK (unavailable_min >= 0),
    idle_min INTEGER NOT NULL DEFAULT 0 CHECK (idle_min >= 0),
    notes TEXT,
    suggested_action TEXT,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    source_node TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_daily_checks_type_created
    ON daily_checks(check_type, created_at DESC);

CREATE TABLE IF NOT EXISTS finance_entries (
    id TEXT PRIMARY KEY,
    account_type TEXT NOT NULL CHECK (account_type IN ('banco', 'binance', 'efectivo')),
    account_name TEXT NOT NULL,
    currency TEXT NOT NULL CHECK (currency IN ('VES', 'COP', 'USD', 'USDT')),
    entry_type TEXT NOT NULL CHECK (entry_type IN ('income', 'expense', 'transfer', 'balance_snapshot')),
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
    tax_iva_cents INTEGER NOT NULL DEFAULT 0 CHECK (tax_iva_cents >= 0),
    status TEXT NOT NULL DEFAULT 'disponible' CHECK (status IN ('disponible', 'comprometido')),
    description TEXT NOT NULL,
    payer TEXT,
    is_unnecessary INTEGER NOT NULL DEFAULT 0,
    bills_breakdown_json TEXT,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    source_node TEXT NOT NULL DEFAULT 'local',
    occurred_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_finance_entries_currency_occurred
    ON finance_entries(currency, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_finance_entries_status
    ON finance_entries(status);

CREATE TABLE IF NOT EXISTS debts_favors (
    id TEXT PRIMARY KEY,
    counterparty TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('por_cobrar', 'por_pagar', 'favor_pedido', 'favor_recibido')),
    amount_cents INTEGER NOT NULL DEFAULT 0 CHECK (amount_cents >= 0),
    currency TEXT CHECK (currency IS NULL OR currency IN ('VES', 'COP', 'USD', 'USDT')),
    time_min INTEGER NOT NULL DEFAULT 0 CHECK (time_min >= 0),
    effort_score INTEGER NOT NULL DEFAULT 1 CHECK (effort_score >= 1 AND effort_score <= 10),
    energy_score INTEGER NOT NULL DEFAULT 1 CHECK (energy_score >= 1 AND energy_score <= 10),
    description TEXT NOT NULL,
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'settled', 'cancelled')),
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    source_node TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_debts_favors_counterparty
    ON debts_favors(counterparty, status);

CREATE TABLE IF NOT EXISTS mobility_trips (
    id TEXT PRIMARY KEY,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    transport_mode TEXT NOT NULL CHECK (transport_mode IN ('moto', 'caminata', 'taxi', 'buseta')),
    eta_min INTEGER NOT NULL CHECK (eta_min > 0),
    departure_at TEXT NOT NULL,
    arrival_eta_at TEXT NOT NULL,
    delay_margin_min INTEGER NOT NULL DEFAULT 0,
    conflict_detected INTEGER NOT NULL DEFAULT 0,
    notice_message TEXT,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    source_node TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mobility_trips_departure
    ON mobility_trips(departure_at DESC);

CREATE TABLE IF NOT EXISTS decision_logs (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    recommended_action TEXT NOT NULL,
    liquidity_guard TEXT NOT NULL,
    context_snapshot_json TEXT NOT NULL,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    relation_type TEXT NOT NULL CHECK (relation_type IN (
        'esposa', 'hijo', 'madre', 'padre', 'familia',
        'amigo_cercano', 'amigo_lejano', 'conocido', 'vecino', 'comunidad'
    )),
    relevance_weight INTEGER NOT NULL DEFAULT 5 CHECK (relevance_weight >= 1 AND relevance_weight <= 10),
    trust_score INTEGER NOT NULL DEFAULT 50 CHECK (trust_score >= 0 AND trust_score <= 100),
    discretion_score INTEGER NOT NULL DEFAULT 50 CHECK (discretion_score >= 0 AND discretion_score <= 100),
    traits_json TEXT NOT NULL DEFAULT '{}',
    positive_count INTEGER NOT NULL DEFAULT 0,
    negative_count INTEGER NOT NULL DEFAULT 0,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_contacts_relation
    ON contacts(relation_type, relevance_weight DESC);

CREATE TABLE IF NOT EXISTS contact_edges (
    id TEXT PRIMARY KEY,
    source_contact_id TEXT NOT NULL,
    target_contact_id TEXT NOT NULL,
    edge_relation TEXT NOT NULL,
    sentiment TEXT NOT NULL CHECK (sentiment IN ('positive', 'neutral', 'tense', 'conflict')),
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (source_contact_id) REFERENCES contacts(id) ON DELETE CASCADE,
    FOREIGN KEY (target_contact_id) REFERENCES contacts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS third_party_context (
    id TEXT PRIMARY KEY,
    contact_id TEXT NOT NULL,
    context_type TEXT NOT NULL CHECK (context_type IN ('work_schedule', 'financial', 'seasonal', 'emotional', 'circumstantial')),
    summary TEXT NOT NULL,
    impact_horizon TEXT NOT NULL CHECK (impact_horizon IN ('corto', 'largo')),
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    created_at TEXT NOT NULL,
    FOREIGN KEY (contact_id) REFERENCES contacts(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_third_party_ctx_contact
    ON third_party_context(contact_id, created_at DESC);

CREATE TABLE IF NOT EXISTS conflicts (
    id TEXT PRIMARY KEY,
    counterparty TEXT NOT NULL,
    circle_scope TEXT NOT NULL,
    summary TEXT NOT NULL,
    legitimacy TEXT NOT NULL DEFAULT 'pendiente' CHECK (legitimacy IN ('legitimo', 'ambiguo', 'manipulacion', 'pendiente')),
    escalation_level TEXT NOT NULL DEFAULT 'mediacion' CHECK (escalation_level IN ('mediacion', 'firmeza', 'legal')),
    leak_risk_notes TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved', 'escalated')),
    source_node TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_conflicts_scope_status
    ON conflicts(circle_scope, status);

CREATE TABLE IF NOT EXISTS somatic_logs (
    id TEXT PRIMARY KEY,
    hydration_level INTEGER NOT NULL CHECK (hydration_level >= 1 AND hydration_level <= 10),
    hunger_level INTEGER NOT NULL CHECK (hunger_level >= 1 AND hunger_level <= 10),
    fatigue_level INTEGER NOT NULL CHECK (fatigue_level >= 1 AND fatigue_level <= 10),
    pain_level INTEGER NOT NULL DEFAULT 0 CHECK (pain_level >= 0 AND pain_level <= 10),
    injury_notes TEXT,
    mood TEXT NOT NULL,
    partner_tension INTEGER NOT NULL DEFAULT 0 CHECK (partner_tension >= 0 AND partner_tension <= 10),
    subtle_signals TEXT,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    source_node TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_somatic_logs_created
    ON somatic_logs(created_at DESC);

CREATE TABLE IF NOT EXISTS metacognition_entries (
    id TEXT PRIMARY KEY,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('reflection', 'intuition', 'core_value', 'negative_space', 'weekly_calibration')),
    mood_context TEXT,
    content TEXT NOT NULL,
    week_key TEXT,
    visibility_scope TEXT NOT NULL DEFAULT 'private',
    source_node TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_metacognition_type_week
    ON metacognition_entries(entry_type, week_key);
"""
