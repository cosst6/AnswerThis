"""Take screenshots and a short screen recording of the running app.

Usage: python docs/capture.py http://localhost:8000
Needs: pip install playwright && python -m playwright install chromium
"""
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
OUT = Path(__file__).parent / "media"
OUT.mkdir(exist_ok=True)
Q = "Does retrieval-augmented generation reduce hallucination?"

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 860}, device_scale_factor=1,
                        record_video_dir=str(OUT / "_video"), record_video_size={"width": 1280, "height": 860})
    pg = ctx.new_page()
    pg.goto(URL)
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / "1-home.png"))

    pg.fill("input[aria-label='Research question']", Q)
    pg.wait_for_timeout(600)
    pg.click("button:has-text('Search')")
    pg.wait_for_selector("text=Citation check", timeout=120_000)
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / "2-answer.png"))
    pg.screenshot(path=str(OUT / "3-answer-and-results.png"), full_page=True)

    pg.mouse.wheel(0, 700)
    pg.wait_for_timeout(1200)
    pg.locator("button:has-text('Show citation map')").first.click()
    pg.wait_for_selector("text=This paper cites", timeout=120_000)
    pg.wait_for_timeout(1500)
    dots = pg.locator("#graph svg a circle[fill='transparent']")
    if dots.count() > 3:
        dots.nth(3).hover()
        pg.wait_for_timeout(800)
    pg.locator("#graph").screenshot(path=str(OUT / "4-citation-map.png"))
    pg.wait_for_timeout(1500)
    pg.mouse.wheel(0, 900)
    pg.wait_for_timeout(1500)

    video = pg.video.path()
    ctx.close()
    b.close()
    shutil.move(video, OUT / "demo.webm")
    shutil.rmtree(OUT / "_video", ignore_errors=True)
print("saved to", OUT)
