from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

from watchman.alerts import send_rich_seat_alert
from watchman.seats import select_adjacent_seats


class CloudflareChallengeTimeout(TimeoutError):
    """Raised when a Cloudflare challenge does not clear within the wait limit."""


class CloudflareAccessBlocked(RuntimeError):
    """Raised when Cloudflare reports a hard access block, such as error 1020."""


async def _cloudflare_page_is_challenged(page: Any) -> bool:
    """Detect a visible Cloudflare challenge or a hard access block."""
    try:
        body_text = (await page.locator("body").inner_text(timeout=2000)).lower()
    except Exception:
        body_text = ""

    blocked_markers = ("you have been blocked", "error 1020", "access denied")
    if any(marker in body_text for marker in blocked_markers):
        raise CloudflareAccessBlocked(
            "Cloudflare is blocking this connection (for example, HTTP 1020). "
            "Watchman will not retry automatically. Check the site in your regular "
            "browser or contact the site operator if the block persists."
        )

    challenge_markers = (
        "checking your browser",
        "just a moment",
        "verify you are human",
        "cf-browser-verification",
        "performing security verification",
    )
    if any(marker in body_text for marker in challenge_markers):
        return True

    try:
        frames = page.locator('iframe[src*="challenges.cloudflare.com"]')
        for index in range(await frames.count()):
            try:
                if await frames.nth(index).is_visible():
                    return True
            except Exception:
                # Do not assume a challenge has cleared if its frame cannot be inspected.
                return True
    except Exception:
        pass

    return False


async def wait_if_cloudflare_challenged(
    page: Any,
    timeout_sec: float = 45,
    poll_interval_sec: float = 1,
    prompt_after_sec: float = 8,
) -> None:
    """Wait for Cloudflare verification; never reload or interact with its iframe."""
    if timeout_sec <= 0:
        raise ValueError("timeout_sec must be greater than 0.")
    if poll_interval_sec <= 0:
        raise ValueError("poll_interval_sec must be greater than 0.")

    if not await _cloudflare_page_is_challenged(page):
        return

    print(
        "Cloudflare verification detected. Waiting without reloading. "
        "Complete any requested check manually in the open browser."
    )
    loop = asyncio.get_running_loop()
    started = loop.time()
    prompted = False

    while True:
        if not await _cloudflare_page_is_challenged(page):
            print("Cloudflare verification cleared.")
            return

        elapsed = loop.time() - started
        if elapsed >= prompt_after_sec and not prompted:
            prompted = True
            print("\a[ACTION REQUIRED] Complete the Cloudflare verification in the browser window.")

        remaining = timeout_sec - elapsed
        if remaining <= 0:
            raise CloudflareChallengeTimeout(
                f"Cloudflare verification did not clear within {timeout_sec:g} seconds. "
                "The browser will remain open for manual review; Watchman will not reload the page."
            )
        await asyncio.sleep(min(poll_interval_sec, remaining))


async def _wait_until_closed(context: Any) -> None:
    """Keep the browser session open until the user closes the window."""
    closed = asyncio.Event()
    context.on("close", lambda *_: closed.set())
    if not context.pages:
        return
    await closed.wait()


async def wait_for_movie_and_click(
    page: Any,
    movie_title: str,
    poll_interval_sec: float,
    max_polls: int | None = None,
    *,
    click: bool = True,
    cloudflare_timeout_sec: float = 45,
) -> None:
    """Poll for a movie, pausing safely whenever Cloudflare verification appears."""
    polls = 0
    while True:
        movie_btn = page.get_by_text(movie_title, exact=False).first
        if await movie_btn.is_visible():
            if click:
                await movie_btn.click()
            return
        polls += 1
        if max_polls is not None and polls >= max_polls:
            raise TimeoutError(f"Movie '{movie_title}' did not appear after {polls} poll(s).")
        print(f"Movie '{movie_title}' not live yet. Retrying in {poll_interval_sec:g}s...")
        await asyncio.sleep(poll_interval_sec)
        await page.reload(wait_until="domcontentloaded")
        await wait_if_cloudflare_challenged(page, timeout_sec=cloudflare_timeout_sec)


async def execute_alert_only_flow(page: Any, config: dict[str, Any]) -> None:
    """Poll the public portal until the target movie appears, then alert and exit."""
    await page.goto(config["booking_url"], wait_until="domcontentloaded")
    await wait_if_cloudflare_challenged(page, timeout_sec=config.get("cloudflare_wait_timeout_sec", 45))
    await wait_for_movie_and_click(
        page,
        movie_title=config["movie_title"],
        poll_interval_sec=config["poll_interval_sec"],
        click=False,
        cloudflare_timeout_sec=config.get("cloudflare_wait_timeout_sec", 45),
    )
    await send_rich_seat_alert(
        config,
        seats=[],
        checkout_url=page.url,
        status="MOVIE LIVE — BOOK IN BROWSER",
    )


async def execute_booking_flow(page: Any, context: Any, config: dict[str, Any]) -> list[str]:
    """Run the state-driven seat selection flow and stop before payment."""
    await page.goto(config["booking_url"], wait_until="domcontentloaded")
    await wait_if_cloudflare_challenged(page, timeout_sec=config.get("cloudflare_wait_timeout_sec", 45))

    # 1. Poll until the target movie appears on the portal
    await wait_for_movie_and_click(
        page,
        movie_title=config["movie_title"],
        poll_interval_sec=config["poll_interval_sec"],
        cloudflare_timeout_sec=config.get("cloudflare_wait_timeout_sec", 45),
    )

    # 2. Select branch, date, and showtime
    await page.get_by_text(config["branch"], exact=False).first.click()
    await page.get_by_text(config["date_text"], exact=False).first.click()
    await page.get_by_text(config["showtime"], exact=False).first.click()

    # 3. Wait for seat map and pick adjacent seats
    seat_selector = config["seat_available_selector"]
    await page.wait_for_selector(seat_selector, timeout=15000)
    picked = await select_adjacent_seats(
        page,
        count=config["seat_count"],
        preferred_rows=config["preferred_rows"],
        available_selector=seat_selector,
        seat_id_attr=config["seat_id_attribute"],
    )
    if not picked:
        await send_rich_seat_alert(
            config,
            seats=[],
            checkout_url=page.url,
            status="SHOW OPEN — PICK SEATS MANUALLY",
        )
        await _wait_until_closed(context)
        return []

    # 4. Proceed to checkout summary and STOP before payment gateway
    proceed_btn = page.get_by_role("button", name="Continue", exact=False).or_(
        page.get_by_role("button", name="Next", exact=False)
    )
    await proceed_btn.first.click()

    # Wait until payment options / summary screen renders, then freeze automation
    await page.wait_for_timeout(2000)
    await send_rich_seat_alert(
        config,
        seats=picked,
        checkout_url=page.url,
        status="SEATS HELD — COMPLETE PAYMENT",
    )

    # Keep browser open until the user finishes paying and closes it
    await _wait_until_closed(context)
    return picked


async def run_booking_agent(
    config: dict[str, Any],
    *,
    login_only: bool = False,
    alert_only: bool = False,
) -> list[str]:
    """Launch a persistent headed Chromium session and run the requested flow."""
    user_data_dir = str(Path(config["user_data_dir"]))
    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=user_data_dir,
            headless=False,
            viewport={"width": 1366, "height": 900},
        )
        try:
            page = context.pages[0] if context.pages else await context.new_page()
            if login_only:
                await page.goto(config["booking_url"], wait_until="domcontentloaded")
                await wait_if_cloudflare_challenged(
                    page, timeout_sec=config.get("cloudflare_wait_timeout_sec", 45)
                )
                print(
                    "\n[PRE-WARM LOGIN] Sign into your Star Cineplex account in the opened "
                    "browser window, then close the browser to save your session.\n"
                )
                await _wait_until_closed(context)
                return []

            if alert_only:
                await execute_alert_only_flow(page, config)
                return []

            return await execute_booking_flow(page, context, config)
        except (CloudflareChallengeTimeout, CloudflareAccessBlocked) as err:
            print(f"\n{err}\n")
            print("Close the browser after reviewing or completing verification. No automatic reload will be attempted.")
            await _wait_until_closed(context)
            return []
        finally:
            try:
                await context.close()
            except Exception:
                pass
