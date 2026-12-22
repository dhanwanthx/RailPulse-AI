import { useEffect, useRef, useState } from 'react';
import {
  Bot,
  MapPin,
  Send,
  Sparkles,
  Ticket,
  Trash2,
  Wrench,
} from 'lucide-react';
import { api, formatINR } from '../api';

const QUICK_PROMPTS = [
  'Where is train 12951 Mumbai Rajdhani right now?',
  'Which trains are currently delayed?',
  'Find trains from Delhi to Varanasi',
  'Check PNR 4218736490',
  'Estimate fare for 22436 CC for 2 passengers',
  'Book 12951 from Mumbai to Delhi in 2A for Meera Iyer age 29',
];

function renderFormattedText(text) {
  // Lightweight safe renderer for **bold** and `code` inline markdown
  const parts = String(text || '').split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code
          key={idx}
          className="mono"
          style={{
            background: 'rgba(12, 107, 102, 0.09)',
            padding: '1px 5px',
            borderRadius: 4,
            fontSize: '0.9em',
          }}
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function InlineCard({ card, onTrackTrain, onOpenRoute }) {
  if (card.type === 'train_location') {
    const t = card.data;
    return (
      <div className="chat-inline-card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
            <span className="train-num">{t.train_number}</span>
            <strong style={{ fontSize: 13.5 }}>{t.train_name}</strong>
          </div>
          <span className={`badge ${t.delay_minutes >= 10 ? 'badge-warn' : 'badge-ok'}`}>
            {t.delay_minutes < 5 ? 'On Time' : `+${t.delay_minutes}m`}
          </span>
        </div>
        <div className="mono" style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
          {t.lat.toFixed(5)}°N, {t.lng.toFixed(5)}°E · {t.speed_kmh} km/h · Heading {t.heading}
        </div>
        <div style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>{t.nearest_landmark}</div>
        <div className="mini-progress">
          <div className={`mini-progress-fill ${t.delay_minutes >= 10 ? 'warn' : ''}`} style={{ width: `${t.progress_pct}%` }} />
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 2 }}>
          <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
            Next: {t.next_station.name} (ETA {t.eta_next_clock})
          </span>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => onTrackTrain(t.train_number)}>
            <MapPin size={13} />
            Open on Map
          </button>
        </div>
      </div>
    );
  }

  if (card.type === 'train_list') {
    const { results, origin, destination } = card.data;
    return (
      <div className="chat-inline-card">
        <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>
          {results.length} train{results.length === 1 ? '' : 's'} found {origin && destination ? `(${origin} → ${destination})` : ''}
        </div>
        {results.slice(0, 4).map((t) => (
          <div
            key={t.train_number}
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 10,
              padding: '7px 0',
              borderTop: '1px solid var(--bg-subtle)',
            }}
          >
            <div>
              <div style={{ fontSize: 13.5, fontWeight: 700 }}>
                <span className="train-num" style={{ marginRight: 6 }}>{t.train_number}</span>
                {t.train_name}
              </div>
              <div className="mono" style={{ fontSize: 11.5, color: 'var(--ink-secondary)' }}>
                {t.departure_time} → {t.arrival_time} ({t.duration}) · From{' '}
                {formatINR(Math.min(...t.classes.map((c) => c.fare_per_passenger)))}
              </div>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onOpenRoute(t.from_station.code, t.to_station.code)}
            >
              <Ticket size={12} />
              Book
            </button>
          </div>
        ))}
      </div>
    );
  }

  if (card.type === 'booking_ticket' || card.type === 'pnr_status') {
    const b = card.data;
    return (
      <div className="chat-inline-card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span className="mono" style={{ fontWeight: 800, fontSize: 14 }}>PNR {b.pnr}</span>
          <span className={`badge ${b.status === 'CANCELLED' ? 'badge-danger' : 'badge-ok'}`}>{b.status}</span>
        </div>
        <div style={{ fontSize: 13, fontWeight: 700 }}>
          {b.train_number} {b.train_name} · {b.from_station.code} → {b.to_station.code}
        </div>
        <div className="mono" style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
          {b.travel_date} · Class {b.coach_class} ·{' '}
          {b.passengers.map((p) => `${p.coach}-${p.seat_number} (${p.berth_allocated})`).join(', ')}
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 2 }}>
          <span className="mono" style={{ fontWeight: 700, fontSize: 13 }}>
            {b.status === 'CANCELLED'
              ? `Refund ${formatINR(b.refund_amount)}`
              : `Fare ${formatINR(b.total_fare)}`}
          </span>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => onTrackTrain(b.train_number)}>
            <MapPin size={12} />
            Track Live
          </button>
        </div>
      </div>
    );
  }

  if (card.type === 'fare_quote') {
    const f = card.data;
    return (
      <div className="chat-inline-card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <strong style={{ fontSize: 13.5 }}>
            {f.train_number} · {f.class_name} ({f.coach_class})
          </strong>
          <span className="mono" style={{ fontWeight: 800, fontSize: 15, color: 'var(--accent-ink)' }}>
            {formatINR(f.total_fare)}
          </span>
        </div>
        <div className="mono" style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
          {f.from_code} → {f.to_code} · {f.distance_km} km · {f.passenger_count} pax · Base {formatINR(f.base_fare)} + GST{' '}
          {formatINR(f.gst_amount)}
        </div>
      </div>
    );
  }

  if (card.type === 'fleet_status') {
    return (
      <div className="chat-inline-card">
        <div style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--ink-muted)', textTransform: 'uppercase' }}>
          Live Fleet Snapshot ({card.data.length} trains)
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {card.data.map((t) => (
            <div
              key={t.train_number}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: 8,
                fontSize: 12.5,
                paddingTop: 5,
                borderTop: '1px solid var(--bg-subtle)',
              }}
            >
              <span style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                <strong className="mono">{t.train_number}</strong> {t.train_name}
              </span>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                <span className={`badge ${t.delay_minutes >= 10 ? 'badge-warn' : 'badge-ok'}`}>
                  {t.delay_minutes < 5 ? 'On Time' : `+${t.delay_minutes}m`}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ padding: '3px 7px', fontSize: 11 }}
                  onClick={() => onTrackTrain(t.train_number)}
                >
                  Track
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  return null;
}

const WELCOME_MSG = {
  id: 'welcome',
  role: 'assistant',
  content:
    "Hi! I'm **RailPulse AI** — your railway booking and live train-tracking concierge. Ask me to pinpoint **exact train coordinates**, check a **PNR**, compare **fares**, spot **delays**, or **book a ticket** directly in chat.",
  tool_calls: [],
  cards: [],
};

export default function AiConcierge({ aiStatus, onTrackTrain, onOpenRoute, onBookingChanged }) {
  const [messages, setMessages] = useState([WELCOME_MSG]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const sendMessage = async (textOverride) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;

    const userMsg = { id: `u-${Date.now()}`, role: 'user', content: text };
    const nextHistory = messages
      .filter((m) => m.id !== 'welcome')
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, userMsg]);
    if (!textOverride) setInput('');
    setSending(true);

    try {
      const res = await api.aiChat(text, nextHistory);
      const botMsg = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        content: res.reply,
        warning: res.warning,
        tool_calls: res.tool_calls || [],
        cards: res.cards || [],
      };
      setMessages((prev) => [...prev, botMsg]);

      // Refresh global bookings list if the assistant booked or cancelled a ticket
      if ((res.tool_calls || []).some((tc) => tc.tool === 'book_ticket' || tc.tool === 'cancel_ticket')) {
        onBookingChanged?.();
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: 'assistant',
          content: `Sorry, something went wrong: ${err.message}`,
          tool_calls: [],
          cards: [],
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <section aria-label="AI Rail Concierge">
      <div className="telemetry-banner">
        <div>
          <h1 className="page-heading">AI Rail Concierge</h1>
          <p className="page-subtitle">
            Natural-language railway assistant with real function-calling tools for live GPS tracking, search, PNR, and booking.
          </p>
        </div>
        <div className={`mode-chip ${aiStatus?.mode === 'gemini' ? 'live' : 'demo'}`}>
          <Sparkles size={13} />
          {aiStatus?.mode === 'gemini'
            ? `Live ${aiStatus.model}`
            : 'Demo AI Mode · Set GEMINI_API_KEY for live Gemini'}
        </div>
      </div>

      <div className="ai-layout">
        <div className="surface chat-card">
          <div className="chat-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <div
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: 10,
                  background: 'var(--accent-soft)',
                  color: 'var(--accent-ink)',
                  display: 'grid',
                  placeItems: 'center',
                }}
              >
                <Bot size={18} />
              </div>
              <div>
                <div style={{ fontWeight: 700, fontSize: 14 }}>RailPulse Assistant</div>
                <div style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
                  7 live tools connected · SQLite &amp; GPS telemetry
                </div>
              </div>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setMessages([WELCOME_MSG])}
              id="ai-clear-chat-btn"
            >
              <Trash2 size={13} />
              Clear Chat
            </button>
          </div>

          <div className="chat-messages">
            {messages.map((msg) => (
              <div key={msg.id} className={`msg-row ${msg.role}`}>
                {msg.tool_calls?.length > 0 && (
                  <div className="tool-trace">
                    {msg.tool_calls.map((tc, idx) => (
                      <span key={idx} className="tool-pill" title={JSON.stringify(tc.args)}>
                        <Wrench size={11} />
                        {tc.tool}: {tc.summary}
                      </span>
                    ))}
                  </div>
                )}

                <div className="msg-bubble">{renderFormattedText(msg.content)}</div>

                {msg.warning && (
                  <div style={{ fontSize: 11.5, color: 'var(--warn)' }}>{msg.warning}</div>
                )}

                {msg.cards?.map((card, idx) => (
                  <InlineCard
                    key={idx}
                    card={card}
                    onTrackTrain={onTrackTrain}
                    onOpenRoute={onOpenRoute}
                  />
                ))}
              </div>
            ))}

            {sending && (
              <div className="msg-row assistant">
                <div className="msg-bubble" style={{ color: 'var(--ink-muted)' }}>
                  Calling railway tools &amp; preparing response…
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <form
            className="chat-composer"
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
          >
            <input
              type="text"
              className="input"
              id="ai-chat-input"
              placeholder="Ask where any train is, check a PNR, compare fares, or book a seat..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button
              type="submit"
              className="btn btn-primary"
              style={{ height: 42 }}
              disabled={sending || !input.trim()}
              id="ai-chat-send-btn"
            >
              <Send size={15} />
              Send
            </button>
          </form>
        </div>

        <aside className="surface ai-prompts-panel">
          <div style={{ fontWeight: 700, fontSize: 14 }}>Try asking</div>
          {QUICK_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              className="prompt-chip"
              onClick={() => sendMessage(prompt)}
            >
              {prompt}
            </button>
          ))}
          <div
            style={{
              marginTop: 6,
              paddingTop: 12,
              borderTop: '1px solid var(--border)',
              fontSize: 12,
              color: 'var(--ink-muted)',
              lineHeight: 1.5,
            }}
          >
            <strong>Live Gemini setup:</strong> Add <code className="mono">GEMINI_API_KEY</code> to{' '}
            <code className="mono">.env</code> and restart the backend to switch seamlessly to{' '}
            <code className="mono">gemini-2.5-flash</code> tool calling.
          </div>
        </aside>
      </div>
    </section>
  );
}
