import { useState } from 'react';
import { Calendar, MapPin, Search, Ticket, XCircle } from 'lucide-react';
import { api, formatINR } from '../api';

export default function MyBookings({ bookings, onRefresh, onTrackTrain, onNotify }) {
  const [pnrInput, setPnrInput] = useState('');
  const [lookupResult, setLookupResult] = useState(null);
  const [lookupError, setLookupError] = useState('');
  const [loading, setLoading] = useState(false);
  const [cancellingPnr, setCancellingPnr] = useState('');

  const handleLookup = async (e) => {
    e.preventDefault();
    const clean = pnrInput.trim();
    if (!clean) return;
    setLoading(true);
    setLookupError('');
    setLookupResult(null);
    try {
      const res = await api.getBooking(clean);
      setLookupResult(res);
    } catch (err) {
      setLookupError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleCancel = async (pnr) => {
    setCancellingPnr(pnr);
    try {
      const res = await api.cancelBooking(pnr);
      onNotify?.(`PNR ${pnr} cancelled · Refund ${formatINR(res.booking.refund_amount)}`);
      if (lookupResult?.booking?.pnr === pnr) {
        setLookupResult({ ...lookupResult, booking: res.booking });
      }
      await onRefresh();
    } catch (err) {
      onNotify?.(err.message, true);
    } finally {
      setCancellingPnr('');
    }
  };

  return (
    <section aria-label="My Bookings and PNR Lookup">
      <div className="telemetry-banner">
        <div>
          <h1 className="page-heading">My Bookings &amp; PNR Status</h1>
          <p className="page-subtitle">
            Inspect confirmed boarding passes, verify PNR status with live train position, or cancel with instant refund calculation.
          </p>
        </div>
        <div className="sim-tag mono">{bookings.length} total ticket{bookings.length === 1 ? '' : 's'}</div>
      </div>

      <form className="surface pnr-lookup-bar" onSubmit={handleLookup}>
        <div className="field" style={{ flex: 1, minWidth: 240 }}>
          <label htmlFor="pnr-lookup-input">Check 10-Digit PNR</label>
          <input
            id="pnr-lookup-input"
            className="input mono"
            placeholder="e.g. 4218736490 or 6849102537"
            value={pnrInput}
            onChange={(e) => setPnrInput(e.target.value)}
          />
        </div>
        <button type="submit" className="btn btn-primary" style={{ height: 42 }} disabled={loading} id="pnr-lookup-btn">
          <Search size={15} />
          {loading ? 'Checking...' : 'Check Status'}
        </button>
        {lookupResult && (
          <button
            type="button"
            className="btn btn-secondary"
            style={{ height: 42 }}
            onClick={() => {
              setLookupResult(null);
              setPnrInput('');
              setLookupError('');
            }}
          >
            Clear
          </button>
        )}
      </form>

      {lookupError && <div className="alert alert-error" style={{ marginBottom: 16 }}>{lookupError}</div>}

      {lookupResult && (
        <div
          className="surface"
          style={{
            padding: 18,
            marginBottom: 20,
            borderColor: '#b4dbd5',
            background: 'var(--accent-soft)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
            <div>
              <span className="badge badge-accent mono" style={{ marginBottom: 6 }}>
                PNR {lookupResult.booking.pnr}
              </span>
              <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800 }}>
                {lookupResult.booking.train_number} {lookupResult.booking.train_name} ·{' '}
                {lookupResult.booking.status}
              </h2>
              {lookupResult.live_train && (
                <p style={{ margin: '4px 0 0', fontSize: 13.5, color: 'var(--ink-secondary)' }}>
                  <MapPin size={13} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                  Live: {lookupResult.live_train.nearest_landmark} ({lookupResult.live_train.speed_kmh} km/h ·{' '}
                  {lookupResult.live_train.delay_minutes < 5
                    ? 'On Time'
                    : `+${lookupResult.live_train.delay_minutes}m late`}
                  )
                </p>
              )}
            </div>
            <button
              type="button"
              className="btn btn-dark btn-sm"
              onClick={() => onTrackTrain(lookupResult.booking.train_number)}
            >
              <MapPin size={14} />
              Open on Map
            </button>
          </div>
        </div>
      )}

      {bookings.length === 0 ? (
        <div className="surface empty-state">
          <Ticket size={30} color="var(--ink-muted)" />
          <h3>No tickets booked yet</h3>
          <p>Search trains or ask RailPulse AI to book your first journey.</p>
        </div>
      ) : (
        <div className="tickets-grid">
          {bookings.map((b) => {
            const isCancelled = b.status === 'CANCELLED';
            return (
              <article key={b.pnr} className="ticket-card">
                <div className="ticket-head" style={isCancelled ? { background: '#4a5559' } : undefined}>
                  <div>
                    <div style={{ fontSize: 10.5, textTransform: 'uppercase', letterSpacing: '0.08em', opacity: 0.72 }}>
                      PNR Number
                    </div>
                    <div className="ticket-pnr">{b.pnr}</div>
                  </div>
                  <span className={`badge ${isCancelled ? 'badge-danger' : 'badge-ok'}`}>
                    {b.status}
                  </span>
                </div>

                <div className="ticket-body">
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                      <span className="train-num">{b.train_number}</span>
                      <strong style={{ fontSize: 15 }}>{b.train_name}</strong>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 14, fontSize: 12.5, color: 'var(--ink-secondary)' }}>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                        <Calendar size={13} /> {b.travel_date}
                      </span>
                      <span className="mono">
                        Class {b.coach_class} · PF {b.platform}
                      </span>
                    </div>
                  </div>

                  <div className="result-schedule">
                    <div>
                      <div className="sched-time" style={{ fontSize: 18 }}>{b.departure_time}</div>
                      <div className="sched-station">{b.from_station.code}</div>
                    </div>
                    <div className="sched-line">
                      <div className="sched-track" />
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <div className="sched-time" style={{ fontSize: 18 }}>{b.arrival_time}</div>
                      <div className="sched-station">{b.to_station.code}</div>
                    </div>
                  </div>

                  <div className="ticket-divider" />

                  <table className="pax-table">
                    <thead>
                      <tr>
                        <th>Passenger</th>
                        <th>Coach / Seat</th>
                        <th>Berth</th>
                        <th style={{ textAlign: 'right' }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {b.passengers.map((p, idx) => (
                        <tr key={idx}>
                          <td>
                            <strong>{p.name}</strong>{' '}
                            <span style={{ color: 'var(--ink-muted)', fontSize: 12 }}>
                              ({p.age}/{p.gender[0]})
                            </span>
                          </td>
                          <td className="mono">
                            {p.coach}-{p.seat_number}
                          </td>
                          <td>{p.berth_allocated}</td>
                          <td style={{ textAlign: 'right' }}>
                            <span style={{ fontSize: 11.5, fontWeight: 700, color: isCancelled ? 'var(--danger)' : 'var(--ok)' }}>
                              {p.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  <div className="ticket-actions">
                    <div>
                      <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                        {isCancelled ? 'Refund Amount' : 'Total Fare'}
                      </span>
                      <div className="mono" style={{ fontWeight: 800, fontSize: 15 }}>
                        {formatINR(isCancelled ? b.refund_amount : b.total_fare)}
                      </div>
                    </div>

                    <div style={{ display: 'flex', gap: 8 }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => onTrackTrain(b.train_number)}
                      >
                        <MapPin size={13} />
                        Track Train
                      </button>
                      {!isCancelled && (
                        <button
                          type="button"
                          className="btn btn-danger-ghost btn-sm"
                          disabled={cancellingPnr === b.pnr}
                          onClick={() => handleCancel(b.pnr)}
                        >
                          <XCircle size={13} />
                          {cancellingPnr === b.pnr ? 'Cancelling...' : 'Cancel'}
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
