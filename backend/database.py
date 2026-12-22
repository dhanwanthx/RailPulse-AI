"""SQLite database initialization and realistic Indian Railways seed data."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Iterator

DATABASE_PATH = os.getenv(
    "DATABASE_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "railpulse.db"),
)

# Real Indian Railways stations with accurate latitude/longitude coordinates.
STATIONS = [
    ("NDLS", "New Delhi", "Delhi", 28.642891, 77.219089, "Northern"),
    ("AGC", "Agra Cantt", "Uttar Pradesh", 27.158367, 77.990687, "North Central"),
    ("GWL", "Gwalior Jn", "Madhya Pradesh", 26.214596, 78.182071, "North Central"),
    ("VGLJ", "Virangana Lakshmibai Jhansi", "Uttar Pradesh", 25.435801, 78.555436, "North Central"),
    ("BPL", "Bhopal Jn", "Madhya Pradesh", 23.267335, 77.412628, "West Central"),
    ("KOTA", "Kota Jn", "Rajasthan", 25.224295, 75.882461, "West Central"),
    ("RTM", "Ratlam Jn", "Madhya Pradesh", 23.341442, 75.049302, "Western"),
    ("BRC", "Vadodara Jn", "Gujarat", 22.310696, 73.181219, "Western"),
    ("ST", "Surat", "Gujarat", 21.204879, 72.840861, "Western"),
    ("MMCT", "Mumbai Central", "Maharashtra", 18.969013, 72.819313, "Western"),
    ("CNB", "Kanpur Central", "Uttar Pradesh", 26.453717, 80.350763, "North Central"),
    ("PRYJ", "Prayagraj Jn", "Uttar Pradesh", 25.446121, 81.826658, "North Central"),
    ("BSB", "Varanasi Jn", "Uttar Pradesh", 25.326776, 82.986228, "Northern"),
    ("DDU", "Pt DD Upadhyaya Jn", "Uttar Pradesh", 25.276889, 83.120023, "East Central"),
    ("GAYA", "Gaya Jn", "Bihar", 24.805115, 84.999443, "East Central"),
    ("DHN", "Dhanbad Jn", "Jharkhand", 23.790888, 86.428971, "East Central"),
    ("HWH", "Howrah Jn", "West Bengal", 22.583857, 88.342636, "Eastern"),
    ("BBS", "Bhubaneswar", "Odisha", 20.266549, 85.843597, "East Coast"),
    ("VSKP", "Visakhapatnam", "Andhra Pradesh", 17.721982, 83.289695, "East Coast"),
    ("BZA", "Vijayawada Jn", "Andhra Pradesh", 16.518673, 80.619973, "South Central"),
    ("MAS", "MGR Chennai Central", "Tamil Nadu", 13.082680, 80.275508, "Southern"),
    ("KPD", "Katpadi Jn", "Tamil Nadu", 12.971847, 79.138088, "Southern"),
    ("SBC", "KSR Bengaluru City", "Karnataka", 12.978102, 77.569566, "South Western"),
    ("MYS", "Mysuru Jn", "Karnataka", 12.316879, 76.645874, "South Western"),
    ("DMM", "Dharmavaram Jn", "Andhra Pradesh", 14.414394, 77.721226, "South Central"),
    ("SUR", "Solapur", "Maharashtra", 17.669969, 75.902267, "Central"),
    ("MMR", "Manmad Jn", "Maharashtra", 20.249123, 74.437576, "Central"),
    ("BSL", "Bhusaval Jn", "Maharashtra", 21.045452, 75.786714, "Central"),
]

# Trains: (number, name, train_type, max_speed_kmh, base_delay_min, start_offset_min, description, runs_days)
# start_offset_min controls where the train starts along its journey at t=0 of demo simulation so the map feels alive immediately.
TRAINS = [
    (
        "12951",
        "Mumbai Rajdhani Express",
        "Rajdhani",
        130,
        2,
        420,
        "Premier overnight superfast service linking Mumbai Central and New Delhi.",
        "Daily",
    ),
    (
        "12952",
        "New Delhi Rajdhani Express",
        "Rajdhani",
        130,
        0,
        265,
        "Return flagship Rajdhani corridor from New Delhi to Mumbai Central.",
        "Daily",
    ),
    (
        "22436",
        "Vande Bharat Express",
        "Vande Bharat",
        160,
        0,
        185,
        "High-speed semi-bullet train connecting New Delhi and Varanasi.",
        "Daily except Thu",
    ),
    (
        "12002",
        "Bhopal Shatabdi Express",
        "Shatabdi",
        150,
        6,
        210,
        "Daytime executive chair car service from New Delhi to Bhopal.",
        "Daily",
    ),
    (
        "12301",
        "Howrah Rajdhani Express",
        "Rajdhani",
        130,
        11,
        510,
        "Eastern corridor flagship linking Howrah and New Delhi via Gaya.",
        "Daily except Sun",
    ),
    (
        "12840",
        "Coromandel Express",
        "Superfast",
        120,
        16,
        640,
        "East Coast lifeline between MGR Chennai Central and Howrah.",
        "Daily",
    ),
    (
        "12008",
        "Mysuru Shatabdi Express",
        "Shatabdi",
        130,
        0,
        205,
        "Swift southern corridor linking Chennai, Bengaluru, and Mysuru.",
        "Daily except Wed",
    ),
    (
        "12627",
        "Karnataka Express",
        "Superfast",
        115,
        22,
        890,
        "Long-distance icon connecting Bengaluru to New Delhi across central India.",
        "Daily",
    ),
]

# Schedules: train_number -> list of (stop_seq, station_code, arr_min, dep_min, distance_km, platform)
SCHEDULES = {
    "12951": [
        (1, "MMCT", 0, 0, 0, "1"),
        (2, "ST", 162, 167, 263, "2"),
        (3, "BRC", 242, 250, 392, "1"),
        (4, "RTM", 412, 415, 653, "4"),
        (5, "KOTA", 588, 598, 920, "1"),
        (6, "NDLS", 928, 928, 1384, "3"),
    ],
    "12952": [
        (1, "NDLS", 0, 0, 0, "3"),
        (2, "KOTA", 295, 305, 464, "2"),
        (3, "RTM", 478, 481, 731, "5"),
        (4, "BRC", 648, 658, 992, "2"),
        (5, "ST", 738, 743, 1121, "1"),
        (6, "MMCT", 915, 915, 1384, "1"),
    ],
    "22436": [
        (1, "NDLS", 0, 0, 0, "16"),
        (2, "CNB", 248, 250, 441, "9"),
        (3, "PRYJ", 368, 370, 635, "6"),
        (4, "BSB", 480, 480, 759, "1"),
    ],
    "12002": [
        (1, "NDLS", 0, 0, 0, "1"),
        (2, "AGC", 118, 123, 195, "1"),
        (3, "GWL", 198, 203, 313, "1"),
        (4, "VGLJ", 268, 276, 411, "2"),
        (5, "BPL", 510, 510, 705, "2"),
    ],
    "12301": [
        (1, "HWH", 0, 0, 0, "9"),
        (2, "DHN", 195, 200, 259, "2"),
        (3, "GAYA", 348, 351, 458, "1"),
        (4, "DDU", 485, 495, 661, "4"),
        (5, "PRYJ", 590, 592, 814, "1"),
        (6, "CNB", 718, 723, 1008, "5"),
        (7, "NDLS", 1020, 1020, 1449, "12"),
    ],
    "12840": [
        (1, "MAS", 0, 0, 0, "4"),
        (2, "BZA", 390, 400, 431, "6"),
        (3, "VSKP", 745, 765, 781, "1"),
        (4, "BBS", 1170, 1180, 1225, "3"),
        (5, "HWH", 1600, 1600, 1662, "21"),
    ],
    "12008": [
        (1, "MAS", 0, 0, 0, "2"),
        (2, "KPD", 105, 107, 130, "1"),
        (3, "SBC", 295, 300, 362, "5"),
        (4, "MYS", 415, 415, 500, "1"),
    ],
    "12627": [
        (1, "SBC", 0, 0, 0, "1"),
        (2, "DMM", 195, 200, 198, "1"),
        (3, "SUR", 620, 625, 698, "2"),
        (4, "MMR", 1015, 1020, 1121, "3"),
        (5, "BSL", 1150, 1155, 1305, "4"),
        (6, "BPL", 1485, 1495, 1689, "1"),
        (7, "VGLJ", 1695, 1703, 1983, "3"),
        (8, "AGC", 1875, 1880, 2199, "2"),
        (9, "NDLS", 2045, 2045, 2394, "6"),
    ],
}

# Departure clock time (HH:MM in 24h) for display
DEPARTURE_CLOCK = {
    "12951": (17, 0),
    "12952": (16, 55),
    "22436": (6, 0),
    "12002": (6, 0),
    "12301": (16, 50),
    "12840": (7, 0),
    "12008": (6, 0),
    "12627": (19, 20),
}

# Coach classes: (train_type, class_code, class_name, capacity, rate_per_km, min_fare, ac_gst)
CLASS_CATALOG = {
    "Rajdhani": [
        ("1A", "AC First Class", 24, 3.85, 1250, True),
        ("2A", "AC 2 Tier", 54, 2.35, 820, True),
        ("3A", "AC 3 Tier", 96, 1.68, 590, True),
    ],
    "Vande Bharat": [
        ("EC", "Executive Chair Car", 42, 3.60, 1050, True),
        ("CC", "AC Chair Car", 120, 1.95, 560, True),
    ],
    "Shatabdi": [
        ("EC", "Executive Chair Car", 42, 3.20, 890, True),
        ("CC", "AC Chair Car", 120, 1.72, 460, True),
    ],
    "Superfast": [
        ("2A", "AC 2 Tier", 48, 2.10, 650, True),
        ("3A", "AC 3 Tier", 90, 1.48, 450, True),
        ("SL", "Sleeper Class", 160, 0.62, 195, False),
    ],
}

COACH_PREFIX = {
    "1A": "H1",
    "2A": "A1",
    "3A": "B2",
    "SL": "S4",
    "CC": "C2",
    "EC": "E1",
}


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables and seed initial railway data if empty."""
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS stations (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                state TEXT NOT NULL,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                zone TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS trains (
                number TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                train_type TEXT NOT NULL,
                max_speed_kmh INTEGER NOT NULL,
                base_delay_min INTEGER NOT NULL DEFAULT 0,
                start_offset_min REAL NOT NULL DEFAULT 0,
                dep_hour INTEGER NOT NULL DEFAULT 6,
                dep_minute INTEGER NOT NULL DEFAULT 0,
                description TEXT NOT NULL,
                runs_days TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS train_schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                train_number TEXT NOT NULL REFERENCES trains(number) ON DELETE CASCADE,
                stop_seq INTEGER NOT NULL,
                station_code TEXT NOT NULL REFERENCES stations(code),
                arr_min INTEGER NOT NULL,
                dep_min INTEGER NOT NULL,
                distance_km REAL NOT NULL,
                platform TEXT NOT NULL,
                UNIQUE(train_number, stop_seq)
            );

            CREATE TABLE IF NOT EXISTS train_classes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                train_number TEXT NOT NULL REFERENCES trains(number) ON DELETE CASCADE,
                class_code TEXT NOT NULL,
                class_name TEXT NOT NULL,
                capacity INTEGER NOT NULL,
                rate_per_km REAL NOT NULL,
                min_fare REAL NOT NULL,
                has_gst INTEGER NOT NULL DEFAULT 1,
                UNIQUE(train_number, class_code)
            );

            CREATE TABLE IF NOT EXISTS bookings (
                pnr TEXT PRIMARY KEY,
                train_number TEXT NOT NULL REFERENCES trains(number),
                from_code TEXT NOT NULL REFERENCES stations(code),
                to_code TEXT NOT NULL REFERENCES stations(code),
                travel_date TEXT NOT NULL,
                coach_class TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'CONFIRMED',
                base_fare REAL NOT NULL,
                gst_amount REAL NOT NULL,
                total_fare REAL NOT NULL,
                refund_amount REAL NOT NULL DEFAULT 0,
                contact_email TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS passengers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pnr TEXT NOT NULL REFERENCES bookings(pnr) ON DELETE CASCADE,
                name TEXT NOT NULL,
                age INTEGER NOT NULL,
                gender TEXT NOT NULL,
                berth_preference TEXT NOT NULL,
                coach TEXT NOT NULL,
                seat_number INTEGER NOT NULL,
                berth_allocated TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'CONFIRMED'
            );
            """
        )

        count = conn.execute("SELECT COUNT(*) FROM stations").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO stations (code, name, state, lat, lng, zone) VALUES (?, ?, ?, ?, ?, ?)",
                STATIONS,
            )

        t_count = conn.execute("SELECT COUNT(*) FROM trains").fetchone()[0]
        if t_count == 0:
            for num, name, ttype, max_spd, delay, offset, desc, runs in TRAINS:
                dh, dm = DEPARTURE_CLOCK[num]
                conn.execute(
                    """
                    INSERT INTO trains
                    (number, name, train_type, max_speed_kmh, base_delay_min, start_offset_min, dep_hour, dep_minute, description, runs_days)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (num, name, ttype, max_spd, delay, offset, dh, dm, desc, runs),
                )
                for seq, code, arr_m, dep_m, dist, plat in SCHEDULES[num]:
                    conn.execute(
                        """
                        INSERT INTO train_schedules
                        (train_number, stop_seq, station_code, arr_min, dep_min, distance_km, platform)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (num, seq, code, arr_m, dep_m, dist, plat),
                    )
                for cls_code, cls_name, cap, rate, min_f, gst in CLASS_CATALOG[ttype]:
                    conn.execute(
                        """
                        INSERT INTO train_classes
                        (train_number, class_code, class_name, capacity, rate_per_km, min_fare, has_gst)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (num, cls_code, cls_name, cap, rate, min_f, 1 if gst else 0),
                    )

        b_count = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
        if b_count == 0:
            today = datetime.now().strftime("%Y-%m-%d")
            tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
            now_iso = datetime.now().isoformat(timespec="seconds")

            sample_bookings = [
                (
                    "4218736490",
                    "12951",
                    "MMCT",
                    "NDLS",
                    today,
                    "2A",
                    "CONFIRMED",
                    3252.0,
                    163.0,
                    3415.0,
                    0.0,
                    "arjun.mehta@example.in",
                    now_iso,
                    [
                        ("Arjun Mehta", 32, "Male", "Lower", "A1", 14, "Lower", "CONFIRMED"),
                    ],
                ),
                (
                    "6849102537",
                    "22436",
                    "NDLS",
                    "BSB",
                    tomorrow,
                    "CC",
                    "CONFIRMED",
                    2960.0,
                    148.0,
                    3108.0,
                    0.0,
                    "priya.nair@example.in",
                    now_iso,
                    [
                        ("Priya Nair", 28, "Female", "Window", "C2", 21, "Window", "CONFIRMED"),
                        ("Rohan Nair", 30, "Male", "Aisle", "C2", 22, "Aisle", "CONFIRMED"),
                    ],
                ),
                (
                    "8352041976",
                    "12008",
                    "MAS",
                    "SBC",
                    today,
                    "EC",
                    "CONFIRMED",
                    1158.0,
                    58.0,
                    1216.0,
                    0.0,
                    "kavya.rao@example.in",
                    now_iso,
                    [
                        ("Kavya Rao", 26, "Female", "Window", "E1", 8, "Window", "CONFIRMED"),
                    ],
                ),
            ]

            for sb in sample_bookings:
                pax_list = sb[-1]
                conn.execute(
                    """
                    INSERT INTO bookings
                    (pnr, train_number, from_code, to_code, travel_date, coach_class, status, base_fare, gst_amount, total_fare, refund_amount, contact_email, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    sb[:-1],
                )
                for p in pax_list:
                    conn.execute(
                        """
                        INSERT INTO passengers
                        (pnr, name, age, gender, berth_preference, coach, seat_number, berth_allocated, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (sb[0], *p),
                    )
