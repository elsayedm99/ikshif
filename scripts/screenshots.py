"""Capture README screenshots of the web app on a phone-sized screen.

Usage (with an Ikshif server already running):
    pip install playwright && playwright install chromium
    python scripts/screenshots.py --url http://127.0.0.1:8000 --out docs/images

Re-run this after switching to a real model, so the screenshots show real drafts.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

NOTE = (
    "ست عندها ٣٤ سنة جاية بكحة بقالها أسبوع وسخونية من يومين. الحرارة ٣٨.٥ والنبض ٩٨ "
    "والضغط ١١٠/٧٠. مفيش ضيق تنفس. الدكتور شايف إنها التهاب شعبي. الخطة: سوائل وخافض حرارة ومتابعة بعد ٣ أيام."
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--out", default="docs/images")
    parser.add_argument("--chrome", default=None, help="path to a Chrome binary (optional)")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = (
            p.chromium.launch(executable_path=args.chrome) if args.chrome else p.chromium.launch()
        )
        page = browser.new_page(
            viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ar-EG"
        )
        page.goto(args.url)
        page.wait_for_selector("#f-notes")
        page.screenshot(path=out / "home.png")

        page.fill("#f-notes", NOTE)
        page.click("#run-btn")
        page.wait_for_selector("#signoff:not([hidden])", timeout=120_000)
        page.check("#signoff-box")
        page.locator("#output-card").screenshot(path=out / "visit-note.png")

        page.click("#tab-playbook")
        page.fill("#f-question", "ماذا أفعل إذا انقطعت الكهرباء؟")
        page.click("#run-btn")
        page.wait_for_selector("#signoff:not([hidden])", timeout=120_000)
        page.locator("#output-card").screenshot(path=out / "playbook.png")
        browser.close()
    print(f"Saved screenshots to {out}")


if __name__ == "__main__":
    main()
