"""Smoke test for the public demo.

Checks that the demo works end to end with fictional data and that it makes
NO requests to any outside host (in particular, no Google Apps Script backend).

Run from the repo root:
    pip install playwright && playwright install chromium
    python tests/smoke_test.py            # add SHOTS=/some/dir to save screenshots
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
SHOTS = os.environ.get("SHOTS")
# Built from pieces so this file itself never contains a production identifier.
FORBIDDEN = ["script" + ".google.com", "AKfycb", "docs.google.com/" + "spreadsheets"]

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    handler = functools.partial(Quiet, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def to_iso(mdy):
    m, d, y = [int(x) for x in mdy.split("/")]
    return f"{y:04d}-{m:02d}-{d:02d}"


def to_24h(hmm_ampm):
    t, period = hmm_ampm.split(" ")
    h, m = [int(x) for x in t.split(":")]
    if period == "PM" and h != 12:
        h += 12
    if period == "AM" and h == 12:
        h = 0
    return f"{h:02d}:{m:02d}"


def shot(page, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=os.path.join(SHOTS, name + ".png"))


def run():
    httpd = serve()
    requests, dialogs, page_errors = [], [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        page.on("request", lambda r: requests.append(r.url))
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))

        page.goto(BASE + "/index.html")
        check("demo banner is visible", page.is_visible("#demo-banner"))
        shot(page, "1-unlock-laptop")

        # --- unlock ---
        page.fill("#unlock-password", "wrong-password")
        page.click("#btn-unlock")
        check("wrong unlock password is rejected", page.is_visible("#unlock-password-error"))
        page.fill("#unlock-password", "demo")
        page.click("#btn-unlock")
        page.wait_for_selector("#screen-main.active", timeout=5000)
        page.wait_for_selector(".volunteer-item", timeout=5000)

        # --- list: 50+ volunteers, clocked-in pinned to the top ---
        total = page.locator(".volunteer-item").count()
        check("shows more than 50 volunteers", total > 50, str(total))
        check("5 fictional volunteers start clocked in", page.locator(".volunteer-item.is-clocked-in").count() == 5)
        check("'Here Now' section is first", "here now" in page.locator(".list-divider").first.inner_text().lower())
        check("first row is a clocked-in volunteer",
              "is-clocked-in" in (page.locator(".volunteer-item").first.get_attribute("class") or ""))
        shot(page, "2-main-laptop")

        # --- clock in, appears at top; clock out ---
        page.fill("#volunteer-search", "Kai Cedar")
        check("search narrows to one volunteer", page.locator(".volunteer-item").count() == 1)
        page.click(".volunteer-item")
        page.wait_for_selector("#screen-clockaction.active")
        page.click("#btn-clock-in")
        page.wait_for_selector("#screen-confirmation.active")
        page.wait_for_selector("#screen-main.active", timeout=8000)
        page.fill("#volunteer-search", "")
        check("clocking in moves volunteer to the clocked-in group",
              page.locator(".volunteer-item.is-clocked-in").count() == 6
              and page.locator(".volunteer-item.is-clocked-in .vol-name", has_text="Kai Cedar").count() == 1)
        check("clocked-in row shows 'since' date and time",
              "Clocked in since" in page.locator(".volunteer-item.is-clocked-in .vol-since").first.inner_text())
        page.click('.volunteer-item[data-name="Kai Cedar"]')
        page.wait_for_selector("#btn-clock-out", state="visible")
        page.click("#btn-clock-out")
        page.wait_for_selector("#screen-main.active", timeout=8000)
        check("clocking out removes volunteer from clocked-in group",
              page.locator(".volunteer-item.is-clocked-in").count() == 5)

        # --- admin ---
        page.click("#btn-admin")
        page.fill("#admin-password", "wrong-password")
        page.click("#btn-admin-login")
        check("wrong admin password is rejected", page.is_visible("#admin-password-error"))
        page.fill("#admin-password", "demo-admin")
        page.click("#btn-admin-login")
        page.wait_for_selector("#screen-admin.active", timeout=5000)
        check("'Who's Here Now' lists the 5 clocked-in volunteers",
              page.locator("#currently-in-list .admin-list-item").count() == 5)

        page.click('.tab[data-tab="tab-manage"]')
        check("manage tab has an Edit Hours button per volunteer",
              page.locator(".btn-edit-hours").count() == total)

        # pick a volunteer with a finished shift
        logs_key = page.evaluate("Object.keys(localStorage).find(k => k.endsWith('kiosk_clock_logs'))")
        logs = json.loads(page.evaluate(f"localStorage.getItem('{logs_key}')"))
        sample = next(l for l in logs if l["status"] == "Complete")
        page.click(f'.btn-edit-hours[data-name="{sample["name"]}"]')
        page.wait_for_selector("#tab-profile.active")
        check("profile opens for the chosen volunteer", page.inner_text("#profile-name") == sample["name"])

        # --- calendar: jump to date, green day, overlap protection ---
        page.fill("#cal-jump-date", to_iso(sample["date"]))
        page.wait_for_selector("#calendar-day-detail", state="visible")
        check("jump-to-date opens that day with its shift", page.locator(".day-record-item").count() >= 1)
        check("days with shifts are marked on the calendar", page.locator(".calendar-cell.has-shift").count() >= 1)
        before = page.locator(".day-record-item").count()
        dialogs.clear()
        page.fill("#cal-new-clockin", to_24h(sample["clockIn"]))
        page.click("#btn-cal-add-record")
        check("overlapping shift is rejected with a message",
              any("overlap" in m for m in dialogs) and page.locator(".day-record-item").count() == before)
        page.fill("#cal-new-clockin", "22:00")
        page.fill("#cal-new-clockout", "22:30")
        page.click("#btn-cal-add-record")
        check("non-overlapping shift is added", page.locator(".day-record-item").count() == before + 1)
        shot(page, "3-profile-laptop")

        # --- exports ---
        today = datetime.date.today()
        page.fill("#profile-export-from", (today - datetime.timedelta(days=60)).isoformat())
        page.fill("#profile-export-to", today.isoformat())
        page.click("#btn-profile-filter")
        page.wait_for_selector("#profile-filtered-results", state="visible")
        check("per-person export lists that volunteer's shifts",
              page.locator("#profile-records-table-body tr").count() >= 1)
        page.click('.tab[data-tab="tab-export"]')
        page.fill("#export-date-from", (today - datetime.timedelta(days=60)).isoformat())
        page.fill("#export-date-to", today.isoformat())
        page.click("#btn-filter-dates")
        page.wait_for_selector("#filtered-results", state="visible")
        check("all-volunteer export lists many records", page.locator("#records-table-body tr").count() > 50)

        page.click("#btn-admin-back")
        page.wait_for_selector("#screen-main.active")

        # --- isolation guarantees ---
        keys = page.evaluate("Object.keys(localStorage)")
        check("all browser storage keys are demo-namespaced", keys and all(k.startswith("demo_") for k in keys), str(keys))
        check("no JavaScript errors", not page_errors, "; ".join(page_errors))

        external = [u for u in requests if not (u.startswith(BASE) or u.startswith("data:"))]
        check("ZERO requests left this machine", not external, str(external))
        check("no request mentions a Google Apps Script backend",
              not any(f in u for u in requests for f in FORBIDDEN))
        blocked = page.evaluate(
            "fetch('https://example.com/', {mode: 'no-cors'}).then(() => 'ALLOWED').catch(() => 'BLOCKED')")
        check("browser security policy blocks outside connections", blocked == "BLOCKED", blocked)

        # --- phone layout ---
        phone = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pp = phone.new_page()
        pp.on("dialog", lambda d: d.accept())
        pp.goto(BASE + "/index.html")
        shot(pp, "4-unlock-phone")
        pp.fill("#unlock-password", "demo")
        pp.click("#btn-unlock")
        pp.wait_for_selector(".volunteer-item", timeout=5000)
        shot(pp, "5-main-phone")
        check("phone layout loads the list", pp.locator(".volunteer-item").count() > 50)
        browser.close()
    httpd.shutdown()

    # --- source scan: nothing production-related in any file ---
    hits = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d != ".git"]
        for f in files:
            path = os.path.join(folder, f)
            try:
                text = open(path, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            for needle in FORBIDDEN:
                if needle in text and not path.endswith("smoke_test.py"):
                    hits.append(f"{os.path.relpath(path, ROOT)}: {needle}")
    check("no production URL or Sheet link anywhere in the repo", not hits, str(hits))

    failed = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    run()
