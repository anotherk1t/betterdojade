import { haversine } from './geo.js';

export const MOTIS_BASE = (import.meta.env.VITE_MOTIS_URL || '/motis').replace(/\/$/, '');

const warsaw = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Europe/Warsaw', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
});

function localISO(date) {
    const wall = warsaw.format(date).replace(' ', 'T');
    const hours = Math.round((Date.parse(wall + 'Z') - date.getTime()) / 3600000);
    return wall + '+' + String(hours).padStart(2, '0') + ':00';
}

function serviceMidnight(date) {
    return Date.parse(localISO(date).slice(0, 10) + 'T00:00:00Z');
}

function wallTimeMs(date) {
    return Date.parse(localISO(date).slice(0, 19) + 'Z');
}

export function secondsOnServiceDay(date, serviceDay) {
    return (wallTimeMs(date) + date.getUTCMilliseconds() - serviceMidnight(serviceDay)) / 1000;
}

export function departureOnServiceDay(seconds, today = new Date()) {
    const wall = serviceMidnight(today) + seconds * 1000;
    const summerTime = new Date(wall - 7200000);
    if (wallTimeMs(summerTime) === Math.floor(wall / 1000) * 1000) return summerTime;
    // The pre-transition offset moves a nonexistent spring departure forward by the gap.
    return new Date(wall - 3600000);
}

function decodeGeometry(geometry) {
    const line = geometry?.points;
    const precision = geometry?.precision ?? 6;
    if (typeof line !== 'string' || !Number.isInteger(precision) || precision < 0 || precision > 7) return null;
    const scale = 10 ** precision;
    let pos = 0;
    function delta() {
        let value = 0;
        for (let shift = 0; shift <= 30 && pos < line.length; shift += 5) {
            const byte = line.charCodeAt(pos++) - 63;
            if (byte < 0 || byte > 63) return NaN;
            value |= (byte & 31) << shift;
            if (byte < 32) return (value >>> 1) ^ -(value & 1);
        }
        return NaN;
    }
    let lat = 0;
    let lon = 0;
    const points = [];
    while (pos < line.length) {
        lat += delta();
        lon += delta();
        if (!(Math.abs(lat) <= 90 * scale && Math.abs(lon) <= 180 * scale)) return null;
        points.push([lat / scale, lon / scale]);
    }
    return points.length > 1 ? points : null;
}

function classify(leg) {
    if (leg.mode === 'WALK') return 'walk';
    if (leg.mode === 'BIKE' || leg.mode === 'RENTAL') return 'bike';
    if (leg.mode === 'TRAM') return 'tram';
    const line = [leg.routeId, leg.routeShortName, leg.agencyName, leg.from.stopId].join(' ');
    if (/gtfs-skm|SKM|Szybka Kolej Miejska/i.test(line)) return 'skm';
    if (/-8P-|PKM/i.test(line)) return 'pkm';
    if (/polregio/i.test(line)) return 'polregio';
    return 'transit';
}

function hasDetour(leg) {
    const { from, to, geometry, distance } = leg;
    const direct = haversine(from.lat, from.lon, to.lat, to.lon);
    if (distance > Math.max(1000, direct * 3)) return true;
    if (!geometry || distance < 2000) return false;
    let nearEnd = false;
    for (const [lat, lon] of geometry) {
        const remaining = haversine(lat, lon, to.lat, to.lon);
        if (remaining < 300) nearEnd = true;
        if (nearEnd && remaining > 1200) return true;
    }
    return false;
}

export function mapMotisItinerary(itinerary, reference) {
    if (!Array.isArray(itinerary?.legs) || !itinerary.legs.length) return null;
    const start = new Date(reference ?? itinerary.startTime ?? itinerary.legs[0]?.startTime);
    if (!Number.isFinite(start.getTime())) return null;
    const midnight = serviceMidnight(start);
    function seconds(value) {
        if (typeof value !== 'string') return null;
        const date = new Date(value);
        return Number.isFinite(date.getTime()) ? (wallTimeMs(date) - midnight) / 1000 : null;
    }
    function place(p) {
        return {
            id: p.stopId, name: p.name || '', lat: p.lat, lon: p.lon,
            arrivalTime: seconds(p.arrival), departureTime: seconds(p.departure),
        };
    }
    function validPlace(p) {
        return Number.isFinite(p?.lat) && Math.abs(p.lat) <= 90 &&
            Number.isFinite(p?.lon) && Math.abs(p.lon) <= 180;
    }
    const legs = [];
    let previousEnd = null;
    for (const raw of itinerary.legs) {
        if (!raw?.mode || raw.cancelled || !validPlace(raw.from) || !validPlace(raw.to)) return null;
        const stops = Array.isArray(raw.intermediateStops) ? raw.intermediateStops.filter(validPlace) : [];
        const departureTime = seconds(raw.startTime);
        const arrivalTime = seconds(raw.endTime);
        if (departureTime == null || arrivalTime == null) return null;
        const startMs = Date.parse(raw.startTime);
        const endMs = Date.parse(raw.endTime);
        if (endMs < startMs) return null;
        if (previousEnd != null && startMs < previousEnd) {
            const previousStop = legs.at(-1).to;
            // A covered stationary walk can be skipped without changing the route's connection.
            if (raw.mode === 'WALK' && endMs <= previousEnd && (raw.distance ?? 0) === 0 &&
                raw.from.lat === previousStop.lat && raw.from.lon === previousStop.lon &&
                raw.to.lat === previousStop.lat && raw.to.lon === previousStop.lon) continue;
            return null;
        }
        previousEnd = endMs;
        const mode = classify(raw);
        const leg = {
            mode, from: place(raw.from), to: place(raw.to),
            departureTime, arrivalTime,
            duration: raw.duration ?? (endMs - startMs) / 1000,
            routeName: raw.routeShortName || raw.displayName || raw.routeLongName || '',
            routeId: raw.routeId, tripId: raw.tripId, headsign: raw.headsign,
            feedId: raw.routeId?.toString().split('_')[0],
            stops: [raw.from, ...stops, raw.to].map(place),
            distance: raw.distance, geometry: decodeGeometry(raw.legGeometry),
            realTime: raw.realTime === true,
            scheduledDepartureTime: seconds(raw.scheduledStartTime),
            scheduledArrivalTime: seconds(raw.scheduledEndTime),
            rental: raw.rental,
        };
        if (mode === 'bike' && hasDetour(leg)) return null;
        legs.push(leg);
    }
    const transit = legs.some(l => l.mode !== 'walk' && l.mode !== 'bike');
    const bike = legs.some(l => l.mode === 'bike');
    return {
        type: transit ? (bike ? 'hybrid' : 'transit') : (bike ? 'bike' : 'walk'),
        departureTime: legs[0].departureTime, arrivalTime: legs.at(-1).arrivalTime,
        totalTime: itinerary.duration ?? (previousEnd - Date.parse(itinerary.legs[0].startTime)) / 1000,
        transfers: itinerary.transfers ?? 0, legs, source: 'motis',
    };
}

export async function getMotisRoutes(from, to, departureTime, { bike = false, direct = '', limit = 5 } = {}) {
    const date = new Date(departureTime);
    const params = new URLSearchParams({
        fromPlace: [from.lat, from.lon].join(','),
        toPlace: [to.lat, to.lon].join(','),
        time: localISO(date),
        numItineraries: String(limit),
        maxMatchingDistance: '250',
        directModes: direct,
        transitModes: direct ? '' : 'TRANSIT',
        preTransitModes: bike ? 'BIKE' : 'WALK',
        postTransitModes: bike ? 'BIKE' : 'WALK',
    });
    if (bike) params.set('requireBikeTransport', 'true');
    if (direct) params.set('maxDirectTime', '14400');
    const response = await fetch(MOTIS_BASE + '/api/v6/plan?' + params, { signal: AbortSignal.timeout(8000) });
    if (!response.ok) throw new Error('MOTIS HTTP ' + response.status);
    const data = await response.json();
    const results = direct ? data?.direct : data?.itineraries;
    if (!Array.isArray(results)) throw new Error('Invalid MOTIS response');
    return results.map(r => mapMotisItinerary(r, date)).filter(Boolean).slice(0, limit);
}
