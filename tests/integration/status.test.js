import { readFileSync } from 'node:fs';
import { JSDOM } from 'jsdom';
import { afterEach, describe, expect, it, vi } from 'vitest';

const html = readFileSync('public/status.html', 'utf8');

const okPayload = {
    checked_at: 1800000000,
    overall: 'ok',
    components: {
        motis: { status: 'ok', detail: 'ready (rt, gbfs)', latency_ms: 14 },
        gtfs: { status: 'ok', last_modified: '2026-12-21T10:00:00Z', age_hours: 2.5 },
        gtfs_rt: { status: 'ok', age_seconds: 35 },
        mevo: { status: 'ok', detail: 'station_status reachable (660 stations); last update 20s ago' },
        delay: { status: 'ok', detail: 'healthy; 120 predictions' },
    },
};

function makeResponse(body, { ok = true, status = 200, contentType = 'application/json; charset=utf-8' } = {}) {
    return {
        ok,
        status,
        headers: {
            get(name) {
                return name.toLowerCase() === 'content-type' ? contentType : null;
            },
        },
        async json() {
            if (typeof body === 'string') throw new SyntaxError('Unexpected token <');
            return body;
        },
    };
}

describe('status page', () => {
    let dom;

    async function render({ url, response }) {
        const fetchMock = vi.fn(async () => response);
        dom = new JSDOM(html, {
            url,
            runScripts: 'dangerously',
            beforeParse(window) {
                window.fetch = fetchMock;
            },
        });
        const doc = dom.window.document;
        await vi.waitFor(() =>
            expect(doc.getElementById('overall-title').textContent).not.toBe('Checking dependencies'),
        );
        return { doc, fetchMock };
    }

    afterEach(() => {
        dom?.window.close();
        dom = undefined;
    });

    it('uses the local status API port on localhost without an override and renders all cards', async () => {
        const { doc, fetchMock } = await render({
            url: 'http://localhost:8787/status',
            response: makeResponse(okPayload),
        });
        expect(fetchMock).toHaveBeenCalledWith('http://127.0.0.1:8092/api/status', { cache: 'no-store' });
        expect(doc.getElementById('overall-title').textContent).toBe('All systems operational');
        expect(doc.getElementById('overall-detail').textContent).toBe('5 operational');
        expect(doc.querySelector('[data-component="motis"] [data-field="latency"]').textContent).toBe('14 ms');
        expect(doc.querySelector('[data-component="mevo"] [data-field="detail"]').textContent).toContain('660 stations');
        expect(doc.querySelector('[data-component="delay"] [data-field="detail"]').textContent).toContain('120 predictions');
        expect(doc.getElementById('error').hidden).toBe(true);
    });

    it('uses /api/status on non-local origins so it never collides with the /status page', async () => {
        const { fetchMock } = await render({
            url: 'https://betterdojade.example/status',
            response: makeResponse(okPayload),
        });
        expect(fetchMock).toHaveBeenCalledWith('/api/status', { cache: 'no-store' });
    });

    it('supports ?api= base URLs and explicit legacy /status URLs', async () => {
        const first = await render({
            url: 'https://betterdojade.example/status.html?api=https://status.example.com',
            response: makeResponse(okPayload),
        });
        expect(first.fetchMock).toHaveBeenCalledWith('https://status.example.com/api/status', { cache: 'no-store' });
        dom?.window.close();
        dom = undefined;

        const second = await render({
            url: 'https://betterdojade.example/status.html?api=https://status.example.com/status',
            response: makeResponse(okPayload),
        });
        expect(second.fetchMock).toHaveBeenCalledWith('https://status.example.com/status', { cache: 'no-store' });
    });

    it('reports an error when the API endpoint returns HTML with HTTP 200', async () => {
        const { doc } = await render({
            url: 'https://betterdojade.example/status',
            response: makeResponse('<!DOCTYPE html>', { contentType: 'text/html; charset=utf-8' }),
        });
        expect(doc.getElementById('overall-title').textContent).toBe('Status unavailable');
        expect(doc.getElementById('error').hidden).toBe(false);
        expect(doc.getElementById('error').textContent).toContain('Unexpected content type: text/html');
    });

    it('links to /delays.html instead of /delays', async () => {
        const { doc } = await render({
            url: 'http://localhost:8787/status',
            response: makeResponse(okPayload),
        });
        const hrefs = [...doc.querySelectorAll('a')].map(a => a.getAttribute('href'));
        expect(hrefs).toContain('/delays.html');
        expect(hrefs).not.toContain('/delays');
    });
});
