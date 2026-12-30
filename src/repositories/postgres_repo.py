"""Relational schedule repository supporting PostgreSQL (primary) and SQLite mirror (offline demo).

Both backends enforce the identical hard constraint:
    UNIQUE (technician_id, visit_date, slot_start)
so the same technician slot can NEVER be double-booked.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any, Optional

from src.config import SLOT_TIMES, load_settings

logger = logging.getLogger(__name__)

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name        TEXT NOT NULL,
    phone_number     TEXT NOT NULL UNIQUE,
    preferred_lang   TEXT NOT NULL DEFAULT 'en',
    address_landmark TEXT,
    do_not_call      INTEGER NOT NULL DEFAULT 0,
    dnd_reason       TEXT,
    created_at       TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS technicians (
    technician_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name        TEXT NOT NULL,
    phone_number     TEXT NOT NULL UNIQUE,
    skills           TEXT NOT NULL,
    max_daily_visits INTEGER NOT NULL DEFAULT 4,
    active           INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS visits (
    visit_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id      INTEGER NOT NULL REFERENCES customers(customer_id),
    visit_date       TEXT NOT NULL,
    requested_slot   TEXT NOT NULL,
    appliance_type   TEXT NOT NULL,
    problem_summary  TEXT,
    address_landmark TEXT,
    status           TEXT NOT NULL DEFAULT 'pending_confirmation',
    urgency          TEXT NOT NULL DEFAULT 'normal',
    created_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at       TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS waiting_list (
    waitlist_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id       INTEGER NOT NULL REFERENCES customers(customer_id),
    visit_date        TEXT NOT NULL,
    preferred_slot    TEXT NOT NULL,
    appliance_type    TEXT NOT NULL,
    problem_summary   TEXT,
    address_landmark  TEXT,
    priority          INTEGER NOT NULL DEFAULT 1,
    status            TEXT NOT NULL DEFAULT 'waiting',
    assigned_visit_id INTEGER REFERENCES visits(visit_id),
    created_at        TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS call_responses (
    response_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    visit_id       INTEGER REFERENCES visits(visit_id),
    customer_id    INTEGER NOT NULL REFERENCES customers(customer_id),
    attempt_number INTEGER NOT NULL DEFAULT 1,
    raw_dtmf       TEXT,
    call_outcome   TEXT NOT NULL,
    bot_reply      TEXT NOT NULL,
    customer_reply TEXT,
    mongo_log_id   TEXT,
    called_at      TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS final_schedule (
    schedule_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    visit_id        INTEGER NOT NULL UNIQUE REFERENCES visits(visit_id),
    technician_id   INTEGER NOT NULL REFERENCES technicians(technician_id),
    customer_id     INTEGER NOT NULL REFERENCES customers(customer_id),
    visit_date      TEXT NOT NULL,
    slot_start      TEXT NOT NULL,
    slot_end        TEXT NOT NULL,
    slot_label      TEXT NOT NULL,
    source_type     TEXT NOT NULL DEFAULT 'booked',
    decision_reason TEXT NOT NULL,
    created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (technician_id, visit_date, slot_start)
);
"""


class ScheduleRepository:
    """Stores structured entities and guarantees zero technician double-booking."""

    def __init__(self, db_path: Optional[Path] = None, force_local: bool = False):
        cfg = load_settings()
        self.backend = "sqlite"
        self.conn: Any = None
        self.db_path = db_path or (cfg.output_dir / "repair_agent_local.db")

        if not force_local and not cfg.use_local_db:
            try:
                import psycopg

                pg_conn = psycopg.connect(cfg.postgres_url, autocommit=False)
                self.conn = pg_conn
                self.backend = "postgres"
                logger.info("Connected to PostgreSQL at %s", cfg.postgres_url)
            except Exception as exc:
                logger.info("PostgreSQL unavailable (%s); using local SQLite mirror at %s", exc, self.db_path)

        if self.backend == "sqlite":
            if str(self.db_path) != ":memory:":
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(self.db_path))
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys = ON;")
            self.conn.executescript(SQLITE_SCHEMA)
            self.conn.commit()

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()

    def reset_and_seed(self, scenario: dict[str, Any]) -> None:
        """Reset all tables and seed the 3 technicians, 10 visits, and 4 waitlist customers."""
        cur = self.conn.cursor()
        if self.backend == "postgres":
            schema_sql = (Path(__file__).resolve().parent.parent.parent / "db" / "postgres" / "schema.sql").read_text(encoding="utf-8")
            cur.execute(schema_sql)
            cur.execute(
                "TRUNCATE TABLE final_schedule, call_responses, waiting_list, visits, customers, technicians RESTART IDENTITY CASCADE;"
            )
            for tech in scenario["technicians"]:
                cur.execute(
                    """
                    INSERT INTO technicians (full_name, phone_number, skills, max_daily_visits)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (tech["full_name"], tech["phone_number"], tech["skills"], tech["max_daily_visits"]),
                )
            for visit in scenario["booked_visits"]:
                cur.execute(
                    """
                    INSERT INTO customers (full_name, phone_number, preferred_lang, address_landmark)
                    VALUES (%s, %s, %s, %s)
                    RETURNING customer_id
                    """,
                    (visit["customer_name"], visit["phone_number"], visit["preferred_lang"], visit["default_landmark"]),
                )
                cid = cur.fetchone()[0]
                cur.execute(
                    """
                    INSERT INTO visits (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark, status)
                    VALUES (%s, %s, %s, %s, %s, %s, 'pending_confirmation')
                    """,
                    (cid, scenario["service_date"], visit["requested_slot"], visit["appliance_type"], visit["default_problem"], visit["default_landmark"]),
                )
            for wl in scenario["waiting_list"]:
                cur.execute(
                    """
                    INSERT INTO customers (full_name, phone_number, preferred_lang, address_landmark)
                    VALUES (%s, %s, %s, %s)
                    RETURNING customer_id
                    """,
                    (wl["customer_name"], wl["phone_number"], wl["preferred_lang"], wl["address_landmark"]),
                )
                cid = cur.fetchone()[0]
                cur.execute(
                    """
                    INSERT INTO waiting_list (customer_id, visit_date, preferred_slot, appliance_type, problem_summary, address_landmark, priority)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (cid, scenario["service_date"], wl["preferred_slot"], wl["appliance_type"], wl["problem_summary"], wl["address_landmark"], wl["priority"]),
                )
        else:
            for tbl in ("final_schedule", "call_responses", "waiting_list", "visits", "customers", "technicians"):
                cur.execute(f"DELETE FROM {tbl};")
            cur.execute("DELETE FROM sqlite_sequence;")
            for tech in scenario["technicians"]:
                cur.execute(
                    """
                    INSERT INTO technicians (full_name, phone_number, skills, max_daily_visits)
                    VALUES (?, ?, ?, ?)
                    """,
                    (tech["full_name"], tech["phone_number"], json.dumps(tech["skills"]), tech["max_daily_visits"]),
                )
            for visit in scenario["booked_visits"]:
                cur.execute(
                    """
                    INSERT INTO customers (full_name, phone_number, preferred_lang, address_landmark)
                    VALUES (?, ?, ?, ?)
                    """,
                    (visit["customer_name"], visit["phone_number"], visit["preferred_lang"], visit["default_landmark"]),
                )
                cid = cur.lastrowid
                cur.execute(
                    """
                    INSERT INTO visits (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark, status)
                    VALUES (?, ?, ?, ?, ?, ?, 'pending_confirmation')
                    """,
                    (cid, scenario["service_date"], visit["requested_slot"], visit["appliance_type"], visit["default_problem"], visit["default_landmark"]),
                )
            for wl in scenario["waiting_list"]:
                cur.execute(
                    """
                    INSERT INTO customers (full_name, phone_number, preferred_lang, address_landmark)
                    VALUES (?, ?, ?, ?)
                    """,
                    (wl["customer_name"], wl["phone_number"], wl["preferred_lang"], wl["address_landmark"]),
                )
                cid = cur.lastrowid
                cur.execute(
                    """
                    INSERT INTO waiting_list (customer_id, visit_date, preferred_slot, appliance_type, problem_summary, address_landmark, priority)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cid, scenario["service_date"], wl["preferred_slot"], wl["appliance_type"], wl["problem_summary"], wl["address_landmark"], wl["priority"]),
                )
        self.conn.commit()

    def ensure_customer_and_visit(
        self,
        customer_name: str,
        phone_number: str,
        preferred_lang: str,
        visit_date: str,
        requested_slot: str,
        appliance_type: str,
        problem_summary: Optional[str] = None,
        address_landmark: Optional[str] = None,
    ) -> tuple[int, int]:
        """Insert or fetch a customer and create a visit (used by standalone test cases)."""
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        cur.execute(f"SELECT customer_id FROM customers WHERE phone_number = {p}", (phone_number,))
        row = cur.fetchone()
        if row:
            customer_id = row[0]
        elif self.backend == "postgres":
            cur.execute(
                "INSERT INTO customers (full_name, phone_number, preferred_lang, address_landmark) VALUES (%s, %s, %s, %s) RETURNING customer_id",
                (customer_name, phone_number, preferred_lang, address_landmark),
            )
            customer_id = cur.fetchone()[0]
        else:
            cur.execute(
                "INSERT INTO customers (full_name, phone_number, preferred_lang, address_landmark) VALUES (?, ?, ?, ?)",
                (customer_name, phone_number, preferred_lang, address_landmark),
            )
            customer_id = cur.lastrowid

        if self.backend == "postgres":
            cur.execute(
                """
                INSERT INTO visits (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'pending_confirmation')
                RETURNING visit_id
                """,
                (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark),
            )
            visit_id = cur.fetchone()[0]
        else:
            cur.execute(
                """
                INSERT INTO visits (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark, status)
                VALUES (?, ?, ?, ?, ?, ?, 'pending_confirmation')
                """,
                (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark),
            )
            visit_id = cur.lastrowid
        self.conn.commit()
        return int(customer_id), int(visit_id)

    def is_customer_dnd(self, customer_id: int) -> bool:
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        cur.execute(f"SELECT do_not_call FROM customers WHERE customer_id = {p}", (customer_id,))
        row = cur.fetchone()
        return bool(row[0]) if row else False

    def mark_do_not_call(self, customer_id: int, reason: str) -> None:
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        val = True if self.backend == "postgres" else 1
        cur.execute(
            f"UPDATE customers SET do_not_call = {p}, dnd_reason = {p} WHERE customer_id = {p}",
            (val, reason, customer_id),
        )
        self.conn.commit()

    def update_visit_status(
        self,
        visit_id: int,
        status: str,
        urgency: str = "normal",
        problem_summary: Optional[str] = None,
        address_landmark: Optional[str] = None,
    ) -> None:
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        cur.execute(
            f"""
            UPDATE visits
            SET status = {p},
                urgency = {p},
                problem_summary = COALESCE({p}, problem_summary),
                address_landmark = COALESCE({p}, address_landmark),
                updated_at = CURRENT_TIMESTAMP
            WHERE visit_id = {p}
            """,
            (status, urgency, problem_summary, address_landmark, visit_id),
        )
        self.conn.commit()

    def save_call_response(
        self,
        visit_id: Optional[int],
        customer_id: int,
        attempt_number: int,
        raw_dtmf: Optional[str],
        call_outcome: str,
        bot_reply: str,
        customer_reply: Optional[str] = None,
        mongo_log_id: Optional[str] = None,
    ) -> None:
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        cur.execute(
            f"""
            INSERT INTO call_responses
                (visit_id, customer_id, attempt_number, raw_dtmf, call_outcome, bot_reply, customer_reply, mongo_log_id)
            VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
            """,
            (visit_id, customer_id, attempt_number, raw_dtmf, call_outcome, bot_reply, customer_reply, mongo_log_id),
        )
        self.conn.commit()

    def find_available_technician(
        self, visit_date: str, slot_label: str, appliance_type: str
    ) -> Optional[dict[str, Any]]:
        """Find a free technician for date+slot preferring matching appliance skill."""
        slot_start = SLOT_TIMES[slot_label][0]
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        active_val = True if self.backend == "postgres" else 1

        cur.execute(
            f"""
            SELECT t.technician_id, t.full_name, t.skills, t.max_daily_visits,
                   (SELECT COUNT(*) FROM final_schedule fs2
                    WHERE fs2.technician_id = t.technician_id AND fs2.visit_date = {p}) AS booked_today
            FROM technicians t
            WHERE t.active = {p}
              AND NOT EXISTS (
                  SELECT 1 FROM final_schedule fs
                  WHERE fs.technician_id = t.technician_id
                    AND fs.visit_date = {p}
                    AND fs.slot_start = {p}
              )
            ORDER BY booked_today ASC, t.technician_id ASC
            """,
            (visit_date, active_val, visit_date, slot_start),
        )
        rows = cur.fetchall()
        candidates: list[dict[str, Any]] = []
        for row in rows:
            skills_raw = row[2]
            skills = skills_raw if isinstance(skills_raw, list) else json.loads(skills_raw)
            booked_today = int(row[4])
            if booked_today >= int(row[3]):
                continue
            candidates.append(
                {
                    "technician_id": int(row[0]),
                    "full_name": row[1],
                    "skills": skills,
                    "booked_today": booked_today,
                    "skill_match": appliance_type.lower() in [s.lower() for s in skills],
                }
            )
        if not candidates:
            return None
        # Prefer exact appliance skill match, then fewest jobs assigned today
        candidates.sort(key=lambda c: (not c["skill_match"], c["booked_today"], c["technician_id"]))
        return candidates[0]

    def book_technician_slot(
        self,
        visit_id: int,
        technician_id: int,
        customer_id: int,
        visit_date: str,
        slot_label: str,
        source_type: str,
        decision_reason: str,
    ) -> bool:
        """Atomically book a slot; returns False if DB UNIQUE constraint prevents double-booking."""
        slot_start, slot_end = SLOT_TIMES[slot_label]
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        try:
            cur.execute(
                f"""
                INSERT INTO final_schedule
                    (visit_id, technician_id, customer_id, visit_date, slot_start, slot_end, slot_label, source_type, decision_reason)
                VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
                """,
                (visit_id, technician_id, customer_id, visit_date, slot_start, slot_end, slot_label, source_type, decision_reason),
            )
            self.conn.commit()
            return True
        except Exception as exc:
            self.conn.rollback()
            logger.warning("Prevented double-booking via DB constraint: %s", exc)
            return False

    def release_visit_slot(self, visit_id: int) -> None:
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        cur.execute(f"DELETE FROM final_schedule WHERE visit_id = {p}", (visit_id,))
        self.conn.commit()

    def backfill_from_waitlist(
        self, visit_date: str, slot_label: str, freed_reason: str
    ) -> Optional[dict[str, Any]]:
        """Promote the highest-priority matching waiting-list customer into a freed slot."""
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        cur.execute(
            f"""
            SELECT w.waitlist_id, w.customer_id, c.full_name, w.preferred_slot,
                   w.appliance_type, w.problem_summary, w.address_landmark
            FROM waiting_list w
            JOIN customers c ON c.customer_id = w.customer_id
            WHERE w.visit_date = {p} AND w.status = 'waiting'
            ORDER BY CASE WHEN w.preferred_slot = {p} THEN 0 ELSE 1 END, w.priority ASC
            LIMIT 1
            """,
            (visit_date, slot_label),
        )
        row = cur.fetchone()
        if not row:
            return None

        waitlist_id, customer_id, customer_name, _pref, appliance_type, problem_summary, landmark = row
        tech = self.find_available_technician(visit_date, slot_label, appliance_type)
        if not tech:
            return None

        # Create a confirmed visit for the backfilled customer
        if self.backend == "postgres":
            cur.execute(
                """
                INSERT INTO visits (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'confirmed')
                RETURNING visit_id
                """,
                (customer_id, visit_date, slot_label, appliance_type, problem_summary, landmark),
            )
            new_visit_id = cur.fetchone()[0]
        else:
            cur.execute(
                """
                INSERT INTO visits (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark, status)
                VALUES (?, ?, ?, ?, ?, ?, 'confirmed')
                """,
                (customer_id, visit_date, slot_label, appliance_type, problem_summary, landmark),
            )
            new_visit_id = cur.lastrowid

        booked = self.book_technician_slot(
            visit_id=int(new_visit_id),
            technician_id=tech["technician_id"],
            customer_id=int(customer_id),
            visit_date=visit_date,
            slot_label=slot_label,
            source_type="waitlist_backfill",
            decision_reason=f"{freed_reason} Assigned to {tech['full_name']}.",
        )
        if not booked:
            return None

        cur.execute(
            f"UPDATE waiting_list SET status = 'assigned', assigned_visit_id = {p} WHERE waitlist_id = {p}",
            (int(new_visit_id), int(waitlist_id)),
        )
        self.conn.commit()
        return {
            "waitlist_id": int(waitlist_id),
            "visit_id": int(new_visit_id),
            "customer_name": customer_name,
            "technician_id": tech["technician_id"],
            "technician_name": tech["full_name"],
            "slot_label": slot_label,
            "appliance_type": appliance_type,
        }

    def get_schedule_by_technician(self, visit_date: str) -> list[dict[str, Any]]:
        """Run the assignment demo SQL query listing tomorrow's schedule by technician."""
        cur = self.conn.cursor()
        p = "%s" if self.backend == "postgres" else "?"
        cur.execute(
            f"""
            SELECT
                t.full_name      AS technician,
                fs.visit_date,
                fs.slot_label,
                c.full_name      AS customer,
                v.appliance_type,
                v.problem_summary,
                v.address_landmark,
                fs.source_type,
                fs.decision_reason
            FROM final_schedule fs
            JOIN technicians t ON t.technician_id = fs.technician_id
            JOIN customers   c ON c.customer_id   = fs.customer_id
            JOIN visits      v ON v.visit_id      = fs.visit_id
            WHERE fs.visit_date = {p}
            ORDER BY t.full_name, fs.slot_start
            """,
            (visit_date,),
        )
        cols = ["technician", "visit_date", "slot_label", "customer", "appliance_type", "problem_summary", "address_landmark", "source_type", "decision_reason"]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def list_dnd_customers(self) -> list[dict[str, Any]]:
        cur = self.conn.cursor()
        val = True if self.backend == "postgres" else 1
        p = "%s" if self.backend == "postgres" else "?"
        cur.execute(
            f"SELECT customer_id, full_name, phone_number, dnd_reason FROM customers WHERE do_not_call = {p}",
            (val,),
        )
        return [
            {"customer_id": r[0], "full_name": r[1], "phone_number": r[2], "dnd_reason": r[3]}
            for r in cur.fetchall()
        ]

    def verify_no_double_bookings(self) -> int:
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT technician_id, visit_date, slot_start, COUNT(*) AS cnt
                FROM final_schedule
                GROUP BY technician_id, visit_date, slot_start
                HAVING COUNT(*) > 1
            ) dup
            """
        )
        return int(cur.fetchone()[0])

    def get_table_counts(self) -> dict[str, int]:
        cur = self.conn.cursor()
        counts = {}
        for tbl in ("customers", "technicians", "visits", "waiting_list", "call_responses", "final_schedule"):
            cur.execute(f"SELECT COUNT(*) FROM {tbl}")
            counts[tbl] = int(cur.fetchone()[0])
        return counts
