import { useEffect, useState } from 'react';
import {
  ArrowLeftRight,
  CheckCircle2,
  MapPin,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { api, formatINR, todayISO } from '../api';

const QUICK_ROUTES = [
  { label: 'Delhi → Mumbai', from: 'NDLS', to: 'MMCT' },
  { label: 'Mumbai → Delhi', from: 'MMCT', to: 'NDLS' },
  { label: 'Delhi → Varanasi', from: 'NDLS', to: 'BSB' },
  { label: 'Chennai → Bengaluru', from: 'MAS', to: 'SBC' },
  { label: 'Howrah → Delhi', from: 'HWH', to: 'NDLS' },
];

const BERTH_OPTIONS_SLEEPER = ['No Preference', 'Lower', 'Middle', 'Upper', 'Side Lower', 'Side Upper'];
const BERTH_OPTIONS_CHAIR = ['No Preference', 'Window', 'Aisle'];

export default function SearchBook({
  stations,
  initialOrigin,
  initialDestination,
  onBooked,
  onTrackTrain,
}) {
  const [origin, setOrigin] = useState(initialOrigin || 'NDLS');
  const [destination, setDestination] = useState(initialDestination || 'MMCT');
  const [travelDate, setTravelDate] = useState(todayISO());
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Booking modal state
  const [selectedBooking, setSelectedBooking] = useState(null);
  const [passengers, setPassengers] = useState([
    { name: '', age: 28, gender: 'Male', berth_preference: 'Lower' },
  ]);
  const [contactEmail, setContactEmail] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [modalError, setModalError] = useState('');
  const [confirmedTicket, setConfirmedTicket] = useState(null);

  const runSearch = async (fromVal = origin, toVal = destination, dateVal = travelDate) => {
    setLoading(true);
    setError('');
    try {
      const res = await api.searchTrains({
        origin: fromVal || undefined,
        destination: toVal || undefined,
        date: dateVal || undefined,
      });
      setResults(res.results || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runSearch(origin, destination, travelDate);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (initialOrigin && initialDestination) {
      setOrigin(initialOrigin);
      setDestination(initialDestination);
      runSearch(initialOrigin, initialDestination, travelDate);
    }
  }, [initialOrigin, initialDestination]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSwap = () => {
    const prevOrigin = origin;
    setOrigin(destination);
    setDestination(prevOrigin);
  };

  const openBookingModal = (train, cls) => {
    const isChair = cls.class_code === 'CC' || cls.class_code === 'EC';
    setSelectedBooking({ train, cls });
    setPassengers([
      {
        name: '',
        age: 28,
        gender: 'Male',
        berth_preference: isChair ? 'Window' : 'Lower',
      },
    ]);
    setContactEmail('');
    setModalError('');
    setConfirmedTicket(null);
  };

  const addPassenger = () => {
    if (passengers.length >= 6 || !selectedBooking) return;
    const isChair = selectedBooking.cls.class_code === 'CC' || selectedBooking.cls.class_code === 'EC';
    setPassengers((prev) => [
      ...prev,
      { name: '', age: 25, gender: 'Female', berth_preference: isChair ? 'Aisle' : 'Upper' },
    ]);
  };

  const updatePassenger = (idx, field, value) => {
    setPassengers((prev) => prev.map((p, i) => (i === idx ? { ...p, [field]: value } : p)));
  };

  const removePassenger = (idx) => {
    if (passengers.length <= 1) return;
    setPassengers((prev) => prev.filter((_, i) => i !== idx));
  };

  const submitBooking = async (e) => {
    e.preventDefault();
    if (!selectedBooking) return;
    setModalError('');
    const missingName = passengers.some((p) => !p.name.trim());
    if (missingName) {
      setModalError('Please enter a name for every passenger.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.createBooking({
        train_number: selectedBooking.train.train_number,
        from_station: selectedBooking.train.from_station.code,
        to_station: selectedBooking.train.to_station.code,
        travel_date: travelDate,
        coach_class: selectedBooking.cls.class_code,
        contact_email: contactEmail || undefined,
        passengers: passengers.map((p) => ({
          ...p,
          age: Number(p.age) || 25,
        })),
      });
      setConfirmedTicket(res.booking);
      if (onBooked) onBooked(res.booking);
    } catch (err) {
      setModalError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const paxCount = passengers.length;
  const estBase = selectedBooking ? selectedBooking.cls.base_fare * paxCount : 0;
  const estGst = selectedBooking ? selectedBooking.cls.gst_amount * paxCount : 0;
  const estTotal = selectedBooking ? selectedBooking.cls.fare_per_passenger * paxCount : 0;

  return (
    <section aria-label="Search and book trains">
      <div className="telemetry-banner">
        <div>
          <h1 className="page-heading">Search &amp; Book Trains</h1>
          <p className="page-subtitle">
            Browse direct &amp; intermediate Indian Railways routes, check seat availability, and receive an instant PNR.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => {
            setOrigin('');
            setDestination('');
            runSearch('', '', travelDate);
          }}
          id="show-all-trains-btn"
        >
          Show All 8 Trains
        </button>
      </div>

      <form
        className="surface search-bar-card"
        onSubmit={(e) => {
          e.preventDefault();
          runSearch();
        }}
      >
        <div className="search-grid">
          <div className="field">
            <label htmlFor="origin-select">From Station</label>
            <select
              id="origin-select"
              className="select"
              value={origin}
              onChange={(e) => setOrigin(e.target.value)}
            >
              <option value="">Any station</option>
              {stations.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.name} ({s.code})
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className="swap-btn"
            onClick={handleSwap}
            title="Swap stations"
            id="swap-stations-btn"
          >
            <ArrowLeftRight size={16} />
          </button>

          <div className="field">
            <label htmlFor="dest-select">To Station</label>
            <select
              id="dest-select"
              className="select"
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
            >
              <option value="">Any station</option>
              {stations.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.name} ({s.code})
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="travel-date">Journey Date</label>
            <input
              id="travel-date"
              type="date"
              className="input mono"
              value={travelDate}
              min={todayISO()}
              onChange={(e) => setTravelDate(e.target.value)}
            />
          </div>

          <button type="submit" className="btn btn-primary" style={{ height: 42 }} id="search-trains-btn">
            <Search size={15} />
            {loading ? 'Searching...' : 'Find Trains'}
          </button>
        </div>

        <div className="route-chips">
          <span className="route-chip-label">Popular:</span>
          {QUICK_ROUTES.map((r) => (
            <button
              type="button"
              key={r.label}
              className="route-chip"
              onClick={() => {
                setOrigin(r.from);
                setDestination(r.to);
                runSearch(r.from, r.to, travelDate);
              }}
            >
              {r.label}
            </button>
          ))}
        </div>
      </form>

      {error && <div className="alert alert-error" style={{ marginBottom: 14 }}>{error}</div>}

      <div className="results-list">
        {results.map((train) => (
          <article key={train.train_number} className="surface train-result-card">
            <div className="result-top">
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <span className="train-num">{train.train_number}</span>
                  <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800, letterSpacing: '-0.02em' }}>
                    {train.train_name}
                  </h2>
                  <span className="badge badge-neutral">{train.train_type}</span>
                </div>
                <p style={{ margin: '4px 0 0', fontSize: 13, color: 'var(--ink-secondary)' }}>
                  {train.description} · Runs {train.runs_days}
                </p>
              </div>

              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => onTrackTrain(train.train_number)}
              >
                <MapPin size={13} />
                Track Live
              </button>
            </div>

            <div className="result-schedule">
              <div>
                <div className="sched-time">{train.departure_time}</div>
                <div className="sched-station">
                  {train.from_station.name} ({train.from_station.code})
                </div>
              </div>
              <div className="sched-line">
                <span className="sched-duration">{train.duration}</span>
                <div className="sched-track" />
                <span className="sched-duration">
                  {train.distance_km} km · {train.stops_count} stops
                </span>
              </div>
              <div style={{ textAlign: 'right' }}>
                <div className="sched-time">{train.arrival_time}</div>
                <div className="sched-station">
                  {train.to_station.name} ({train.to_station.code})
                </div>
              </div>
            </div>

            <div className="class-grid">
              {train.classes.map((cls) => (
                <button
                  type="button"
                  key={cls.class_code}
                  className="class-tile"
                  disabled={cls.available_seats <= 0}
                  onClick={() => openBookingModal(train, cls)}
                  id={`book-${train.train_number}-${cls.class_code}`}
                >
                  <div className="class-tile-head">
                    <span className="class-code">{cls.class_code}</span>
                    <span className="class-fare">{formatINR(cls.fare_per_passenger)}</span>
                  </div>
                  <span style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>{cls.class_name}</span>
                  <span className={`class-avail ${cls.available_seats <= 0 ? 'waitlist' : ''}`}>
                    {cls.available_seats > 0
                      ? `AVAILABLE · ${cls.available_seats} seats`
                      : 'WAITLISTED'}
                  </span>
                </button>
              ))}
            </div>
          </article>
        ))}

        {!loading && results.length === 0 && (
          <div className="surface empty-state">
            <Search size={28} color="var(--ink-muted)" />
            <h3>No direct trains found for this corridor</h3>
            <p>Try one of the popular routes above or click “Show All 8 Trains”.</p>
          </div>
        )}
      </div>

      {/* Booking Modal */}
      {selectedBooking && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Complete train booking"
        >
          <div className="modal-card">
            <div className="modal-header">
              <div>
                <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800 }}>
                  {confirmedTicket ? 'Booking Confirmed' : 'Passenger Details'}
                </h2>
                <p style={{ margin: '2px 0 0', fontSize: 13, color: 'var(--ink-secondary)' }}>
                  {selectedBooking.train.train_number} {selectedBooking.train.train_name} ·{' '}
                  {selectedBooking.train.from_station.code} → {selectedBooking.train.to_station.code} ·{' '}
                  {selectedBooking.cls.class_code}
                </p>
              </div>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setSelectedBooking(null)}
                aria-label="Close modal"
              >
                <X size={16} />
              </button>
            </div>

            {confirmedTicket ? (
              <>
                <div className="modal-body">
                  <div className="alert alert-ok">
                    <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <CheckCircle2 size={18} />
                      Ticket booked! Your PNR is{' '}
                      <strong className="mono" style={{ letterSpacing: '0.05em' }}>
                        {confirmedTicket.pnr}
                      </strong>
                    </span>
                    <span className="badge badge-ok">CONFIRMED</span>
                  </div>

                  <table className="pax-table">
                    <thead>
                      <tr>
                        <th>Passenger</th>
                        <th>Coach / Seat</th>
                        <th>Berth</th>
                      </tr>
                    </thead>
                    <tbody>
                      {confirmedTicket.passengers.map((p, idx) => (
                        <tr key={idx}>
                          <td>
                            <strong>{p.name}</strong> ({p.age}, {p.gender})
                          </td>
                          <td className="mono">
                            {p.coach}-{p.seat_number}
                          </td>
                          <td>{p.berth_allocated}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  <div className="fare-summary">
                    <div className="fare-total" style={{ borderTop: 'none', marginTop: 0, paddingTop: 0 }}>
                      <span>Total Paid</span>
                      <span className="mono">{formatINR(confirmedTicket.total_fare)}</span>
                    </div>
                  </div>
                </div>
                <div className="modal-footer">
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => {
                      const num = confirmedTicket.train_number;
                      setSelectedBooking(null);
                      onTrackTrain(num);
                    }}
                  >
                    <MapPin size={14} />
                    Track {confirmedTicket.train_number} Live
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => setSelectedBooking(null)}
                  >
                    Done
                  </button>
                </div>
              </>
            ) : (
              <form onSubmit={submitBooking} style={{ display: 'flex', flexDirection: 'column', minHeight: 0 }}>
                <div className="modal-body">
                  {modalError && <div className="alert alert-error">{modalError}</div>}

                  {passengers.map((pax, idx) => {
                    const isChair =
                      selectedBooking.cls.class_code === 'CC' || selectedBooking.cls.class_code === 'EC';
                    const berthList = isChair ? BERTH_OPTIONS_CHAIR : BERTH_OPTIONS_SLEEPER;
                    return (
                      <div key={idx} className="pax-row">
                        <div className="field">
                          <label>Passenger {idx + 1}</label>
                          <input
                            className="input"
                            placeholder="Full name"
                            value={pax.name}
                            onChange={(e) => updatePassenger(idx, 'name', e.target.value)}
                            required
                          />
                        </div>
                        <div className="field">
                          <label>Age</label>
                          <input
                            type="number"
                            min="1"
                            max="120"
                            className="input mono"
                            value={pax.age}
                            onChange={(e) => updatePassenger(idx, 'age', e.target.value)}
                            required
                          />
                        </div>
                        <div className="field">
                          <label>Gender</label>
                          <select
                            className="select"
                            value={pax.gender}
                            onChange={(e) => updatePassenger(idx, 'gender', e.target.value)}
                          >
                            <option value="Male">Male</option>
                            <option value="Female">Female</option>
                            <option value="Other">Other</option>
                          </select>
                        </div>
                        <div className="field">
                          <label>Berth</label>
                          <select
                            className="select"
                            value={pax.berth_preference}
                            onChange={(e) => updatePassenger(idx, 'berth_preference', e.target.value)}
                          >
                            {berthList.map((b) => (
                              <option key={b} value={b}>
                                {b}
                              </option>
                            ))}
                          </select>
                        </div>
                        <button
                          type="button"
                          className="icon-btn"
                          style={{ marginBottom: 4 }}
                          disabled={passengers.length <= 1}
                          onClick={() => removePassenger(idx)}
                          title="Remove passenger"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    );
                  })}

                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    style={{ alignSelf: 'flex-start' }}
                    disabled={passengers.length >= 6}
                    onClick={addPassenger}
                  >
                    <Plus size={14} />
                    Add Passenger ({passengers.length}/6)
                  </button>

                  <div className="field">
                    <label htmlFor="contact-email">Confirmation Email (Optional)</label>
                    <input
                      id="contact-email"
                      type="email"
                      className="input"
                      placeholder="you@example.com"
                      value={contactEmail}
                      onChange={(e) => setContactEmail(e.target.value)}
                    />
                  </div>

                  <div className="fare-summary">
                    <div className="fare-line">
                      <span>Base Fare + Reservation ({paxCount} pax)</span>
                      <span className="mono">{formatINR(estBase)}</span>
                    </div>
                    <div className="fare-line">
                      <span>GST (5% on AC classes)</span>
                      <span className="mono">{formatINR(estGst)}</span>
                    </div>
                    <div className="fare-total">
                      <span>Total Payable</span>
                      <span className="mono">{formatINR(estTotal)}</span>
                    </div>
                  </div>
                </div>

                <div className="modal-footer">
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setSelectedBooking(null)}
                  >
                    Cancel
                  </button>
                  <button type="submit" className="btn btn-primary" disabled={submitting} id="confirm-booking-btn">
                    {submitting ? 'Confirming...' : `Confirm & Pay ${formatINR(estTotal)}`}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
