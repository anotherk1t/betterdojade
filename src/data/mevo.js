import { findNearby } from '../routing/geo.js';

const discovery = 'https://gbfs.urbansharing.com/rowermevo.pl/gbfs.json';
const maxAge = 5 * 60 * 1000;
let stations = [];
let status = new Map();
let statusUrl;
let retryAt = 0;
let pending;

async function request(url) {
    const endpoint = new URL(url, discovery);
    if (endpoint.origin !== new URL(discovery).origin) throw new Error('Unexpected GBFS origin');
    const response = await fetch(endpoint.href, {
        headers: { 'Client-Identifier': 'betterdojade-routing' },
        signal: AbortSignal.timeout(6000),
    });
    if (!response.ok) throw new Error('GBFS HTTP ' + response.status);
    return response.json();
}

function normalize(rows) {
    return rows.filter(s => (s.station_id ?? s.id) != null && Number.isFinite(s.lat) && Number.isFinite(s.lon))
        .map(s => ({
            id: String(s.station_id ?? s.id),
            name: s.name,
            address: s.address || '',
            lat: s.lat,
            lon: s.lon,
            capacity: s.capacity || 0,
            type: 'mevo',
        }));
}

async function refresh() {
    retryAt = Date.now() + 60000;
    try {
        if (!statusUrl) {
            const { data } = await request(discovery);
            const feeds = data.feeds ?? data.pl?.feeds ?? Object.values(data)[0]?.feeds;
            const info = feeds.find(f => f.name === 'station_information');
            const live = feeds.find(f => f.name === 'station_status');
            if (!info?.url || !live?.url) throw new Error('Incomplete GBFS discovery');
            const next = normalize((await request(info.url)).data.stations);
            if (!next.length) throw new Error('No MEVO stations');
            stations = next;
            statusUrl = live.url;
        }
        const payload = await request(statusUrl);
        const updated = Number(payload.last_updated) * 1000;
        if (!Number.isFinite(updated) || updated > Date.now() + 60000 || Date.now() - updated > maxAge) {
            throw new Error('Invalid GBFS timestamp');
        }
        const next = new Map();
        for (const row of payload.data.stations) {
            const bikes = row.num_bikes_available ?? row.num_vehicles_available;
            const docks = row.num_docks_available;
            if (![bikes, docks].every(n => Number.isInteger(n) && n >= 0)) continue;
            const lastUpdate = Math.min(updated, Number(row.last_reported ?? payload.last_updated) * 1000);
            next.set(String(row.station_id), {
                bikesAvailable: bikes,
                docksAvailable: docks,
                canRent: Boolean(row.is_installed && row.is_renting && bikes > 0),
                canReturn: Boolean(row.is_installed && row.is_returning && docks > 0),
                lastUpdate,
            });
        }
        if (!next.size) throw new Error('No MEVO status');
        status = next;
    } catch (error) {
        statusUrl = null;
        console.warn('[MEVO]', error.message);
        if (!stations.length) {
            const { default: snapshot } = await import('./mevo_stations_snapshot.json');
            stations = normalize(snapshot.stations);
        }
    }
    return stations;
}

export async function loadStations() {
    if (pending) return pending;
    if (Date.now() < retryAt) return stations;
    pending = refresh().finally(() => { pending = null; });
    return pending;
}

export function getStations() {
    return stations;
}

export function getStationAvailability(id) {
    const item = status.get(String(id));
    return item && Date.now() - item.lastUpdate <= maxAge ? item : null;
}

export function getStationsNear(lat, lon, radiusM = 800, action) {
    const nearby = findNearby({ lat, lon }, stations, radiusM);
    if (!action) return nearby;
    return nearby.filter(({ item }) => getStationAvailability(item.id)?.[action]);
}
