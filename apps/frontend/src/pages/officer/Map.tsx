import InspectionOutcome from '../../components/ui/InspectionOutcome';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { MapContainer, Marker, Popup, TileLayer, useMap, useMapEvents } from 'react-leaflet';
import { divIcon } from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { inspectionsApi } from '../../api/inspections';
import type { InspectionListItem } from '../../api/types';
import { assessmentLabel, manufacturerLabel } from '../../utils/assessment';
import { validCoordinates } from '../../utils/coordinates';

const tileUrl = import.meta.env.VITE_MAP_TILE_URL ?? 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const attribution = import.meta.env.VITE_MAP_TILE_ATTRIBUTION ||
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>';

type PositionedInspection = InspectionListItem & { latitude: number; longitude: number };

function hasPosition(item: InspectionListItem): item is PositionedInspection {
  return validCoordinates(item.latitude, item.longitude);
}

function LocationDetails({ item }: { item: InspectionListItem }) {
  return <>
    {item.location_text && <div className="break-words">{item.location_text}</div>}
    <div>{hasPosition(item) ? `${item.latitude}, ${item.longitude}` : 'Location coordinates unavailable'}</div>
  </>;
}

function FitLocations({ locations }: { locations: PositionedInspection[] }) {
  const map = useMap();
  const positions = JSON.stringify(locations.map(item => [item.latitude, item.longitude]));
  useEffect(() => {
    const points: [number, number][] = JSON.parse(positions);
    if (points.length) map.fitBounds(points, { padding: [32, 32], maxZoom: 15 });
  }, [map, positions]);
  return null;
}

const indiaBounds: [[number, number], [number, number]] = [[6, 67], [37, 98]];

function InspectionPopup({ item }: { item: InspectionListItem }) {
  return <div className="space-y-1">
    <strong>{item.inspection_code || item.id}</strong>
    <div>{item.product_name_ai || 'Product name unavailable'}</div>
    <LocationDetails item={item} />
    <div>{manufacturerLabel(item.manufacturer_name, item.manufacturer_source)}</div>
    <div>{item.inspection_date ? new Date(item.inspection_date).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' }) : 'Inspection date unavailable'}</div>
    <InspectionOutcome item={item} />
    <Link to={`/app/inspection/${item.id}`}>Open dossier</Link>
  </div>;
}

function InspectionMarkers({ locations }: { locations: PositionedInspection[] }) {
  const map = useMap();
  const [zoom, setZoom] = useState(map.getZoom());
  useMapEvents({ zoomend: () => setZoom(map.getZoom()) });
  const groups = new Map<string, PositionedInspection[]>();
  for (const item of locations) {
    const point = map.project([item.latitude, item.longitude], zoom);
    const key = `${Math.floor(point.x / 42)},${Math.floor(point.y / 42)}`;
    const group = groups.get(key);
    if (group) group.push(item);
    else groups.set(key, [item]);
  }
  return [...groups.entries()].map(([key, items]) => {
    const first = items[0];
    if (items.length > 1) {
      const showItems = zoom >= 18 || items.every(item => item.latitude === first.latitude && item.longitude === first.longitude);
      const center: [number, number] = [first.latitude, first.longitude];
      return <Marker key={key} position={center} title={`${showItems ? 'Show' : 'Zoom to'} ${items.length} inspections`}
        icon={divIcon({ className: 'inspection-cluster', html: String(items.length), iconSize: [32, 32] })}
        eventHandlers={showItems ? undefined : { click: () => map.fitBounds(
          items.map(item => [item.latitude, item.longitude]), { padding: [36, 36], maxZoom: 18, animate: false },
        ) }}>
        {showItems && <Popup><div className="max-h-64 space-y-3 overflow-y-auto">
          {items.map(item => <InspectionPopup key={item.id} item={item} />)}
        </div></Popup>}
      </Marker>;
    }
    const status = assessmentLabel(first);
    const color = status === 'COMPLIANT' ? '#047857' : status === 'NON_COMPLIANT' ? '#b91c1c'
      : status === 'INCONCLUSIVE' ? '#b45309' : '#475569';
    return <Marker key={first.id} position={[first.latitude, first.longitude]}
      title={`${first.inspection_code || first.id}: ${status}`}
      icon={divIcon({ className: 'inspection-pin', html: `<span style="display:block;background:${color};border:2px solid white;border-radius:50%;width:18px;height:18px"></span>`, iconSize: [18, 18] })}>
      <Popup><InspectionPopup item={first} /></Popup>
    </Marker>;
  });
}

export default function MapView() {
  const [locations, setLocations] = useState<InspectionListItem[]>([]);
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [tileFailed, setTileFailed] = useState(false);
  const [tileAttempt, setTileAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    let loadingLocations = false;
    async function load() {
      if (loadingLocations) return;
      loadingLocations = true;
      try {
        const first = await inspectionsApi.getInspections({ page_size: 100 });
        const items = first.items.slice();
        for (let page = 2; active && page <= first.pagination.total_pages; page++) {
          items.push(...(await inspectionsApi.getInspections({ page, page_size: 100 })).items);
        }
        if (active) {
          setLocations([...new Map(items
            .map(item => [item.id, item])).values()]);
          setError('');
        }
      } catch {
        if (active) setError('Inspection locations could not be loaded.');
      } finally {
        loadingLocations = false;
        if (active) setLoading(false);
      }
    }
    void load();
    const refresh = window.setInterval(load, 30_000);
    window.addEventListener('focus', load);
    return () => {
      active = false;
      window.clearInterval(refresh);
      window.removeEventListener('focus', load);
    };
  }, []);

  const visible = status ? locations.filter(item =>
    assessmentLabel(item) === status || item.assessment_state === status) : locations;

  const positioned = visible.filter(hasPosition);

  return <div className="space-y-6 pb-8">
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <h1 className="text-2xl font-bold">Inspection map</h1>
      <div className="grid gap-1.5 text-sm font-medium text-slate-700 sm:flex sm:items-center sm:gap-3">
        <label htmlFor="map-system-assessment">System assessment</label>
        <select id="map-system-assessment" className="portal-control w-full sm:w-auto" value={status} onChange={event => setStatus(event.target.value)}>
          <option value="">All statuses</option>
          <option value="PENDING">Pending</option>
          <option value="STALE">Reassessment required</option>
          <option value="LEGACY">Legacy assessment</option>
          <option value="COMPLIANT">Legacy: compliant</option>
          <option value="NON_COMPLIANT">Legacy: non-compliant</option>
          <option value="INCONCLUSIVE">Inconclusive</option>
        </select>
      </div>
    </div>
    {loading && <p role="status">Loading inspection locations…</p>}
    {error && <p role="alert">{error}</p>}
    {!loading && !error && (positioned.length ? <>
      <div className="portal-card relative z-0 h-96 overflow-hidden sm:h-[30rem]">
        <MapContainer className="india-map h-full w-full" bounds={indiaBounds} minZoom={3} maxZoom={18}>
          {tileUrl && <TileLayer key={tileAttempt} url={tileUrl} attribution={attribution}
            eventHandlers={{ tileerror: () => setTileFailed(true) }} />}
          <FitLocations locations={positioned} />
          <InspectionMarkers locations={positioned} />
        </MapContainer>
      </div>
      {tileFailed && <div role="status" className="flex flex-wrap items-center gap-3 text-sm text-slate-700">
        Some map tiles could not load. Recorded locations are available below.
        <button className="portal-button" onClick={() => {
          setTileFailed(false);
          setTileAttempt(attempt => attempt + 1);
        }}>Retry map tiles</button>
      </div>}
    </> : visible.length > 0 && <p>No matching inspections have valid coordinates.</p>)}
    {!loading && !error && <section aria-labelledby="recorded-locations" className="portal-card space-y-3 p-4">
      <h2 id="recorded-locations" className="font-semibold">Recorded inspection locations</h2>
      {!visible.length && <p>{locations.length ? 'No inspections match this filter.' : 'No recorded inspections.'}</p>}
      <ul className="grid gap-3 xl:grid-cols-2">
        {visible.map(item => <li key={item.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
          <Link className="font-semibold underline" to={`/app/inspection/${item.id}`}>{item.inspection_code || item.id}</Link>
          <p>{item.product_name_ai || 'Product name unavailable'} · {manufacturerLabel(item.manufacturer_name, item.manufacturer_source)}</p>
          <LocationDetails item={item} />
          <Link className="underline" to={`/app/inspection/${item.id}`}>Open dossier</Link>
          <InspectionOutcome item={item} />
        </li>)}
      </ul>
    </section>}
  </div>;
}
