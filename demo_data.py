"""Create a private, temporary SQLite snapshot from editable shipment records."""
import json
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

SAMPLES = Path(__file__).resolve().with_name("shipments.json")
_scratch = tempfile.TemporaryDirectory(prefix="relay-demo-")
_cache = {}
samples = []


def timestamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Use an ISO timestamp with a UTC offset, e.g. 2026-12-28T16:30:00+00:00.")
    return result


def load_records(db, records):
    if not isinstance(records, list) or not records:
        raise ValueError("Provide a JSON array of shipments.")
    codes = set()
    for row in records:
        code = row["code"]
        if not isinstance(code, str) or not re.fullmatch("[0-9]{8}", code) or code in codes:
            raise ValueError("Each shipment needs a unique eight-digit code stored as text.")
        codes.add(code)
        if not row["origin"] or not row["destination"] or not row["scans"]:
            raise ValueError(f"{code} needs an origin, destination and at least one scan.")
        profile = row["freight"]
        for key in ("carrier", "service", "goods", "unit", "vehicle", "reference", "movement", "handling"):
            if not isinstance(profile.get(key), str) or not profile[key].strip():
                raise ValueError(f"{code} needs freight.{key}.")
        if profile["mode"] not in ("Air", "Road", "Sea") or profile["quantity"] < 1 or profile["kg"] <= 0:
            raise ValueError(f"Check freight mode, package count and weight for {code}.")
        date.fromisoformat(profile["start"])
        if profile.get("hub_eta"):
            timestamp(profile["hub_eta"])
        if profile["mode"] == "Sea" and not all(profile.get(k) for k in ("voyage","container")):
            raise ValueError(f"{code} needs a voyage and container for sea freight.")
        db.execute("INSERT INTO orders VALUES (?,?,?)", (code, row["origin"], row["destination"]))
        db.execute("INSERT INTO freight_profiles VALUES (?,?)", (code, json.dumps(profile)))
        previous = None
        for scan in row["scans"]:
            at = timestamp(scan["at"])
            if previous is not None and at < previous:
                raise ValueError(f"Order scans for {code} from earliest to latest.")
            previous = at
            if scan.get("eta"):
                date.fromisoformat(scan["eta"])
            event = db.execute("INSERT INTO events(code,status,city,eta,at) VALUES (?,?,?,?,?)",
                               (code, scan["status"], scan["city"], scan.get("eta"), at.isoformat()))
            if scan.get("note"):
                db.execute("INSERT INTO tracking_notes VALUES (?,?)", (event.lastrowid,scan["note"]))


def database(source=SAMPLES):
    source = Path(source).resolve()
    if source in _cache:
        return _cache[source]
    records = json.loads(source.read_text(encoding="utf-8"))
    path = Path(_scratch.name) / f"snapshot-{len(_cache)}.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE orders (code TEXT PRIMARY KEY, origin TEXT, destination TEXT);
            CREATE TABLE events (id INTEGER PRIMARY KEY, code TEXT, status TEXT, city TEXT, eta TEXT, at TEXT);
            CREATE INDEX by_shipment ON events(code,id);
            CREATE TABLE tracking_notes (event_id INTEGER PRIMARY KEY, note TEXT);
            CREATE TABLE freight_profiles (code TEXT PRIMARY KEY, data TEXT);
        """)
        load_records(db, records)
    _cache[source] = path
    # Do not advertise customer-supplied codes in the demo picker by default.
    samples[:] = [dict(code=r["code"],mode=r["freight"]["mode"]) for r in records if r.get("sample", source == SAMPLES)]
    return path


if __name__ == "__main__":
    import sys
    path = database(sys.argv[1] if len(sys.argv) > 1 else SAMPLES)
    with closing(sqlite3.connect(path)) as db:
        print("Validated", db.execute("SELECT count(*) FROM orders").fetchone()[0], "shipments.")
