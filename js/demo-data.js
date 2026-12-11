// FICTIONAL DEMO DATA ONLY.
// Every name below is invented from word lists. No real people, no real records.
// Data is generated in the browser, is deterministic, and is never sent anywhere.
window.DEMO_SEED = function (now) {
    const FIRST = ['Avery', 'Blake', 'Casey', 'Dana', 'Emerson', 'Finley', 'Gray', 'Harper', 'Indigo', 'Jules',
        'Kai', 'Lane', 'Marley', 'Noel', 'Oakley', 'Parker', 'Quinn', 'Reese', 'Sage', 'Tatum'];
    const LAST = ['Alder', 'Birch', 'Cedar', 'Dune', 'Ember', 'Fjord', 'Grove', 'Harbor', 'Isle', 'Juniper',
        'Knoll', 'Lake'];
    const VOLUNTEER_COUNT = 56; // deliberately more than 50
    const HISTORY_DAYS = 28;
    const CLOCKED_IN_NOW = [3, 11, 17, 29, 42];

    // Small seeded random generator so the demo looks the same every time.
    let state = 20260101;
    function rand() {
        state |= 0; state = (state + 0x6D2B79F5) | 0;
        let t = Math.imul(state ^ (state >>> 15), 1 | state);
        t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }

    function fmtTime(totalMinutes) {
        const m = ((totalMinutes % 1440) + 1440) % 1440;
        const h24 = Math.floor(m / 60);
        const mm = String(m % 60).padStart(2, '0');
        const period = h24 >= 12 ? 'PM' : 'AM';
        const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
        return `${h12}:${mm} ${period}`;
    }

    const names = [];
    for (let i = 0; i < VOLUNTEER_COUNT; i++) {
        names.push(`${FIRST[i % 20]} ${LAST[(i * 5 + Math.floor(i / 20)) % 12]}`);
    }

    const todayStr = now.toLocaleDateString('en-US');
    const nowMinutes = now.getHours() * 60 + now.getMinutes();
    const volunteers = [];
    const logs = [];

    names.forEach((name, i) => {
        const isIn = CLOCKED_IN_NOW.includes(i);
        let inTime = null;

        // Past shifts (one per day at most, so nothing overlaps)
        for (let d = HISTORY_DAYS; d >= 1; d--) {
            if (rand() < 0.18) {
                const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() - d);
                const start = (8 + Math.floor(rand() * 7)) * 60 + Math.floor(rand() * 4) * 15;
                const length = (2 + Math.floor(rand() * 4)) * 60 + Math.floor(rand() * 2) * 30;
                logs.push({
                    date: day.toLocaleDateString('en-US'),
                    name: name,
                    clockIn: fmtTime(start),
                    clockOut: fmtTime(start + length),
                    hours: Math.round((length / 60) * 100) / 100,
                    status: 'Complete'
                });
            }
        }

        // People who are "here now"
        if (isIn) {
            const start = Math.max(1, nowMinutes - (20 + Math.floor(rand() * 130)));
            inTime = fmtTime(start);
            logs.push({
                date: todayStr,
                name: name,
                clockIn: inTime,
                clockOut: '',
                hours: '',
                status: 'Clocked In'
            });
        }

        volunteers.push({
            name: name,
            clockedIn: isIn,
            clockInTime: inTime,
            clockInDate: isIn ? todayStr : null
        });
    });

    return { volunteers: volunteers, logs: logs };
};
