import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Map,
  Search,
  Sparkles,
  Ticket,
  TrainFront,
  XCircle,
} from 'lucide-react';
import { api, subscribeLiveTracking } from './api';
import LiveTracker from './components/LiveTracker';
import SearchBook from './components/SearchBook';
import MyBookings from './components/MyBookings';
import AiConcierge from './components/AiConcierge';

export default function App() {
  const [activeTab, setActiveTab] = useState('tracker');
  const [trains, setTrains] = useState([]);
  const [clock, setClock] = useState(null);
  const [stations, setStations] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [aiStatus, setAiStatus] = useState({ mode: 'demo', model: 'railpulse-demo-agent' });
  const [selectedTrainNumber, setSelectedTrainNumber] = useState('12951');
  const [streamConnected, setStreamConnected] = useState(false);
  const [routePreset, setRoutePreset] = useState({ origin: 'NDLS', destination: 'MMCT' });
  const [toast, setToast] = useState(null);

  const showToast = useCallback((message, isError = false) => {
    setToast({ message, isError });
    window.clearTimeout(window.__railpulseToast);
    window.__railpulseToast = window.setTimeout(() => setToast(null), 3500);
  }, []);

  const refreshBookings = useCallback(async () => {
    try {
      const res = await api.bookings();
      setBookings(res.bookings || []);
    } catch (err) {
      console.error('Bookings fetch failed:', err);
    }
  }, []);

  // Initial metadata + live snapshot load
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [stRes, liveRes, aiRes, bRes] = await Promise.all([
          api.stations(),
          api.liveTrains(true),
          api.aiStatus(),
          api.bookings(),
        ]);
        if (!active) return;
        setStations(stRes.stations || []);
        setTrains(liveRes.trains || []);
        setClock(liveRes.clock || null);
        setAiStatus(aiRes);
        setBookings(bRes.bookings || []);
      } catch (err) {
        console.error('Initial load error:', err);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  // Real-time SSE live tracking subscription
  useEffect(() => {
    const unsubscribe = subscribeLiveTracking(
      (payload) => {
        setStreamConnected(true);
        if (payload.trains) setTrains(payload.trains);
        if (payload.clock) setClock(payload.clock);
      },
      () => {
        setStreamConnected(false);
      }
    );
    return unsubscribe;
  }, []);

  const handleUpdateClock = async (payload) => {
    try {
      const updated = await api.updateClock(payload);
      setClock(updated);
      const snap = await api.liveTrains(true);
      setTrains(snap.trains || []);
    } catch (err) {
      showToast(err.message, true);
    }
  };

  useEffect(() => {
    window.scrollTo(0, 0);
    document.documentElement.scrollTop = 0;
    document.body.scrollTop = 0;
  }, [activeTab]);

  const switchTab = useCallback((tab) => {
    setActiveTab(tab);
  }, []);

  const handleTrackTrain = (trainNumber) => {
    setSelectedTrainNumber(trainNumber);
    switchTab('tracker');
  };

  const handleOpenRoute = (origin, destination) => {
    setRoutePreset({ origin, destination });
    switchTab('book');
  };

  const handleBookFromTracker = (train) => {
    handleOpenRoute(train.origin.code, train.destination.code);
  };

  const activeBookingsCount = bookings.filter((b) => b.status === 'CONFIRMED').length;

  return (
    <div className="app-shell">
      <header className="topbar">
        <button type="button" className="brand" onClick={() => switchTab('tracker')}>
          <span className="brand-mark">
            <TrainFront size={20} />
          </span>
          <span className="brand-text">
            <span className="brand-name">RailPulse AI</span>
            <span className="brand-sub">Booking &amp; Live Train Radar</span>
          </span>
        </button>

        <nav className="nav-tabs" aria-label="Main navigation">
          <button
            type="button"
            className={`nav-tab ${activeTab === 'tracker' ? 'active' : ''}`}
            onClick={() => switchTab('tracker')}
            id="nav-tab-tracker"
          >
            <Map size={15} />
            Live Radar
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === 'book' ? 'active' : ''}`}
            onClick={() => switchTab('book')}
            id="nav-tab-book"
          >
            <Search size={15} />
            Search &amp; Book
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === 'bookings' ? 'active' : ''}`}
            onClick={() => switchTab('bookings')}
            id="nav-tab-bookings"
          >
            <Ticket size={15} />
            My Bookings
            {activeBookingsCount > 0 && <span className="nav-count">{activeBookingsCount}</span>}
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === 'ai' ? 'active' : ''}`}
            onClick={() => switchTab('ai')}
            id="nav-tab-ai"
          >
            <Sparkles size={15} />
            AI Concierge
          </button>
        </nav>

        <div className="topbar-meta">
          <button
            type="button"
            className={`mode-chip ${aiStatus.mode === 'gemini' ? 'live' : 'demo'}`}
            style={{ cursor: 'pointer' }}
            onClick={() => switchTab('ai')}
            title="Open RailPulse AI Concierge"
          >
            <span className="status-dot pulse" />
            {aiStatus.mode === 'gemini' ? 'Gemini Live' : 'Demo AI'}
          </button>
        </div>
      </header>

      <main className="main-container">
        {activeTab === 'tracker' && (
          <LiveTracker
            trains={trains}
            clock={clock}
            selectedTrainNumber={selectedTrainNumber}
            onSelectTrain={setSelectedTrainNumber}
            onUpdateClock={handleUpdateClock}
            onBookTrain={handleBookFromTracker}
            streamConnected={streamConnected}
          />
        )}

        {activeTab === 'book' && (
          <SearchBook
            stations={stations}
            initialOrigin={routePreset.origin}
            initialDestination={routePreset.destination}
            onBooked={(ticket) => {
              refreshBookings();
              showToast(`Confirmed PNR ${ticket.pnr} on ${ticket.train_number}`);
            }}
            onTrackTrain={handleTrackTrain}
          />
        )}

        {activeTab === 'bookings' && (
          <MyBookings
            bookings={bookings}
            onRefresh={refreshBookings}
            onTrackTrain={handleTrackTrain}
            onNotify={showToast}
          />
        )}

        {activeTab === 'ai' && (
          <AiConcierge
            aiStatus={aiStatus}
            onTrackTrain={handleTrackTrain}
            onOpenRoute={handleOpenRoute}
            onBookingChanged={() => {
              refreshBookings();
              showToast('Bookings updated by RailPulse AI');
            }}
          />
        )}
      </main>

      {toast && (
        <div
          className="toast"
          role="status"
          style={toast.isError ? { background: 'var(--danger)' } : undefined}
        >
          {toast.isError ? <XCircle size={16} /> : <CheckCircle2 size={16} color="#7fe0a5" />}
          {toast.message}
        </div>
      )}
    </div>
  );
}
