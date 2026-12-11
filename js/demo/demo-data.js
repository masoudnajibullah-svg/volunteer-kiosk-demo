// FICTIONAL DEMO DATA ONLY.
// Every name is built from two invented word lists. No real people or records.
// Generated in the browser with a fixed seed, so the demo looks the same each day.
window.DEMO_SEED = function (now) {
    'use strict';

    const FIRST = ['Avery', 'Blake', 'Casey', 'Dana', 'Emerson', 'Finley', 'Gray', 'Harper', 'Indigo', 'Jules',
        'Kai', 'Lane', 'Marley', 'Noel', 'Oakley', 'Parker', 'Quinn', 'Reese', 'Sage', 'Tatum'];
    const LAST = ['Alder', 'Birch', 'Cedar', 'Dune', 'Ember', 'Fjord', 'Grove', 'Harbor', 'Isle', 'Juniper',
        'Knoll', 'Lake'];
    const VOLUNTEER_COUNT = 56;          // deliberately more than 50
    const HISTORY_DAYS = 28;
    const CLOCKED_IN_NOW = [3, 11, 17, 29, 42];

    let state = 20260101;                // small deterministic random generator
    function rand() {
        state |= 0; state = (state + 0x6D2B79F5) | 0;
        let t = Math.imul(state ^ (state >>> 15), 1 | state);
        t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }

    const fmtDate = d => `${d.getMonth() + 1}/${d.getDate()}/${d.getFullYear()}`;
    function fmtTime(totalMinutes) {
        const h24 = Math.floor(totalMinutes / 60);
        const mm = String(totalMinutes % 60).padStart(2, '0');
        const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
        return `${h12}:${mm} ${h24 >= 12 ? 'PM' : 'AM'}`;
    }

    const today = fmtDate(now);
    const addedDate = fmtDate(new Date(now.getFullYear(), now.getMonth(), now.getDate() - HISTORY_DAYS - 7));
    const nowMinutes = now.getHours() * 60 + now.getMinutes();
    const volunteers = [];
    const logs = [];

    for (let i = 0; i < VOLUNTEER_COUNT; i++) {
        const name = `${FIRST[i % 20]} ${LAST[(i * 5 + Math.floor(i / 20)) % 12]}`;
        volunteers.push({ name: name, addedDate: addedDate });

        // At most one finished shift per past day, so nothing overlaps.
        for (let d = HISTORY_DAYS; d >= 1; d--) {
            if (rand() >= 0.18) continue;
            const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() - d);
            const start = (8 + Math.floor(rand() * 7)) * 60 + Math.floor(rand() * 4) * 15;
            const length = (2 + Math.floor(rand() * 4)) * 60 + Math.floor(rand() * 2) * 30;
            logs.push({
                date: fmtDate(day), name: name, clockIn: fmtTime(start), clockOut: fmtTime(start + length),
                hours: Math.round((length / 60) * 100) / 100, status: 'Complete'
            });
        }

        if (CLOCKED_IN_NOW.includes(i)) {
            const start = Math.max(0, nowMinutes - (20 + Math.floor(rand() * 130)));
            logs.push({ date: today, name: name, clockIn: fmtTime(start), clockOut: '', hours: '', status: 'Clocked In' });
        }
    }

    return { volunteers: volunteers, logs: logs };
};
