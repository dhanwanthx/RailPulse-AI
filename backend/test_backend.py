"""Pytest suite covering search, live GPS tracking, booking lifecycle, and AI concierge."""

import os
import tempfile

from fastapi.testclient import TestClient

# Use an isolated temporary database for tests
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_PATH"] = _tmp_db.name
os.environ["GEMINI_API_KEY"] = ""

import database  # noqa: E402
database.DATABASE_PATH = _tmp_db.name

from main import app  # noqa: E402


def test_health_and_stations():
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["ai"]["mode"] == "demo"

        st = client.get("/api/stations")
        assert st.status_code == 200
        codes = {s["code"] for s in st.json()["stations"]}
        assert {"NDLS", "MMCT", "BSB", "SBC", "MAS", "HWH"}.issubset(codes)


def test_search_trains_intermediate_and_aliases():
    with TestClient(app) as client:
        r = client.get("/api/trains/search?origin=mumbai&destination=delhi")
        assert r.status_code == 200
        results = r.json()["results"]
        assert any(t["train_number"] == "12951" for t in results)

        # Intermediate stop search (Kota to New Delhi)
        r2 = client.get("/api/trains/search?origin=KOTA&destination=NDLS")
        assert r2.status_code == 200
        assert any(t["train_number"] == "12951" for t in r2.json()["results"])


def test_live_tracking_and_clock_controls():
    with TestClient(app) as client:
        r = client.get("/api/trains/live")
        assert r.status_code == 200
        trains = r.json()["trains"]
        assert len(trains) >= 6
        t0 = trains[0]
        assert 6.0 <= t0["lat"] <= 36.0
        assert 68.0 <= t0["lng"] <= 96.0
        assert len(t0["timeline"]) >= 3
        assert len(t0["route_points"]) >= 10

        # Advance virtual clock and verify train moves
        before = client.get("/api/trains/12951/live").json()
        clk = client.post("/api/tracking/clock", json={"advance_minutes": 45, "paused": True})
        assert clk.status_code == 200
        after = client.get("/api/trains/12951/live").json()
        assert (before["lat"], before["lng"]) != (after["lat"], after["lng"])


def test_booking_lifecycle_and_cancellation():
    with TestClient(app) as client:
        payload = {
            "train_number": "22436",
            "from_station": "NDLS",
            "to_station": "BSB",
            "travel_date": "2026-12-25",
            "coach_class": "CC",
            "contact_email": "test@example.in",
            "passengers": [
                {"name": "Ananya Sharma", "age": 29, "gender": "Female", "berth_preference": "Window"},
                {"name": "Vikram Sharma", "age": 31, "gender": "Male", "berth_preference": "Aisle"},
            ],
        }
        create = client.post("/api/bookings", json=payload)
        assert create.status_code == 201
        booking = create.json()["booking"]
        pnr = booking["pnr"]
        assert len(pnr) == 10
        assert booking["status"] == "CONFIRMED"
        assert len(booking["passengers"]) == 2
        assert booking["passengers"][0]["berth_allocated"] == "Window"

        lookup = client.get(f"/api/bookings/{pnr}")
        assert lookup.status_code == 200
        assert lookup.json()["booking"]["pnr"] == pnr
        assert lookup.json()["live_train"]["train_number"] == "22436"

        cancel = client.post(f"/api/bookings/{pnr}/cancel")
        assert cancel.status_code == 200
        assert cancel.json()["booking"]["status"] == "CANCELLED"
        assert cancel.json()["booking"]["refund_amount"] > 0


def test_ai_assistant_tools_in_demo_mode():
    with TestClient(app) as client:
        # Location query
        r1 = client.post("/api/ai/chat", json={"message": "Where is train 12951 right now?"})
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["tool_calls"][0]["tool"] == "get_live_train_location"
        assert any(c["type"] == "train_location" for c in b1["cards"])

        # Search query
        r2 = client.post("/api/ai/chat", json={"message": "Find trains from Delhi to Varanasi"})
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["tool_calls"][0]["tool"] == "search_trains"
        assert any(c["type"] == "train_list" for c in b2["cards"])

        # PNR lookup
        r3 = client.post("/api/ai/chat", json={"message": "Check PNR 4218736490"})
        assert r3.status_code == 200
        b3 = r3.json()
        assert b3["tool_calls"][0]["tool"] == "check_pnr_status"
        assert any(c["type"] == "pnr_status" for c in b3["cards"])

        # Direct chat booking
        r4 = client.post(
            "/api/ai/chat",
            json={"message": "Book 12951 from Mumbai to Delhi in 2A for Meera Iyer age 27"},
        )
        assert r4.status_code == 200
        b4 = r4.json()
        assert b4["tool_calls"][0]["tool"] == "book_ticket"
        assert any(c["type"] == "booking_ticket" for c in b4["cards"])
