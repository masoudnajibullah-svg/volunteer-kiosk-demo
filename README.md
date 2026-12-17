# Volunteer Kiosk

A tablet-friendly clock-in/clock-out kiosk for a nonprofit's volunteers, with a staff admin
area for fixing hours and producing reports. It was built for, and used at, a food-distribution
nonprofit whose volunteers include many older people. That is why the interface uses large
text, plain-English labels and step-by-step help on every screen.

**Live demo:** https://masoudnajibullah-svg.github.io/volunteer-kiosk-demo/
It uses fictional volunteers only, makes no network requests and needs no passwords.

![Volunteer list on a laptop](docs/screenshots/main-laptop.png)

## What it does

**For volunteers**
- Find your name (search or scroll) and tap **Clock In** or **Clock Out**.
- People who are clocked in move to the top, showing "Clocked in since [date] at [time]."
- A large confirmation screen appears, then the kiosk returns to the list automatically.

**For staff (Admin)**
- **Who's Here Now:** everyone currently clocked in, and for how long.
- **Today's Activity:** every clock-in and clock-out today.
- **Add / Remove Volunteers:** each name has an **Edit Hours** button that opens the person's profile.
- **Profile:** total hours, shifts and monthly hours. A calendar marks the days worked, and
  shifts can be added, edited or deleted, with a jump-to-date field.
- **Reports:** filter by date range for everyone or one person, then print or download a CSV.

**Safety rules, enforced by the server**
- A person can't be clocked in twice, even from two kiosks at once.
- Shifts for the same person can't overlap. Back-to-back shifts are allowed.
- Names, dates and times are validated, including blocking spreadsheet-formula and HTML injection.
- Writes are serialized with a lock, so simultaneous edits can't corrupt each other.

| Clock in | Profile calendar | Phone |
|---|---|---|
| ![Clock in](docs/screenshots/clock-in-laptop.png) | ![Profile calendar](docs/screenshots/profile-calendar-laptop.png) | ![Phone](docs/screenshots/main-phone.png) |

| Who's here now | Tablet | Network error handling |
|---|---|---|
| ![Admin](docs/screenshots/admin-laptop.png) | ![Tablet](docs/screenshots/main-tablet.png) | ![Network error](docs/screenshots/network-error-laptop.png) |

## Try the demo
1. Open the demo link. The volunteer list appears right away.
2. Tap any name, then **Clock In**. Tap it again to **Clock Out**.
3. Tap **⚙️ Admin** at the bottom. In the demo, no password is needed.
4. Go to **Add / Remove Volunteers**, then **✏️ Edit Hours** on any name to open the calendar.
   Try saving the same shift twice, or an overlapping one, to see the server rules.
5. Use **Reset demo** (top banner) at any time to restore the sample data.

All demo data is generated in your browser and saved only in that browser's `localStorage`.

## Technologies
- **HTML, CSS, JavaScript.** No framework and no build step.
- **Google Apps Script** for the backend web app (`backend/Code.js`).
- **Google Sheets** as the database, with `Volunteers` and `Logs` tabs.
- **GitHub Pages** for hosting.
- **Playwright (Python)** for automated browser tests.

## Architecture

```
Browser (index.html, js/app.js)          UI only: screens, rendering, messages
        │
        ▼
js/api.js  ── production ──▶  HTTPS POST ──▶  Apps Script web app (backend/Code.js) ──▶ Google Sheet
        │
        └──── demo ────────▶  backend/Code.js running in the page
                              + js/demo/fake-google.js (fake Sheet in localStorage)
```

- **One set of rules.** All access control and business rules live in `backend/Code.js`. The
  demo runs that same file in the browser against a small imitation of the Google services
  it uses, so the demo and the tests exercise the real rules.
- **Access control.** Each request carries a key checked by the server. A **kiosk key** (entered
  once per device) can read names and clock people in or out. An **admin key** (entered
  each time) is required for history, exports and edits. Keys live in Apps Script Script
  Properties, never in code, and missing keys reject everything.
- **Failure handling.** Requests time out after 15 seconds. Reads retry once, but writes never
  retry automatically, which avoids duplicates. Errors are shown in plain language, and the
  kiosk never shows a success it didn't get.
- **Demo isolation.** `js/config.js` sets `demoMode: true`, and the page's Content-Security-Policy
  (`connect-src 'none'`) makes the browser block any outside connection.

```
backend/Code.js          Apps Script backend: auth, validation, locking, sheet access
js/app.js                User interface
js/api.js                Backend client (HTTP for production, in-page for the demo)
js/config.js             Mode and backend address
js/demo/                 Fictional data generator and fake Google services (demo only)
tests/run_tests.py       Automated tests
docs/SECURITY.md         Security review: findings, fixes, remaining limits
docs/DEPLOYMENT.md       Production setup and migration steps
```

## Testing

```bash
pip install playwright && playwright install chromium
python tests/run_tests.py                 # add --screenshots to refresh docs/screenshots
```

The suite runs 118 automated checks in headless Chromium with no network access:
- **Backend rules (62).** Access control by role, fail-closed configuration, duplicate
  clock-ins, overlapping shifts, input validation (including formula and HTML injection),
  overnight shifts, write locking, and that errors don't leak internal details.
- **Demo end to end (31).** Clock in/out, a stale second kiosk, admin, profile calendar,
  double-tap protection, reports and CSV, Reset, and proof that no request leaves the page.
- **Production mode (18).** The real HTTP client against a simulated Apps Script server:
  device setup, wrong and right keys, the kiosk key refused for admin, network outages,
  "Try Again", a reply lost after the server already recorded the action, and key rotation.
- **Layout (6).** Phone, tablet and laptop sizes: no sideways scrolling, and the Admin button sits at the top.
- **Repository scan (1).** No backend URL, spreadsheet link, token or real organization name.

During development, the app was also tested by hand on an iPhone and a Mac laptop.
Safari and iPad behavior are not covered by the automated tests.

## Known limitations
- **Earlier versions were insecure.** The organization's system ran with a publicly readable and
  writable backend until this hardened version was deployed. See [docs/SECURITY.md](docs/SECURITY.md).
- **Shared keys, not personal accounts.** There is no record of which staff member made an edit,
  and a set-up kiosk can clock in any listed volunteer.
- **No login-attempt limit.** Security relies on key length: 16+ characters by default. A deployment may choose shorter keys for ease of use, which makes them easier to guess.
- **Not load-tested.** The design aims to handle 50+ volunteers. The demo contains 56 fictional
  ones, but real concurrent use at that scale has not been measured. Each request reads the
  whole sheet, and Apps Script has execution quotas.
- **Identity by name.** Two volunteers with the same name aren't supported, and renaming isn't built in.
- **No offline mode.** If the internet is down, clock-ins fail with a message and must be retried.

## Future improvements
- Per-staff accounts (for example Google sign-in for admins) with an audit log of edits.
- Stable record IDs instead of identifying shifts by name, date and time.
- Reading only recent rows, plus a measured load test with simulated kiosks.
- An offline queue that syncs when the connection returns.
- A rate limit on failed key attempts.
- An accessibility audit (screen readers, contrast) and automated Safari/iPad tests.

## How this was built
I defined the requirements, guided the development,
tested each feature on real devices, identified problems and iterated on the application.
The code was written with **Kiro**, an AI coding assistant.

The security review in `docs/SECURITY.md` came from a deliberate review late in the project.
Earlier versions worked in daily use but had serious problems that weren't visible from
the interface: a publicly readable and writable backend, and passwords checked only in the browser.

## Engineering lessons
This is a small operations tool, not AI safety research. It did teach practices that
transfer to building and evaluating AI systems responsibly.

- **Working is not the same as safe.** The kiosk worked well every day while its backend
  was open to anyone with the URL. Finding that required inspecting the system directly, not
  trusting that it behaved.
- **Enforce controls where they can't be bypassed.** Checks in the browser are a user
  interface. Access control and data rules belong on the server, with the least privilege
  each role needs, and they should fail closed when misconfigured.
- **Validate at trust boundaries.** Values that look harmless, like a volunteer's name, could run as
  a spreadsheet formula or as script in the kiosk. Validation and output escaping are separate,
  and both are needed.
- **Design for failure.** Use timeouts, no automatic retries of writes, server-enforced rules
  that make a repeated request harmless, and locks around read-check-write sequences. The
  interface should never claim success it didn't get.
- **Test the real thing.** Running the actual backend code inside the demo and tests caught
  bugs a separate mock would have hidden.
- **Verify AI-generated code.** The assistant produced working features quickly. It also
  introduced or carried forward real flaws, such as incomplete HTML escaping and a public backend, that
  were only caught by explicit review and tests. Human-defined requirements, adversarial review
  and automated checks were what made the result trustworthy.
- **State limitations plainly.** This README says what is untested (scale, Safari automation)
  and what is not yet deployed, rather than overstating the system.
