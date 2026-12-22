"""Railway search, seat inventory, fare engine, berth allocation, and booking management."""

from __future__ import annotations

import random
import string
from datetime import datetime
from typing import Any

from database import COACH_PREFIX, db_session
from tracker import format_clock_time

SLEEPER_BERTHS = ["Lower", "Middle", "Upper", "Lower", "Middle", "Upper", "Side Lower", "Side Upper"]
AC2_BERTHS = ["Lower", "Upper", "Lower", "Upper", "Side Lower", "Side Upper"]
CHAIR_BERTHS = ["Window", "Aisle", "Middle", "Aisle", "Window"]


def _generate_pnr(conn) -> str:
    for _ in range(50):
        pnr = random.choice(["2", "4", "6", "8"]) + "".join(random.choices(string.digits, k=9))
        exists = conn.execute("SELECT 1 FROM bookings WHERE pnr = ?", (pnr,)).fetchone()
        if not exists:
            return pnr
    raise RuntimeError("Could not generate unique PNR")


def _resolve_station_code(conn, query: str) -> str | None:
    q = query.strip().lower()
    if not q:
        return None
    row = conn.execute(
        "SELECT code FROM stations WHERE LOWER(code) = ?", (q,)
    ).fetchone()
    if row:
        return row["code"]
    # Common aliases
    aliases = {
        "delhi": "NDLS",
        "new delhi": "NDLS",
        "mumbai": "MMCT",
        "bombay": "MMCT",
        "bangalore": "SBC",
        "bengaluru": "SBC",
        "mysore": "MYS",
        "mysuru": "MYS",
        "kolkata": "HWH",
        "calcutta": "HWH",
        "howrah": "HWH",
        "chennai": "MAS",
        "madras": "MAS",
        "varanasi": "BSB",
        "benares": "BSB",
        "banaras": "BSB",
        "allahabad": "PRYJ",
        "prayagraj": "PRYJ",
        "vizag": "VSKP",
        "baroda": "BRC",
        "vadodara": "BRC",
        "jhansi": "VGLJ",
        "mughalsarai": "DDU",
    }
    if q in aliases:
        return aliases[q]
    row = conn.execute(
        "SELECT code FROM stations WHERE LOWER(name) LIKE ? OR LOWER(state) LIKE ? LIMIT 1",
        (f"%{q}%", f"%{q}%"),
    ).fetchone()
    return row["code"] if row else None


def list_stations() -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM stations ORDER BY name").fetchall()
        return [dict(r) for r in rows]


def _get_booked_count(conn, train_number: str, coach_class: str, travel_date: str) -> int:
    row = conn.execute(
        """
        SELECT COUNT(p.id)
        FROM passengers p
        JOIN bookings b ON b.pnr = p.pnr
        WHERE b.train_number = ? AND b.coach_class = ? AND b.travel_date = ?
          AND b.status != 'CANCELLED' AND p.status != 'CANCELLED'
        """,
        (train_number, coach_class, travel_date),
    ).fetchone()
    return int(row[0]) if row else 0


def calculate_fare(
    distance_km: float, rate_per_km: float, min_fare: float, has_gst: bool, passenger_count: int
) -> dict[str, float]:
    per_pax = max(min_fare, round(distance_km * rate_per_km))
    reservation_fee = 40.0 if has_gst else 20.0
    base_per_pax = per_pax + reservation_fee
    base_total = round(base_per_pax * passenger_count, 2)
    gst_total = round(base_total * 0.05) if has_gst else 0.0
    return {
        "per_passenger_base": float(base_per_pax),
        "base_fare": float(base_total),
        "gst_amount": float(gst_total),
        "total_fare": float(base_total + gst_total),
    }


def _allocate_berth(coach_class: str, preference: str, seat_num: int) -> str:
    pref = (preference or "").strip()
    if coach_class in ("CC", "EC"):
        pool = CHAIR_BERTHS
    elif coach_class in ("1A", "2A"):
        pool = AC2_BERTHS
    else:
        pool = SLEEPER_BERTHS
    if pref and pref != "No Preference" and pref in pool:
        return pref
    return pool[(seat_num - 1) % len(pool)]


def _available_seats_for(conn, train_number: str, class_row, travel_date: str) -> int:
    booked = _get_booked_count(conn, train_number, class_row["class_code"], travel_date)
    # Deterministic minor occupancy baseline so numbers look realistic per date
    seed_occ = (sum(ord(c) for c in (train_number + class_row["class_code"] + travel_date)) % 14) + 4
    return max(0, int(class_row["capacity"]) - seed_occ - booked)


def search_trains(
    origin: str | None = None,
    destination: str | None = None,
    travel_date: str | None = None,
) -> dict[str, Any]:
    date_str = travel_date or datetime.now().strftime("%Y-%m-%d")
    with db_session() as conn:
        from_code = _resolve_station_code(conn, origin) if origin else None
        to_code = _resolve_station_code(conn, destination) if destination else None

        if origin and not from_code:
            return {"travel_date": date_str, "origin": origin, "destination": destination, "results": [], "note": f"No station matched '{origin}'."}
        if destination and not to_code:
            return {"travel_date": date_str, "origin": origin, "destination": destination, "results": [], "note": f"No station matched '{destination}'."}

        trains = conn.execute("SELECT * FROM trains ORDER BY number").fetchall()
        results = []

        for tr in trains:
            stops = conn.execute(
                """
                SELECT ts.*, s.name AS station_name
                FROM train_schedules ts
                JOIN stations s ON s.code = ts.station_code
                WHERE ts.train_number = ?
                ORDER BY ts.stop_seq
                """,
                (tr["number"],),
            ).fetchall()

            if from_code and to_code:
                from_stop = next((s for s in stops if s["station_code"] == from_code), None)
                to_stop = next((s for s in stops if s["station_code"] == to_code), None)
                if not from_stop or not to_stop or from_stop["stop_seq"] >= to_stop["stop_seq"]:
                    continue
            elif from_code:
                from_stop = next((s for s in stops if s["station_code"] == from_code), None)
                if not from_stop or from_stop["stop_seq"] == stops[-1]["stop_seq"]:
                    continue
                to_stop = stops[-1]
            elif to_code:
                to_stop = next((s for s in stops if s["station_code"] == to_code), None)
                if not to_stop or to_stop["stop_seq"] == stops[0]["stop_seq"]:
                    continue
                from_stop = stops[0]
            else:
                from_stop = stops[0]
                to_stop = stops[-1]

            distance_km = round(float(to_stop["distance_km"] - from_stop["distance_km"]), 1)
            duration_min = int(to_stop["arr_min"] - from_stop["dep_min"])
            hours, mins = divmod(duration_min, 60)

            classes = conn.execute(
                "SELECT * FROM train_classes WHERE train_number = ? ORDER BY rate_per_km DESC",
                (tr["number"],),
            ).fetchall()
            class_options = []
            for cls in classes:
                fare = calculate_fare(
                    distance_km, cls["rate_per_km"], cls["min_fare"], bool(cls["has_gst"]), 1
                )
                avail = _available_seats_for(conn, tr["number"], cls, date_str)
                class_options.append({
                    "class_code": cls["class_code"],
                    "class_name": cls["class_name"],
                    "capacity": cls["capacity"],
                    "available_seats": avail,
                    "availability_status": "AVAILABLE" if avail > 0 else "WAITLIST",
                    "fare_per_passenger": fare["total_fare"],
                    "base_fare": fare["base_fare"],
                    "gst_amount": fare["gst_amount"],
                })

            results.append({
                "train_number": tr["number"],
                "train_name": tr["name"],
                "train_type": tr["train_type"],
                "description": tr["description"],
                "runs_days": tr["runs_days"],
                "max_speed_kmh": tr["max_speed_kmh"],
                "from_station": {"code": from_stop["station_code"], "name": from_stop["station_name"]},
                "to_station": {"code": to_stop["station_code"], "name": to_stop["station_name"]},
                "departure_time": format_clock_time(tr["dep_hour"], tr["dep_minute"], from_stop["dep_min"]),
                "arrival_time": format_clock_time(tr["dep_hour"], tr["dep_minute"], to_stop["arr_min"]),
                "duration": f"{hours}h {mins:02d}m",
                "duration_minutes": duration_min,
                "distance_km": distance_km,
                "stops_count": int(to_stop["stop_seq"] - from_stop["stop_seq"]) + 1,
                "classes": class_options,
            })

        return {
            "travel_date": date_str,
            "origin": from_code or origin,
            "destination": to_code or destination,
            "results": results,
        }


def estimate_fare(
    train_number: str,
    coach_class: str,
    passenger_count: int = 1,
    origin: str | None = None,
    destination: str | None = None,
) -> dict[str, Any]:
    with db_session() as conn:
        tr = conn.execute("SELECT * FROM trains WHERE number = ?", (train_number,)).fetchone()
        if not tr:
            raise ValueError(f"Train {train_number} not found.")
        cls = conn.execute(
            "SELECT * FROM train_classes WHERE train_number = ? AND UPPER(class_code) = ?",
            (train_number, coach_class.upper()),
        ).fetchone()
        if not cls:
            raise ValueError(f"Class {coach_class} is not available on train {train_number}.")

        stops = conn.execute(
            "SELECT * FROM train_schedules WHERE train_number = ? ORDER BY stop_seq",
            (train_number,),
        ).fetchall()
        from_code = _resolve_station_code(conn, origin) if origin else stops[0]["station_code"]
        to_code = _resolve_station_code(conn, destination) if destination else stops[-1]["station_code"]
        from_stop = next((s for s in stops if s["station_code"] == from_code), None)
        to_stop = next((s for s in stops if s["station_code"] == to_code), None)
        if not from_stop or not to_stop or from_stop["stop_seq"] >= to_stop["stop_seq"]:
            raise ValueError("Invalid boarding/alighting stations for this train.")

        dist = round(float(to_stop["distance_km"] - from_stop["distance_km"]), 1)
        breakdown = calculate_fare(dist, cls["rate_per_km"], cls["min_fare"], bool(cls["has_gst"]), passenger_count)
        return {
            "train_number": train_number,
            "train_name": tr["name"],
            "from_code": from_code,
            "to_code": to_code,
            "coach_class": cls["class_code"],
            "class_name": cls["class_name"],
            "distance_km": dist,
            "passenger_count": passenger_count,
            **breakdown,
        }


def create_booking(
    train_number: str,
    from_station: str,
    to_station: str,
    travel_date: str,
    coach_class: str,
    passengers: list[dict[str, Any]],
    contact_email: str | None = None,
) -> dict[str, Any]:
    if not passengers:
        raise ValueError("At least one passenger is required.")
    if len(passengers) > 6:
        raise ValueError("Maximum 6 passengers allowed per PNR booking.")

    with db_session() as conn:
        tr = conn.execute("SELECT * FROM trains WHERE number = ?", (train_number,)).fetchone()
        if not tr:
            raise ValueError(f"Train {train_number} not found.")

        from_code = _resolve_station_code(conn, from_station)
        to_code = _resolve_station_code(conn, to_station)
        if not from_code or not to_code:
            raise ValueError("Could not resolve origin or destination station.")

        stops = conn.execute(
            """
            SELECT ts.*, s.name AS station_name
            FROM train_schedules ts
            JOIN stations s ON s.code = ts.station_code
            WHERE ts.train_number = ?
            ORDER BY ts.stop_seq
            """,
            (train_number,),
        ).fetchall()
        from_stop = next((s for s in stops if s["station_code"] == from_code), None)
        to_stop = next((s for s in stops if s["station_code"] == to_code), None)
        if not from_stop or not to_stop or from_stop["stop_seq"] >= to_stop["stop_seq"]:
            raise ValueError(f"Train {train_number} does not operate from {from_code} to {to_code}.")

        cls = conn.execute(
            "SELECT * FROM train_classes WHERE train_number = ? AND UPPER(class_code) = ?",
            (train_number, coach_class.upper()),
        ).fetchone()
        if not cls:
            raise ValueError(f"Class {coach_class} is not offered on train {train_number}.")

        avail = _available_seats_for(conn, train_number, cls, travel_date)
        if avail < len(passengers):
            raise ValueError(f"Only {avail} seat(s) left in {cls['class_code']} on {travel_date}.")

        dist = round(float(to_stop["distance_km"] - from_stop["distance_km"]), 1)
        fare = calculate_fare(dist, cls["rate_per_km"], cls["min_fare"], bool(cls["has_gst"]), len(passengers))
        pnr = _generate_pnr(conn)
        created_at = datetime.now().isoformat(timespec="seconds")

        conn.execute(
            """
            INSERT INTO bookings
            (pnr, train_number, from_code, to_code, travel_date, coach_class, status, base_fare, gst_amount, total_fare, refund_amount, contact_email, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'CONFIRMED', ?, ?, ?, 0, ?, ?)
            """,
            (
                pnr,
                train_number,
                from_code,
                to_code,
                travel_date,
                cls["class_code"],
                fare["base_fare"],
                fare["gst_amount"],
                fare["total_fare"],
                contact_email or "",
                created_at,
            ),
        )

        # Assign consecutive seats in coach
        existing_pax = _get_booked_count(conn, train_number, cls["class_code"], travel_date)
        coach_code = COACH_PREFIX.get(cls["class_code"], "B1")
        allocated = []
        for idx, pax in enumerate(passengers):
            seat_num = 10 + ((existing_pax + idx) % max(1, cls["capacity"] - 12))
            pref = pax.get("berth_preference") or "No Preference"
            berth = _allocate_berth(cls["class_code"], pref, seat_num)
            name = str(pax.get("name", "")).strip()
            if not name:
                raise ValueError("Passenger name cannot be empty.")
            age = int(pax.get("age", 25))
            gender = str(pax.get("gender", "Other")).strip() or "Other"
            conn.execute(
                """
                INSERT INTO passengers
                (pnr, name, age, gender, berth_preference, coach, seat_number, berth_allocated, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'CONFIRMED')
                """,
                (pnr, name, age, gender, pref, coach_code, seat_num, berth),
            )
            allocated.append({
                "name": name,
                "age": age,
                "gender": gender,
                "berth_preference": pref,
                "coach": coach_code,
                "seat_number": seat_num,
                "berth_allocated": berth,
                "status": "CONFIRMED",
            })

    return get_booking_by_pnr(pnr)  # type: ignore[return-value]


def _hydrate_booking(conn, row) -> dict[str, Any]:
    pax_rows = conn.execute(
        "SELECT name, age, gender, berth_preference, coach, seat_number, berth_allocated, status FROM passengers WHERE pnr = ? ORDER BY id",
        (row["pnr"],),
    ).fetchall()
    tr = conn.execute("SELECT * FROM trains WHERE number = ?", (row["train_number"],)).fetchone()
    fs = conn.execute("SELECT code, name FROM stations WHERE code = ?", (row["from_code"],)).fetchone()
    ts = conn.execute("SELECT code, name FROM stations WHERE code = ?", (row["to_code"],)).fetchone()
    f_sched = conn.execute(
        "SELECT dep_min, platform FROM train_schedules WHERE train_number = ? AND station_code = ?",
        (row["train_number"], row["from_code"]),
    ).fetchone()
    t_sched = conn.execute(
        "SELECT arr_min, platform FROM train_schedules WHERE train_number = ? AND station_code = ?",
        (row["train_number"], row["to_code"]),
    ).fetchone()
    cls = conn.execute(
        "SELECT class_name FROM train_classes WHERE train_number = ? AND class_code = ?",
        (row["train_number"], row["coach_class"]),
    ).fetchone()

    return {
        "pnr": row["pnr"],
        "train_number": row["train_number"],
        "train_name": tr["name"] if tr else row["train_number"],
        "train_type": tr["train_type"] if tr else "",
        "from_station": dict(fs) if fs else {"code": row["from_code"], "name": row["from_code"]},
        "to_station": dict(ts) if ts else {"code": row["to_code"], "name": row["to_code"]},
        "departure_time": format_clock_time(tr["dep_hour"], tr["dep_minute"], f_sched["dep_min"]) if tr and f_sched else "--",
        "arrival_time": format_clock_time(tr["dep_hour"], tr["dep_minute"], t_sched["arr_min"]) if tr and t_sched else "--",
        "platform": f_sched["platform"] if f_sched else "1",
        "travel_date": row["travel_date"],
        "coach_class": row["coach_class"],
        "class_name": cls["class_name"] if cls else row["coach_class"],
        "status": row["status"],
        "base_fare": row["base_fare"],
        "gst_amount": row["gst_amount"],
        "total_fare": row["total_fare"],
        "refund_amount": row["refund_amount"],
        "contact_email": row["contact_email"],
        "created_at": row["created_at"],
        "passengers": [dict(p) for p in pax_rows],
    }


def list_bookings() -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM bookings ORDER BY created_at DESC").fetchall()
        return [_hydrate_booking(conn, r) for r in rows]


def get_booking_by_pnr(pnr: str) -> dict[str, Any] | None:
    clean = pnr.strip().replace("-", "").replace(" ", "")
    with db_session() as conn:
        row = conn.execute("SELECT * FROM bookings WHERE pnr = ?", (clean,)).fetchone()
        if not row:
            return None
        return _hydrate_booking(conn, row)


def cancel_booking(pnr: str) -> dict[str, Any]:
    clean = pnr.strip().replace("-", "").replace(" ", "")
    with db_session() as conn:
        row = conn.execute("SELECT * FROM bookings WHERE pnr = ?", (clean,)).fetchone()
        if not row:
            raise ValueError(f"PNR {clean} not found.")
        if row["status"] == "CANCELLED":
            raise ValueError(f"PNR {clean} is already cancelled.")

        # Standard tiered cancellation charge (₹120/pax AC or ₹60/pax SL, capped at fare)
        pax_count = conn.execute("SELECT COUNT(*) FROM passengers WHERE pnr = ?", (clean,)).fetchone()[0]
        charge_per_pax = 60.0 if row["coach_class"] == "SL" else 120.0
        refund = max(0.0, round(float(row["total_fare"]) - charge_per_pax * max(1, pax_count), 2))

        conn.execute(
            "UPDATE bookings SET status = 'CANCELLED', refund_amount = ? WHERE pnr = ?",
            (refund, clean),
        )
        conn.execute("UPDATE passengers SET status = 'CANCELLED' WHERE pnr = ?", (clean,))
        updated = conn.execute("SELECT * FROM bookings WHERE pnr = ?", (clean,)).fetchone()
        return _hydrate_booking(conn, updated)
