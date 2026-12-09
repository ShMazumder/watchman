I want to buy star cine plex ticket. I want to setup an auto agent. 
==============
To get a Star Cineplex ticket in Bangladesh, you can book directly on the official portal (`starcineplex.com` or `ticket.cineplexbd.com`) or through partner platforms like Ki Chole. Building an **auto agent** makes the most sense as a **seat watcher + checkout pre-filler** that alerts you the moment tickets open and holds seats up to the payment screen—leaving the final payment approval to you for safety and OTP/2FA reasons.

---

### How to Approach a Star Cineplex Auto Agent

1. **Alert & Monitor First (Safest & Easiest):** Poll showtimes or seat availability at a sensible interval and trigger a Telegram, Discord, or email alert when a specific movie, branch, date, or row opens up.
2. **Browser Automation Up to Payment (Playwright / Puppeteer):** Use a headless or headed browser script to select the branch, showtime, and target seats, then pause right before payment so you complete bKash/card checkout manually.
3. **Avoid Full Unattended Payment:** Do not store payment credentials or automate final financial checkout in a background bot. Seat holds typically expire quickly, and UI layouts or session tokens on single-page booking flows can change.

### Practical Build Considerations

* **Single-page state:** Booking flows often behave like a single-page kiosk where the URL stays similar across steps, so scripts should wait for visible UI elements and verify state changes rather than relying on URL changes alone.
* **Rate limits & seat timers:** Aggressive polling can trigger blocks or errors under high demand, and held seats release after a short window if checkout is not completed.
* **Official channels only:** Always point any script or alert strictly at official booking pages or authorized partners, and never share account passwords, PINs, or OTPs with third-party scripts.


=============
Design a Playwright automation workflow for selecting movie seats and stopping before the payment gateway so I can pay manually.
=============
A Playwright seat-selection workflow should run in **headed mode (`headless=False`)** with a persistent browser profile so your login session stays active, stopping right on the checkout/payment gateway screen and alerting you before the seat hold timer expires.

### Architecture Overview

1. **Persistent Auth Context:** Use `launch_persistent_context` so you log into `ticket.cineplexbd.com` once manually. This avoids handling passwords or OTPs inside code.
2. **State-Driven Navigation:** Because the Star Cineplex booking portal transitions through movie, branch, date, showtime, seat class, and seat map inside a single-page flow, wait for visible UI locators (`get_by_text`, `get_by_role`) rather than fixed `sleep()` calls or URL changes.
3. **Seat Selection Heuristic:** Query available seat nodes in the DOM, filter by preferred rows (e.g., middle-to-back rows like `G`, `H`, `I`), and select `N` adjacent seats.
4. **Hard Stop & Alert Before Payment:** Advance to the order summary / payment method screen (where bKash/card options appear), trigger a local sound or Telegram webhook alert, and keep the browser open for manual checkout.

---

### Python + Playwright Blueprint

```python
import asyncio
import os
import urllib.request
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

BOOKING_URL = "https://ticket.cineplexbd.com/home"
USER_DATA_DIR = "./cineplex_profile"

CONFIG = {
    "movie_title": "Avengers: Doomsday",
    "branch": "Bashundhara Shopping Mall",  # or SKS Tower, Shimanto Shambhar, etc.
    "date_text": "18 Dec",
    "showtime": "07:00 PM",
    "seat_count": 2,
    "preferred_rows": ["H", "G", "I", "F"],
    "poll_interval_sec": 15,
    "telegram_bot_token": os.getenv("TG_BOT_TOKEN", ""),
    "telegram_chat_id": os.getenv("TG_CHAT_ID", ""),
}


def notify_user(message: str) -> None:
    print(f"\n[ACTION REQUIRED] {message}\n")
    token = CONFIG["telegram_bot_token"]
    chat_id = CONFIG["telegram_chat_id"]
    if token and chat_id:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = f"chat_id={chat_id}&text={urllib.parse.quote(message)}".encode()
        try:
            urllib.request.urlopen(url, data=data, timeout=5)
        except Exception as exc:
            print(f"Telegram alert failed: {exc}")


async def select_adjacent_seats(page, count: int, preferred_rows: list[str]) -> list[str]:
    """
    Inspect the live DOM for available seat elements and pick adjacent seats
    in preferred rows. Adjust the CSS selector after inspecting the live seat map.
    """
    # Example selector pattern: update class/attribute names to match live DOM
    seat_locator = page.locator("[data-seat-status='available'], .seat.available")
    total = await seat_locator.count()
    if total < count:
        return []

    by_row: dict[str, list[tuple[int, object, str]]] = {}
    for i in range(total):
        el = seat_locator.nth(i)
        label = (await el.get_attribute("data-seat-id")) or (await el.inner_text()).strip()
        if len(label) >= 2 and label[0].isalpha() and label[1:].isdigit():
            row = label[0].upper()
            col = int(label[1:])
            by_row.setdefault(row, []).append((col, el, label))

    search_order = preferred_rows + [r for r in sorted(by_row.keys()) if r not in preferred_rows]
    for row in search_order:
        seats = sorted(by_row.get(row, []), key=lambda x: x[0])
        for idx in range(len(seats) - count + 1):
            block = seats[idx : idx + count]
            # Verify contiguous seat numbers (e.g., H7, H8)
            if all(block[j + 1][0] - block[j][0] == 1 for j in range(count - 1)):
                chosen = []
                for _, el, label in block:
                    await el.click()
                    chosen.append(label)
                return chosen
    return []


async def run_booking_agent():
    async with async_playwright() as p:
        # Headed browser with persistent session so you stay logged in
        context = await p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            viewport={"width": 1366, "height": 900},
        )
        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto(BOOKING_URL, wait_until="domcontentloaded")

        # 1. Poll until the target movie appears on the portal
        while True:
            movie_btn = page.get_by_text(CONFIG["movie_title"], exact=False).first
            if await movie_btn.is_visible():
                await movie_btn.click()
                break
            print(f"Movie '{CONFIG['movie_title']}' not live yet. Retrying in {CONFIG['poll_interval_sec']}s...")
            await asyncio.sleep(CONFIG["poll_interval_sec"])
            await page.reload(wait_until="domcontentloaded")

        # 2. Select branch, date, and showtime
        await page.get_by_text(CONFIG["branch"], exact=False).first.click()
        await page.get_by_text(CONFIG["date_text"], exact=False).first.click()
        await page.get_by_text(CONFIG["showtime"], exact=False).first.click()

        # 3. Wait for seat map and pick adjacent seats
        await page.wait_for_selector("[data-seat-status='available'], .seat.available", timeout=15000)
        picked = await select_adjacent_seats(page, CONFIG["seat_count"], CONFIG["preferred_rows"])
        if not picked:
            notify_user("Show opened, but no adjacent seats matched. Pick manually in the open browser!")
            await asyncio.Event().wait()
            return

        # 4. Proceed to checkout summary and STOP before payment gateway
        proceed_btn = page.get_by_role("button", name="Continue", exact=False).or_(
            page.get_by_role("button", name="Next", exact=False)
        )
        await proceed_btn.first.click()

        # Wait until payment options / summary screen renders, then freeze automation
        await page.wait_for_timeout(2000)
        notify_user(
            f"Seats {', '.join(picked)} held for {CONFIG['movie_title']} ({CONFIG['showtime']}). "
            "Complete payment manually in the browser before the hold timer expires!"
        )

        # Keep browser open indefinitely until you finish paying and close it
        await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(run_booking_agent())
    except PlaywrightTimeout as err:
        print(f"Flow timed out waiting for an element: {err}")

```

---

### Calibration Checklist Before Live Drop

* **Inspect live DOM selectors first:** Open `[ticket.cineplexbd.com/home](https://ticket.cineplexbd.com/home)` on an active movie, right-click an available seat, and update `[data-seat-status='available'], .seat.available` and `data-seat-id` in `select_adjacent_seats()` to match the exact attributes currently used by the site.
* **Pre-warm your login:** Run the script once ahead of time, sign into your Star Cineplex account inside the opened Chromium window, and close it so `cineplex_profile/` caches your session cookies.
* **Respect seat-hold timers:** Online portals hold selected seats for only a few minutes before releasing them back to the pool, so keep Telegram or desktop sound notifications enabled when running the watcher.
=============
Add cross-platform desktop sound alerts and rich Telegram notifications with showtime details to the Playwright seat booking script.
=============
To catch seat holds before they expire, pair **cross-platform desktop audio** (macOS `afplay`, Linux `paplay`/`aplay`/`ffplay`, Windows `winsound` with a fallback chime) with **HTML-formatted Telegram alerts** containing movie, branch, date, showtime, selected seats, and the live checkout URL.

### Alerting Design

* **Non-blocking audio playback:** Run sound playback via `asyncio.to_thread()` so it never stalls the Playwright event loop or browser session.
* **OS-aware sound fallback:** Play a custom `.wav`/`.mp3` chime when available (`ALERT_SOUND_PATH`), falling back to built-in OS chimes (`Glass.aiff` on macOS, `Beep` on Windows, or `paplay`/`aplay`/`ffplay` on Linux).
* **Structured HTML Telegram payload:** Use `parse_mode="HTML"` and escape dynamic strings with `html.escape()` so characters like `&` or `<` in movie or branch names never break Telegram parsing.

---

### Updated Alert & Notification Module for Your Playwright Script

```python
import asyncio
import html
import os
import platform
import shutil
import subprocess
import urllib.parse
import urllib.request


def _play_sound_sync(sound_file: str | None = None, repeats: int = 3, gap_sec: float = 0.6) -> None:
    system = platform.system().lower()

    for idx in range(repeats):
        played = False
        if sound_file and os.path.exists(sound_file):
            if system == "darwin" and shutil.which("afplay"):
                subprocess.run(["afplay", sound_file], check=False)
                played = True
            elif system == "linux":
                for player in ("paplay", "ffplay", "aplay"):
                    if shutil.which(player):
                        cmd = (
                            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", sound_file]
                            if player == "ffplay"
                            else [player, sound_file]
                        )
                        subprocess.run(cmd, check=False)
                        played = True
                        break
            elif system == "windows":
                try:
                    import winsound

                    winsound.PlaySound(sound_file, winsound.SND_FILENAME)
                    played = True
                except Exception:
                    pass

        if not played:
            if system == "darwin":
                default_chime = "/System/Library/Sounds/Glass.aiff"
                if os.path.exists(default_chime) and shutil.which("afplay"):
                    subprocess.run(["afplay", default_chime], check=False)
                else:
                    print("\a", end="", flush=True)
            elif system == "windows":
                try:
                    import winsound

                    winsound.Beep(1046, 350)
                except Exception:
                    print("\a", end="", flush=True)
            else:
                for player in ("paplay", "canberra-gtk-play"):
                    if shutil.which(player):
                        args = (
                            [player, "/usr/share/sounds/freedesktop/stereo/complete.oga"]
                            if player == "paplay"
                            else [player, "-i", "complete"]
                        )
                        subprocess.run(args, check=False)
                        break
                else:
                    print("\a", end="", flush=True)

        if idx < repeats - 1:
            import time

            time.sleep(gap_sec)


def _send_telegram_html_sync(token: str, chat_id: str, html_text: str) -> None:
    if not token or not chat_id:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode(
        {
            "chat_id": chat_id,
            "text": html_text,
            "parse_mode": "HTML",
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    with urllib.request.urlopen(req, timeout=8) as resp:
        resp.read()


async def send_rich_seat_alert(
    config: dict,
    seats: list[str],
    checkout_url: str,
    status: str = "SEATS HELD — PAY NOW",
) -> None:
    movie = html.escape(config["movie_title"])
    branch = html.escape(config["branch"])
    date_str = html.escape(config["date_text"])
    showtime = html.escape(config["showtime"])
    seats_str = html.escape(", ".join(seats)) if seats else "Manual selection needed"
    safe_url = html.escape(checkout_url, quote=True)
    safe_status = html.escape(status)

    console_msg = (
        f"[{safe_status}] {config['movie_title']} | {config['branch']} | "
        f"{config['date_text']} @ {config['showtime']} | Seats: {', '.join(seats) or 'N/A'} | {checkout_url}"
    )
    print(f"\n{console_msg}\n")

    telegram_html = (
        f"🎟️ <b>{safe_status}</b>\n"
        f"<b>Movie:</b> {movie}\n"
        f"<b>Branch:</b> {branch}\n"
        f"<b>Date &amp; Time:</b> {date_str} • <b>{showtime}</b>\n"
        f"<b>Seats:</b> <code>{seats_str}</code>\n"
        f"<b>Checkout:</b> <a href=\"{safe_url}\">Open Browser Tab</a>\n"
        f"<i>Complete payment manually before the seat hold timer expires.</i>"
    )

    await asyncio.gather(
        asyncio.to_thread(_play_sound_sync, config.get("alert_sound_path"), 3, 0.5),
        asyncio.to_thread(
            _send_telegram_html_sync,
            config.get("telegram_bot_token", ""),
            config.get("telegram_chat_id", ""),
            telegram_html,
        ),
    )

```

### Wiring It Into Your Booking Flow

Add `"alert_sound_path": os.getenv("ALERT_SOUND_PATH", "")` to `CONFIG`, then replace your `notify_user(...)` call right after clicking the checkout/continue button with:

```python
await send_rich_seat_alert(
    CONFIG,
    seats=picked,
    checkout_url=page.url,
    status="SEATS HELD — COMPLETE PAYMENT",
)

```

If no adjacent seats match, call `send_rich_seat_alert` with `seats=[]` and `status="SHOW OPEN — PICK SEATS MANUALLY"` so you still get both the audio chime and Telegram link before seats get taken.