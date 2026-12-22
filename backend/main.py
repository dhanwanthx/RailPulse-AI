"""FastAPI server for RailPulse AI — Railway Booking & Live Train Tracking."""

from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from ai_assistant import chat_with_assistant, get_ai_status
from booking import (
    cancel_booking,
    create_booking,
    estimate_fare,
    get_booking_by_pnr,
    list_bookings,
    list_stations,
    search_trains,
)
from database import init_db
from tracker import tracker


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="RailPulse AI API",
    description="Gen-AI railway booking, PNR management, and real-time simulated GPS train tracking.",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class PassengerInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    age: int = Field(..., ge=1, le=120)
    gender: str = Field(default="Other")
    berth_preference: str = Field(default="No Preference")


class BookingRequest(BaseModel):
    train_number: str
    from_station: str
    to_station: str
    travel_date: str
    coach_class: str
    passengers: list[PassengerInput] = Field(..., min_length=1, max_length=6)
    contact_email: str | None = None


class ClockUpdateRequest(BaseModel):
    speed_multiplier: float | None = Field(default=None, ge=1, le=600)
    paused: bool | None = None
    reset: bool = False
    advance_minutes: float | None = None


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    history: list[ChatMessage] = Field(default_factory=list)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "RailPulse AI",
        "ai": get_ai_status(),
        "clock": tracker.get_clock_state(),
    }


@app.get("/api/stations")
def api_stations() -> dict[str, Any]:
    return {"stations": list_stations()}


@app.get("/api/trains/search")
def api_search_trains(
    origin: str | None = Query(default=None),
    destination: str | None = Query(default=None),
    date: str | None = Query(default=None),
) -> dict[str, Any]:
    return search_trains(origin=origin, destination=destination, travel_date=date)


@app.get("/api/trains/live")
def api_live_trains(geometry: bool = Query(default=True)) -> dict[str, Any]:
    return tracker.get_all_positions(include_geometry=geometry)


@app.get("/api/trains/{train_query}/live")
def api_live_train(train_query: str) -> dict[str, Any]:
    pos = tracker.get_train_position(train_query)
    if not pos:
        raise HTTPException(status_code=404, detail=f"Train '{train_query}' not found.")
    return pos


@app.get("/api/trains/{train_number}/fare")
def api_estimate_fare(
    train_number: str,
    coach_class: str = Query(...),
    passengers: int = Query(default=1, ge=1, le=6),
    origin: str | None = Query(default=None),
    destination: str | None = Query(default=None),
) -> dict[str, Any]:
    try:
        return estimate_fare(
            train_number=train_number,
            coach_class=coach_class,
            passenger_count=passengers,
            origin=origin,
            destination=destination,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/tracking/clock")
def api_update_clock(payload: ClockUpdateRequest) -> dict[str, Any]:
    return tracker.update_clock(
        speed_multiplier=payload.speed_multiplier,
        paused=payload.paused,
        reset=payload.reset,
        advance_minutes=payload.advance_minutes,
    )


@app.get("/api/stream/tracking")
async def api_stream_tracking():
    """Server-Sent Events stream pushing exact train positions every second."""

    async def event_generator():
        while True:
            snapshot = tracker.get_all_positions(include_geometry=True)
            data = json.dumps(snapshot)
            yield f"data: {data}\n\n"
            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/bookings")
def api_list_bookings() -> dict[str, Any]:
    return {"bookings": list_bookings()}


@app.get("/api/bookings/{pnr}")
def api_get_booking(pnr: str) -> dict[str, Any]:
    booking = get_booking_by_pnr(pnr)
    if not booking:
        raise HTTPException(status_code=404, detail=f"PNR '{pnr}' not found.")
    live = tracker.get_train_position(booking["train_number"])
    if live:
        live.pop("route_points", None)
        live.pop("traveled_points", None)
    return {"booking": booking, "live_train": live}


@app.post("/api/bookings", status_code=201)
def api_create_booking(payload: BookingRequest) -> dict[str, Any]:
    try:
        booking = create_booking(
            train_number=payload.train_number,
            from_station=payload.from_station,
            to_station=payload.to_station,
            travel_date=payload.travel_date,
            coach_class=payload.coach_class,
            passengers=[p.model_dump() for p in payload.passengers],
            contact_email=payload.contact_email,
        )
        return {"booking": booking}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/bookings/{pnr}/cancel")
def api_cancel_booking(pnr: str) -> dict[str, Any]:
    try:
        cancelled = cancel_booking(pnr)
        return {"booking": cancelled}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/ai/status")
def api_ai_status() -> dict[str, Any]:
    return get_ai_status()


@app.post("/api/ai/chat")
def api_ai_chat(payload: ChatRequest) -> dict[str, Any]:
    history = [m.model_dump() for m in payload.history]
    return chat_with_assistant(payload.message, history)
