import { getMotisRoutes, departureOnServiceDay } from './motis.js';
import { haversine, estimateWalkTime } from './geo.js';
import { getStationsNear } from '../data/mevo.js';
import { getWalkingRoute, getCyclingRoute, getPtRoutes } from './graphhopper.js';
import { loadShapes, getShapeForLeg, shapesLoaded } from '../data/shapes.js';

async function transitRoutes(from, to, date, bike = false) {
    const limit = bike ? 3 : 5;
    try {
        return await getMotisRoutes(from, to, date, { bike, limit });
    } catch (error) {
        console.warn('[MOTIS]', error.message);
        if (import.meta.env.VITE_GRAPH_HOPPER_FALLBACK === 'false') return [];
        return getPtRoutes(from, to, date.toISOString(), {
            limitSolutions: limit, accessProfile: 'foot', egressProfile: bike ? 'bike' : 'foot',
        }).catch(() => []);
    }
}

export async function planRoutes({ origin, destination, departureTimeSec, ownBike = false, preferredMode }) {
    const routes = [];
    const directDistance = haversine(origin.lat, origin.lon, destination.lat, destination.lon);
    const date = departureOnServiceDay(departureTimeSec);
    const [walkRoute, ptRoutes, ptBikeRoutes, personalBike] = await Promise.all([
        directDistance < 2000 || preferredMode === 'walk'
            ? getWalkingRoute(origin, destination).catch(() => null) : null,
        transitRoutes(origin, destination, date),
        ownBike ? transitRoutes(origin, destination, date, true) : [],
        ownBike ? getCyclingRoute(origin, destination).catch(() => null) : null,
    ]);

    if (personalBike) {
        const arrivalTime = departureTimeSec + personalBike.duration;
        routes.push({
            type: 'bike', totalTime: personalBike.duration, departureTime: departureTimeSec, arrivalTime,
            legs: [{ ...personalBike, mode: 'bike', from: origin, to: destination, departureTime: departureTimeSec, arrivalTime }],
        });
    }

    if (walkRoute) {
        routes.push({
            type: 'walk',
            totalTime: walkRoute.duration,
            departureTime: departureTimeSec,
            arrivalTime: departureTimeSec + walkRoute.duration,
            legs: [{
                mode: 'walk',
                from: { lat: origin.lat, lon: origin.lon, name: 'Start' },
                to: { lat: destination.lat, lon: destination.lon, name: 'Destination' },
                departureTime: departureTimeSec,
                arrivalTime: departureTimeSec + walkRoute.duration,
                duration: walkRoute.duration,
                distance: walkRoute.distance,
                geometry: walkRoute.geometry,
            }],
        });
    }

    // --- MEVO bike with walk access/egress (if stations nearby) ---
    const originBikeStations = getStationsNear(origin.lat, origin.lon, 800, 'canRent');
    const destBikeStations = getStationsNear(destination.lat, destination.lon, 800, 'canReturn');

    if (originBikeStations.length && destBikeStations.length && originBikeStations[0].item.id !== destBikeStations[0].item.id) {
        const bikeStn = originBikeStations[0].item;
        const destStn = destBikeStations[0].item;

        const [mevoBikeRoute, walkToRoute, walkFromRoute] = await Promise.all([
            getCyclingRoute(bikeStn, destStn).catch(() => null),
            getWalkingRoute(origin, bikeStn).catch(() => null),
            getWalkingRoute(destStn, destination).catch(() => null),
        ]);

        const walkToBike   = walkToRoute?.duration   ?? estimateWalkTime(originBikeStations[0].distance);
        const walkFromBike = walkFromRoute?.duration  ?? estimateWalkTime(destBikeStations[0].distance);
        const bikeTime = mevoBikeRoute?.duration ?? 0;
        const totalBikeTime = walkToBike + bikeTime + walkFromBike;

        if (mevoBikeRoute) {
            routes.push({
                type: 'bike',
                totalTime: totalBikeTime,
                departureTime: departureTimeSec,
                arrivalTime: departureTimeSec + totalBikeTime,
                legs: [
                    {
                        mode: 'walk',
                        from: { lat: origin.lat, lon: origin.lon, name: 'Start' },
                        to: { lat: bikeStn.lat, lon: bikeStn.lon, name: `MEVO ${bikeStn.name}` },
                        departureTime: departureTimeSec,
                        arrivalTime: departureTimeSec + walkToBike,
                        duration: walkToBike,
                        distance: walkToRoute?.distance ?? originBikeStations[0].distance,
                        geometry: walkToRoute?.geometry,
                    },
                    {
                        mode: 'bike',
                        rental: { providerId: 'mevo' },
                        from: { lat: bikeStn.lat, lon: bikeStn.lon, name: `MEVO ${bikeStn.name}` },
                        to: { lat: destStn.lat, lon: destStn.lon, name: `MEVO ${destStn.name}` },
                        departureTime: departureTimeSec + walkToBike,
                        arrivalTime: departureTimeSec + walkToBike + bikeTime,
                        duration: bikeTime,
                        distance: mevoBikeRoute.distance,
                        geometry: mevoBikeRoute.geometry,
                    },
                    {
                        mode: 'walk',
                        from: { lat: destStn.lat, lon: destStn.lon, name: `MEVO ${destStn.name}` },
                        to: { lat: destination.lat, lon: destination.lon, name: 'Destination' },
                        departureTime: departureTimeSec + walkToBike + bikeTime,
                        arrivalTime: departureTimeSec + totalBikeTime,
                        duration: walkFromBike,
                        distance: walkFromRoute?.distance ?? destBikeStations[0].distance,
                        geometry: walkFromRoute?.geometry,
                    },
                ],
            });
        }
    }

    const TRANSIT_MODES = new Set(['transit', 'tram', 'skm', 'pkm', 'polregio']);
    for (const ptRoute of ptRoutes) {
        const hasPtLeg = ptRoute.legs?.some(l => TRANSIT_MODES.has(l.mode));
        if (hasPtLeg) routes.push(ptRoute);
    }

    for (const ptBikeRoute of ptBikeRoutes) {
        const hasPtLeg = ptBikeRoute.legs?.some(l => TRANSIT_MODES.has(l.mode));
        if (hasPtLeg && ptBikeRoute.legs.some(l => l.mode === 'bike')) {
            ptBikeRoute.type = 'hybrid';
            routes.push(ptBikeRoute);
        }
    }

    // -----------------------------------------------------------------------
    // MEVO + PT hybrid routes
    // Generates: walk→MEVO→PT→walk, walk→PT→MEVO→walk, walk→MEVO→PT→MEVO→walk
    // -----------------------------------------------------------------------
    for (const ptRoute of ptRoutes) {
        if (!ptRoute.legs || ptRoute.legs.length === 0) continue;

        // Find the first and last PT (non-walk) legs to get boarding/alighting points
        const firstPtLegIdx = ptRoute.legs.findIndex(l => l.mode !== 'walk' && l.mode !== 'bike');
        const lastPtLegIdx = findLastIndex(ptRoute.legs, l => l.mode !== 'walk' && l.mode !== 'bike');
        if (firstPtLegIdx < 0) continue;

        const firstPtLeg = ptRoute.legs[firstPtLegIdx];
        const lastPtLeg = ptRoute.legs[lastPtLegIdx];
        const ptLegs = ptRoute.legs.slice(firstPtLegIdx, lastPtLegIdx + 1); // all PT+transfer legs

        const boardingPoint = firstPtLeg.from;
        const alightingPoint = lastPtLeg.to;
        if (!boardingPoint || !alightingPoint) continue;

        // Find MEVO stations near boarding and alighting points
        const mevoNearBoarding = getStationsNear(boardingPoint.lat, boardingPoint.lon, 500, 'canReturn');
        const mevoNearAlighting = getStationsNear(alightingPoint.lat, alightingPoint.lon, 500, 'canRent');

        // --- Pattern A: walk → MEVO → PT → walk ---
        // Bike from origin-area MEVO to boarding-area MEVO, then PT, then walk
        if (originBikeStations.length > 0 && mevoNearBoarding.length > 0) {
            const originStn = originBikeStations[0].item;
            const boardStn = mevoNearBoarding[0].item;
            // Only if biking to the station is meaningful (>200m)
            const bikeDist = haversine(originStn.lat, originStn.lon, boardStn.lat, boardStn.lon);
            if (bikeDist > 200) {
                const hybrid = await buildMevoPtHybrid({
                    origin, destination, departureTimeSec,
                    mevoAccessStn: originStn, mevoAccessDist: originBikeStations[0].distance,
                    mevoEgressStn: null, mevoEgressDist: 0,
                    boardingPoint, alightingPoint, ptLegs,
                });
                if (hybrid) routes.push(hybrid);
            }
        }

        // --- Pattern B: walk → PT → MEVO → walk ---
        // Walk to PT, then bike from alighting-area MEVO to dest-area MEVO
        if (destBikeStations.length > 0 && mevoNearAlighting.length > 0) {
            const alightStn = mevoNearAlighting[0].item;
            const destStn = destBikeStations[0].item;
            const bikeDist = haversine(alightStn.lat, alightStn.lon, destStn.lat, destStn.lon);
            if (bikeDist > 200) {
                const hybrid = await buildMevoPtHybrid({
                    origin, destination, departureTimeSec,
                    mevoAccessStn: null, mevoAccessDist: 0,
                    mevoEgressStn: destBikeStations[0],
                    mevoEgressAlightStn: alightStn,
                    boardingPoint, alightingPoint, ptLegs,
                });
                if (hybrid) routes.push(hybrid);
            }
        }

        // --- Pattern C: walk → MEVO → PT → MEVO → walk ---
        if (originBikeStations.length > 0 && mevoNearBoarding.length > 0 &&
            destBikeStations.length > 0 && mevoNearAlighting.length > 0) {
            const originStn = originBikeStations[0].item;
            const boardStn = mevoNearBoarding[0].item;
            const alightStn = mevoNearAlighting[0].item;
            const destStn = destBikeStations[0].item;
            const accessDist = haversine(originStn.lat, originStn.lon, boardStn.lat, boardStn.lon);
            const egressDist = haversine(alightStn.lat, alightStn.lon, destStn.lat, destStn.lon);
            if (accessDist > 200 && egressDist > 200) {
                const hybrid = await buildMevoPtHybrid({
                    origin, destination, departureTimeSec,
                    mevoAccessStn: originStn, mevoAccessDist: originBikeStations[0].distance,
                    mevoEgressStn: destBikeStations[0],
                    mevoEgressAlightStn: alightStn,
                    boardingPoint, alightingPoint, ptLegs,
                });
                if (hybrid) routes.push(hybrid);
            }
        }

        break; // Only augment the first PT route to avoid too many combos
    }

    // Sort by arrival time and deduplicate similar routes
    routes.sort((a, b) => a.arrivalTime - b.arrivalTime);

    // Remove duplicates (same arrival within 60s and same number of legs)
    const unique = [];
    for (const r of routes) {
        const isDup = unique.some(u =>
            Math.abs(u.arrivalTime - r.arrivalTime) < 60 &&
            u.legs.length === r.legs.length &&
            u.type === r.type &&
            u.legs.some(l => l.rental) === r.legs.some(l => l.rental)
        );
        if (!isDup) unique.push(r);
    }

    if (preferredMode) {
        const preferred = route => preferredMode === 'mevo'
            ? route.legs.some(l => l.rental?.providerId === 'mevo')
            : route.type === preferredMode;
        unique.sort((a, b) => Number(preferred(b)) - Number(preferred(a)));
    }
    const finalRoutes = unique.slice(0, 7);

    // Enrich walk/bike legs with real GraphHopper geometry (replace straight lines)
    const legacy = finalRoutes.filter(r => r.legs.some(l => l.feedId?.startsWith('gtfs_')));
    if (legacy.length) await enrichLegsWithGeometry(legacy);

    return finalRoutes;
}

/**
 * Find the last index matching a predicate.
 */
function findLastIndex(arr, pred) {
    for (let i = arr.length - 1; i >= 0; i--) {
        if (pred(arr[i])) return i;
    }
    return -1;
}

/**
 * Build a MEVO+PT hybrid route.
 * Replaces walk access and/or egress of a PT route with MEVO bike legs.
 *
 * @param {Object} params
 * @param {{ lat, lon }} params.origin
 * @param {{ lat, lon }} params.destination
 * @param {number} params.departureTimeSec
 * @param {Object|null} params.mevoAccessStn - MEVO station near origin (null = walk access)
 * @param {number} params.mevoAccessDist - Walk distance to access MEVO station
 * @param {Object|null} params.mevoEgressStn - { item, distance } near destination (null = walk egress)
 * @param {Object|null} params.mevoEgressAlightStn - MEVO station near alighting point
 * @param {{ lat, lon, name }} params.boardingPoint - PT boarding location
 * @param {{ lat, lon, name }} params.alightingPoint - PT alighting location
 * @param {Array} params.ptLegs - The PT legs to keep in the middle
 * @returns {Object|null} A hybrid route, or null if routing fails.
 */
async function buildMevoPtHybrid({
    origin, destination, departureTimeSec,
    mevoAccessStn, mevoAccessDist,
    mevoEgressStn, mevoEgressAlightStn,
    boardingPoint, alightingPoint, ptLegs,
}) {
    const legs = [];
    let clock = departureTimeSec;

    // --- Access: walk → MEVO → ride to boarding, OR walk to boarding ---
    if (mevoAccessStn) {
        // Walk from origin to MEVO station
        const walkToMevo = await getWalkingRoute(origin, mevoAccessStn).catch(() => null);
        const walkDur = walkToMevo?.duration ?? estimateWalkTime(mevoAccessDist);
        legs.push({
            mode: 'walk',
            from: { lat: origin.lat, lon: origin.lon, name: 'Start' },
            to: { lat: mevoAccessStn.lat, lon: mevoAccessStn.lon, name: `MEVO ${mevoAccessStn.name}` },
            departureTime: clock,
            arrivalTime: clock + walkDur,
            duration: walkDur,
            distance: walkToMevo?.distance ?? mevoAccessDist,
            geometry: walkToMevo?.geometry,
        });
        clock += walkDur;

        // Bike from MEVO to near boarding point — find MEVO station near boarding
        const mevoNearBoard = getStationsNear(boardingPoint.lat, boardingPoint.lon, 500, 'canReturn');
        const boardMevoStn = mevoNearBoard.length > 0 ? mevoNearBoard[0].item : null;
        if (boardMevoStn) {
            const bikeRoute = await getCyclingRoute(mevoAccessStn, boardMevoStn).catch(() => null);
            if (!bikeRoute) return null;
            const bikeDur = bikeRoute.duration;
            legs.push({
                mode: 'bike',
                rental: { providerId: 'mevo' },
                from: { lat: mevoAccessStn.lat, lon: mevoAccessStn.lon, name: `MEVO ${mevoAccessStn.name}` },
                to: { lat: boardMevoStn.lat, lon: boardMevoStn.lon, name: `MEVO ${boardMevoStn.name}` },
                departureTime: clock,
                arrivalTime: clock + bikeDur,
                duration: bikeDur,
                distance: bikeRoute?.distance ?? haversine(mevoAccessStn.lat, mevoAccessStn.lon, boardMevoStn.lat, boardMevoStn.lon),
                geometry: bikeRoute?.geometry,
            });
            clock += bikeDur;

            // Walk from MEVO drop-off to boarding point
            const walkToBoard = await getWalkingRoute(boardMevoStn, boardingPoint).catch(() => null);
            const walkBoardDur = walkToBoard?.duration ?? estimateWalkTime(
                haversine(boardMevoStn.lat, boardMevoStn.lon, boardingPoint.lat, boardingPoint.lon)
            );
            if (walkBoardDur > 0) {
                legs.push({
                    mode: 'walk',
                    from: { lat: boardMevoStn.lat, lon: boardMevoStn.lon, name: `MEVO ${boardMevoStn.name}` },
                    to: { lat: boardingPoint.lat, lon: boardingPoint.lon, name: boardingPoint.name },
                    departureTime: clock,
                    arrivalTime: clock + walkBoardDur,
                    duration: walkBoardDur,
                    distance: walkToBoard?.distance ?? haversine(boardMevoStn.lat, boardMevoStn.lon, boardingPoint.lat, boardingPoint.lon),
                    geometry: walkToBoard?.geometry,
                });
                clock += walkBoardDur;
            }
        } else {
            return null; // No MEVO station near boarding — can't build this hybrid
        }
    } else {
        // Walk access to boarding point
        const walkToBoard = await getWalkingRoute(origin, boardingPoint).catch(() => null);
        const walkDur = walkToBoard?.duration ?? estimateWalkTime(
            haversine(origin.lat, origin.lon, boardingPoint.lat, boardingPoint.lon)
        );
        legs.push({
            mode: 'walk',
            from: { lat: origin.lat, lon: origin.lon, name: 'Start' },
            to: { lat: boardingPoint.lat, lon: boardingPoint.lon, name: boardingPoint.name },
            departureTime: clock,
            arrivalTime: clock + walkDur,
            duration: walkDur,
            distance: walkToBoard?.distance ?? haversine(origin.lat, origin.lon, boardingPoint.lat, boardingPoint.lon),
            geometry: walkToBoard?.geometry,
        });
        clock += walkDur;
    }

    // --- PT legs (use their actual timings) ---
    const ptDepartureTime = ptLegs[0]?.departureTime ?? clock;
    if (clock > ptDepartureTime) return null;

    for (const ptLeg of ptLegs) {
        legs.push({ ...ptLeg }); // Copy PT legs as-is
    }
    clock = ptLegs[ptLegs.length - 1]?.arrivalTime ?? clock;

    // --- Egress: walk from alighting → MEVO → ride → walk to dest, OR walk ---
    if (mevoEgressStn && mevoEgressAlightStn) {
        const destStn = mevoEgressStn.item;

        // Walk from alighting point to MEVO station nearby
        const walkToMevo = await getWalkingRoute(alightingPoint, mevoEgressAlightStn).catch(() => null);
        const walkDur = walkToMevo?.duration ?? estimateWalkTime(
            haversine(alightingPoint.lat, alightingPoint.lon, mevoEgressAlightStn.lat, mevoEgressAlightStn.lon)
        );
        if (walkDur > 0) {
            legs.push({
                mode: 'walk',
                from: { lat: alightingPoint.lat, lon: alightingPoint.lon, name: alightingPoint.name },
                to: { lat: mevoEgressAlightStn.lat, lon: mevoEgressAlightStn.lon, name: `MEVO ${mevoEgressAlightStn.name}` },
                departureTime: clock,
                arrivalTime: clock + walkDur,
                duration: walkDur,
                distance: walkToMevo?.distance ?? haversine(alightingPoint.lat, alightingPoint.lon, mevoEgressAlightStn.lat, mevoEgressAlightStn.lon),
                geometry: walkToMevo?.geometry,
            });
            clock += walkDur;
        }

        // Bike from alighting-area MEVO to dest-area MEVO
        const bikeRoute = await getCyclingRoute(mevoEgressAlightStn, destStn).catch(() => null);
        if (!bikeRoute) return null;
        const bikeDur = bikeRoute.duration;
        legs.push({
            mode: 'bike',
            rental: { providerId: 'mevo' },
            from: { lat: mevoEgressAlightStn.lat, lon: mevoEgressAlightStn.lon, name: `MEVO ${mevoEgressAlightStn.name}` },
            to: { lat: destStn.lat, lon: destStn.lon, name: `MEVO ${destStn.name}` },
            departureTime: clock,
            arrivalTime: clock + bikeDur,
            duration: bikeDur,
            distance: bikeRoute?.distance ?? haversine(mevoEgressAlightStn.lat, mevoEgressAlightStn.lon, destStn.lat, destStn.lon),
            geometry: bikeRoute?.geometry,
        });
        clock += bikeDur;

        // Walk from MEVO to destination
        const walkToDest = await getWalkingRoute(destStn, destination).catch(() => null);
        const walkDestDur = walkToDest?.duration ?? estimateWalkTime(mevoEgressStn.distance);
        legs.push({
            mode: 'walk',
            from: { lat: destStn.lat, lon: destStn.lon, name: `MEVO ${destStn.name}` },
            to: { lat: destination.lat, lon: destination.lon, name: 'Destination' },
            departureTime: clock,
            arrivalTime: clock + walkDestDur,
            duration: walkDestDur,
            distance: walkToDest?.distance ?? mevoEgressStn.distance,
            geometry: walkToDest?.geometry,
        });
        clock += walkDestDur;
    } else {
        // Walk egress from alighting to destination
        const walkToDest = await getWalkingRoute(alightingPoint, destination).catch(() => null);
        const walkDur = walkToDest?.duration ?? estimateWalkTime(
            haversine(alightingPoint.lat, alightingPoint.lon, destination.lat, destination.lon)
        );
        legs.push({
            mode: 'walk',
            from: { lat: alightingPoint.lat, lon: alightingPoint.lon, name: alightingPoint.name },
            to: { lat: destination.lat, lon: destination.lon, name: 'Destination' },
            departureTime: clock,
            arrivalTime: clock + walkDur,
            duration: walkDur,
            distance: walkToDest?.distance ?? haversine(alightingPoint.lat, alightingPoint.lon, destination.lat, destination.lon),
            geometry: walkToDest?.geometry,
        });
        clock += walkDur;
    }

    const totalTime = clock - departureTimeSec;

    return {
        type: 'hybrid',
        totalTime,
        departureTime: legs[0].departureTime,
        arrivalTime: legs[legs.length - 1].arrivalTime,
        legs,
    };
}

/**
 * Fetch GraphHopper walking/cycling geometry for all walk and bike legs that
 * don't already have proper geometry (more than just 2 endpoints).
 * Requests are batched in parallel per route to keep latency low.
 */
async function enrichLegsWithGeometry(routes) {
    // Ensure GTFS shapes are loaded (lazy, one-time fetch)
    if (!shapesLoaded()) {
        await loadShapes();
    }

    const tasks = [];
    const PT_MODES = new Set(['transit', 'tram', 'skm', 'pkm', 'polregio']);

    for (const route of routes) {
        for (const leg of route.legs) {
            if (!leg.from || !leg.to) continue;

            // --- PT legs: enrich with GTFS shape geometry ---
            if (PT_MODES.has(leg.mode) && leg.feedId && leg.routeId) {
                const shape = getShapeForLeg(
                    leg.feedId, leg.routeId, leg.from, leg.to
                );
                if (shape && shape.length > 2) {
                    leg.geometry = shape;
                    continue;  // done with this leg
                }
                // else: no shape found → keep whatever geometry we have
            }

            // Skip legs that already have real geometry (>2 points)
            if (leg.geometry && leg.geometry.length > 2) continue;

            if (leg.mode === 'walk') {
                tasks.push(
                    getWalkingRoute(leg.from, leg.to)
                        .then(result => {
                            if (result) {
                                leg.geometry = result.geometry;
                                leg.distance = result.distance;
                                leg.duration = result.duration;
                            }
                        })
                        .catch(() => { /* keep straight-line fallback */ })
                );
            } else if (leg.mode === 'bike' && (!leg.geometry || leg.geometry.length <= 2)) {
                tasks.push(
                    getCyclingRoute(leg.from, leg.to)
                        .then(result => {
                            if (result) {
                                leg.geometry = result.geometry;
                                leg.distance = result.distance;
                                leg.duration = result.duration;
                            }
                        })
                        .catch(() => { /* keep straight-line fallback */ })
                );
            }
        }
    }

    if (tasks.length > 0) {
        await Promise.all(tasks);
    }
}
