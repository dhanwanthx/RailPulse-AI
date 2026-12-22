import { useMemo, useState } from 'react';
import {
  Clock,
  Compass,
  FastForward,
  Gauge,
  MapPin,
  Navigation,
  Pause,
  Play,
  RotateCcw,
  Search,
  Ticket,
} from 'lucide-react';
import LiveMap from './LiveMap';

const SPEED_OPTIONS = [1, 30, 60, 180, 300];

export default function LiveTracker({
  trains,
  clock,
  selectedTrainNumber,
  onSelectTrain,
  onUpdateClock,
  onBookTrain,
  streamConnected,
}) {
  const [query, setQuery] = useState('');
  const [followSelected, setFollowSelected] = useState(false);

  const filteredTrains = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return trains;
    return trains.filter(
      (t) =>
        t.train_number.toLowerCase().includes(q) ||
        t.train_name.toLowerCase().includes(q) ||
        t.origin.name.toLowerCase().includes(q) ||
        t.destination.name.toLowerCase().includes(q) ||
        t.origin.code.toLowerCase().includes(q) ||
        t.destination.code.toLowerCase().includes(q)
    );
  }, [trains, query]);

  const selected = trains.find((t) => t.train_number === selectedTrainNumber) || trains[0];

  const getStatusBadge = (train) => {
    if (train.status === 'At Station') return { cls: 'badge-accent', label: 'At Station' };
    if (train.status === 'Arrived at Terminus') return { cls: 'badge-neutral', label: 'Terminus' };
    if (train.status === 'Approaching') return { cls: 'badge-warn', label: 'Approaching' };
    if (train.delay_minutes >= 10) return { cls: 'badge-warn', label: `+${train.delay_minutes}m Delayed` };
    return { cls: 'badge-ok', label: 'On Time' };
  };

  return (
    <section aria-label="Live Train Tracker">
      <div className="telemetry-banner">
        <div>
          <h1 className="page-heading">Live Train Radar</h1>
          <p className="page-subtitle">
            Pinpoint exact coordinates, speed, next halt ETA, and delay status across major Indian corridors.
          </p>
        </div>
        <div className="sim-tag">
          <span
            className={`status-dot ${streamConnected && !clock?.paused ? 'pulse' : ''}`}
            style={{ color: streamConnected ? 'var(--ok)' : 'var(--warn)' }}
          />
          {streamConnected ? 'Live stream connected' : 'Polling snapshot'} · Simulated GPS telemetry
        </div>
      </div>

      <div className="tracker-layout">
        {/* Left fleet rail selector */}
        <aside className="surface train-sidebar" aria-label="Tracked trains">
          <div className="sidebar-header">
            <div className="sidebar-search">
              <Search size={15} />
              <input
                type="text"
                className="input"
                placeholder="Search number, name or city..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                id="tracker-search-input"
              />
            </div>
          </div>
          <div className="train-list">
            {filteredTrains.map((train) => {
              const badge = getStatusBadge(train);
              const isSelected = selected?.train_number === train.train_number;
              return (
                <button
                  type="button"
                  key={train.train_number}
                  className={`train-item ${isSelected ? 'selected' : ''}`}
                  onClick={() => onSelectTrain(train.train_number)}
                  id={`select-train-${train.train_number}`}
                >
                  <div className="train-item-top">
                    <span className="train-num">{train.train_number}</span>
                    <span className={`badge ${badge.cls}`}>{badge.label}</span>
                  </div>
                  <div className="train-item-name">{train.train_name}</div>
                  <div className="train-item-route">
                    <span className="mono">
                      {train.origin.code} → {train.destination.code}
                    </span>
                    <span className="mono">{train.speed_kmh} km/h</span>
                  </div>
                  <div className="mini-progress">
                    <div
                      className={`mini-progress-fill ${train.delay_minutes >= 10 ? 'warn' : ''}`}
                      style={{ width: `${train.progress_pct}%` }}
                    />
                  </div>
                </button>
              );
            })}
            {filteredTrains.length === 0 && (
              <div className="empty-state" style={{ padding: '24px 12px' }}>
                <p>No trains match “{query}”.</p>
              </div>
            )}
          </div>
        </aside>

        {/* Right map + telemetry + timeline stage */}
        <div className="tracker-stage">
          <div className="surface map-card">
            <div className="map-toolbar">
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className={`btn btn-sm ${followSelected ? 'btn-primary' : 'btn-secondary'}`}
                  onClick={() => setFollowSelected((v) => !v)}
                  id="follow-train-toggle"
                >
                  <Navigation size={13} />
                  {followSelected ? 'Following Train' : 'Auto-Follow'}
                </button>
                <span style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>
                  Demo clock speed:
                </span>
                <div className="speed-pills" role="group" aria-label="Simulation speed">
                  {SPEED_OPTIONS.map((spd) => (
                    <button
                      type="button"
                      key={spd}
                      className={`speed-pill ${Math.round(clock?.speed_multiplier || 60) === spd ? 'active' : ''}`}
                      onClick={() => onUpdateClock({ speed_multiplier: spd })}
                      id={`speed-btn-${spd}`}
                    >
                      {spd}x
                    </button>
                  ))}
                </div>
              </div>

              <div className="clock-controls">
                <button
                  type="button"
                  className="btn btn-sm btn-secondary"
                  onClick={() => onUpdateClock({ paused: !clock?.paused })}
                  id="clock-pause-btn"
                >
                  {clock?.paused ? <Play size={13} /> : <Pause size={13} />}
                  {clock?.paused ? 'Resume' : 'Pause'}
                </button>
                <button
                  type="button"
                  className="btn btn-sm btn-secondary"
                  onClick={() => onUpdateClock({ advance_minutes: 15 })}
                  title="Jump simulation forward 15 minutes"
                  id="clock-skip-btn"
                >
                  <FastForward size={13} />
                  +15m
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() => onUpdateClock({ reset: true })}
                  title="Reset demo clock"
                  id="clock-reset-btn"
                >
                  <RotateCcw size={14} />
                </button>
              </div>
            </div>

            <LiveMap
              trains={trains}
              selectedTrainNumber={selected?.train_number}
              onSelectTrain={onSelectTrain}
              followSelected={followSelected}
              onToggleFollow={setFollowSelected}
            />
          </div>

          {selected && (
            <>
              <div className="surface telemetry-card">
                <div className="telemetry-header">
                  <div>
                    <h2 className="telemetry-title">
                      <span className="train-num" style={{ fontSize: 13.5, padding: '2px 8px' }}>
                        {selected.train_number}
                      </span>
                      {selected.train_name}
                      <span className={`badge ${getStatusBadge(selected).cls}`}>
                        {getStatusBadge(selected).label}
                      </span>
                    </h2>
                    <p className="landmark-line">
                      <MapPin size={15} color="var(--accent)" />
                      {selected.nearest_landmark}
                    </p>
                  </div>

                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => onBookTrain(selected)}
                    id="tracker-book-train-btn"
                  >
                    <Ticket size={14} />
                    Book This Train
                  </button>
                </div>

                <div className="telemetry-metrics">
                  <div className="metric-box">
                    <span className="metric-label">Current Speed</span>
                    <span className="metric-value">
                      <Gauge size={14} style={{ marginRight: 5, verticalAlign: '-2px', color: 'var(--accent)' }} />
                      {selected.speed_kmh} km/h
                    </span>
                    <span className="metric-note">Max {selected.max_speed_kmh} km/h</span>
                  </div>

                  <div className="metric-box">
                    <span className="metric-label">Next Stop ETA</span>
                    <span className="metric-value">
                      <Clock size={14} style={{ marginRight: 5, verticalAlign: '-2px', color: 'var(--accent)' }} />
                      {selected.eta_next_clock}
                    </span>
                    <span className="metric-note">
                      {selected.next_station.name} · {selected.distance_to_next_km} km away
                    </span>
                  </div>

                  <div className="metric-box">
                    <span className="metric-label">Exact Coordinates</span>
                    <span className="metric-value" style={{ fontSize: 15 }}>
                      <Compass size={14} style={{ marginRight: 5, verticalAlign: '-2px', color: 'var(--accent)' }} />
                      {selected.lat.toFixed(4)}, {selected.lng.toFixed(4)}
                    </span>
                    <span className="metric-note">
                      Heading {selected.heading} ({Math.round(selected.bearing)}°)
                    </span>
                  </div>

                  <div className="metric-box">
                    <span className="metric-label">Journey Progress</span>
                    <span className="metric-value">{selected.progress_pct}%</span>
                    <span className="metric-note">
                      {selected.km_covered} / {selected.total_km} km · Final ETA {selected.eta_destination_clock}
                    </span>
                  </div>
                </div>
              </div>

              <div className="surface timeline-card">
                <div className="section-title">
                  <span>Live Route Timeline ({selected.origin.code} → {selected.destination.code})</span>
                  <span className="badge badge-neutral mono">{selected.runs_days}</span>
                </div>

                <div className="station-timeline">
                  {selected.timeline.map((stop) => (
                    <div key={stop.code} className={`tl-row ${stop.status}`}>
                      <div className="tl-time">
                        {stop.live_arrival !== '--' ? stop.live_arrival : stop.live_departure}
                        <span className="tl-time-sub">
                          Sch {stop.scheduled_arrival !== '--' ? stop.scheduled_arrival : stop.scheduled_departure}
                        </span>
                      </div>
                      <div className="tl-rail">
                        <span className="tl-node" />
                      </div>
                      <div>
                        <div className="tl-station-name">
                          {stop.name}
                          <span className="tl-station-code">{stop.code}</span>
                        </div>
                        <div className="tl-station-meta">
                          {stop.state}
                          {stop.status === 'current' && ' · Currently halted here'}
                          {stop.status === 'next' && ` · Next stop (${selected.distance_to_next_km} km)`}
                          {stop.status === 'departed' && ' · Departed'}
                          {stop.status === 'arrived' && ' · Terminus reached'}
                        </div>
                      </div>
                      <div className="tl-dist">{Math.round(stop.distance_km)} km</div>
                      <div className="tl-pf">PF {stop.platform}</div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
