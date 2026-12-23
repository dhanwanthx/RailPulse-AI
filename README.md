# RailPulse AI

A full-stack Gen-AI **Railway Booking & Live Train Tracking** platform built with **FastAPI**, **React + Vite**, **Leaflet**, **SQLite**, and **Google Gemini (`google-genai`)**.

## Features

- **Live Train Radar**: Interactive Leaflet map plotting real Indian Railways corridors and station coordinates, live SSE updates every second (`/api/stream/tracking`), rotating train heading pins, exact latitude/longitude, speed (km/h), bearing, delay status, nearest landmark, and station-by-station timeline.
- **Simulation Controls**: Adjust virtual clock speed (`1x`–`300x`), pause/resume, skip `+15m`, or reset so you can watch trains depart, cruise, and arrive in real time.
- **Search & Multi-Passenger Booking**: Search direct or intermediate stations across 8 major trains (Rajdhani, Vande Bharat, Shatabdi, Superfast), compare live seat availability and fares per class (`1A`, `2A`, `3A`, `SL`, `CC`, `EC`), pick berth preferences, and generate instant 10-digit PNRs.
- **My Bookings & PNR Status**: Look up PNRs with live train position attached, view boarding-pass tickets, jump straight to tracking that train on the map, or cancel with tiered refund calculation.
- **AI Rail Concierge (Gemini + Demo AI Mode)**: Natural-language assistant powered by **Google Gemini (`gemini-2.5-flash`)** function calling across 7 real backend tools. When `GEMINI_API_KEY` is omitted, it seamlessly runs in built-in **Demo AI Mode** invoking the exact same real tools and rendering inline map, fare, search, and PNR cards.

> **Note on Telemetry:** Station coordinates and schedules mirror real Indian Railways corridors, while live GPS positions, speed curves, and delay drift are deterministically simulated so the app works immediately without requiring an external live NTES feed.

## Quick Start

```bash
chmod +x start.sh
./start.sh
```

Or run backend and frontend separately:

```bash
# Backend (https://railpulse-ai-9077.onrender.com)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Frontend (http://localhost:5173)
cd frontend
npm install
npm run dev
```

## Enabling Live Gemini AI

Copy `.env.example` to `.env` and add your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

Restart the backend server and the status badge in the top bar switches to **Gemini Live**.

## Pre-Seeded Sample PNRs

- `4218736490` — `12951` Mumbai Rajdhani Express (`MMCT → NDLS`, `2A`)
- `6849102537` — `22436` Vande Bharat Express (`NDLS → BSB`, `CC`)
- `8352041976` — `12008` Mysuru Shatabdi Express (`MAS → SBC`, `EC`)

## Running Backend Tests

```bash
cd backend
.venv/bin/pytest -v
```
