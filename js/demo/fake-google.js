// DEMO / TEST ONLY.
// Minimal stand-ins for the Google Apps Script services that backend/Code.js uses
// (SpreadsheetApp, LockService, PropertiesService, ContentService), stored in this
// browser's localStorage. This lets the public demo run the real backend code with
// fictional data and no network access.
(function () {
    'use strict';

    const STORAGE_KEY = 'demo_fake_sheets_v1';
    const options = window.FAKE_GOOGLE_OPTIONS || {};

    // Demo-only keys. They protect nothing real; the demo client sends them automatically.
    const props = options.properties || {
        KIOSK_KEY: 'demo-kiosk-key-not-a-secret',
        ADMIN_KEY: 'demo-admin-key-not-a-secret'
    };

    const lockState = { available: true, calls: 0 };

    function freshDatabase() {
        const seed = typeof window.DEMO_SEED === 'function'
            ? window.DEMO_SEED(new Date())
            : { volunteers: [], logs: [] };
        return {
            seededOn: new Date().toDateString(),
            Volunteers: [['Name', 'Added Date']].concat(seed.volunteers.map(v => [v.name, v.addedDate])),
            Logs: [['Date', 'Volunteer Name', 'Clock In', 'Clock Out', 'Hours', 'Status']].concat(
                seed.logs.map(l => [l.date, l.name, l.clockIn, l.clockOut, String(l.hours), l.status]))
        };
    }

    function load() {
        try {
            const db = JSON.parse(localStorage.getItem(STORAGE_KEY));
            // Re-seed once per day so "who is here now" stays believable.
            if (db && db.Volunteers && db.Logs && (options.keepData || db.seededOn === new Date().toDateString())) {
                return db;
            }
        } catch (e) { /* corrupted demo data: start over */ }
        return freshDatabase();
    }

    let db = load();
    function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(db)); }
    save();

    // Re-read storage on every access, so two open tabs behave like two kiosks
    // sharing one spreadsheet (used to test duplicate clock-ins across devices).
    function current() {
        try {
            const stored = JSON.parse(localStorage.getItem(STORAGE_KEY));
            if (stored && stored.Volunteers && stored.Logs) db = stored;
        } catch (e) { /* keep the in-memory copy */ }
        return db;
    }

    const display = value => (value == null ? '' : String(value));

    function makeSheet(name) {
        const rows = () => current()[name];
        return {
            getDataRange: () => ({
                getValues: () => rows().map(r => r.slice()),
                getDisplayValues: () => rows().map(r => r.map(display))
            }),
            appendRow: values => { rows().push(values.map(display)); save(); },
            deleteRow: rowNumber => { rows().splice(rowNumber - 1, 1); save(); },
            getRange: (row, col) => ({
                setValue: value => {
                    const r = rows()[row - 1];
                    while (r.length < col) r.push('');
                    r[col - 1] = display(value);
                    save();
                }
            })
        };
    }

    window.SpreadsheetApp = {
        getActiveSpreadsheet: () => ({
            getSheetByName: name => (Array.isArray(current()[name]) ? makeSheet(name) : null)
        })
    };

    window.LockService = {
        getScriptLock: () => ({
            tryLock: () => { lockState.calls += 1; return lockState.available; },
            waitLock: () => {},
            releaseLock: () => {}
        })
    };

    window.PropertiesService = {
        getScriptProperties: () => ({ getProperty: key => (props.hasOwnProperty(key) ? props[key] : null) })
    };

    window.ContentService = {
        MimeType: { JSON: 'application/json' },
        createTextOutput: text => ({
            setMimeType() { return this; },
            getContent: () => text
        })
    };

    window.FakeGoogle = {
        keys: { kiosk: props.KIOSK_KEY, admin: props.ADMIN_KEY },
        properties: props,
        lock: lockState,
        rows: name => current()[name].map(r => r.slice()),
        reset: () => { localStorage.removeItem(STORAGE_KEY); db = freshDatabase(); save(); }
    };
})();
