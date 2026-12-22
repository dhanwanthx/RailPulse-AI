"""Gen-AI railway concierge powered by Google Gemini (google-genai) with real tool calling
and an intelligent built-in Demo AI mode when GEMINI_API_KEY is not configured.
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any

from booking import (
    cancel_booking,
    create_booking,
    estimate_fare,
    get_booking_by_pnr,
    search_trains,
)
from tracker import tracker

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"

SYSTEM_INSTRUCTION = """You are RailPulse AI, a crisp, helpful Indian Railways travel & live-tracking concierge.
You have real tools to search trains, inspect exact simulated live GPS positions/speed/ETA/delays,
look up PNRs, estimate fares, book tickets, and cancel tickets.
Always call the appropriate tool before stating train positions, schedules, availability, fares, or PNR status.
Clearly mention that live GPS coordinates are simulated real-time telemetry along real Indian Railways routes.
Be concise, accurate, and friendly. Format currency in INR (₹)."""

CITY_KEYWORDS = {
    "new delhi": "NDLS",
    "delhi": "NDLS",
    "ndls": "NDLS",
    "mumbai": "MMCT",
    "bombay": "MMCT",
    "mmct": "MMCT",
    "bengaluru": "SBC",
    "bangalore": "SBC",
    "sbc": "SBC",
    "mysuru": "MYS",
    "mysore": "MYS",
    "mys": "MYS",
    "chennai": "MAS",
    "madras": "MAS",
    "mas": "MAS",
    "howrah": "HWH",
    "kolkata": "HWH",
    "hwh": "HWH",
    "varanasi": "BSB",
    "benares": "BSB",
    "bsb": "BSB",
    "prayagraj": "PRYJ",
    "allahabad": "PRYJ",
    "pryj": "PRYJ",
    "kanpur": "CNB",
    "cnb": "CNB",
    "bhopal": "BPL",
    "bpl": "BPL",
    "agra": "AGC",
    "agc": "AGC",
    "gwalior": "GWL",
    "gwl": "GWL",
    "jhansi": "VGLJ",
    "vglj": "VGLJ",
    "kota": "KOTA",
    "ratlam": "RTM",
    "rtm": "RTM",
    "vadodara": "BRC",
    "baroda": "BRC",
    "brc": "BRC",
    "surat": "ST",
    "bhubaneswar": "BBS",
    "bbs": "BBS",
    "visakhapatnam": "VSKP",
    "vizag": "VSKP",
    "vskp": "VSKP",
    "vijayawada": "BZA",
    "bza": "BZA",
    "gaya": "GAYA",
    "dhanbad": "DHN",
    "dhn": "DHN",
    "solapur": "SUR",
    "sur": "SUR",
    "manmad": "MMR",
    "mmr": "MMR",
    "bhusaval": "BSL",
    "bsl": "BSL",
    "katpadi": "KPD",
    "kpd": "KPD",
    "dharmavaram": "DMM",
    "dmm": "DMM",
    "ddu": "DDU",
}

TRAIN_NAME_HINTS = {
    "vande bharat": "22436",
    "mumbai rajdhani": "12951",
    "new delhi rajdhani": "12952",
    "delhi rajdhani": "12952",
    "howrah rajdhani": "12301",
    "bhopal shatabdi": "12002",
    "mysuru shatabdi": "12008",
    "mysore shatabdi": "12008",
    "coromandel": "12840",
    "karnataka express": "12627",
    "karnataka": "12627",
    "rajdhani": "12951",
    "shatabdi": "12002",
}


def get_ai_status() -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    return {
        "mode": "gemini" if api_key else "demo",
        "model": model if api_key else "railpulse-demo-agent",
        "gemini_configured": bool(api_key),
    }


def _strip_geometry(pos: dict[str, Any]) -> dict[str, Any]:
    slim = dict(pos)
    slim.pop("route_points", None)
    slim.pop("traveled_points", None)
    return slim


def _run_tool(name: str, args: dict[str, Any], trace: list[dict[str, Any]], cards: list[dict[str, Any]]) -> dict[str, Any]:
    """Execute a real backend tool and record both trace metadata and rich UI cards."""
    try:
        if name == "search_trains":
            res = search_trains(
                origin=args.get("origin"),
                destination=args.get("destination"),
                travel_date=args.get("travel_date"),
            )
            trace.append({
                "tool": name,
                "args": args,
                "summary": f"Found {len(res['results'])} train(s)",
            })
            if res["results"]:
                cards.append({"type": "train_list", "data": res})
            return res

        if name == "get_live_train_location":
            query = str(args.get("train_query", "")).strip()
            pos = tracker.get_train_position(query)
            if not pos:
                trace.append({"tool": name, "args": args, "summary": "No matching train found"})
                return {"error": f"No train matched '{query}'."}
            slim = _strip_geometry(pos)
            trace.append({
                "tool": name,
                "args": args,
                "summary": f"{pos['train_number']} at {pos['lat']:.4f}, {pos['lng']:.4f} ({pos['speed_kmh']} km/h)",
            })
            cards.append({"type": "train_location", "data": slim})
            return slim

        if name == "list_all_running_trains":
            snap = tracker.get_all_positions(include_geometry=False)
            trace.append({
                "tool": name,
                "args": args,
                "summary": f"Fetched telemetry for {len(snap['trains'])} trains",
            })
            cards.append({"type": "fleet_status", "data": snap["trains"]})
            return {
                "clock": snap["clock"],
                "trains": [
                    {
                        "train_number": t["train_number"],
                        "train_name": t["train_name"],
                        "status": t["status"],
                        "delay_minutes": t["delay_minutes"],
                        "speed_kmh": t["speed_kmh"],
                        "nearest_landmark": t["nearest_landmark"],
                        "progress_pct": t["progress_pct"],
                    }
                    for t in snap["trains"]
                ],
            }

        if name == "check_pnr_status":
            pnr = str(args.get("pnr", "")).strip()
            booking = get_booking_by_pnr(pnr)
            if not booking:
                trace.append({"tool": name, "args": args, "summary": f"PNR {pnr} not found"})
                return {"error": f"PNR {pnr} was not found."}
            live = tracker.get_train_position(booking["train_number"])
            trace.append({
                "tool": name,
                "args": args,
                "summary": f"PNR {booking['pnr']} · {booking['status']}",
            })
            cards.append({"type": "pnr_status", "data": booking})
            return {"booking": booking, "live_train": _strip_geometry(live) if live else None}

        if name == "estimate_fare":
            res = estimate_fare(
                train_number=str(args.get("train_number", "")),
                coach_class=str(args.get("coach_class", "3A")),
                passenger_count=int(args.get("passenger_count", 1)),
                origin=args.get("origin"),
                destination=args.get("destination"),
            )
            trace.append({
                "tool": name,
                "args": args,
                "summary": f"Total ₹{res['total_fare']:,.0f} ({res['coach_class']})",
            })
            cards.append({"type": "fare_quote", "data": res})
            return res

        if name == "book_ticket":
            booking = create_booking(
                train_number=str(args.get("train_number", "")),
                from_station=str(args.get("from_station", "")),
                to_station=str(args.get("to_station", "")),
                travel_date=str(args.get("travel_date") or datetime.now().strftime("%Y-%m-%d")),
                coach_class=str(args.get("coach_class", "3A")),
                passengers=args.get("passengers", []),
                contact_email=args.get("contact_email"),
            )
            trace.append({
                "tool": name,
                "args": {"train_number": booking["train_number"], "class": booking["coach_class"]},
                "summary": f"Confirmed PNR {booking['pnr']}",
            })
            cards.append({"type": "booking_ticket", "data": booking})
            return booking

        if name == "cancel_ticket":
            cancelled = cancel_booking(str(args.get("pnr", "")))
            trace.append({
                "tool": name,
                "args": args,
                "summary": f"Cancelled PNR {cancelled['pnr']} (refund ₹{cancelled['refund_amount']:,.0f})",
            })
            cards.append({"type": "pnr_status", "data": cancelled})
            return cancelled

        return {"error": f"Unknown tool: {name}"}
    except Exception as exc:
        trace.append({"tool": name, "args": args, "summary": f"Error: {exc}"})
        return {"error": str(exc)}


def _call_gemini(message: str, history: list[dict[str, str]]) -> dict[str, Any]:
    """Execute chat turn using Google Gemini SDK with real function calling."""
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    client = genai.Client(api_key=api_key)

    trace: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []

    def tool_search_trains(origin: str = "", destination: str = "", travel_date: str = "") -> dict:
        """Search available trains between origin and destination stations."""
        return _run_tool(
            "search_trains",
            {"origin": origin or None, "destination": destination or None, "travel_date": travel_date or None},
            trace,
            cards,
        )

    def tool_get_live_train_location(train_query: str) -> dict:
        """Get the exact simulated real-time GPS location, speed, delay, next station, and ETA of a train by number or name."""
        return _run_tool("get_live_train_location", {"train_query": train_query}, trace, cards)

    def tool_list_all_running_trains() -> dict:
        """List live running status, delay minutes, speed, and position of all tracked trains."""
        return _run_tool("list_all_running_trains", {}, trace, cards)

    def tool_check_pnr_status(pnr: str) -> dict:
        """Look up a booking by its 10-digit PNR along with its train's live location."""
        return _run_tool("check_pnr_status", {"pnr": pnr}, trace, cards)

    def tool_estimate_fare(
        train_number: str,
        coach_class: str,
        passenger_count: int = 1,
        origin: str = "",
        destination: str = "",
    ) -> dict:
        """Calculate exact fare breakdown including reservation fee and GST for a train journey."""
        return _run_tool(
            "estimate_fare",
            {
                "train_number": train_number,
                "coach_class": coach_class,
                "passenger_count": passenger_count,
                "origin": origin or None,
                "destination": destination or None,
            },
            trace,
            cards,
        )

    def tool_book_ticket(
        train_number: str,
        from_station: str,
        to_station: str,
        coach_class: str,
        passenger_name: str,
        passenger_age: int = 28,
        passenger_gender: str = "Other",
        berth_preference: str = "Lower",
        travel_date: str = "",
    ) -> dict:
        """Create a confirmed railway ticket booking and return the generated PNR ticket."""
        return _run_tool(
            "book_ticket",
            {
                "train_number": train_number,
                "from_station": from_station,
                "to_station": to_station,
                "coach_class": coach_class,
                "travel_date": travel_date or datetime.now().strftime("%Y-%m-%d"),
                "passengers": [
                    {
                        "name": passenger_name,
                        "age": passenger_age,
                        "gender": passenger_gender,
                        "berth_preference": berth_preference,
                    }
                ],
            },
            trace,
            cards,
        )

    def tool_cancel_ticket(pnr: str) -> dict:
        """Cancel a confirmed booking by PNR and calculate the refund."""
        return _run_tool("cancel_ticket", {"pnr": pnr}, trace, cards)

    contents: list[Any] = []
    for item in history[-8:]:
        role = "model" if item.get("role") == "assistant" else "user"
        text = str(item.get("content", "")).strip()
        if text:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=message)]))

    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.3,
            tools=[
                tool_search_trains,
                tool_get_live_train_location,
                tool_list_all_running_trains,
                tool_check_pnr_status,
                tool_estimate_fare,
                tool_book_ticket,
                tool_cancel_ticket,
            ],
        ),
    )

    return {
        "reply": response.text or "I processed your request using the live railway tools.",
        "mode": "gemini",
        "model": model,
        "tool_calls": trace,
        "cards": cards,
    }


def _extract_stations(text: str) -> list[str]:
    low = text.lower()
    matches: list[tuple[int, str]] = []
    # Check longest keys first so "new delhi" matches before "delhi"
    for kw in sorted(CITY_KEYWORDS.keys(), key=len, reverse=True):
        pattern = r"\b" + re.escape(kw) + r"\b"
        m = re.search(pattern, low)
        if m:
            code = CITY_KEYWORDS[kw]
            # Avoid duplicating same station matched by overlapping alias
            if not any(pos <= m.start() < pos + 12 and c == code for pos, c in matches):
                matches.append((m.start(), code))
    matches.sort(key=lambda x: x[0])
    ordered: list[str] = []
    for _, c in matches:
        if c not in ordered:
            ordered.append(c)
    return ordered


def _extract_train_query(text: str) -> str | None:
    num_match = re.search(r"\b(\d{5})\b", text)
    if num_match:
        return num_match.group(1)
    low = text.lower()
    for name_hint, num in sorted(TRAIN_NAME_HINTS.items(), key=len, reverse=True):
        if name_hint in low:
            return num
    return None


def _run_demo_agent(message: str, warning: str | None = None) -> dict[str, Any]:
    """Smart intent-routed demo agent that invokes the exact same real backend tools."""
    low = message.lower().strip()
    trace: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []

    pnr_match = re.search(r"\b(\d{10})\b", message)
    train_query = _extract_train_query(message)
    stations = _extract_stations(message)
    cls_match = re.search(r"\b(1a|2a|3a|sl|cc|ec)\b", low)
    date_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", message)

    # 1. Cancel PNR
    if "cancel" in low and pnr_match:
        res = _run_tool("cancel_ticket", {"pnr": pnr_match.group(1)}, trace, cards)
        if "error" in res:
            reply = f"I couldn't cancel that booking: {res['error']}"
        else:
            reply = (
                f"Done — **PNR `{res['pnr']}`** on **{res['train_number']} {res['train_name']}** has been cancelled. "
                f"Estimated refund: **₹{res['refund_amount']:,.0f}** (original fare ₹{res['total_fare']:,.0f})."
            )
    # 2. PNR status lookup
    elif pnr_match or ("pnr" in low and not any(w in low for w in ["book", "reserve"])):
        if pnr_match:
            res = _run_tool("check_pnr_status", {"pnr": pnr_match.group(1)}, trace, cards)
            if "error" in res:
                reply = f"I checked our reservation database, and **PNR `{pnr_match.group(1)}`** wasn't found. Try one of the seeded PNRs like `4218736490`, `6849102537`, or `8352041976`."
            else:
                b = res["booking"]
                lt = res.get("live_train")
                live_line = ""
                if lt:
                    live_line = (
                        f" Right now **{lt['train_number']}** is at `{lt['lat']:.4f}, {lt['lng']:.4f}` "
                        f"({lt['nearest_landmark']}), running at **{lt['speed_kmh']} km/h** ({lt['status']})."
                    )
                reply = (
                    f"**PNR `{b['pnr']}`** is **{b['status']}** for **{b['train_number']} {b['train_name']}** "
                    f"({b['from_station']['code']} → {b['to_station']['code']}, {b['travel_date']}, class **{b['coach_class']}**).{live_line}"
                )
        else:
            reply = "Share a 10-digit PNR number (for example, `4218736490` or `6849102537`) and I'll fetch its confirmation status plus the train's live GPS location."
    # 3. Direct booking intent
    elif any(w in low for w in ["book", "reserve ticket", "buy ticket"]):
        if train_query and len(stations) >= 2:
            coach_class = cls_match.group(1).upper() if cls_match else "2A"
            # Try to extract passenger name after "for"
            name_m = re.search(r"\bfor\s+([A-Za-z][A-Za-z\s]{1,28}?)(?:\s+age|\s*,|\s+on|\s+in|\s+berth|$)", message, re.IGNORECASE)
            pax_name = name_m.group(1).strip().title() if name_m else "Guest Traveller"
            age_m = re.search(r"\bage\s*(\d{1,2})\b", low)
            pax_age = int(age_m.group(1)) if age_m else 28
            berth = "Window" if coach_class in ("CC", "EC") else "Lower"
            if "upper" in low:
                berth = "Upper"
            elif "side lower" in low:
                berth = "Side Lower"
            elif "aisle" in low:
                berth = "Aisle"
            res = _run_tool(
                "book_ticket",
                {
                    "train_number": train_query,
                    "from_station": stations[0],
                    "to_station": stations[1],
                    "travel_date": date_match.group(1) if date_match else datetime.now().strftime("%Y-%m-%d"),
                    "coach_class": coach_class,
                    "passengers": [{"name": pax_name, "age": pax_age, "gender": "Other", "berth_preference": berth}],
                },
                trace,
                cards,
            )
            if "error" in res:
                reply = f"I couldn't complete that booking: {res['error']} Try searching trains first to pick a valid class or route."
            else:
                p0 = res["passengers"][0]
                reply = (
                    f"Ticket confirmed! **PNR `{res['pnr']}`** on **{res['train_number']} {res['train_name']}** "
                    f"({res['from_station']['code']} → {res['to_station']['code']}, {res['travel_date']}). "
                    f"Seat **{p0['coach']}-{p0['seat_number']} ({p0['berth_allocated']})** assigned to **{p0['name']}**. "
                    f"Total fare: **₹{res['total_fare']:,.0f}**."
                )
        elif len(stations) >= 2:
            res = _run_tool(
                "search_trains",
                {"origin": stations[0], "destination": stations[1], "travel_date": date_match.group(1) if date_match else None},
                trace,
                cards,
            )
            if res["results"]:
                first = res["results"][0]
                reply = (
                    f"Here are the trains from **{stations[0]}** to **{stations[1]}**. "
                    f"To book right here in chat, say something like: *\"Book {first['train_number']} from {stations[0]} to {stations[1]} in {first['classes'][0]['class_code']} for Ananya Verma age 27\"*, "
                    f"or tap **Book** on any card below."
                )
            else:
                reply = f"No direct trains found from **{stations[0]}** to **{stations[1]}** in our network yet. Try NDLS ↔ MMCT, NDLS ↔ BSB, NDLS ↔ BPL, MAS ↔ SBC, or MAS ↔ HWH."
        else:
            reply = (
                "I can book your ticket right away! Tell me the train number, route, class, and passenger name — for example:\n"
                "*\"Book 12951 from Mumbai to Delhi in 2A for Aarav Shah age 31\"*"
            )
    # 4. Fare estimate
    elif any(w in low for w in ["fare", "price", "cost", "how much"]) and train_query:
        coach = cls_match.group(1).upper() if cls_match else "3A"
        pax_m = re.search(r"(\d)\s*(?:passenger|pax|people|ticket|adult)", low)
        pax_cnt = int(pax_m.group(1)) if pax_m else 1
        res = _run_tool(
            "estimate_fare",
            {
                "train_number": train_query,
                "coach_class": coach,
                "passenger_count": pax_cnt,
                "origin": stations[0] if len(stations) >= 2 else None,
                "destination": stations[1] if len(stations) >= 2 else None,
            },
            trace,
            cards,
        )
        if "error" in res:
            reply = f"Couldn't calculate that fare: {res['error']}"
        else:
            reply = (
                f"Estimated fare for **{res['train_number']} {res['train_name']}** ({res['coach_class']} · {res['from_code']} → {res['to_code']}, "
                f"{res['distance_km']} km, {pax_cnt} passenger{'s' if pax_cnt > 1 else ''}): "
                f"**₹{res['total_fare']:,.0f}** (Base ₹{res['base_fare']:,.0f} + GST ₹{res['gst_amount']:,.0f})."
            )
    # 5. Live fleet / delays
    elif any(w in low for w in ["delay", "delayed", "late", "all train", "running train", "fleet", "status of all", "on time"]):
        res = _run_tool("list_all_running_trains", {}, trace, cards)
        delayed = [t for t in res["trains"] if t["delay_minutes"] >= 10]
        on_time = [t for t in res["trains"] if t["delay_minutes"] < 10]
        if "delay" in low or "late" in low:
            if delayed:
                bullets = ", ".join(f"**{t['train_number']} {t['train_name']}** (+{t['delay_minutes']}m)" for t in delayed)
                reply = f"Currently **{len(delayed)} train(s)** are running 10+ minutes behind schedule: {bullets}. The other **{len(on_time)} trains** are on time or within minor margin. *(Simulated real-time telemetry)*"
            else:
                reply = "Good news — all tracked trains are running on time right now! *(Simulated real-time telemetry)*"
        else:
            reply = f"Tracking **{len(res['trains'])} live trains** across India right now — **{len(on_time)} on time** and **{len(delayed)} delayed**. Tap any train below to jump the map to its exact GPS pin. *(Simulated real-time telemetry)*"
    # 6. Exact train location query
    elif train_query or any(w in low for w in ["where is", "track", "location", "position", "eta", "speed", "live"]):
        if train_query:
            res = _run_tool("get_live_train_location", {"train_query": train_query}, trace, cards)
            if "error" in res:
                reply = f"I couldn't locate that train: {res['error']}"
            else:
                delay_txt = "on time" if res["delay_minutes"] < 5 else f"delayed by {res['delay_minutes']} min"
                reply = (
                    f"**{res['train_number']} {res['train_name']}** is currently at **`{res['lat']:.4f}°N, {res['lng']:.4f}°E`**, "
                    f"moving **{res['heading']}** at **{res['speed_kmh']} km/h** ({delay_txt}).\n\n"
                    f"📍 {res['nearest_landmark']}\n"
                    f"⏱ Next stop **{res['next_station']['name']}** (PF {res['next_station']['platform']}) ETA **{res['eta_next_clock']}** · "
                    f"Journey **{res['progress_pct']}%** complete. *(Simulated real-time telemetry)*"
                )
        else:
            res = _run_tool("list_all_running_trains", {}, trace, cards)
            reply = "Which train would you like to pinpoint? Ask for a number like `12951`, `22436`, `12002`, or a name like *Vande Bharat* or *Howrah Rajdhani*. Here's the live fleet overview:"
    # 7. Route search
    elif len(stations) >= 2 or any(w in low for w in ["find train", "search train", "trains from", "trains to", "route", "go from"]):
        origin = stations[0] if len(stations) >= 1 else None
        dest = stations[1] if len(stations) >= 2 else None
        res = _run_tool(
            "search_trains",
            {"origin": origin, "destination": dest, "travel_date": date_match.group(1) if date_match else None},
            trace,
            cards,
        )
        if res["results"]:
            reply = f"I found **{len(res['results'])} train(s)** matching your route on **{res['travel_date']}**. Compare fares, check live availability, or jump straight to booking below."
        else:
            reply = "No direct trains matched that corridor in our seeded network. Popular routes include **Delhi → Mumbai**, **Delhi → Varanasi**, **Delhi → Bhopal**, **Chennai → Bengaluru**, **Howrah → Delhi**, and **Bengaluru → Delhi**."
    # 8. Greeting / help fallback
    else:
        reply = (
            "I'm **RailPulse AI**, your railway booking & live tracking assistant. Here's what I can do right now:\n"
            "• **Pinpoint a train** — *\"Where is 22436 Vande Bharat right now?\"*\n"
            "• **Search routes** — *\"Trains from New Delhi to Mumbai\"*\n"
            "• **Check a PNR** — *\"Check PNR 4218736490\"*\n"
            "• **Estimate fares** — *\"Fare for 12951 2A for 2 passengers\"*\n"
            "• **Book tickets** — *\"Book 12951 from Mumbai to Delhi in 2A for Meera Iyer age 29\"*\n"
            "• **Delay overview** — *\"Which trains are delayed?\"*"
        )

    return {
        "reply": reply,
        "mode": "demo",
        "model": "railpulse-demo-agent",
        "warning": warning,
        "tool_calls": trace,
        "cards": cards,
    }


def chat_with_assistant(message: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            return _call_gemini(message, history or [])
        except Exception as exc:
            return _run_demo_agent(
                message,
                warning=f"Gemini API call failed ({type(exc).__name__}); responded with built-in Demo AI tools.",
            )
    return _run_demo_agent(message)
