import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../setup.js';

vi.mock('../../src/routing/graphhopper.js', () => ({
    getWalkingRoute: vi.fn(),
    getCyclingRoute: vi.fn(),
    getPtRoutes: vi.fn(),
}));

vi.mock('../../src/data/shapes.js', () => ({
    loadShapes: vi.fn().mockResolvedValue(undefined),
    getShapeForLeg: vi.fn(() => null),
    shapesLoaded: vi.fn(() => true),
}));

vi.mock('../../src/data/mevo.js', () => ({
    getStationsNear: vi.fn(() => []),
}));

let planRoutes;
let gh;
let mevo;

beforeEach(async () => {
    vi.resetModules();
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
    const mm = await import('../../src/routing/multimodal.js');
    planRoutes = mm.planRoutes;
    gh = await import('../../src/routing/graphhopper.js');
    mevo = await import('../../src/data/mevo.js');

    gh.getWalkingRoute.mockReset();
    gh.getCyclingRoute.mockReset();
    gh.getPtRoutes.mockReset();
    mevo.getStationsNear.mockReset();
    mevo.getStationsNear.mockReturnValue([]);
});

const ORIGIN = { lat: 54.350, lon: 18.650 };
const DEST_CLOSE = { lat: 54.355, lon: 18.655 };       // ~700m — within 2km walk threshold
const DEST_FAR = { lat: 54.450, lon: 18.650 };          // ~11km — outside walk threshold
const DEP = 8 * 3600;

const ptFixture = {
    type: 'transit',
    totalTime: 1200,
    departureTime: DEP + 60,
    arrivalTime: DEP + 1260,
    legs: [
        { mode: 'walk', from: ORIGIN, to: { lat: 54.351, lon: 18.651, name: 'Stop A' },
          departureTime: DEP + 60, arrivalTime: DEP + 180, duration: 120, distance: 100 },
        { mode: 'tram', routeName: '6', routeType: 'TRAM', feedId: 'gtfs_0', routeId: 'R6', tripId: 'tr1',
          from: { lat: 54.351, lon: 18.651, name: 'Stop A' },
          to: { lat: 54.450, lon: 18.650, name: 'Stop B' },
          departureTime: DEP + 240, arrivalTime: DEP + 1140, duration: 900 },
        { mode: 'walk', from: { lat: 54.450, lon: 18.650, name: 'Stop B' }, to: DEST_FAR,
          departureTime: DEP + 1140, arrivalTime: DEP + 1260, duration: 120, distance: 100 },
    ],
};

describe('planRoutes', () => {
    it('returns a walking route when direct distance < 2 km and GH walk succeeds', async () => {
        gh.getWalkingRoute.mockResolvedValue({ duration: 600, distance: 700, geometry: null });
        gh.getPtRoutes.mockResolvedValue([]);
        gh.getCyclingRoute.mockResolvedValue(null);

        const routes = await planRoutes({
            origin: ORIGIN, destination: DEST_CLOSE,
            departureTimeSec: DEP, ownBike: false,
        });

        expect(routes.some(r => r.type === 'walk')).toBe(true);
        const walk = routes.find(r => r.type === 'walk');
        expect(walk.totalTime).toBe(600);
        expect(walk.legs).toHaveLength(1);
        expect(walk.legs[0].mode).toBe('walk');
    });

    it('does not attempt a walking route when distance >= 2 km', async () => {
        gh.getWalkingRoute.mockResolvedValue({ duration: 999, distance: 999, geometry: null });
        gh.getPtRoutes.mockResolvedValue([]);

        await planRoutes({
            origin: ORIGIN, destination: DEST_FAR,
            departureTimeSec: DEP, ownBike: false,
        });

        // Only enrichment-time getWalkingRoute calls would happen — and there's no walk leg in the
        // empty PT result, so it should not be called for the direct origin→destination walk.
        const calls = gh.getWalkingRoute.mock.calls;
        const directWalkCalled = calls.some(([from, to]) =>
            from.lat === ORIGIN.lat && from.lon === ORIGIN.lon &&
            to.lat === DEST_FAR.lat && to.lon === DEST_FAR.lon
        );
        expect(directWalkCalled).toBe(false);
    });

    it('includes a transit alternative when GH PT returns one with a transit leg', async () => {
        gh.getWalkingRoute.mockResolvedValue(null);
        gh.getPtRoutes.mockResolvedValue([ptFixture]);
        gh.getCyclingRoute.mockResolvedValue(null);

        const routes = await planRoutes({
            origin: ORIGIN, destination: DEST_FAR,
            departureTimeSec: DEP, ownBike: false,
        });

        const transit = routes.find(r => r.legs.some(l => l.mode === 'tram'));
        expect(transit).toBeDefined();
        expect(transit.arrivalTime).toBe(DEP + 1260);
    });

    it('filters out walk-only "PT" results (must contain a real transit leg)', async () => {
        const walkOnlyPt = {
            ...ptFixture,
            legs: [{ mode: 'walk', from: ORIGIN, to: DEST_FAR,
                    departureTime: DEP, arrivalTime: DEP + 600, duration: 600 }],
        };
        gh.getWalkingRoute.mockResolvedValue(null);
        gh.getPtRoutes.mockResolvedValue([walkOnlyPt]);

        const routes = await planRoutes({
            origin: ORIGIN, destination: DEST_FAR,
            departureTimeSec: DEP, ownBike: false,
        });

        expect(routes.find(r => r === walkOnlyPt)).toBeUndefined();
    });

    it('returns a MEVO bike alternative when stations exist near both ends and cycling route resolves', async () => {
        const stnA = { id: 'A', name: 'A', lat: 54.351, lon: 18.650 };
        const stnB = { id: 'B', name: 'B', lat: 54.449, lon: 18.650 };

        mevo.getStationsNear.mockImplementation((lat) => {
            // Near origin or destination, return appropriate station; otherwise empty.
            if (Math.abs(lat - ORIGIN.lat) < 0.005) return [{ item: stnA, distance: 100 }];
            if (Math.abs(lat - DEST_FAR.lat) < 0.005) return [{ item: stnB, distance: 100 }];
            return [];
        });

        gh.getWalkingRoute.mockResolvedValue({ duration: 100, distance: 100, geometry: null });
        gh.getCyclingRoute.mockResolvedValue({ duration: 1500, distance: 11000, geometry: null });
        gh.getPtRoutes.mockResolvedValue([]);

        const routes = await planRoutes({
            origin: ORIGIN, destination: DEST_FAR,
            departureTimeSec: DEP, ownBike: false,
        });

        const bike = routes.find(r => r.type === 'bike');
        expect(bike).toBeDefined();
        // 3 legs: walk → bike → walk
        expect(bike.legs.map(l => l.mode)).toEqual(['walk', 'bike', 'walk']);
        expect(bike.legs[1].duration).toBe(1500);
    });

    it('returns an empty array when GH walk + PT + bike all fail or yield nothing', async () => {
        gh.getWalkingRoute.mockRejectedValue(new Error('boom'));
        gh.getPtRoutes.mockRejectedValue(new Error('boom'));
        gh.getCyclingRoute.mockRejectedValue(new Error('boom'));

        const routes = await planRoutes({
            origin: ORIGIN, destination: DEST_FAR,
            departureTimeSec: DEP, ownBike: false,
        });
        expect(routes).toEqual([]);
    });

    it('sorts the final routes by arrivalTime ascending', async () => {
        const slowPt = { ...ptFixture, arrivalTime: DEP + 3000,
            legs: [{ ...ptFixture.legs[1], arrivalTime: DEP + 3000 }] };
        const fastPt = { ...ptFixture, arrivalTime: DEP + 1260 };

        gh.getWalkingRoute.mockResolvedValue(null);
        gh.getPtRoutes.mockResolvedValue([slowPt, fastPt]);

        const routes = await planRoutes({
            origin: ORIGIN, destination: DEST_FAR,
            departureTimeSec: DEP, ownBike: false,
        });

        const arrivals = routes.map(r => r.arrivalTime);
        expect(arrivals).toEqual([...arrivals].sort((a, b) => a - b));
    });
});

describe('MEVO and public transport', () => {
    const boarding = { lat: 54.356, lon: 18.650, name: 'Boarding stop' };
    const alighting = { lat: 54.444, lon: 18.650, name: 'Alighting stop' };
    const transferArrival = { lat: 54.400, lon: 18.650, name: 'Tram transfer stop' };
    const transferDeparture = { lat: 54.401, lon: 18.650, name: 'Bus transfer stop' };
    const originStation = { id: 'origin', name: 'Origin', lat: 54.3506, lon: 18.650 };
    const boardingStation = { id: 'board', name: 'Boarding', lat: 54.3554, lon: 18.650 };
    const alightingStation = { id: 'alight', name: 'Alighting', lat: 54.4446, lon: 18.650 };
    const destinationStation = { id: 'destination', name: 'Destination', lat: 54.4494, lon: 18.650 };
    const params = { origin: ORIGIN, destination: DEST_FAR, departureTimeSec: DEP };

    function mockStations(...unavailable) {
        const stations = [
            { point: ORIGIN, item: originStation, radius: 800, action: 'canRent' },
            { point: boarding, item: boardingStation, radius: 500, action: 'canReturn' },
            { point: alighting, item: alightingStation, radius: 500, action: 'canRent' },
            { point: DEST_FAR, item: destinationStation, radius: 800, action: 'canReturn' },
        ];
        mevo.getStationsNear.mockImplementation((lat, lon, radius, action) => {
            const station = stations.find(entry =>
                entry.point.lat === lat && entry.point.lon === lon &&
                entry.radius === radius && entry.action === action
            );
            return station && !unavailable.includes(station.item)
                ? [{ item: station.item, distance: 67 }]
                : [];
        });
    }

    function cyclingRoute(from, to) {
        return from === originStation && to === destinationStation
            ? { duration: 2400, distance: 11000 }
            : { duration: 120, distance: 550 };
    }

    function rentalLegs(route) {
        return route.legs.filter(leg => leg.rental?.providerId === 'mevo');
    }

    beforeEach(() => {
        vi.useFakeTimers().setSystemTime(new Date('2026-12-17T06:00:00Z'));
        fetch.mockResolvedValue(jsonResponse({ itineraries: [{ legs: [
            {
                mode: 'TRAM', routeShortName: '6', realTime: true, from: boarding, to: transferArrival,
                startTime: '2026-12-17T07:04:00Z', endTime: '2026-12-17T07:11:40Z',
            },
            {
                mode: 'WALK', from: transferArrival, to: transferDeparture,
                startTime: '2026-12-17T07:11:40Z', endTime: '2026-12-17T07:12:40Z',
            },
            {
                mode: 'BUS', routeShortName: '132', from: transferDeparture, to: alighting,
                startTime: '2026-12-17T07:13:00Z', endTime: '2026-12-17T07:19:00Z',
            },
        ] }] }));
        mockStations();
        gh.getWalkingRoute.mockResolvedValue({ duration: 60, distance: 67 });
        gh.getCyclingRoute.mockImplementation(async (from, to) => cyclingRoute(from, to));
    });

    afterEach(() => vi.useRealTimers());

    it('offers rentals before transit, after transit and at both ends', async () => {
        const routes = await planRoutes(params);
        const transit = routes.find(route => route.type === 'transit');
        const hybrids = routes.filter(route => route.type === 'hybrid');
        expect(hybrids).toHaveLength(3);
        expect(transit.legs[0]).toMatchObject({
            mode: 'tram', departureTime: DEP + 240, realTime: true,
        });
        expect(gh.getPtRoutes).not.toHaveBeenCalled();

        const scenarios = [
            {
                modes: ['walk', 'bike', 'walk', 'tram', 'walk', 'transit', 'walk'],
                rentals: [['MEVO Origin', 'MEVO Boarding']],
                duration: 1200,
            },
            {
                modes: ['walk', 'tram', 'walk', 'transit', 'walk', 'bike', 'walk'],
                rentals: [['MEVO Alighting', 'MEVO Destination']],
                duration: 1380,
            },
            {
                modes: ['walk', 'bike', 'walk', 'tram', 'walk', 'transit', 'walk', 'bike', 'walk'],
                rentals: [['MEVO Origin', 'MEVO Boarding'], ['MEVO Alighting', 'MEVO Destination']],
                duration: 1380,
            },
        ];
        const actual = hybrids.map(route => ({
            modes: route.legs.map(leg => leg.mode),
            rentals: rentalLegs(route).map(leg => [leg.from.name, leg.to.name]),
            duration: route.totalTime,
        }));
        expect(actual).toEqual(expect.arrayContaining(scenarios));

        for (const route of hybrids) {
            expect(route).toMatchObject({
                departureTime: DEP, arrivalTime: DEP + route.totalTime,
            });
            const firstTransitIndex = route.legs.findIndex(leg => leg.mode === 'tram');
            expect(route.legs.slice(firstTransitIndex, firstTransitIndex + 3)).toEqual(transit.legs);

            if (route.legs[1].mode === 'bike') {
                expect(route.legs[firstTransitIndex - 1].arrivalTime).toBe(transit.departureTime);
            }
        }
    });

    it('discards MEVO access when it reaches the transit stop one second late', async () => {
        gh.getCyclingRoute.mockImplementation(async (from, to) =>
            to === boardingStation ? { duration: 121, distance: 550 } : cyclingRoute(from, to)
        );
        const routes = await planRoutes(params);
        const hybrids = routes.filter(route => route.type === 'hybrid');
        expect(gh.getCyclingRoute).toHaveBeenCalledWith(originStation, boardingStation);
        expect(hybrids).toHaveLength(1);
        expect(rentalLegs(hybrids[0]).map(leg => leg.from.name)).toEqual(['MEVO Alighting']);
        expect(routes.map(route => route.type)).toContain('transit');
    });

    it.each([
        ['a return dock at the boarding stop', boardingStation, 'MEVO Alighting'],
        ['a rental bike at the alighting stop', alightingStation, 'MEVO Origin'],
    ])('keeps the other alternatives when there is no %s', async (_, unavailable, remainingPickup) => {
        mockStations(unavailable);
        const routes = await planRoutes(params);
        const hybrids = routes.filter(route => route.type === 'hybrid');
        expect(hybrids).toHaveLength(1);
        expect(rentalLegs(hybrids[0]).map(leg => leg.from.name)).toEqual([remainingPickup]);
        expect(routes.map(route => route.type).sort()).toEqual(['bike', 'hybrid', 'transit']);
    });

    it.each([
        ['access', originStation, boardingStation, 'MEVO Alighting'],
        ['egress', alightingStation, destinationStation, 'MEVO Origin'],
    ])('keeps the other alternatives when MEVO %s cycling fails', async (_, pickup, dropoff, remainingPickup) => {
        gh.getCyclingRoute.mockImplementation(async (from, to) => {
            if (from === pickup && to === dropoff) throw new Error('Cycling route unavailable');
            return cyclingRoute(from, to);
        });
        const routes = await planRoutes(params);
        const hybrids = routes.filter(route => route.type === 'hybrid');
        expect(gh.getCyclingRoute).toHaveBeenCalledWith(pickup, dropoff);
        expect(hybrids).toHaveLength(1);
        expect(rentalLegs(hybrids[0]).map(leg => leg.from.name)).toEqual([remainingPickup]);
        expect(routes.map(route => route.type).sort()).toEqual(['bike', 'hybrid', 'transit']);
    });
});

describe('MOTIS migration', () => {
    const params = { origin: ORIGIN, destination: DEST_FAR, departureTimeSec: DEP };

    it('uses the MOTIS timetable without GraphHopper PT and preserves live status', async () => {
        const start = new Date();
        const end = new Date(start.getTime() + 600000);
        fetch.mockResolvedValue({ ok: true, json: async () => ({ itineraries: [{ legs: [{
            mode: 'TRAM', from: ORIGIN, to: DEST_FAR, realTime: true, routeShortName: '3',
            startTime: start.toISOString(), endTime: end.toISOString(),
        }] }] }) });
        const routes = await planRoutes(params);
        expect(routes[0].legs[0]).toMatchObject({ mode: 'tram', realTime: true });
        expect(gh.getPtRoutes).not.toHaveBeenCalled();
        expect(gh.getWalkingRoute).not.toHaveBeenCalled();
    });

    it('does not override a valid empty result', async () => {
        fetch.mockResolvedValue({ ok: true, json: async () => ({ itineraries: [] }) });
        expect(await planRoutes(params)).toEqual([]);
        expect(gh.getPtRoutes).not.toHaveBeenCalled();
    });

    it('respects disabled fallback during an outage', async () => {
        vi.stubEnv('VITE_GRAPH_HOPPER_FALLBACK', 'false');
        try {
            expect(await planRoutes(params)).toEqual([]);
            expect(gh.getPtRoutes).not.toHaveBeenCalled();
        } finally {
            vi.unstubAllEnvs();
        }
    });

    it('moves a spring-gap departure forward and shares that time with the transit fallback', async () => {
        vi.useFakeTimers({ toFake: ['Date'] }).setSystemTime(new Date('2026-03-29T12:00Z'));
        vi.stubEnv('VITE_GRAPH_HOPPER_FALLBACK', 'true');
        try {
            gh.getWalkingRoute.mockResolvedValue({ duration: 300, distance: 350 });
            gh.getPtRoutes.mockResolvedValue([]);
            const routes = await planRoutes({ ...params, destination: DEST_CLOSE, departureTimeSec: 9000 });
            const motisUrl = new URL(fetch.mock.calls[0][0], 'https://local.test');
            expect(motisUrl.searchParams.get('time')).toBe('2026-03-29T03:30:00+02:00');
            expect(gh.getPtRoutes).toHaveBeenCalledWith(
                ORIGIN, DEST_CLOSE, '2026-03-29T01:30:00.000Z', expect.any(Object)
            );
            expect(routes).toMatchObject([{ type: 'walk', departureTime: 12600, arrivalTime: 12900 }]);
        } finally {
            vi.unstubAllEnvs();
            vi.useRealTimers();
        }
    });

    it('falls back on invalid JSON and preserves walking and bicycle request profiles', async () => {
        fetch.mockResolvedValue({ ok: true, json: async () => JSON.parse('{') });
        gh.getPtRoutes.mockResolvedValue([ptFixture]);
        gh.getWalkingRoute.mockResolvedValue(null);
        gh.getCyclingRoute.mockResolvedValue(null);
        const routes = await planRoutes({ ...params, ownBike: true });
        expect(gh.getPtRoutes).toHaveBeenCalledTimes(2);
        for (const [limitSolutions, egressProfile] of [[5, 'foot'], [3, 'bike']]) {
            expect(gh.getPtRoutes).toHaveBeenCalledWith(ORIGIN, DEST_FAR, expect.any(String), {
                limitSolutions, accessProfile: 'foot', egressProfile,
            });
        }
        expect(routes.map(route => route.type)).toEqual(['transit']);
    });

    it('keeps personal bike plus rail separate from direct cycling and transit-only options', async () => {
        const bike = {
            mode: 'BIKE', from: ORIGIN, to: ptFixture.legs[1].from,
            startTime: '2026-12-17T07:00Z', endTime: '2026-12-17T07:02Z', distance: 180,
        };
        const train = {
            mode: 'REGIONAL_RAIL', routeId: 'gtfs-skm_19', from: bike.to, to: DEST_FAR,
            startTime: '2026-12-17T07:05Z', endTime: '2026-12-17T07:20Z',
        };
        fetch.mockImplementation(async url => ({
            ok: true, json: async () => ({ itineraries: url.includes('requireBikeTransport=true')
                ? [{ legs: [bike, train] }, { legs: [train] }] : [{ legs: [train] }] }),
        }));
        gh.getCyclingRoute.mockResolvedValue({ duration: 1800, distance: 12000 });
        vi.useFakeTimers().setSystemTime(new Date('2026-12-17T06:00Z'));
        try {
            const routes = await planRoutes({ ...params, ownBike: true });
            expect(routes.map(route => route.type)).toEqual(['transit', 'hybrid', 'bike']);
            expect(routes[1].legs.map(l => l.mode)).toEqual(['bike', 'skm']);
            expect(routes[1].totalTime).toBe(1200);
            expect(gh.getPtRoutes).not.toHaveBeenCalled();
        } finally {
            vi.useRealTimers();
        }
    });

    it('checks MEVO pickup and return separately', async () => {
        gh.getPtRoutes.mockResolvedValue([]);
        await planRoutes(params);
        expect(mevo.getStationsNear).toHaveBeenCalledWith(ORIGIN.lat, ORIGIN.lon, 800, 'canRent');
        expect(mevo.getStationsNear).toHaveBeenCalledWith(DEST_FAR.lat, DEST_FAR.lon, 800, 'canReturn');
    });
});
