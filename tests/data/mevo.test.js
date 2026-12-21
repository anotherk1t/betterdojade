import { beforeEach, describe, expect, it, vi } from 'vitest';

// Mock the JSON snapshot so the test is hermetic and independent of the real file.
vi.mock('../../src/data/mevo_stations_snapshot.json', () => ({
    default: {
        stations: [
            { id: 's1', name: 'Centrum', address: 'Main St', lat: 54.350, lon: 18.650, capacity: 10 },
            { id: 's2', name: 'Park',                       lat: 54.351, lon: 18.650, capacity: 5 },
            { id: 's3', name: 'Far',                        lat: 54.370, lon: 18.650 },
        ],
    },
}));

describe('mevo', () => {
    let mevo;

    beforeEach(async () => {
        // Re-import the module fresh so the module-level `stations` cache resets.
        vi.resetModules();
        vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
        mevo = await import('../../src/data/mevo.js');
    });

    it('getStations returns [] before loadStations is called', () => {
        expect(mevo.getStations()).toEqual([]);
    });

    it('getStationsNear returns [] before stations are loaded', () => {
        expect(mevo.getStationsNear(54.35, 18.65)).toEqual([]);
    });

    it('loadStations normalizes shape and defaults address/capacity', async () => {
        const stations = await mevo.loadStations();
        expect(stations).toHaveLength(3);
        expect(stations[0]).toEqual({
            id: 's1', name: 'Centrum', address: 'Main St',
            lat: 54.350, lon: 18.650, capacity: 10, type: 'mevo',
        });
        // Missing address → empty string, missing capacity → 0
        expect(stations[2].address).toBe('');
        expect(stations[2].capacity).toBe(0);
    });

    it('loadStations is idempotent (returns cached list on second call)', async () => {
        const first = await mevo.loadStations();
        const second = await mevo.loadStations();
        expect(second).toBe(first);
    });

    it('getStationsNear filters by radius and sorts by distance', async () => {
        await mevo.loadStations();
        // 800m default — s1 (0m) and s2 (~111m) are in range; s3 (~2.2km) is not.
        const near = mevo.getStationsNear(54.350, 18.650);
        const ids = near.map(n => n.item.id);
        expect(ids).toEqual(['s1', 's2']);
        // Sorted ascending by distance
        expect(near[0].distance).toBeLessThanOrEqual(near[1].distance);
    });

    it('getStationsNear honors a custom radius', async () => {
        await mevo.loadStations();
        const near = mevo.getStationsNear(54.350, 18.650, 50);
        expect(near.map(n => n.item.id)).toEqual(['s1']);
    });

    it('never fabricates availability from the snapshot', async () => {
        await mevo.loadStations();
        expect(mevo.getStationAvailability('s1')).toBeNull();
    });
});

describe('official MEVO GBFS', () => {
    async function setup(age = 0) {
        vi.resetModules();
        const mevo = await import('../../src/data/mevo.js');
        const now = Math.floor(Date.now() / 1000) - age;
        const stations = ['A', 'B', 'C'].map(station_id => ({ station_id, name: station_id, lat: 54.35, lon: 18.65 }));
        const feeds = ['station_information', 'station_status'].map(name => ({
            name, url: 'https://gbfs.urbansharing.com/rowermevo.pl/' + name + '.json',
        }));
        const requests = vi.fn();
        for (const body of [
            { data: { pl: { feeds } } },
            { data: { stations } },
            { last_updated: now, data: { stations: stations.map((row, i) => ({
                ...row, is_installed: i !== 2, is_renting: true, is_returning: true,
                num_bikes_available: i === 1 ? 0 : 3, num_docks_available: i === 0 ? 0 : 4,
            })) } },
        ]) requests.mockResolvedValueOnce({ ok: true, json: async () => body });
        vi.stubGlobal('fetch', requests);
        await Promise.all([mevo.loadStations(), mevo.loadStations()]);
        return mevo;
    }

    it('discovers feeds once, identifies the client and separates pickup from return', async () => {
        const mevo = await setup();
        expect(fetch).toHaveBeenCalledTimes(3);
        for (const [, options] of fetch.mock.calls) expect(options.headers['Client-Identifier']).toBeTruthy();
        expect(mevo.getStationsNear(54.35, 18.65, 800, 'canRent').map(s => s.item.id)).toEqual(['A']);
        expect(mevo.getStationsNear(54.35, 18.65, 800, 'canReturn').map(s => s.item.id)).toEqual(['B']);
    });

    it('keeps the map but excludes stale availability from planning', async () => {
        const mevo = await setup(600);
        expect(mevo.getStations()).toHaveLength(3);
        expect(mevo.getStationAvailability('A')).toBeNull();
        expect(mevo.getStationsNear(54.35, 18.65, 800, 'canRent')).toHaveLength(0);
    });
});
