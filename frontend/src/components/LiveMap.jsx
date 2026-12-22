import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import { Crosshair, Maximize2 } from 'lucide-react';

const INDIA_CENTER = [21.5, 79.0];
const INDIA_ZOOM = 5;

function createTrainIcon(train, isSelected) {
  const isDelayed = train.delay_minutes >= 10;
  const classes = ['train-pin'];
  if (isSelected) classes.push('active');
  else if (isDelayed) classes.push('delayed');

  const html = `
    <div class="${classes.join(' ')}" title="${train.train_number} ${train.train_name}">
      <span class="train-arrow" style="transform: rotate(${Math.round(train.bearing || 0)}deg);">
        <svg width="11" height="11" viewBox="0 0 12 12" fill="none">
          <path d="M6 1L10.5 10.5L6 8.2L1.5 10.5L6 1Z" fill="currentColor"/>
        </svg>
      </span>
      <span>${train.train_number}</span>
    </div>
  `;

  return L.divIcon({
    className: 'train-marker-wrap',
    html,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}

function createStationIcon(passed) {
  return L.divIcon({
    className: `station-dot-marker ${passed ? 'passed' : ''}`,
    iconSize: [10, 10],
    iconAnchor: [5, 5],
  });
}

export default function LiveMap({
  trains,
  selectedTrainNumber,
  onSelectTrain,
  followSelected,
  onToggleFollow,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const routeLayerRef = useRef(null);
  const markerLayerRef = useRef(null);
  const [tileError, setTileError] = useState(false);

  const selectedTrain = trains.find((t) => t.train_number === selectedTrainNumber) || trains[0];

  // Initialize Leaflet map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: INDIA_CENTER,
      zoom: INDIA_ZOOM,
      zoomControl: true,
      scrollWheelZoom: true,
    });

    const tileLayer = L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}',
      {
        attribution: 'Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ',
        maxZoom: 16,
      }
    );
    const labelLayer = L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}',
      {
        maxZoom: 16,
        opacity: 0.85,
      }
    );
    tileLayer.on('tileerror', () => setTileError(true));
    tileLayer.addTo(map);
    labelLayer.addTo(map);

    routeLayerRef.current = L.layerGroup().addTo(map);
    markerLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Draw route geometry, stations, and live train markers whenever data updates
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !routeLayerRef.current || !markerLayerRef.current) return;

    routeLayerRef.current.clearLayers();
    markerLayerRef.current.clearLayers();

    // Subtle background corridors for all non-selected trains
    trains.forEach((train) => {
      if (train.train_number === selectedTrainNumber || !train.route_points) return;
      L.polyline(train.route_points, {
        color: '#8da0a6',
        weight: 2,
        opacity: 0.35,
        dashArray: '4 6',
      }).addTo(routeLayerRef.current);
    });

    // Highlighted route for selected train
    if (selectedTrain && selectedTrain.route_points) {
      // Remaining dashed path
      L.polyline(selectedTrain.route_points, {
        color: '#0c6b66',
        weight: 3.5,
        opacity: 0.35,
        dashArray: '7 7',
      }).addTo(routeLayerRef.current);

      // Covered solid path
      if (selectedTrain.traveled_points && selectedTrain.traveled_points.length > 1) {
        L.polyline(selectedTrain.traveled_points, {
          color: selectedTrain.delay_minutes >= 10 ? '#b85312' : '#0c6b66',
          weight: 4.5,
          opacity: 0.92,
        }).addTo(routeLayerRef.current);
      }

      // Station nodes along selected train's corridor
      (selectedTrain.timeline || []).forEach((stop) => {
        const passed = stop.status === 'departed' || stop.status === 'arrived' || stop.status === 'current';
        const marker = L.marker([stop.lat, stop.lng], {
          icon: createStationIcon(passed),
          zIndexOffset: 200,
        });
        marker.bindTooltip(
          `<strong>${stop.name} (${stop.code})</strong><br/>Live: ${
            stop.live_arrival !== '--' ? stop.live_arrival : stop.live_departure
          } · PF ${stop.platform}`,
          { direction: 'top', offset: [0, -6] }
        );
        marker.addTo(routeLayerRef.current);
      });
    }

    // Live train markers
    trains.forEach((train) => {
      const isSelected = train.train_number === selectedTrainNumber;
      const marker = L.marker([train.lat, train.lng], {
        icon: createTrainIcon(train, isSelected),
        zIndexOffset: isSelected ? 1000 : 500,
      });
      marker.on('click', () => onSelectTrain(train.train_number));
      marker.bindTooltip(
        `<strong>${train.train_number} ${train.train_name}</strong><br/>${train.speed_kmh} km/h · ${train.heading} · ${
          train.delay_minutes < 5 ? 'On Time' : `+${train.delay_minutes}m late`
        }`,
        { direction: 'top', offset: [0, -16] }
      );
      marker.addTo(markerLayerRef.current);
    });

    if (followSelected && selectedTrain) {
      map.panTo([selectedTrain.lat, selectedTrain.lng], { animate: true, duration: 0.65 });
    }
  }, [trains, selectedTrainNumber, selectedTrain, followSelected, onSelectTrain]);

  // Fit bounds when switching train explicitly
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedTrain || !selectedTrain.route_points?.length) return;
    if (!followSelected) {
      const bounds = L.latLngBounds(selectedTrain.route_points);
      map.fitBounds(bounds, { padding: [46, 46], maxZoom: 7 });
    }
  }, [selectedTrainNumber]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleResetView = () => {
    if (!mapRef.current) return;
    if (followSelected && onToggleFollow) onToggleFollow(false);
    mapRef.current.setView(INDIA_CENTER, INDIA_ZOOM, { animate: true });
  };

  const handleSnapToTrain = () => {
    if (!mapRef.current || !selectedTrain) return;
    mapRef.current.setView([selectedTrain.lat, selectedTrain.lng], 8, { animate: true });
  };

  return (
    <div className="map-viewport">
      <div ref={containerRef} style={{ width: '100%', height: '100%' }} id="live-train-map" />

      {tileError && (
        <div className="map-tile-fallback">
          Offline basemap · plotting exact GPS coordinates & corridors
        </div>
      )}

      {selectedTrain && (
        <div className="map-overlay-pill">
          <div>
            <div className="coord-readout">
              {selectedTrain.lat.toFixed(5)}°N, {selectedTrain.lng.toFixed(5)}°E
            </div>
            <div className="coord-sub">
              {selectedTrain.train_number} · Heading {selectedTrain.heading} ({Math.round(selectedTrain.bearing)}°) ·{' '}
              {selectedTrain.speed_kmh} km/h
            </div>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <button
              type="button"
              className="btn btn-sm"
              style={{
                background: followSelected ? '#0c6b66' : 'rgba(255,255,255,0.14)',
                color: '#fff',
                border: '1px solid rgba(255,255,255,0.2)',
              }}
              onClick={handleSnapToTrain}
              id="map-snap-train-btn"
              title="Zoom to exact train position"
            >
              <Crosshair size={13} />
              Pinpoint
            </button>
            <button
              type="button"
              className="btn btn-sm"
              style={{
                background: 'rgba(255,255,255,0.14)',
                color: '#fff',
                border: '1px solid rgba(255,255,255,0.2)',
              }}
              onClick={handleResetView}
              id="map-reset-view-btn"
              title="View all India routes"
            >
              <Maximize2 size={13} />
              All India
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
