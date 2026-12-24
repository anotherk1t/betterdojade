import { describe, expect, it, vi } from 'vitest';
import { inspectRegion } from './probe.js';

const feeds = ['vehicle_types', 'free_bike_status'].map(name => ({
    name, url: 'https://gbfs.api.ridedott.com/public/v2/hannover/' + name + '.json',
}));
const response = data => ({
    ok: true, json: async () => ({ version: '2.3', last_updated: 1700000000, ttl: 300, data }),
});
const catalog = response({ en: { feeds } });
const types = response({ vehicle_types: [
    { vehicle_type_id: 's', form_factor: 'scooter', propulsion_type: 'electric' },
    { vehicle_type_id: 'b', form_factor: 'bicycle', propulsion_type: 'electric' },
] });

describe('public Dott GBFS probe', () => {
    it('never substitutes another region or treats a missing feed as an empty fleet', async () => {
        const request = vi.fn().mockResolvedValue(catalog);
        expect(await inspectRegion('gdansk', request)).toEqual({
            region: 'gdansk', status: 'no matching public feed pair',
        });
        expect(request).toHaveBeenCalledTimes(1);
    });

    it('reports aggregate electric scooter fields and requires explicit availability flags', async () => {
        const scooter = {
            vehicle_type_id: 's', lat: 52.37, lon: 9.73, is_disabled: false, is_reserved: false,
        };
        const bikes = [
            { ...scooter, current_fuel_percent: 0, current_range_meters: 0 },
            { ...scooter, is_reserved: true }, { ...scooter, is_disabled: true },
            { ...scooter, is_reserved: null }, { ...scooter, lat: 99, current_fuel_percent: 120 },
            { ...scooter, vehicle_type_id: 'b' }, null,
        ];
        const request = vi.fn().mockResolvedValueOnce(catalog).mockResolvedValueOnce(types)
            .mockResolvedValueOnce(response({ bikes }));
        expect(await inspectRegion('hannover', request)).toEqual({
            region: 'hannover', updated: '2023-11-14T22:13:20.000Z', ttlSeconds: 300,
            scooterRecords: 5, withCoordinates: 4, withBattery: 1, withRange: 1,
            locatedAndUnreservedAndEnabled: 1,
        });
        expect(request.mock.calls.slice(1).map(([url]) => url)).toEqual(feeds.map(feed => feed.url));
    });

    it('stops on HTTP failure', async () => {
        const request = vi.fn().mockResolvedValue({ ok: false, status: 429 });
        await expect(inspectRegion('hannover', request)).rejects.toThrow('Dott HTTP 429');
        expect(request).toHaveBeenCalledTimes(1);
    });

    it('rejects a missing vehicle list', async () => {
        const request = vi.fn().mockResolvedValueOnce(catalog).mockResolvedValueOnce(types)
            .mockResolvedValueOnce(response({}));
        await expect(inspectRegion('hannover', request)).rejects.toThrow('Invalid fleet response');
    });
});
