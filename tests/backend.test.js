// Unit tests for backend/Code.js, run in a browser against js/demo/fake-google.js.
// Called by tests/run_tests.py; returns [{ name, ok, detail }].
window.runBackendTests = function () {
    'use strict';
    const results = [];
    const K = window.FakeGoogle.keys;
    const call = (action, key, body) => handleRequest(Object.assign({ action: action, key: key }, body || {}));
    const check = (name, ok, detail) => results.push({ name: name, ok: Boolean(ok), detail: detail ? JSON.stringify(detail) : '' });
    const logRows = () => window.FakeGoogle.rows('Logs').slice(1);
    const fmt = d => `${d.getMonth() + 1}/${d.getDate()}/${d.getFullYear()}`;
    const daysAgo = n => { const d = new Date(); d.setDate(d.getDate() - n); return fmt(d); };

    const names = window.FakeGoogle.rows('Volunteers').slice(1).map(r => r[0]);
    const openNames = new Set(logRows().filter(r => r[5] === 'Clocked In').map(r => r[1]));
    const notIn = names.filter(n => !openNames.has(n));
    const alreadyIn = names.find(n => openNames.has(n));

    // --- Access control --------------------------------------------------
    check('request without a key is rejected', call('getKioskState').code === 'AUTH');
    check('request with a wrong key is rejected', call('getKioskState', 'wrong-key-wrong-key-1').code === 'AUTH');
    check('kiosk key cannot read shift history', call('getLogs', K.kiosk).code === 'AUTH');
    check('kiosk key cannot add volunteers', call('addVolunteer', K.kiosk, { name: 'Test Person' }).code === 'AUTH');
    check('kiosk key cannot delete shifts',
        call('deleteRecord', K.kiosk, { name: notIn[0], date: daysAgo(1), clockIn: '9:00 AM' }).code === 'AUTH');
    check('admin key can read shift history', call('getLogs', K.admin).success);
    check('admin key can also use kiosk actions', call('getKioskState', K.admin).success);
    const state = call('getKioskState', K.kiosk);
    check('kiosk state contains names and who is in, but no history',
        state.success && Array.isArray(state.volunteers) && Array.isArray(state.active) && !('logs' in state));
    const getResponse = JSON.parse(doGet({ parameter: { action: 'getLogs' } }).getContent());
    check('GET requests return no data', getResponse.success === false && !('logs' in getResponse));
    check('malformed JSON body is rejected',
        JSON.parse(doPost({ postData: { contents: 'not json' } }).getContent()).code === 'BAD_REQUEST');
    check('unknown action is rejected', call('dropEverything', K.admin).code === 'BAD_REQUEST');
    check('built-in object names are not treated as actions', call('constructor', K.admin).code === 'BAD_REQUEST');

    const savedProps = Object.assign({}, window.FakeGoogle.properties);
    window.FakeGoogle.properties.KIOSK_KEY = '';
    window.FakeGoogle.properties.ADMIN_KEY = 'short';
    check('missing or too-short keys reject everything (fail closed)',
        call('getKioskState', '').code === 'AUTH' && call('getLogs', 'short').code === 'AUTH');
    Object.assign(window.FakeGoogle.properties, savedProps);

    // Short keys are only possible if the owner sets MIN_KEY_LENGTH, and never below 4.
    Object.assign(window.FakeGoogle.properties, { KIOSK_KEY: 'abcd', ADMIN_KEY: 'abcd2026' });
    check('short keys are refused by default', call('getKioskState', 'abcd').code === 'AUTH');
    window.FakeGoogle.properties.MIN_KEY_LENGTH = '4';
    check('MIN_KEY_LENGTH lets an owner choose short keys',
        call('getKioskState', 'abcd').success && call('getLogs', 'abcd2026').success);
    check('short keys keep their roles (kiosk key cannot read history)', call('getLogs', 'abcd').code === 'AUTH');
    check('a key shorter than the configured minimum is refused', call('getKioskState', 'abc').code === 'AUTH');
    window.FakeGoogle.properties.MIN_KEY_LENGTH = '2';
    check('MIN_KEY_LENGTH cannot go below 4 (falls back to the default)', call('getKioskState', 'abcd').code === 'AUTH');
    delete window.FakeGoogle.properties.MIN_KEY_LENGTH;
    Object.assign(window.FakeGoogle.properties, savedProps);

    // --- Clock in / out ----------------------------------------------------
    const v = notIn[0];
    check('clock in works', call('clockIn', K.kiosk, { name: v }).success);
    check('second clock-in for the same person is rejected', call('clockIn', K.kiosk, { name: v }).code === 'ALREADY_IN');
    check('clock-in with different capitalization is also rejected',
        call('clockIn', K.kiosk, { name: v.toUpperCase() }).code === 'ALREADY_IN');
    check('only one open shift row exists', logRows().filter(r => r[1] === v && r[5] === 'Clocked In').length === 1);
    const out = call('clockOut', K.kiosk, { name: v });
    check('clock out works and returns hours', out.success && typeof out.hours === 'number', out);
    check('clock out when not clocked in is rejected', call('clockOut', K.kiosk, { name: v }).code === 'NOT_IN');
    check('someone not on the list cannot clock in', call('clockIn', K.kiosk, { name: 'Nobody Here' }).code === 'NOT_FOUND');

    // --- Input validation ----------------------------------------------------
    ['=HYPERLINK("http://example.com","x")', '+1 555', '@SUM(A1)', '<img src=x onerror=alert(1)>',
        'Robert"); DROP', '', '   ', 'A'.repeat(61), 12345].forEach(bad => {
        check(`rejects bad name ${JSON.stringify(bad).slice(0, 28)}`,
            call('addVolunteer', K.admin, { name: bad }).code === 'INVALID');
    });
    const z = "Zoë O'Neil-Ramírez";
    check('accepts accented letters, apostrophes and hyphens', call('addVolunteer', K.admin, { name: z }).success);
    check('duplicate volunteer is rejected (ignoring case)', call('addVolunteer', K.admin, { name: z.toLowerCase() }).code === 'DUPLICATE');
    check('extra spaces in names are cleaned up', call('addVolunteer', K.admin, { name: '  Pat   Example  ' }).name === 'Pat Example');

    // --- Shift rules ---------------------------------------------------------
    const day = daysAgo(3);
    const add = (clockIn, clockOut, date) => call('addRecord', K.admin, { name: z, date: date || day, clockIn: clockIn, clockOut: clockOut });
    check('add a past shift', add('9:00 AM', '12:00 PM').success);
    check('saving the same shift twice is rejected (the original double-save bug)', add('9:00 AM', '12:00 PM').code === 'OVERLAP');
    check('an overlapping shift is rejected', add('10:00 AM', '11:00 AM').code === 'OVERLAP');
    check('a back-to-back shift is allowed', add('12:00 PM', '2:00 PM').success);
    check('hours are calculated by the server',
        logRows().some(r => r[1] === z && r[2] === '9:00 AM' && r[4] === '3'));
    check('clock-out before clock-in is rejected', add('3:00 PM', '2:30 PM').code === 'INVALID');
    check('an impossible time is rejected', add('13:00 PM', '').code === 'INVALID');
    check('an impossible date is rejected', add('9:00 AM', '10:00 AM', '2/30/2025').code === 'INVALID');
    const tomorrow = new Date(); tomorrow.setDate(tomorrow.getDate() + 1);
    check('a future date is rejected', add('9:00 AM', '10:00 AM', fmt(tomorrow)).code === 'INVALID');
    check('editing a shift does not conflict with itself',
        call('updateRecord', K.admin, { name: z, date: day, origClockIn: '9:00 AM', clockIn: '9:00 AM', clockOut: '11:00 AM' }).success);
    check('editing a shift into another shift is rejected',
        call('updateRecord', K.admin, { name: z, date: day, origClockIn: '9:00 AM', clockIn: '11:00 AM', clockOut: '1:00 PM' }).code === 'OVERLAP');
    check('editing a shift that no longer exists is reported',
        call('updateRecord', K.admin, { name: z, date: day, origClockIn: '7:00 AM', clockIn: '7:00 AM', clockOut: '8:00 AM' }).code === 'NOT_FOUND');
    check('delete a shift', call('deleteRecord', K.admin, { name: z, date: day, clockIn: '12:00 PM' }).success);
    check('deleting it again is reported as not found', call('deleteRecord', K.admin, { name: z, date: day, clockIn: '12:00 PM' }).code === 'NOT_FOUND');

    // Open shifts and removal
    check('an open shift can be added by an admin', call('addRecord', K.admin, { name: z, date: daysAgo(1), clockIn: '5:00 PM' }).success);
    check('a second open shift for the same person is rejected', call('addRecord', K.admin, { name: z, date: daysAgo(2), clockIn: '9:00 AM' }).code === 'ALREADY_IN');
    const overnight = call('clockOut', K.kiosk, { name: z });
    const expected = (Date.now() - new Date(new Date().setDate(new Date().getDate() - 1)).setHours(17, 0, 0, 0)) / 3600000;
    check('a shift left open overnight is measured using the full date', overnight.success && Math.abs(overnight.hours - expected) < 0.1,
        { got: overnight.hours, expected: Math.round(expected * 100) / 100 });
    check('a clocked-in volunteer cannot be removed', call('removeVolunteer', K.admin, { name: alreadyIn }).code === 'ALREADY_IN');
    const historyBefore = logRows().filter(r => r[1] === z).length;
    check('removing a volunteer works', call('removeVolunteer', K.admin, { name: z }).success);
    check('removing a volunteer keeps their past hours', logRows().filter(r => r[1] === z).length === historyBefore && historyBefore > 0);
    check('a removed volunteer cannot clock in', call('clockIn', K.kiosk, { name: z }).code === 'NOT_FOUND');

    // --- Concurrency ---------------------------------------------------------
    const lock = window.FakeGoogle.lock;
    const before = lock.calls;
    call('getKioskState', K.kiosk);
    check('reads do not take the write lock', lock.calls === before);
    call('clockIn', K.kiosk, { name: notIn[1] });
    check('writes take the write lock', lock.calls === before + 1);
    lock.available = false;
    const rowsBefore = logRows().length;
    const busy = call('clockOut', K.kiosk, { name: notIn[1] });
    lock.available = true;
    check('if the lock is busy the write is refused and nothing changes', busy.code === 'BUSY' && logRows().length === rowsBefore);
    call('clockOut', K.kiosk, { name: notIn[1] });

    // --- Error handling ------------------------------------------------------
    const realApp = window.SpreadsheetApp;
    window.SpreadsheetApp = { getActiveSpreadsheet: () => { throw new Error('internal detail: sheet id 123'); } };
    const originalConsoleError = console.error;
    console.error = () => {};
    const crash = call('getKioskState', K.kiosk);
    console.error = originalConsoleError;
    window.SpreadsheetApp = realApp;
    check('unexpected errors return a generic message without internal details',
        crash.code === 'SERVER' && !/internal|sheet id/i.test(crash.error), crash);

    return results;
};
