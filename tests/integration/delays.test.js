import { readFileSync } from 'node:fs';
import { JSDOM } from 'jsdom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../setup.js';

const html = readFileSync('public/delays.html', 'utf8');
const row = { route: '132', headsign: 'Port', lead_time_min: 7, ztm_delay_s: -90, model_final_s: 120, divergence_s: 210 };
const summary = {
    live: {
        overall: { gain: 8, model: 22, ztm: 30 }, routes_win: 1, routes_total: 2,
        buckets: [{ label: '5–10 min', model: 22, base: 30, gain: 8 }],
        top_wins: [{ route: '132', model: 20, ztm: 30, gain: 10 }],
    },
    planning: { buckets: [{ label: '15–20 min', model: 24, base: 31, gain: 7 }] },
    generated: '2026-12-17',
};

describe('delay dashboard', () => {
    let dom;

    async function render(response) {
        dom = new JSDOM(html, {
            url: 'https://local.test/delays.html',
            runScripts: 'dangerously',
            beforeParse(window) {
                window.fetch = vi.fn(async url => {
                    if (url === '/delays_summary.json') return jsonResponse(summary);
                    if (response instanceof Error) throw response;
                    return response;
                });
            },
        });
        const doc = dom.window.document;
        await vi.waitFor(() => expect(doc.getElementById('statustxt').textContent).not.toContain('connecting'));
        return doc;
    }

    afterEach(() => {
        dom?.window.close();
        dom = undefined;
    });

    it('renders the backtest summary even when live predictions are unavailable', async () => {
        const doc = await render(new Error('offline'));
        await vi.waitFor(() => expect(doc.getElementById('footer').textContent).toContain(summary.generated));
        expect(doc.querySelector('#headline .gain').textContent).toBe('+8s');
        expect(doc.querySelector('#bucketstbl tbody').textContent).toContain('5–10 min');
        expect(doc.querySelector('#wins tbody .route').textContent).toBe('132');
        expect(doc.querySelector('#planning tbody').textContent).toContain('15–20 min');
    });

    it('keeps ZTM and model columns distinct, escaping text and hiding only close pairs', async () => {
        const doc = await render(jsonResponse({ predictions: [
            { ...row, headsign: '<b>Port</b>' },
            { ...row, ztm_delay_s: 0, divergence_s: 120 },
            { ...row, ztm_delay_s: -60, model_final_s: 60, divergence_s: 120 },
        ] }));
        const rows = doc.querySelectorAll('#livebody tr');
        expect(rows).toHaveLength(2);
        expect(rows[0].cells[1].textContent).toBe('<b>Port</b>');
        expect(rows[0].querySelector('b')).toBeNull();
        expect([...rows[0].cells].slice(4).map(cell => cell.textContent))
            .toEqual(['1m 30s early', '+2m late', '+210s']);
        expect(rows[1].cells[4].textContent).toBe('on time');
        expect(doc.getElementById('shown').textContent).toContain('1 on-time hidden');
        expect(doc.getElementById('statustxt').textContent).toBe('Feed status · 3 departures · updated periodically');
    });

    it('counts incomplete records separately from hidden on-time departures', async () => {
        const doc = await render(jsonResponse({ predictions: [
            null, { ...row, model_final_s: null }, { ...row, ztm_delay_s: 'unknown' }, row,
            { ...row, ztm_delay_s: 0, model_final_s: 0, divergence_s: 0 },
        ] }));
        expect(doc.querySelectorAll('#livebody tr')).toHaveLength(1);
        expect(doc.querySelector('#livebody .late').textContent).toBe('+2m late');
        expect(doc.getElementById('statustxt').textContent)
            .toBe('Feed status · 2 departures · 3 incomplete records skipped · updated periodically');
        expect(doc.getElementById('shown').textContent).toBe('1 delayed · 1 on-time hidden');
    });

    it('reports an entirely incomplete response without showing fake departures', async () => {
        const doc = await render(jsonResponse({ predictions: [null, { ...row, divergence_s: '' }] }));
        expect(doc.getElementById('statustxt').textContent)
            .toBe('Feed status · 0 departures · 2 incomplete records skipped · updated periodically');
        expect(doc.getElementById('shown').textContent).toBe('0 delayed');
        expect(doc.querySelectorAll('#livebody tr')).toHaveLength(0);
    });

    it.each([
        ['network failure', new Error('offline')],
        ['server error', jsonResponse({}, { ok: false, status: 503 })],
        ['missing predictions', jsonResponse({})],
        ['invalid predictions', jsonResponse({ predictions: {} })],
    ])('shows the unavailable state on %s', async (_, response) => {
        const doc = await render(response);
        expect(doc.getElementById('status').classList.contains('stale')).toBe(true);
        expect(doc.getElementById('banner').textContent).toContain('unavailable');
        expect(doc.querySelectorAll('#livebody tr')).toHaveLength(0);
    });
});
