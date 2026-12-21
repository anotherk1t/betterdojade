import { JSDOM } from 'jsdom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DEFAULT_PREFERENCES, loadPreferences, savePreferences } from './preferences.js';

const markup = `
    <button id="prefs-open-btn"></button>
    <div id="prefs-overlay" hidden>
        <button id="prefs-close-btn"></button>
        <button id="prefs-done-btn"></button>
        <button id="prefs-reset-btn"></button>
        <button data-theme-choice="dark"></button>
        <button data-theme-choice="auto"></button>
        <button data-default-mode="walk"></button>
        <button id="pref-own-bike-default"></button>
        <input id="pref-home"><input id="pref-work">
        <button data-place="home" data-target="from"></button>
        <button data-place="work" data-target="to"></button>
        <span id="prefs-status"></span>
    </div>`;

const byId = id => document.getElementById(id);
const button = selector => document.querySelector('button' + selector);

function type(place, text) {
    const input = byId('pref-' + place);
    input.value = text;
    input.dispatchEvent(new input.ownerDocument.defaultView.Event('input'));
}

describe('preferences panel', () => {
    let dom;
    let panel;

    beforeEach(async () => {
        vi.useFakeTimers();
        vi.resetModules();
        dom = new JSDOM(markup);
        vi.stubGlobal('document', dom.window.document);
        panel = await import('./ui-preferences.js');
    });

    afterEach(() => {
        dom.window.close();
        vi.useRealTimers();
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
    });

    it('restores saved settings, updates the form and keeps callback objects independent', () => {
        savePreferences({ theme: 'dark', ownBike: true, home: 'Station', defaultMode: 'transit' });
        const onApply = vi.fn();
        panel.initPreferences({ onApply });
        expect(byId('pref-home').value).toBe('Station');
        expect(byId('pref-own-bike-default').getAttribute('aria-checked')).toBe('true');
        expect(document.documentElement.dataset.theme).toBe('dark');
        byId('prefs-open-btn').click();
        button('[data-default-mode="walk"]').click();
        byId('pref-own-bike-default').click();
        expect(button('[data-default-mode="walk"]').getAttribute('aria-pressed')).toBe('true');
        expect(loadPreferences()).toMatchObject({ defaultMode: 'walk', ownBike: false, home: 'Station' });
        const [last] = onApply.mock.lastCall;
        expect(last).toEqual(loadPreferences());
        last.home = '';
        expect(panel.getPreferences().home).toBe('Station');
    });

    it('follows changes to the system theme only in auto mode', () => {
        const media = { matches: false, addEventListener: vi.fn() };
        vi.stubGlobal('matchMedia', vi.fn(() => media));
        panel.initPreferences();
        const root = document.documentElement;
        byId('prefs-open-btn').click();
        button('[data-theme-choice="auto"]').click();
        expect(root.dataset.theme).toBe('light');
        const [event, change] = media.addEventListener.mock.calls[0];
        expect(event).toBe('change');
        media.matches = true;
        change();
        expect(root.dataset.theme).toBe('dark');
        expect(loadPreferences().theme).toBe('auto');
        button('[data-theme-choice="dark"]').click();
        media.matches = false;
        change();
        expect(root.dataset.theme).toBe('dark');
    });

    it('flushes pending edits on Escape and returns keyboard focus', () => {
        panel.initPreferences();
        const open = byId('prefs-open-btn');
        open.focus();
        open.click();
        expect(document.activeElement).toBe(byId('prefs-close-btn'));
        expect(open.getAttribute('aria-expanded')).toBe('true');
        type('home', '  Station  ');
        type('work', '  Office  ');
        document.dispatchEvent(new dom.window.KeyboardEvent('keydown', { key: 'Escape' }));
        expect(loadPreferences()).toMatchObject({ home: 'Station', work: 'Office' });
        expect(byId('prefs-overlay').hidden).toBe(true);
        expect(open.getAttribute('aria-expanded')).toBe('false');
        expect(document.activeElement).toBe(open);
    });

    it.each([['home', 'from'], ['work', 'to']])('debounces %s and fills the correct endpoint', (place, target) => {
        const onUsePlace = vi.fn();
        panel.initPreferences({ onUsePlace });
        byId('prefs-open-btn').click();
        const use = button('[data-place="' + place + '"]');
        type(place, '  ');
        expect(use.disabled).toBe(true);
        type(place, '  Central  ');
        expect(use.disabled).toBe(false);
        vi.advanceTimersByTime(299);
        expect(loadPreferences()[place]).toBe('');
        vi.advanceTimersByTime(1);
        expect(loadPreferences()[place]).toBe('Central');
        use.click();
        expect(onUsePlace).toHaveBeenCalledWith(place, target, 'Central');
        expect(byId('prefs-overlay').hidden).toBe(true);
    });

    it('resets saved and pending fields without a delayed write restoring them', () => {
        savePreferences({ theme: 'dark', ownBike: true, work: 'Office' });
        panel.initPreferences();
        byId('prefs-open-btn').click();
        type('home', 'Station');
        byId('prefs-reset-btn').click();
        vi.advanceTimersByTime(2300);
        expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
        expect(byId('pref-home').value).toBe('');
        expect(byId('pref-work').value).toBe('');
        expect(byId('prefs-status').textContent).toBe('');
        expect(document.documentElement.dataset.theme).toBe('light');
    });

    it('keeps session changes when the browser denies storage access', () => {
        vi.spyOn(window, 'localStorage', 'get').mockImplementation(() => {
            throw new DOMException('Denied', 'SecurityError');
        });
        expect(panel.initPreferences()).toEqual(DEFAULT_PREFERENCES);
        panel.updatePreferences({ ownBike: true });
        expect(panel.getPreferences().ownBike).toBe(true);
        expect(loadPreferences().ownBike).toBe(false);
    });

    it('returns normalized settings when storage is full', () => {
        vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
            throw new DOMException('Full', 'QuotaExceededError');
        });
        expect(savePreferences({ work: ' Office ', home: 15 })).toEqual({ ...DEFAULT_PREFERENCES, work: 'Office' });
        expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
    });
});
