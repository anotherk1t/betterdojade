import html from '../index.html?raw';
import { initPreferences } from '../src/ui/preferences.js';
import { describe, it, expect, vi } from 'vitest';

import {
    DEFAULT_PREFERENCES,
    PREFERENCES_KEY,
    applyTheme,
    loadPreferences,
    normalizePreferences,
    resolveTheme,
    savePreferences,
} from '../src/preferences.js';

describe('local preferences', () => {
    it('returns light defaults when nothing is stored', () => {
        expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
        expect(DEFAULT_PREFERENCES).toEqual({
            theme: 'light',
            defaultMode: 'mevo',
            ownBike: false,
            home: '',
            work: '',
        });
    });

    it('persists and restores every preference', () => {
        savePreferences({
            theme: 'dark',
            defaultMode: 'transit',
            ownBike: true,
            home: 'Gdańsk Główny',
            work: '54.3520, 18.6466',
        });

        expect(loadPreferences()).toEqual({
            theme: 'dark',
            defaultMode: 'transit',
            ownBike: true,
            home: 'Gdańsk Główny',
            work: '54.3520, 18.6466',
        });

        expect(JSON.parse(localStorage.getItem(PREFERENCES_KEY))).toEqual(loadPreferences());
    });

    it('trims saved place text', () => {
        expect(normalizePreferences({ home: '  Home  ', work: '  Work ' })).toMatchObject({
            home: 'Home',
            work: 'Work',
        });
    });

    it('falls back on invalid values without discarding valid ones', () => {
        expect(normalizePreferences({
            theme: 'neon',
            defaultMode: 'teleport',
            ownBike: 'yes',
            home: 'Home',
        })).toEqual({
            ...DEFAULT_PREFERENCES,
            home: 'Home',
        });
    });

    it('survives corrupt or non-object storage', () => {
        localStorage.setItem(PREFERENCES_KEY, '{not-json');
        expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);

        localStorage.setItem(PREFERENCES_KEY, '"a string"');
        expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);

        expect(normalizePreferences(null)).toEqual(DEFAULT_PREFERENCES);
    });

    it('works without a storage object', () => {
        expect(loadPreferences(null)).toEqual(DEFAULT_PREFERENCES);
        expect(savePreferences({ theme: 'dark' }, null)).toMatchObject({ theme: 'dark' });
    });

    it('resolves light, dark, and auto themes', () => {
        expect(resolveTheme('light', true)).toBe('light');
        expect(resolveTheme('dark', false)).toBe('dark');
        expect(resolveTheme('auto', true)).toBe('dark');
        expect(resolveTheme('auto', false)).toBe('light');
        expect(resolveTheme('unknown', true)).toBe('light');
    });

    it('applies the resolved theme to the document root', () => {
        const root = document.documentElement;

        expect(applyTheme('dark', { root, prefersDark: false })).toBe('dark');
        expect(root.getAttribute('data-theme')).toBe('dark');
        expect(root.getAttribute('data-theme-choice')).toBe('dark');

        expect(applyTheme('auto', { root, prefersDark: true })).toBe('dark');
        expect(root.getAttribute('data-theme')).toBe('dark');
        expect(root.getAttribute('data-theme-choice')).toBe('auto');

        expect(applyTheme('auto', { root, prefersDark: false })).toBe('light');
        expect(root.getAttribute('data-theme')).toBe('light');
        expect(root.getAttribute('data-theme-choice')).toBe('auto');
    });
});

it('saves defaults, applies a saved place, cancels preview and resets the panel', () => {
    const template = new DOMParser().parseFromString(html, 'text/html');
    document.body.replaceChildren(template.getElementById('prefs-overlay'), template.getElementById('prefs-open-btn'));
    const dialog = document.querySelector('dialog');
    const onUsePlace = vi.fn();
    const onApply = vi.fn();
    dialog.showModal = () => { dialog.open = true; };
    dialog.close = () => {
        dialog.open = false;
        dialog.dispatchEvent(new Event('close'));
    };
    initPreferences({ onApply, onUsePlace });
    const open = document.getElementById('prefs-open-btn');
    open.click();
    const form = dialog.querySelector('form');
    const fields = form.elements;
    fields.theme.value = 'dark';
    fields.defaultMode.value = 'walk';
    fields.ownBike.checked = true;
    fields.home.value = '  Gdańsk  ';
    fields.home.dispatchEvent(new Event('input', { bubbles: true }));
    dialog.querySelector('[data-place=home][data-target=dest]').click();
    expect(onUsePlace).toHaveBeenCalledWith('dest', 'Gdańsk');
    expect(loadPreferences()).toMatchObject({ ownBike: true, theme: 'dark', defaultMode: 'walk' });
    open.click();
    fields.theme.value = 'light';
    fields.theme.dispatchEvent(new Event('change'));
    expect(document.documentElement.dataset.theme).toBe('light');
    document.getElementById('prefs-close-btn').click();
    expect(document.documentElement.dataset.theme).toBe('dark');
    open.click();
    document.getElementById('prefs-reset-btn').click();
    expect(onApply).toHaveBeenLastCalledWith(DEFAULT_PREFERENCES);
    expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
    document.body.replaceChildren();
});
