"""Real-time GPS train tracking simulation engine with great-circle interpolation.

NOTE: Coordinates and schedules mirror real Indian Railways stations, while live train
telemetry (position, speed, delay drift) is deterministically simulated so the app
works smoothly out of the box without requiring a paid external NTES feed.
"""

from __future__ import annotations

import math
import threading
import time
from datetime import datetime, timedelta
from typing import Any

from database import db_session

EARTH_RADIUS_KM = 6371.0
CARDINAL_DIRS = [
    "N", "NNE", "NE", "ENE",
    "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW",
    "W", "WNW", "NW", "NNW",
]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def calculate_bearing(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lng2 - lng1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def bearing_to_cardinal(bearing: float) -> str:
    idx = int(((bearing + 11.25) % 360.0) / 22.5)
    return CARDINAL_DIRS[idx]


def interpolate_point(
    lat1: float, lng1: float, lat2: float, lng2: float, frac: float
) -> tuple[float, float]:
    """Great-circle interpolation (slerp) between two lat/lng points."""
    frac = max(0.0, min(1.0, frac))
    if frac == 0.0:
        return lat1, lng1
    if frac == 1.0:
        return lat2, lng2

    p1, l1 = math.radians(lat1), math.radians(lng1)
    p2, l2 = math.radians(lat2), math.radians(lng2)
    d = haversine_km(lat1, lng1, lat2, lng2) / EARTH_RADIUS_KM
    if d < 1e-9:
        return lat1, lng1

    sin_d = math.sin(d)
    a = math.sin((1.0 - frac) * d) / sin_d
    b = math.sin(frac * d) / sin_d
    x = a * math.cos(p1) * math.cos(l1) + b * math.cos(p2) * math.cos(l2)
    y = a * math.cos(p1) * math.sin(l1) + b * math.cos(p2) * math.sin(l2)
    z = a * math.sin(p1) + b * math.sin(p2)
    lat = math.degrees(math.atan2(z, math.sqrt(x * x + y * y)))
    lng = math.degrees(math.atan2(y, x))
    return lat, lng


def format_clock_time(dep_hour: int, dep_minute: int, offset_min: float) -> str:
    base = datetime.now().replace(hour=dep_hour, minute=dep_minute, second=0, microsecond=0)
    dt = base + timedelta(minutes=int(round(offset_min)))
    day_diff = (dt.date() - base.date()).days
    suffix = f" (+{day_diff})" if day_diff > 0 else ""
    return f"{dt.strftime('%H:%M')}{suffix}"


def _build_curved_segment(
    s1: dict[str, Any], s2: dict[str, Any], steps: int = 8
) -> list[list[float]]:
    """Create subtly natural rail corridor waypoints between two stations."""
    pts: list[list[float]] = []
    lat1, lng1 = s1["lat"], s1["lng"]
    lat2, lng2 = s2["lat"], s2["lng"]
    dist = haversine_km(lat1, lng1, lat2, lng2)
    # Perpendicular unit vector in degree space for gentle rail curvature
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    norm = math.hypot(dlat, dlng) or 1.0
    # Deterministic slight bend based on station codes
    seed_sign = 1.0 if (hash(s1["code"] + s2["code"]) % 2 == 0) else -1.0
    bend_amp = min(0.06, dist * 0.00018) * seed_sign

    for i in range(steps + 1):
        t = i / steps
        lat, lng = interpolate_point(lat1, lng1, lat2, lng2, t)
        offset = math.sin(math.pi * t) * bend_amp
        pts.append([round(lat - (dlng / norm) * offset, 6), round(lng + (dlat / norm) * offset, 6)])
    return pts


def _sample_polyline(points: list[list[float]], frac: float) -> tuple[float, float, float]:
    """Sample exact lat, lng, bearing at fractional distance along a polyline."""
    frac = max(0.0, min(1.0, frac))
    if len(points) < 2:
        return points[0][0], points[0][1], 0.0

    cum = [0.0]
    for i in range(1, len(points)):
        cum.append(cum[-1] + haversine_km(points[i - 1][0], points[i - 1][1], points[i][0], points[i][1]))
    total = cum[-1] or 1.0
    target = frac * total

    for i in range(1, len(points)):
        if cum[i] >= target or i == len(points) - 1:
            seg_len = (cum[i] - cum[i - 1]) or 1.0
            local_t = max(0.0, min(1.0, (target - cum[i - 1]) / seg_len))
            lat, lng = interpolate_point(points[i - 1][0], points[i - 1][1], points[i][0], points[i][1], local_t)
            bearing = calculate_bearing(points[i - 1][0], points[i - 1][1], points[i][0], points[i][1])
            return lat, lng, bearing
    return points[-1][0], points[-1][1], 0.0


class LiveTracker:
    """Thread-safe virtual clock and real-time train position calculator."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._speed_multiplier: float = 60.0  # 1 real second = 1 simulated minute by default
        self._paused: bool = False
        self._virtual_minutes: float = 0.0
        self._last_wall: float = time.monotonic()

    def _tick_locked(self) -> float:
        now = time.monotonic()
        elapsed_sec = now - self._last_wall
        self._last_wall = now
        if not self._paused:
            self._virtual_minutes += (elapsed_sec / 60.0) * self._speed_multiplier
        return self._virtual_minutes

    def get_clock_state(self) -> dict[str, Any]:
        with self._lock:
            vmin = self._tick_locked()
            return {
                "virtual_minutes_elapsed": round(vmin, 2),
                "speed_multiplier": self._speed_multiplier,
                "paused": self._paused,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "telemetry_mode": "SIMULATED_REALTIME",
            }

    def update_clock(
        self,
        speed_multiplier: float | None = None,
        paused: bool | None = None,
        reset: bool = False,
        advance_minutes: float | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._tick_locked()
            if speed_multiplier is not None:
                self._speed_multiplier = max(1.0, min(600.0, float(speed_multiplier)))
            if paused is not None:
                self._paused = bool(paused)
            if reset:
                self._virtual_minutes = 0.0
            if advance_minutes is not None:
                self._virtual_minutes += float(advance_minutes)
            return {
                "virtual_minutes_elapsed": round(self._virtual_minutes, 2),
                "speed_multiplier": self._speed_multiplier,
                "paused": self._paused,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "telemetry_mode": "SIMULATED_REALTIME",
            }

    def _load_train_data(self, train_number: str | None = None) -> list[dict[str, Any]]:
        with db_session() as conn:
            if train_number:
                t_rows = conn.execute(
                    "SELECT * FROM trains WHERE number = ?", (train_number,)
                ).fetchall()
            else:
                t_rows = conn.execute("SELECT * FROM trains ORDER BY number").fetchall()

            trains = []
            for tr in t_rows:
                stops_rows = conn.execute(
                    """
                    SELECT ts.*, s.name AS station_name, s.state, s.lat, s.lng, s.zone
                    FROM train_schedules ts
                    JOIN stations s ON s.code = ts.station_code
                    WHERE ts.train_number = ?
                    ORDER BY ts.stop_seq
                    """,
                    (tr["number"],),
                ).fetchall()
                stops = [
                    {
                        "seq": r["stop_seq"],
                        "code": r["station_code"],
                        "name": r["station_name"],
                        "state": r["state"],
                        "zone": r["zone"],
                        "lat": r["lat"],
                        "lng": r["lng"],
                        "arr_min": r["arr_min"],
                        "dep_min": r["dep_min"],
                        "distance_km": r["distance_km"],
                        "platform": r["platform"],
                    }
                    for r in stops_rows
                ]
                item = dict(tr)
                item["stops"] = stops
                trains.append(item)
            return trains

    def _compute_train_state(self, train: dict[str, Any], vmin: float) -> dict[str, Any]:
        stops = train["stops"]
        total_duration = float(stops[-1]["arr_min"])
        total_km = float(stops[-1]["distance_km"])
        # Continuous cycle with a 25-minute terminus turnaround
        cycle = total_duration + 25.0
        elapsed = (train["start_offset_min"] + vmin) % cycle

        # Smooth slight delay variation (+/- 2 min oscillation)
        delay_drift = round(math.sin((vmin + len(train["number"]) * 7) / 45.0) * 2)
        delay_min = max(0, int(train["base_delay_min"]) + (delay_drift if train["base_delay_min"] > 0 else 0))

        # Precompute route corridor polyline per leg
        leg_polylines: list[list[list[float]]] = []
        full_route: list[list[float]] = []
        for i in range(len(stops) - 1):
            seg = _build_curved_segment(stops[i], stops[i + 1], steps=8)
            leg_polylines.append(seg)
            full_route.extend(seg if i == 0 else seg[1:])

        # Determine exact leg or dwell
        current_station: dict[str, Any] | None = None
        last_station = stops[0]
        next_station = stops[-1]
        leg_index = 0
        leg_frac = 0.0
        speed_kmh = 0.0
        status = "Running On Time"
        km_covered = 0.0
        lat, lng = stops[0]["lat"], stops[0]["lng"]
        bearing = calculate_bearing(stops[0]["lat"], stops[0]["lng"], stops[1]["lat"], stops[1]["lng"])
        traveled_poly: list[list[float]] = [full_route[0]]

        if elapsed >= total_duration:
            # At final terminus awaiting turnaround
            current_station = stops[-1]
            last_station = stops[-1]
            next_station = stops[-1]
            km_covered = total_km
            lat, lng = stops[-1]["lat"], stops[-1]["lng"]
            leg_index = len(stops) - 1
            leg_frac = 1.0
            speed_kmh = 0.0
            status = "Arrived at Terminus"
            traveled_poly = list(full_route)
        else:
            found = False
            for i, stop in enumerate(stops):
                # Station dwell window
                if i < len(stops) - 1 and stop["arr_min"] <= elapsed < stop["dep_min"]:
                    current_station = stop
                    last_station = stop
                    next_station = stops[i + 1]
                    leg_index = i
                    leg_frac = 0.0
                    km_covered = float(stop["distance_km"])
                    lat, lng = stop["lat"], stop["lng"]
                    bearing = calculate_bearing(stop["lat"], stop["lng"], stops[i + 1]["lat"], stops[i + 1]["lng"])
                    speed_kmh = 0.0
                    status = "At Station"
                    found = True
                    # Build traveled poly up to this station
                    traveled_poly = []
                    for k in range(i):
                        traveled_poly.extend(leg_polylines[k] if k == 0 else leg_polylines[k][1:])
                    traveled_poly.append([lat, lng])
                    break

                # Running leg between stop i and i+1
                if i < len(stops) - 1 and stop["dep_min"] <= elapsed < stops[i + 1]["arr_min"]:
                    last_station = stop
                    next_station = stops[i + 1]
                    leg_index = i
                    leg_dur = max(1.0, float(stops[i + 1]["arr_min"] - stop["dep_min"]))
                    leg_frac = (elapsed - stop["dep_min"]) / leg_dur
                    leg_dist = float(stops[i + 1]["distance_km"] - stop["distance_km"])
                    km_covered = float(stop["distance_km"]) + leg_dist * leg_frac

                    # Smooth acceleration/cruising/deceleration curve
                    avg_speed = (leg_dist / (leg_dur / 60.0))
                    cruise_speed = min(float(train["max_speed_kmh"]), avg_speed * 1.16)
                    if leg_frac < 0.12:
                        speed_kmh = cruise_speed * (0.25 + 0.75 * (leg_frac / 0.12))
                    elif leg_frac > 0.88:
                        speed_kmh = cruise_speed * (0.25 + 0.75 * ((1.0 - leg_frac) / 0.12))
                    else:
                        # Minor micro-variation for live feel
                        ripple = math.sin(vmin * 0.8 + i) * 3.5
                        speed_kmh = max(35.0, min(float(train["max_speed_kmh"]), cruise_speed + ripple))

                    lat, lng, bearing = _sample_polyline(leg_polylines[i], leg_frac)

                    # Build traveled polyline accurately up to current pin
                    traveled_poly = []
                    for k in range(i):
                        traveled_poly.extend(leg_polylines[k] if k == 0 else leg_polylines[k][1:])
                    seg_pts = leg_polylines[i]
                    split_idx = max(1, int(leg_frac * (len(seg_pts) - 1)))
                    sub = seg_pts[:split_idx] if i > 0 else seg_pts[:split_idx]
                    traveled_poly.extend(sub[1:] if i > 0 and sub else sub)
                    traveled_poly.append([round(lat, 6), round(lng, 6)])

                    if (1.0 - leg_frac) * leg_dist <= 18.0:
                        status = "Approaching"
                    elif delay_min >= 10:
                        status = "Delayed"
                    else:
                        status = "Running On Time"
                    found = True
                    break

            if not found:
                lat, lng = stops[0]["lat"], stops[0]["lng"]

        dist_to_next = max(0.0, float(next_station["distance_km"]) - km_covered)
        eta_next_min = max(0.0, float(next_station["arr_min"]) - elapsed) if elapsed < total_duration else 0.0
        eta_next_clock = format_clock_time(train["dep_hour"], train["dep_minute"], next_station["arr_min"] + delay_min)
        eta_dest_clock = format_clock_time(train["dep_hour"], train["dep_minute"], stops[-1]["arr_min"] + delay_min)
        progress_pct = round(min(100.0, (km_covered / max(1.0, total_km)) * 100.0), 1)
        cardinal = bearing_to_cardinal(bearing)

        if current_station:
            landmark = f"Halted at {current_station['name']} ({current_station['code']}), Platform {current_station['platform']}"
        else:
            dist_from_last = max(0.0, km_covered - float(last_station["distance_km"]))
            landmark = (
                f"{dist_from_last:.1f} km {cardinal} of {last_station['name']} ({last_station['code']}) · "
                f"{dist_to_next:.1f} km to {next_station['name']} ({next_station['code']})"
            )

        # Build station-by-station live timeline
        timeline = []
        for idx, s in enumerate(stops):
            if elapsed >= s["arr_min"] and (idx == len(stops) - 1 or elapsed >= s["dep_min"]):
                stop_state = "departed" if idx < len(stops) - 1 else "arrived"
            elif current_station and current_station["code"] == s["code"]:
                stop_state = "current"
            elif next_station["code"] == s["code"] and not current_station:
                stop_state = "next"
            else:
                stop_state = "upcoming"

            timeline.append({
                "seq": s["seq"],
                "code": s["code"],
                "name": s["name"],
                "state": s["state"],
                "lat": s["lat"],
                "lng": s["lng"],
                "platform": s["platform"],
                "distance_km": s["distance_km"],
                "scheduled_arrival": "--" if idx == 0 else format_clock_time(train["dep_hour"], train["dep_minute"], s["arr_min"]),
                "scheduled_departure": "--" if idx == len(stops) - 1 else format_clock_time(train["dep_hour"], train["dep_minute"], s["dep_min"]),
                "live_arrival": "--" if idx == 0 else format_clock_time(train["dep_hour"], train["dep_minute"], s["arr_min"] + delay_min),
                "live_departure": "--" if idx == len(stops) - 1 else format_clock_time(train["dep_hour"], train["dep_minute"], s["dep_min"] + delay_min),
                "status": stop_state,
            })

        return {
            "train_number": train["number"],
            "train_name": train["name"],
            "train_type": train["train_type"],
            "max_speed_kmh": train["max_speed_kmh"],
            "runs_days": train["runs_days"],
            "origin": {"code": stops[0]["code"], "name": stops[0]["name"]},
            "destination": {"code": stops[-1]["code"], "name": stops[-1]["name"]},
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "bearing": round(bearing, 1),
            "heading": cardinal,
            "speed_kmh": round(speed_kmh, 1),
            "status": status,
            "delay_minutes": delay_min,
            "km_covered": round(km_covered, 1),
            "total_km": round(total_km, 1),
            "progress_pct": progress_pct,
            "current_station": current_station["name"] if current_station else None,
            "last_station": {"code": last_station["code"], "name": last_station["name"]},
            "next_station": {"code": next_station["code"], "name": next_station["name"], "platform": next_station["platform"]},
            "distance_to_next_km": round(dist_to_next, 1),
            "eta_next_minutes": round(eta_next_min, 1),
            "eta_next_clock": eta_next_clock,
            "eta_destination_clock": eta_dest_clock,
            "nearest_landmark": landmark,
            "telemetry_mode": "SIMULATED_REALTIME",
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "timeline": timeline,
            "route_points": full_route,
            "traveled_points": traveled_poly,
        }

    def get_all_positions(self, include_geometry: bool = True) -> dict[str, Any]:
        with self._lock:
            vmin = self._tick_locked()
            clock = {
                "virtual_minutes_elapsed": round(vmin, 2),
                "speed_multiplier": self._speed_multiplier,
                "paused": self._paused,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "telemetry_mode": "SIMULATED_REALTIME",
            }
        trains = self._load_train_data()
        positions = []
        for t in trains:
            pos = self._compute_train_state(t, vmin)
            if not include_geometry:
                pos.pop("route_points", None)
                pos.pop("traveled_points", None)
            positions.append(pos)
        return {"clock": clock, "trains": positions}

    def get_train_position(self, query: str) -> dict[str, Any] | None:
        q = query.strip().lower()
        with self._lock:
            vmin = self._tick_locked()
        trains = self._load_train_data()
        match = None
        for t in trains:
            if t["number"].lower() == q or q in t["name"].lower():
                match = t
                break
        if not match:
            # Try station or train_type partial match
            for t in trains:
                if q in t["train_type"].lower():
                    match = t
                    break
        if not match:
            return None
        return self._compute_train_state(match, vmin)


tracker = LiveTracker()
