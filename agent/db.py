"""All database code. Postgres = facts we act on. MongoDB = what was said and why."""
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from pymongo import MongoClient

load_dotenv()
ROOT = Path(__file__).parent.parent
IST = ZoneInfo("Asia/Kolkata")
SLOTS = ["09-11", "11-13", "14-16", "16-18"]

mongo = MongoClient(os.getenv("MONGO_URL", "mongodb://localhost:27017"),
                    serverSelectionTimeoutMS=5000)["shramii"]


def tomorrow():
    return (datetime.now(IST) + timedelta(days=1)).date()


def connect():
    url = os.getenv("POSTGRES_URL", "postgresql://shramii:shramii@localhost:5432/shramii")
    return psycopg.connect(url, row_factory=dict_row)


def query(sql, params=()):
    """Run one statement and return its rows (if it has any)."""
    with connect() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


# ---------- seed ----------
BOOKINGS = [  # name, appliance, slot, technician
    ("Asha Verma", "washing machine", "09-11", 1), ("Rohit Nair", "refrigerator", "09-11", 2),
    ("Meena Iyer", "microwave", "09-11", 3), ("Imran Khan", "air conditioner", "11-13", 1),
    ("Kavya Reddy", "washing machine", "11-13", 2), ("Suresh Patil", "water purifier", "11-13", 3),
    ("Neelam Gupta", "refrigerator", "14-16", 1), ("John Mathew", "air conditioner", "14-16", 2),
    ("Farah Sheikh", "microwave", "16-18", 1), ("Vikram Singh", "washing machine", "16-18", 2),
]
WAITING = [  # name, appliance, preferred slot (None = any)
    ("Pooja Das", "refrigerator", "16-18"), ("Arjun Menon", "air conditioner", None),
    ("Lata Joshi", "washing machine", "09-11"), ("Deepak Rao", "microwave", "11-13"),
]


def seed(with_waiting_list=True):
    with connect() as conn:
        conn.execute((ROOT / "sql/schema.sql").read_text(encoding="utf-8"))
        for i, name in enumerate(["Ravi", "Salman", "Priya"], 1):
            conn.execute("INSERT INTO technicians VALUES (%s, %s)", (i, name))
        for i, (name, appliance, slot, tech) in enumerate(BOOKINGS, 1):
            conn.execute("INSERT INTO customers VALUES (%s, %s, %s)", (i, name, f"+91-00000-000{i:02}"))
            conn.execute("INSERT INTO visits (id, customer_id, visit_date, appliance) VALUES (%s,%s,%s,%s)",
                         (i, i, tomorrow(), appliance))
            conn.execute("INSERT INTO schedule (visit_id, technician_id, visit_date, slot) VALUES (%s,%s,%s,%s)",
                         (i, tech, tomorrow(), slot))
        conn.execute("ALTER TABLE visits ALTER COLUMN id RESTART WITH 11")
        for i, (name, appliance, slot) in enumerate(WAITING if with_waiting_list else [], 1):
            conn.execute("INSERT INTO customers VALUES (%s, %s, %s)", (10 + i, name, f"+91-00000-000{10 + i}"))
            conn.execute("INSERT INTO waiting_list VALUES (%s, %s, %s, %s)", (i, 10 + i, appliance, slot))
    mongo.calls.drop()
    mongo.decision_logs.drop()


# ---------- reads ----------
def get_visit(visit_id):
    rows = query("""SELECT v.*, c.name, c.do_not_call, s.slot
                    FROM visits v JOIN customers c ON c.id = v.customer_id
                    LEFT JOIN schedule s ON s.visit_id = v.id WHERE v.id = %s""", (visit_id,))
    if not rows:
        raise ValueError(f"Visit {visit_id} does not exist")
    return {**rows[0], "visit_date": str(rows[0]["visit_date"])}


def visits_to_call():
    rows = query("SELECT id FROM visits WHERE status = 'booked' AND visit_date = %s ORDER BY id", (tomorrow(),))
    return [r["id"] for r in rows]


def open_slots():
    """Slots where at least one technician is free tomorrow."""
    technicians = query("SELECT count(*) AS n FROM technicians")[0]["n"]
    used = {r["slot"]: r["n"] for r in query(
        "SELECT slot, count(*) AS n FROM schedule WHERE visit_date = %s GROUP BY slot", (tomorrow(),))}
    return [s for s in SLOTS if used.get(s, 0) < technicians]


# ---------- writes ----------
def save_response(visit_id, attempt, raw_input, meaning):
    query("INSERT INTO call_responses (visit_id, attempt, raw_input, meaning) VALUES (%s,%s,%s,%s)",
          (visit_id, attempt, raw_input, meaning))


def book_slot(visit_id, slot):
    """Move or add a visit to `slot`. Returns False if every technician is busy.

    We do not check first and insert later, because two calls could both pass the check.
    We just try, and the UNIQUE constraint in Postgres rejects the second one.
    If nothing is free the visit keeps its old slot.
    """
    with connect() as conn:
        current = conn.execute("SELECT slot FROM schedule WHERE visit_id = %s", (visit_id,)).fetchone()
        if current and current["slot"] == slot:
            return True
        for tech in conn.execute("SELECT id FROM technicians ORDER BY id").fetchall():
            try:
                with conn.transaction():  # savepoint, so one failure does not end the outer transaction
                    conn.execute("""INSERT INTO schedule (visit_id, technician_id, visit_date, slot)
                                    VALUES (%s, %s, %s, %s)
                                    ON CONFLICT (visit_id) DO UPDATE
                                    SET technician_id = EXCLUDED.technician_id, slot = EXCLUDED.slot""",
                                 (visit_id, tech["id"], tomorrow(), slot))
                return True
            except psycopg.errors.UniqueViolation:
                continue
    return False


def release_slot(visit_id):
    query("DELETE FROM schedule WHERE visit_id = %s", (visit_id,))
