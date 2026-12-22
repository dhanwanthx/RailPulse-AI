const API_BASE = '/api';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.error || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  health: () => request('/health'),
  stations: () => request('/stations'),
  searchTrains: ({ origin, destination, date }) => {
    const params = new URLSearchParams();
    if (origin) params.set('origin', origin);
    if (destination) params.set('destination', destination);
    if (date) params.set('date', date);
    return request(`/trains/search?${params.toString()}`);
  },
  liveTrains: (geometry = true) => request(`/trains/live?geometry=${geometry}`),
  liveTrain: (trainQuery) => request(`/trains/${encodeURIComponent(trainQuery)}/live`),
  updateClock: (payload) =>
    request('/tracking/clock', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  bookings: () => request('/bookings'),
  getBooking: (pnr) => request(`/bookings/${encodeURIComponent(pnr)}`),
  createBooking: (payload) =>
    request('/bookings', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  cancelBooking: (pnr) =>
    request(`/bookings/${encodeURIComponent(pnr)}/cancel`, {
      method: 'POST',
    }),
  aiStatus: () => request('/ai/status'),
  aiChat: (message, history = []) =>
    request('/ai/chat', {
      method: 'POST',
      body: JSON.stringify({ message, history }),
    }),
};

export function subscribeLiveTracking(onData, onError) {
  const source = new EventSource(`${API_BASE}/stream/tracking`);
  source.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data);
      onData(payload);
    } catch (err) {
      console.error('Failed to parse SSE tracking payload:', err);
    }
  };
  source.onerror = (err) => {
    if (onError) onError(err);
  };
  return () => source.close();
}

export function formatINR(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(value || 0));
}

export function todayISO() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}
