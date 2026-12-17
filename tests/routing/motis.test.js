import { getWalkingRoute } from '../../src/routing/graphhopper.js';
import { describe, expect, it, vi } from 'vitest';
import { departureOnServiceDay, getMotisRoutes, mapMotisItinerary } from '../../src/routing/motis.js';
import { jsonResponse, mockFetch } from '../setup.js';

const from = { name: 'A', lat: 54.355, lon: 18.644 };
const to = { name: 'B', lat: 54.4415, lon: 18.5605 };
const leg = {
    from, to, mode: 'TRAM', routeShortName: '8', routeId: 'gtfs-gdansk_8',
    startTime: '2026-12-17T22:58:00Z', endTime: '2026-12-17T23:08:00Z',
    scheduledStartTime: '2026-12-17T22:57:00Z', realTime: true,
    legGeometry: { points: 'ybqtfBk||pb@}Fq@sHk@', precision: 6 },
};

describe('MOTIS', () => {
    it.each([
        ['2026-01-21', '07:00', '+01:00'],
        ['2026-07-21', '06:00', '+02:00'],
    ])('requests Warsaw 08:00 on %s', async (day, utc, offset) => {
        const date = departureOnServiceDay(28800, new Date(day + 'T12:00Z'));
        expect(date.toISOString()).toBe(day + 'T' + utc + ':00.000Z');
        const fetch = mockFetch(jsonResponse({ itineraries: [] }));
        await getMotisRoutes(from, to, date, { bike: true });
        const url = new URL(fetch.mock.calls[0][0], 'https://local.test');
        expect(url.pathname).toMatch(/api\/v6\/plan$/);
        expect(Object.fromEntries(url.searchParams)).toMatchObject({
            time: day + 'T08:00:00' + offset, preTransitModes: 'BIKE', postTransitModes: 'BIKE',
            requireBikeTransport: 'true', maxMatchingDistance: '250', fromPlace: '54.355,18.644',
        });
    });

    it('maps midnight, schedule, GTFS-RT and Leaflet precision', () => {
        const result = mapMotisItinerary({ legs: [leg] });
        expect(result).toMatchObject({ type: 'transit', departureTime: 86280, arrivalTime: 86880, totalTime: 600 });
        expect(result.legs[0]).toMatchObject({
            mode: 'tram', routeName: '8', scheduledDepartureTime: 86220, realTime: true,
        });
        expect(result.legs[0].geometry).toHaveLength(3);
        expect(result.legs[0].geometry[0][0]).toBeCloseTo(54.355, 2);
    });

    it.each([
        ['BUS', 'gtfs-gdynia_111', 'transit'],
        ['REGIONAL_RAIL', 'gtfs-skm_19', 'skm'],
        ['REGIONAL_RAIL', 'gtfs-polregio_A-8P-B', 'pkm'],
        ['REGIONAL_RAIL', 'gtfs-polregio_PR', 'polregio'],
        ['WALK', '', 'walk'],
        ['BIKE', '', 'bike'],
        ['RENTAL', '', 'bike'],
    ])('maps %s %s without live data', (mode, routeId, expected) => {
        const result = mapMotisItinerary({ legs: [{ ...leg, mode, routeId, realTime: undefined }] });
        expect(result.legs[0]).toMatchObject({ mode: expected, realTime: false });
    });

    it('keeps direct results separate and rejects implausible bike detours', async () => {
        const fetch = mockFetch(jsonResponse({
            direct: [{ legs: [{ ...leg, mode: 'BIKE', distance: 50000 }] }, { legs: [{ ...leg, mode: 'BIKE', distance: 12000 }] }],
            itineraries: [{ legs: [leg] }],
        }));
        const routes = await getMotisRoutes(from, to, leg.startTime, { direct: 'BIKE' });
        expect(routes.map(r => r.type)).toEqual(['bike']);
        expect(fetch.mock.calls[0][0]).toContain('directModes=BIKE');
    });

    it('drops corrupt and cancelled legs and tolerates missing geometry', () => {
        expect(mapMotisItinerary({ legs: [{ ...leg, startTime: 'bad' }] })).toBeNull();
        expect(mapMotisItinerary({ legs: [{ ...leg, cancelled: true }] })).toBeNull();
        const result = mapMotisItinerary({ legs: [{ ...leg, legGeometry: { points: '???' } }] });
        expect(result.legs[0].geometry).toBeNull();
    });
});

it('uses MOTIS for street routing when GraphHopper is disabled', async () => {
    vi.stubEnv('VITE_GRAPH_HOPPER_FALLBACK', 'false');
    try {
        const fetch = mockFetch(jsonResponse({
            direct: [{ legs: [{ ...leg, mode: 'WALK', distance: 750 }] }],
        }));
        const route = await getWalkingRoute(from, to);
        expect(route.distance).toBe(750);
        expect(fetch).toHaveBeenCalledTimes(1);
        expect(fetch.mock.calls[0][0]).toContain('directModes=WALK');
    } finally {
        vi.unstubAllEnvs();
    }
});
