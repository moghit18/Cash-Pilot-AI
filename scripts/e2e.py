"""Browser smoke test. Needs: pip install playwright; a running server on BASE."""
import os, sys
from datetime import date, timedelta
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("BASE", "http://127.0.0.1:8000")
OUT = Path(os.getenv("SHOTS", "/tmp/shots")); OUT.mkdir(exist_ok=True)
PAGES = ["dashboard", "forecast", "transactions", "analytics", "invoices", "advisor", "simulator", "reports", "settings"]
problems = []

with sync_playwright() as p:
    browser = p.chromium.launch()
    for label, size in (("desktop", {"width": 1360, "height": 900}), ("mobile", {"width": 390, "height": 844})):
        page = browser.new_page(viewport=size)
        page.on("pageerror", lambda e: problems.append(f"pageerror {e}"))
        page.on("console", lambda m: m.type == "error" and "401" not in m.text and problems.append(f"console {m.text}"))
        page.goto(BASE); page.wait_for_load_state("networkidle")
        page.screenshot(path=OUT / f"{label}-landing.png", full_page=True)
        page.get_by_role("button", name="Try the live demo").click()
        expect(page.get_by_text("Current cash balance")).to_be_visible()
        for name in PAGES:
            page.goto(f"{BASE}/{name}"); page.wait_for_load_state("networkidle"); page.wait_for_timeout(1700)
            page.screenshot(path=OUT / f"{label}-{name}.png", full_page=True)
            over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
            if over > 1:
                problems.append(f"{label} {name}: horizontal overflow {over}px")
        if label == "desktop":
            page.goto(f"{BASE}/transactions")
            page.get_by_role("button", name="+ Income").click()
            page.get_by_label("Amount (₹)").fill("1234.50")
            page.get_by_label("Description").fill("E2E sale")
            page.get_by_role("button", name="Save").click()
            expect(page.get_by_text("E2E sale")).to_be_visible()
            page.get_by_role("button", name="Import CSV").click()
            d = date.today() - timedelta(days=1)
            page.locator("input[type=file]").set_input_files(files=[{"name": "a.csv", "mimeType": "text/csv",
                "buffer": f"Date,Description,Amount,Type\n{d:%d/%m/%Y},Imported row,500,income\n".encode()}])
            page.get_by_role("button", name="Import 1 transactions").click()
            expect(page.get_by_text("Imported 1.")).to_be_visible()
            page.goto(f"{BASE}/invoices")
            page.get_by_role("button", name="Record payment").first.click()
            page.get_by_role("dialog").get_by_role("button", name="Record payment").click()
            expect(page.get_by_role("cell", name="paid", exact=True)).to_be_visible()
            page.goto(f"{BASE}/simulator")
            page.get_by_label("Pay suppliers later").fill("30")
            expect(page.get_by_text("No shortage in this scenario.")).to_be_visible()
            page.goto(f"{BASE}/advisor")
            page.get_by_role("button", name="Any unusual expenses?").click()
            expect(page.get_by_text("Calculated summary").first).to_be_visible()
        page.close()
    page = browser.new_page()
    page.goto(f"{BASE}/register")
    page.get_by_label("Your name").fill("Asha")
    page.get_by_label("Email").fill(f"asha{os.getpid()}@example.com")
    page.get_by_label("Password (8+ characters)").fill("password123")
    page.get_by_role("button", name="Create account").click()
    page.get_by_label("Opening cash balance").fill("25000")
    page.get_by_role("button", name="Save settings").click()
    expect(page.get_by_text("Settings saved.")).to_be_visible()
    page.goto(f"{BASE}/dashboard")
    expect(page.get_by_text("Load synthetic demo data")).to_be_visible()
    browser.close()
print("PROBLEMS:", problems or "none")
sys.exit(1 if problems else 0)
