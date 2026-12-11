# Volunteer Kiosk (public demo)

A tablet-friendly kiosk where volunteers tap their name to clock in and out, and
staff manage volunteers, fix shifts on a calendar, and export hours.

**This is a demonstration build.** It uses only fictional, auto-generated
volunteers and never connects to any server. A production build of the same
code runs for a real nonprofit against a private backend that is not part of
this repository.

## Try it
Open `index.html` (or the GitHub Pages link). Passwords are shown on the yellow
demo banner: unlock `demo`, admin `demo-admin`. "Reset demo" restores the sample data.

## How the demo is isolated from real data
- `js/config.js` sets `demoMode: true`. In demo mode the backend URL is ignored and
  no network calls are made. Data lives only in this browser's `localStorage`, under
  keys prefixed `demo_`.
- A Content-Security-Policy (`connect-src 'none'`) in `index.html` makes the browser
  block any outside connection, even if code tried to make one.
- `js/demo-data.js` generates 56 fictional volunteers from word lists, so the demo
  shows the 50+ volunteer case.
- No backend URL, spreadsheet link, credential, or real name exists in this repo or its history.

## Tech
Plain HTML, CSS and JavaScript (no framework, no build step). Production mode uses
Google Apps Script with Google Sheets as the backend (code not included here).

## Test
```
pip install playwright && playwright install chromium
python tests/smoke_test.py
```
The smoke test runs 27 checks, including clock in/out, calendar edits, overlap
protection, exports, phone layout, and "zero requests leave the machine."

## Known limits (demo and production)
- Passwords are checked in the browser. That is fine for a demo, but it is not real
  security. In production, access control must be enforced by the backend.
