-- PostgreSQL schema for Home Appliance Repair Voice AI Agent
-- Enforces referential integrity and prevents double-booking a technician slot.

CREATE TABLE IF NOT EXISTS customers (
    customer_id      SERIAL PRIMARY KEY,
    full_name        VARCHAR(120) NOT NULL,
    phone_number     VARCHAR(20) NOT NULL UNIQUE,
    preferred_lang   VARCHAR(10) NOT NULL DEFAULT 'en' CHECK (preferred_lang IN ('en', 'hi', 'hinglish')),
    address_landmark TEXT,
    do_not_call      BOOLEAN NOT NULL DEFAULT FALSE,
    dnd_reason       TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS technicians (
    technician_id    SERIAL PRIMARY KEY,
    full_name        VARCHAR(120) NOT NULL,
    phone_number     VARCHAR(20) NOT NULL UNIQUE,
    skills           TEXT[] NOT NULL,
    max_daily_visits INT NOT NULL DEFAULT 4 CHECK (max_daily_visits > 0),
    active           BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS visits (
    visit_id         SERIAL PRIMARY KEY,
    customer_id      INT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    visit_date       DATE NOT NULL,
    requested_slot   VARCHAR(20) NOT NULL CHECK (requested_slot IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    appliance_type   VARCHAR(80) NOT NULL,
    problem_summary  TEXT,
    address_landmark TEXT,
    status           VARCHAR(30) NOT NULL DEFAULT 'pending_confirmation'
                     CHECK (status IN (
                         'pending_confirmation',
                         'confirmed',
                         'cancelled',
                         'reschedule_requested',
                         'needs_human_review',
                         'urgent_escalation',
                         'dnd_blocked',
                         'completed'
                     )),
    urgency          VARCHAR(20) NOT NULL DEFAULT 'normal' CHECK (urgency IN ('normal', 'high', 'critical')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS waiting_list (
    waitlist_id      SERIAL PRIMARY KEY,
    customer_id      INT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    visit_date       DATE NOT NULL,
    preferred_slot   VARCHAR(20) NOT NULL CHECK (preferred_slot IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    appliance_type   VARCHAR(80) NOT NULL,
    problem_summary  TEXT,
    address_landmark TEXT,
    priority         INT NOT NULL DEFAULT 1,
    status           VARCHAR(20) NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'assigned', 'expired', 'cancelled')),
    assigned_visit_id INT REFERENCES visits(visit_id),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS call_responses (
    response_id      SERIAL PRIMARY KEY,
    visit_id         INT REFERENCES visits(visit_id) ON DELETE SET NULL,
    customer_id      INT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    attempt_number   INT NOT NULL DEFAULT 1,
    raw_dtmf         VARCHAR(10),
    call_outcome     VARCHAR(30) NOT NULL CHECK (call_outcome IN (
                         'confirmed',
                         'cancelled',
                         'cancelled_after_confirm',
                         'reschedule',
                         'wrong_key',
                         'no_answer',
                         'do_not_call',
                         'urgent_safety',
                         'needs_human'
                     )),
    bot_reply        TEXT NOT NULL,
    customer_reply   TEXT,
    mongo_log_id     VARCHAR(64),
    called_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS final_schedule (
    schedule_id      SERIAL PRIMARY KEY,
    visit_id         INT NOT NULL UNIQUE REFERENCES visits(visit_id) ON DELETE CASCADE,
    technician_id    INT NOT NULL REFERENCES technicians(technician_id) ON DELETE RESTRICT,
    customer_id      INT NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    visit_date       DATE NOT NULL,
    slot_start       TIME NOT NULL,
    slot_end         TIME NOT NULL,
    slot_label       VARCHAR(20) NOT NULL CHECK (slot_label IN ('09:00-11:00', '11:00-13:00', '14:00-16:00', '16:00-18:00')),
    source_type      VARCHAR(20) NOT NULL DEFAULT 'booked' CHECK (source_type IN ('booked', 'rescheduled', 'waitlist_backfill')),
    decision_reason  TEXT NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- HARD DOUBLE-BOOKING GUARD: same technician cannot be booked twice in the same date + start slot
    CONSTRAINT uq_technician_date_slot UNIQUE (technician_id, visit_date, slot_start),
    CONSTRAINT chk_slot_order CHECK (slot_end > slot_start)
);

CREATE INDEX IF NOT EXISTS idx_visits_date_status ON visits(visit_date, status);
CREATE INDEX IF NOT EXISTS idx_waitlist_date_status ON waiting_list(visit_date, status, priority);
CREATE INDEX IF NOT EXISTS idx_call_responses_visit ON call_responses(visit_id, called_at DESC);
CREATE INDEX IF NOT EXISTS idx_final_schedule_tech_date ON final_schedule(technician_id, visit_date, slot_start);
