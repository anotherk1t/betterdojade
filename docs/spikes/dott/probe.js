import { pathToFileURL } from 'node:url';

const catalog = 'https://gbfs.api.ridedott.com/public/v2/gbfs.json';

async function read(url, request) {
    const response = await request(url, {
        headers: { Accept: 'application/json' },
        redirect: 'error',
        signal: AbortSignal.timeout(15000),
    });
    if (!response.ok) throw new Error('Dott HTTP ' + response.status);
    const feed = await response.json();
    if (feed?.version !== '2.3' || !feed.data) throw new Error('Expected GBFS 2.3');
    return feed;
}

export async function inspectRegion(region, request = fetch) {
    if (!/^[a-z0-9-]+$/.test(region)) throw new Error('Expected a region slug');
    const { data } = await read(catalog, request);
    const feeds = data.en?.feeds;
    if (!Array.isArray(feeds)) throw new Error('Invalid discovery document');

    function find(name) {
        const expected = new URL(region + '/' + name + '.json', catalog).href;
        return feeds.find(feed => feed?.name === name && feed.url === expected)?.url;
    }

    const typesUrl = find('vehicle_types');
    const statusUrl = find('free_bike_status');
    if (!typesUrl || !statusUrl) return { region, status: 'no matching public feed pair' };

    const types = (await read(typesUrl, request)).data.vehicle_types;
    const status = await read(statusUrl, request);
    const bikes = status.data.bikes;
    if (!Array.isArray(types) || !Array.isArray(bikes) || !Number.isInteger(status.last_updated)) {
        throw new Error('Invalid fleet response');
    }

    const scooterIds = new Set(types.filter(t => t?.form_factor === 'scooter' &&
        t.propulsion_type === 'electric' && t.vehicle_type_id).map(t => t.vehicle_type_id));
    const scooters = bikes.filter(b => scooterIds.has(b?.vehicle_type_id));
    const located = scooters.filter(b => Number.isFinite(b.lat) && Math.abs(b.lat) <= 90 &&
        Number.isFinite(b.lon) && Math.abs(b.lon) <= 180);

    return {
        region,
        updated: new Date(status.last_updated * 1000).toISOString(),
        ttlSeconds: status.ttl,
        scooterRecords: scooters.length,
        withCoordinates: located.length,
        withBattery: scooters.filter(b => Number.isFinite(b.current_fuel_percent) &&
            b.current_fuel_percent >= 0 && b.current_fuel_percent <= 1).length,
        withRange: scooters.filter(b => Number.isFinite(b.current_range_meters) &&
            b.current_range_meters >= 0).length,
        locatedAndUnreservedAndEnabled: located.filter(b => b.is_reserved === false && b.is_disabled === false).length,
    };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
    console.log(JSON.stringify(await inspectRegion(process.argv[2] ?? 'gdansk'), null, 2));
}
