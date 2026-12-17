"""Repeatable tests for the Volunteer Kiosk.

Runs everything in a headless Chromium browser, with no network access needed:
  1. Backend unit tests: backend/Code.js against an in-browser fake Google Sheet.
  2. Demo end-to-end: the public demo, including "no request ever leaves the page".
  3. Production mode end-to-end: the real HTTP client against a simulated Apps Script
     server, covering device keys, admin keys, network failures and key changes.
  4. Layout on phone, tablet and laptop sizes (no sideways scrolling).
  5. Repository scan for backend URLs, credentials and real organization names.

Usage (from the repository root):
    pip install playwright && playwright install chromium
    python tests/run_tests.py                 # run tests
    python tests/run_tests.py --screenshots   # also refresh docs/screenshots/
"""
import datetime
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
SHOTS_DIR = os.path.join(ROOT, "docs", "screenshots") if "--screenshots" in sys.argv else None
FAKE_BACKEND = "https://backend.example.test/exec"
# Built from pieces so this file never contains a real identifier itself.
FORBIDDEN = ["script" + ".google.com/macros", "AKfy" + "cb", "docs.google.com/" + "spreadsheets",
             "IC" + "NA", "gh" + "p_", "github" + "_pat_"]

results = []


def check(group, name, ok, detail=""):
    results.append((group, name, bool(ok)))
    print(("  PASS  " if ok else "  FAIL  ") + name + (f"   [{detail}]" if detail and not ok else ""))


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start_server():
    handler = functools.partial(QuietHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def shot(page, name, full_page=False):
    if SHOTS_DIR:
        os.makedirs(SHOTS_DIR, exist_ok=True)
        page.wait_for_timeout(600)  # let the screen transition finish
        page.screenshot(path=os.path.join(SHOTS_DIR, name + ".png"), full_page=full_page)


def to_iso(mdy):
    m, d, y = [int(x) for x in mdy.split("/")]
    return f"{y:04d}-{m:02d}-{d:02d}"


def wait_until(page, expression, timeout=5000):
    """Polls a JavaScript expression. (Playwright's wait_for_function uses eval,
    which the app's Content-Security-Policy correctly blocks.)"""
    waited = 0
    while waited < timeout:
        if page.evaluate(expression):
            return True
        page.wait_for_timeout(100)
        waited += 100
    raise TimeoutError("timed out waiting for: " + expression)


def no_sideways_scroll(page):
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


# ---------------------------------------------------------------------------
# 1. Backend unit tests
# ---------------------------------------------------------------------------
def backend_tests(browser):
    print("\n1. Backend rules (backend/Code.js)")
    page = browser.new_page()
    page.goto(BASE + "/tests/harness.html")
    page.evaluate("localStorage.clear()")
    for path in ["js/demo/demo-data.js", "js/demo/fake-google.js", "backend/Code.js", "tests/backend.test.js"]:
        page.add_script_tag(url=BASE + "/" + path)
    for r in page.evaluate("window.runBackendTests()"):
        check("backend", r["name"], r["ok"], r["detail"])
    page.close()


# ---------------------------------------------------------------------------
# 2. Demo end-to-end
# ---------------------------------------------------------------------------
def demo_tests(browser):
    print("\n2. Public demo, end to end")
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    requests, errors, dialogs = [], [], []
    page.on("request", lambda r: requests.append(r.url))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))
    g = "demo"

    page.goto(BASE + "/index.html")
    page.wait_for_selector(".volunteer-item", timeout=8000)
    check(g, "opens straight to the volunteer list (no password)", page.is_visible("#screen-main.active"))
    check(g, "demo banner is shown", page.is_visible("#demo-banner"))
    total = page.locator(".volunteer-item").count()
    check(g, "shows more than 50 fictional volunteers", total > 50, total)
    check(g, "5 fictional volunteers start clocked in", page.locator(".volunteer-item.is-clocked-in").count() == 5)
    check(g, "clocked-in volunteers are listed first",
          "is-clocked-in" in (page.locator(".volunteer-item").first.get_attribute("class") or ""))
    shot(page, "main-laptop")

    # Clock in, confirmation, return to list, clock out
    page.fill("#volunteer-search", "Kai Cedar")
    check(g, "search narrows the list", page.locator(".volunteer-item").count() == 1)
    page.click(".volunteer-item")
    page.wait_for_selector("#screen-clockaction.active")
    shot(page, "clock-in-laptop")
    page.click("#btn-clock-in")
    page.wait_for_selector("#screen-confirmation.active", timeout=5000)
    shot(page, "confirmation-laptop")
    page.wait_for_selector("#screen-main.active", timeout=8000)
    wait_until(page, "document.querySelectorAll('.volunteer-item.is-clocked-in').length === 6")
    check(g, "clocking in moves the volunteer into 'Here Now'",
          page.locator('.volunteer-item.is-clocked-in[data-name="Kai Cedar"]').count() == 1)
    check(g, "clocked-in row shows date and time",
          "Clocked in since" in page.inner_text('.volunteer-item[data-name="Kai Cedar"] .vol-since'))

    # A second open tab acts as a second kiosk with an out-of-date list
    other = ctx.new_page()
    other_dialogs = []
    other.on("dialog", lambda d: (other_dialogs.append(d.message), d.accept()))
    other.goto(BASE + "/index.html")
    other.wait_for_selector(".volunteer-item")
    page.click('.volunteer-item[data-name="Kai Cedar"]')
    page.click("#btn-clock-out")
    page.wait_for_selector("#screen-main.active", timeout=8000)
    other.click('.volunteer-item[data-name="Kai Cedar"]')   # stale: still shows Kai as clocked in
    other.click("#btn-clock-out")
    wait_until(other, "document.querySelector('#btn-clock-in:not(.hidden)') !== null")
    check(g, "second kiosk with a stale list cannot clock out twice; it shows the reason and refreshes",
          any("not clocked in" in m for m in other_dialogs), other_dialogs)
    other.close()
    check(g, "clocking out removes the volunteer from 'Here Now'",
          page.locator(".volunteer-item.is-clocked-in").count() == 5)

    # Admin: no password in the demo
    page.click("#btn-admin")
    page.wait_for_selector("#screen-admin.active", timeout=5000)
    page.wait_for_selector("#currently-in-list .admin-list-item")
    check(g, "admin opens without a password", True)
    check(g, "'Who's Here Now' lists the 5 clocked-in volunteers",
          page.locator("#currently-in-list .admin-list-item").count() == 5)
    shot(page, "admin-laptop")

    page.click('.tab[data-tab="tab-manage"]')
    check(g, "every volunteer has an Edit Hours button", page.locator(".btn-edit-hours").count() == total)
    dialogs.clear()
    page.fill("#new-volunteer-name", "=HYPERLINK(\"x\")")
    page.click("#btn-add-volunteer")
    wait_until(page, "document.querySelector('#btn-add-volunteer').disabled === false")
    page.wait_for_timeout(300)
    check(g, "a formula-like name is refused with a clear message", any("letters" in m for m in dialogs), dialogs)
    page.fill("#new-volunteer-name", "Robin Testcase")
    page.click("#btn-add-volunteer")
    page.wait_for_selector('.clickable-name[data-name="Robin Testcase"]', timeout=5000)
    check(g, "adding a volunteer works", True)

    # Profile, calendar, editing
    logs = page.evaluate("FakeGoogle.rows('Logs').slice(1)")
    sample = next(r for r in logs if r[5] == "Complete")
    name, date, clock_in = sample[1], sample[0], sample[2]
    page.click(f'.btn-edit-hours[data-name="{name}"]')
    page.wait_for_selector("#tab-profile.active")
    check(g, "Edit Hours opens that person's profile", page.inner_text("#profile-name") == name)
    page.fill("#cal-jump-date", to_iso(date))
    page.wait_for_selector("#calendar-day-detail", state="visible")
    check(g, "jump-to-date opens that day and its shift", page.locator(".day-record-item").count() >= 1)
    check(g, "days with shifts are highlighted", page.locator(".calendar-cell.has-shift").count() >= 1)
    shot(page, "profile-calendar-laptop", full_page=False)

    before = page.locator(".day-record-item").count()
    dialogs.clear()
    page.fill("#cal-new-clockin", "21:00")
    page.fill("#cal-new-clockout", "21:30")
    page.dblclick("#btn-cal-add-record")   # the original "saved twice" bug
    wait_until(page, f"document.querySelectorAll('.day-record-item').length === {before + 1}", timeout=5000)
    page.wait_for_timeout(600)
    check(g, "double-tapping Save adds the shift only once", page.locator(".day-record-item").count() == before + 1)
    check(g, "a confirmation message is shown after saving", "saved" in page.inner_text("#day-detail-status").lower())
    page.fill("#cal-new-clockin", "21:15")
    page.fill("#cal-new-clockout", "21:45")
    page.click("#btn-cal-add-record")
    page.wait_for_timeout(800)
    check(g, "an overlapping shift is refused with a clear message",
          any("overlaps" in m for m in dialogs) and page.locator(".day-record-item").count() == before + 1, dialogs)
    page.locator(".btn-delete-day-record").last.click()
    wait_until(page, f"document.querySelectorAll('.day-record-item').length === {before}", timeout=5000)
    check(g, "deleting a shift works", True)

    # Reports
    today = datetime.date.today()
    page.fill("#profile-export-from", (today - datetime.timedelta(days=60)).isoformat())
    page.fill("#profile-export-to", today.isoformat())
    page.click("#btn-profile-filter")
    page.wait_for_selector("#profile-filtered-results", state="visible")
    check(g, "per-person report lists their shifts", page.locator("#profile-records-table-body tr").count() >= 1)
    with page.expect_download() as dl:
        page.click("#btn-profile-export-csv")
    csv_text = open(dl.value.path(), encoding="utf-8").read()
    check(g, "per-person CSV download contains the header and their name",
          csv_text.startswith('"Date","Volunteer Name"') and name in csv_text)
    page.click('.tab[data-tab="tab-export"]')
    page.fill("#export-date-from", (today - datetime.timedelta(days=60)).isoformat())
    page.fill("#export-date-to", today.isoformat())
    page.click("#btn-filter-dates")
    page.wait_for_selector("#filtered-results", state="visible")
    check(g, "all-volunteer report lists many records", page.locator("#records-table-body tr").count() > 50)

    page.click('.tab[data-tab="tab-settings"]')
    check(g, "settings explains demo mode and offers Reset", page.is_visible("#btn-settings-reset-demo")
          and not page.is_visible("#btn-forget-device"))
    page.click("#btn-admin-back")
    page.wait_for_selector("#screen-main.active")

    # Reset demo restores the original fictional data
    page.click("#demo-reset")
    page.wait_for_selector(".volunteer-item", timeout=8000)
    check(g, "Reset demo restores the starting data",
          page.locator('.volunteer-item[data-name="Robin Testcase"]').count() == 0
          and page.locator(".volunteer-item.is-clocked-in").count() == 5)

    # Isolation guarantees
    check(g, "no JavaScript errors", not errors, errors)
    outside = [u for u in requests if not (u.startswith(BASE) or u.startswith("data:") or u.startswith("blob:"))]
    check(g, "no request ever left the page (only local files were loaded)", not outside, outside)
    blocked = page.evaluate(
        "fetch('https://example.com/', {mode: 'no-cors'}).then(() => 'ALLOWED').catch(() => 'BLOCKED')")
    check(g, "the browser security policy blocks outside connections", blocked == "BLOCKED", blocked)
    keys = page.evaluate("Object.keys(localStorage)")
    check(g, "demo data is stored only under demo_ keys", keys and all(k.startswith("demo_") for k in keys), keys)
    ctx.close()


# ---------------------------------------------------------------------------
# 3. Production mode against a simulated Apps Script server
# ---------------------------------------------------------------------------
PROD_KIOSK_KEY = "prod-test-kiosk-key-1234"
PROD_ADMIN_KEY = "prod-test-admin-key-5678"


def production_tests(browser):
    print("\n3. Production mode (real HTTP client, simulated server)")
    g = "production"
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    ctx.route("**/js/config.js*", lambda route: route.fulfill(
        content_type="application/javascript",
        body=f"window.KIOSK_CONFIG = {{ demoMode: false, scriptUrl: '{FAKE_BACKEND}' }};"))
    ctx.add_init_script(script=(
        "window.FAKE_GOOGLE_OPTIONS = { keepData: true, properties: "
        f"{{ KIOSK_KEY: '{PROD_KIOSK_KEY}', ADMIN_KEY: '{PROD_ADMIN_KEY}' }} }};"))
    for path in ["js/demo/demo-data.js", "js/demo/fake-google.js", "backend/Code.js"]:
        ctx.add_init_script(script=read(path))
    # Simulated network: requests to the backend URL are answered by Code.js's doPost.
    ctx.add_init_script(script=f"""
        window.__net = {{ methods: [], actions: [] }};  // outage flag lives in sessionStorage so it survives reloads
        const realFetch = window.fetch;
        window.fetch = async (url, init) => {{
            if (String(url).startsWith('{FAKE_BACKEND}')) {{
                window.__net.methods.push((init && init.method) || 'GET');
                window.__net.actions.push(JSON.parse(init.body).action);
                if (sessionStorage.getItem('net_down') === '1') throw new TypeError('Failed to fetch');
                const out = doPost({{ postData: {{ contents: init.body }} }});
                if (sessionStorage.getItem('net_lose_reply') === '1') {{
                    sessionStorage.removeItem('net_lose_reply');   // only the first reply is lost
                    throw new TypeError('Failed to fetch');
                }}
                return new Response(out.getContent(), {{ status: 200, headers: {{ 'Content-Type': 'application/json' }} }});
            }}
            return realFetch(url, init);
        }};""")
    page = ctx.new_page()
    dialogs, errors = [], []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))
    page.on("pageerror", lambda e: errors.append(str(e)))

    page.goto(BASE + "/index.html")
    page.wait_for_selector("#screen-unlock.active")
    check(g, "a new device asks for the kiosk key first", not page.is_visible("#screen-main.active"))
    shot(page, "device-setup-laptop")
    page.fill("#device-key", "this-is-not-the-right-key")
    page.click("#btn-save-device-key")
    page.wait_for_selector("#device-key-error", state="visible")
    check(g, "a wrong kiosk key is rejected by the server",
          "not accepted" in page.inner_text("#device-key-error")
          and page.evaluate("localStorage.getItem('kiosk_device_key')") is None)
    page.fill("#device-key", PROD_KIOSK_KEY)
    page.click("#btn-save-device-key")
    page.wait_for_selector(".volunteer-item", timeout=8000)
    check(g, "the correct kiosk key opens the volunteer list", page.locator(".volunteer-item").count() > 50)
    page.reload()
    page.wait_for_selector(".volunteer-item", timeout=8000)
    check(g, "the device remembers its key (no daily password)", page.is_visible("#screen-main.active"))

    # Admin sign-in is decided by the server
    page.click("#btn-admin")
    page.wait_for_selector("#screen-admin-login.active")
    page.fill("#admin-password", "wrong-admin-key-000000")
    page.click("#btn-admin-login")
    page.wait_for_selector("#admin-password-error", state="visible")
    check(g, "a wrong admin key is rejected", "Wrong admin password" in page.inner_text("#admin-password-error"))
    page.fill("#admin-password", PROD_KIOSK_KEY)
    page.click("#btn-admin-login")
    page.wait_for_timeout(500)
    check(g, "the kiosk key does not open the admin area", not page.is_visible("#screen-admin.active"))
    page.fill("#admin-password", PROD_ADMIN_KEY)
    page.click("#btn-admin-login")
    page.wait_for_selector("#screen-admin.active", timeout=5000)
    check(g, "the correct admin key opens the admin area", True)
    stored = page.evaluate("JSON.stringify(localStorage) + JSON.stringify(sessionStorage)")
    check(g, "the admin key is not saved in browser storage", PROD_ADMIN_KEY not in stored)

    # Network failure inside admin
    dialogs.clear()
    page.evaluate("sessionStorage.setItem('net_down', '1')")
    page.click('.tab[data-tab="tab-log"]')
    page.wait_for_timeout(800)
    check(g, "a network failure in admin shows a clear message", any("Could not reach the server" in m for m in dialogs), dialogs)
    page.evaluate("sessionStorage.removeItem('net_down')")
    page.click("#btn-admin-back")
    page.wait_for_selector("#screen-main.active")
    page.wait_for_selector(".volunteer-item")

    # The server records the action but the reply is lost on the way back
    lost = page.evaluate("[...document.querySelectorAll('.volunteer-item:not(.is-clocked-in)')][1].dataset.name")
    page.click(f'.volunteer-item[data-name="{lost}"]')
    dialogs.clear()
    page.evaluate("sessionStorage.setItem('net_lose_reply', '1')")
    page.click("#btn-clock-in")
    page.wait_for_selector("#screen-confirmation.active", timeout=8000)
    rows = page.evaluate("FakeGoogle.rows('Logs')")
    check(g, "clock-in whose reply was lost: kiosk re-checks, confirms, and shows no error",
          not dialogs and sum(1 for r in rows if r[1] == lost and r[5] == "Clocked In") == 1, dialogs)
    page.wait_for_selector("#screen-main.active", timeout=8000)
    page.click(f'.volunteer-item[data-name="{lost}"]')
    page.evaluate("sessionStorage.setItem('net_lose_reply', '1')")
    page.click("#btn-clock-out")
    page.wait_for_selector("#screen-confirmation.active", timeout=8000)
    rows = page.evaluate("FakeGoogle.rows('Logs')")
    check(g, "clock-out whose reply was lost: kiosk re-checks, confirms, and shows no error",
          not dialogs and not any(r[1] == lost and r[5] == "Clocked In" for r in rows), dialogs)
    page.wait_for_selector("#screen-main.active", timeout=8000)

    # Clock-in during an outage must not show a false success
    target = page.evaluate("[...document.querySelectorAll('.volunteer-item:not(.is-clocked-in)')][0].dataset.name")
    page.click(f'.volunteer-item[data-name="{target}"]')
    dialogs.clear()
    page.evaluate("sessionStorage.setItem('net_down', '1')")
    page.click("#btn-clock-in")
    page.wait_for_timeout(800)
    check(g, "clock-in during an outage shows an error, not a confirmation",
          not page.is_visible("#screen-confirmation.active") and any("Could not reach" in m for m in dialogs), dialogs)
    rows = page.evaluate("FakeGoogle.rows('Logs')")
    check(g, "nothing was recorded during the outage", not any(r[1] == target and r[5] == "Clocked In" for r in rows))

    # Loading the list during an outage offers Try Again
    page.reload()
    page.wait_for_selector('[data-action="retry-load"]', timeout=8000)
    check(g, "an outage at start-up shows 'Try Again' instead of an empty list", True)
    shot(page, "network-error-laptop")
    page.evaluate("sessionStorage.removeItem('net_down')")
    page.click('[data-action="retry-load"]')
    page.wait_for_selector(".volunteer-item", timeout=8000)
    check(g, "'Try Again' loads the list once the network is back", True)

    # Changing the kiosk key on the server signs this device out
    page.evaluate(f"FakeGoogle.properties.KIOSK_KEY = 'rotated-kiosk-key-9999'")
    page.click(f'.volunteer-item[data-name="{target}"]')
    page.click("#btn-clock-in")
    page.wait_for_selector("#screen-unlock.active", timeout=5000)
    check(g, "after the key is changed on the server, the device asks for the new key",
          "no longer accepted" in page.inner_text("#device-key-error")
          and page.evaluate("localStorage.getItem('kiosk_device_key')") is None)

    methods = set(page.evaluate("window.__net.methods"))
    check(g, "the client only ever sends POST requests", methods == {"POST"}, methods)
    check(g, "no JavaScript errors", not errors, errors)
    ctx.close()


# ---------------------------------------------------------------------------
# 4. Layout on different devices
# ---------------------------------------------------------------------------
def layout_tests(browser):
    print("\n4. Layout on phone, tablet and laptop")
    devices = [("phone", 390, 844, True), ("tablet", 820, 1180, True), ("laptop", 1366, 768, False)]
    for label, w, h, touch in devices:
        ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=touch, has_touch=touch)
        page = ctx.new_page()
        page.goto(BASE + "/index.html")
        page.wait_for_selector(".volunteer-item", timeout=8000)
        page.wait_for_timeout(500)
        ok_main = no_sideways_scroll(page)
        box = page.locator("#btn-admin").bounding_box()
        check("layout", f"{label}: Admin button is at the top and tappable without scrolling",
              box is not None and box["y"] + box["height"] < 170 and box["height"] >= 44 and page.locator("#btn-admin").is_visible(), box)
        shot(page, f"main-{label}")
        page.click("#btn-admin")
        page.wait_for_selector("#screen-admin.active")
        page.click('.tab[data-tab="tab-manage"]')
        page.locator(".btn-edit-hours").first.click()
        page.wait_for_selector("#tab-profile.active")
        page.wait_for_timeout(400)
        ok_profile = no_sideways_scroll(page)
        if label == "phone":
            shot(page, "profile-phone")
        check("layout", f"{label} ({w}x{h}): no sideways scrolling on list and profile", ok_main and ok_profile)
        ctx.close()


# ---------------------------------------------------------------------------
# 5. Repository scan
# ---------------------------------------------------------------------------
def repo_scan():
    print("\n5. Repository scan")
    hits = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        for f in files:
            path = os.path.join(folder, f)
            if f.endswith(".png"):
                continue
            try:
                text = open(path, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            hits += [f"{os.path.relpath(path, ROOT)}: {n}" for n in FORBIDDEN if n in text]
    check("scan", "no backend URL, spreadsheet link, token or real organization name in any file", not hits, hits)


def main():
    httpd = start_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            backend_tests(browser)
            demo_tests(browser)
            production_tests(browser)
            layout_tests(browser)
            browser.close()
    finally:
        httpd.shutdown()
    repo_scan()

    failed = [(g, n) for g, n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
