import { DEFAULT_PREFERENCES, applyTheme, loadPreferences, savePreferences } from '../preferences.js';

export function initPreferences({ onApply, onUsePlace }) {
    const dialog = document.getElementById('prefs-overlay');
    const form = dialog.querySelector('form');
    const open = document.getElementById('prefs-open-btn');
    const status = document.getElementById('prefs-status');
    const fields = form.elements;
    let current = loadPreferences();

    function apply() {
        applyTheme(current.theme);
        onApply(current);
    }

    function syncPlaces() {
        for (const button of form.querySelectorAll('[data-place]')) {
            button.disabled = !fields[button.dataset.place].value.trim();
        }
    }

    function fill() {
        for (const key of ['theme', 'defaultMode', 'home', 'work']) fields[key].value = current[key];
        fields.ownBike.checked = current.ownBike;
        syncPlaces();
    }

    function save() {
        current = savePreferences({
            theme: fields.theme.value,
            defaultMode: fields.defaultMode.value,
            ownBike: fields.ownBike.checked,
            home: fields.home.value,
            work: fields.work.value,
        });
        apply();
    }

    apply();
    window.matchMedia?.('(prefers-color-scheme: dark)')?.addEventListener?.('change', () => {
        if (current.theme === 'auto') applyTheme('auto');
    });
    open.addEventListener('click', () => {
        fill();
        status.textContent = '';
        dialog.showModal();
    });
    dialog.addEventListener('close', () => applyTheme(current.theme));
    document.getElementById('prefs-close-btn').addEventListener('click', () => dialog.close());
    fields.theme.addEventListener('change', () => applyTheme(fields.theme.value));
    form.addEventListener('input', syncPlaces);
    form.addEventListener('submit', event => {
        event.preventDefault();
        save();
        dialog.close();
    });
    document.getElementById('prefs-reset-btn').addEventListener('click', () => {
        current = savePreferences(DEFAULT_PREFERENCES);
        fill();
        apply();
        status.textContent = 'Defaults restored';
    });
    for (const button of form.querySelectorAll('[data-place]')) {
        button.addEventListener('click', () => {
            save();
            dialog.close();
            onUsePlace(button.dataset.target, current[button.dataset.place]);
        });
    }
}
