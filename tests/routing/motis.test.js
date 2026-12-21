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

describe('MOTIS service days and elapsed time', () => {
    it('preserves fractional seconds on a summer service day', () => {
        expect(departureOnServiceDay(28800.5, new Date('2026-07-21T12:00Z')).toISOString())
            .toBe('2026-07-21T06:00:00.500Z');
    });

    it('selects the first occurrence of the repeated autumn hour', () => {
        expect(departureOnServiceDay(9000, new Date('2026-10-25T12:00Z')).toISOString())
            .toBe('2026-10-25T00:30:00.000Z');
    });

    it.each([
        ['2026-03-29', 6900, 11100],
        ['2026-10-25', 10500, 7500],
    ])('keeps elapsed time separate from Warsaw clock readings on %s', (day, departureTime, arrivalTime) => {
        const route = mapMotisItinerary({ legs: [{
            ...leg, startTime: day + 'T00:55:00Z', endTime: day + 'T01:05:00Z',
            scheduledStartTime: undefined,
        }] });
        expect(route).toMatchObject({ departureTime, arrivalTime, totalTime: 600 });
        expect(route.legs[0]).toMatchObject({ duration: 600, scheduledDepartureTime: null });
    });

    it('keeps next-day stops and signed GTFS-RT adjustments relative to the request day', () => {
        const stop = { ...from, stopId: 'via', arrival: '2026-12-17T23:02Z', departure: '2026-12-17T23:03Z' };
        const route = mapMotisItinerary({ legs: [{
            ...leg, intermediateStops: [stop], scheduledEndTime: '2026-12-17T23:09Z',
        }] }, '2026-12-17T22:50Z');
        const [tram] = route.legs;
        expect(tram.stops[1]).toMatchObject({ id: 'via', arrivalTime: 86520, departureTime: 86580 });
        expect(tram.departureTime - tram.scheduledDepartureTime).toBe(60);
        expect(tram.arrivalTime - tram.scheduledArrivalTime).toBe(-60);
    });
});

describe('MOTIS plan responses', () => {
    it('filters broken alternatives before limiting the requested transit results', async () => {
        const fetch = mockFetch(jsonResponse({ itineraries: [
            null, { legs: [] }, { legs: [{ ...leg, from: { ...from, lat: 95 } }] },
            { legs: [{ ...leg, endTime: '2026-12-17T22:00Z' }] },
            { legs: [leg] }, { legs: [{ ...leg, routeShortName: '2' }] },
        ] }));
        const routes = await getMotisRoutes(from, to, leg.startTime, { limit: 1 });
        expect(routes.map(r => r.legs[0].routeName)).toEqual(['8']);
        const params = new URL(fetch.mock.calls[0][0], 'https://local.test').searchParams;
        expect(Object.fromEntries(params)).toMatchObject({
            toPlace: '54.4415,18.5605', numItineraries: '1', directModes: '',
            transitModes: 'TRANSIT', preTransitModes: 'WALK', postTransitModes: 'WALK',
        });
        expect(params.has('requireBikeTransport')).toBe(false);
    });

    it.each([null, {}, { itineraries: {} }])('rejects invalid plan envelopes (%j)', async body => {
        mockFetch(jsonResponse(body));
        await expect(getMotisRoutes(from, to, leg.startTime)).rejects.toThrow('Invalid MOTIS response');
    });

    it('rejects HTTP errors before attempting to decode the body', async () => {
        const json = vi.fn();
        mockFetch({ ok: false, status: 503, json });
        await expect(getMotisRoutes(from, to, leg.startTime)).rejects.toThrow('MOTIS HTTP 503');
        expect(json).not.toHaveBeenCalled();
    });

    it('passes an eight-second abort signal to the transport', async () => {
        const controller = new AbortController();
        const timeout = vi.spyOn(AbortSignal, 'timeout').mockReturnValue(controller.signal);
        mockFetch(async (_, { signal }) => {
            controller.abort(new DOMException('Request timed out', 'TimeoutError'));
            signal.throwIfAborted();
        });
        await expect(getMotisRoutes(from, to, leg.startTime)).rejects.toMatchObject({ name: 'TimeoutError' });
        expect(timeout).toHaveBeenCalledWith(8000);
    });

    it('skips a fully covered stationary walk while keeping the connecting trips', () => {
        const walk = {
            from: to, to, mode: 'WALK', distance: 0,
            startTime: '2026-12-17T23:07Z', endTime: '2026-12-17T23:08Z',
        };
        const onward = {
            from: to, to: from, mode: 'BUS', routeShortName: '2',
            startTime: '2026-12-17T23:10Z', endTime: '2026-12-17T23:20Z',
        };
        const result = mapMotisItinerary({ legs: [leg, walk, onward] });
        expect(result.legs.map(l => l.routeName)).toEqual(['8', '2']);
        expect(result.legs[0].to).toEqual(result.legs[1].from);
        expect(result.totalTime).toBe(1320);
    });

    it('discards an impossible overlap without losing other complete alternatives', async () => {
        const connection = {
            from: to, to: from, mode: 'BUS', routeShortName: '2',
            startTime: '2026-12-17T23:07Z', endTime: '2026-12-17T23:20Z',
        };
        const movingWalk = { ...connection, mode: 'WALK', endTime: leg.endTime };
        mockFetch(jsonResponse({
            itineraries: [{ legs: [leg, connection] }, { legs: [leg, movingWalk] }, { legs: [leg] }],
        }));
        const routes = await getMotisRoutes(from, to, leg.startTime);
        expect(routes.map(route => route.legs.map(l => l.routeName))).toEqual([['8']]);
    });

    it('keeps the itinerary when only optional intermediate stops are malformed', () => {
        const valid = { ...from, name: 'Intermediate stop' };
        const stops = [null, valid, { ...from, lat: 91 }];
        const result = mapMotisItinerary({ legs: [{ ...leg, intermediateStops: stops }] });
        expect(result.legs[0].stops.map(stop => stop.name)).toEqual(['A', 'Intermediate stop', 'B']);
        const noIntermediateStops = mapMotisItinerary({ legs: [{ ...leg, intermediateStops: {} }] });
        expect(noIntermediateStops.legs[0].stops.map(stop => stop.name)).toEqual(['A', 'B']);
    });

    it('requires string timestamps and leaves invalid optional schedule times unavailable', () => {
        expect(mapMotisItinerary({ legs: [{ ...leg, startTime: Date.parse(leg.startTime) }] })).toBeNull();
        const result = mapMotisItinerary({
            legs: [{ ...leg, scheduledStartTime: Date.parse(leg.scheduledStartTime) }],
        });
        expect(result.legs[0].scheduledDepartureTime).toBeNull();
    });

    it('rejects a bike track that reaches the destination and then doubles back', () => {
        const bike = {
            ...leg, mode: 'BIKE', distance: 4500,
            from: { lat: 38.52, lon: -120.22 }, to: { lat: 38.5, lon: -120.2 },
            legGeometry: { points: '_p~iF~ps|U_ulLnnqC', precision: 5 },
        };
        expect(mapMotisItinerary({ legs: [bike] })).toBeNull();
        expect(mapMotisItinerary({ legs: [{ ...bike, legGeometry: null }] })?.type).toBe('bike');
    });

    it('decodes precision five and discards malformed geometry without losing the leg', () => {
        const geometry = legGeometry => mapMotisItinerary({ legs: [{ ...leg, legGeometry }] }).legs[0].geometry;
        expect(geometry({ points: '_p~iF~ps|U_ulLnnqC_mqNvxq`@', precision: 5 }))
            .toEqual([[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]]);
        for (const points of ['??', '!!!', '~~~~~~~', [1, 2]]) {
            expect(geometry({ points })).toBeNull();
        }
        for (const precision of [-1, 5.5, 8, '6']) {
            expect(geometry({ points: leg.legGeometry.points, precision })).toBeNull();
        }
    });
});
