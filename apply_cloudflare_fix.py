from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent
AGENT = ROOT / "watchman" / "agent.py"
CONFIG = ROOT / "watchman" / "config.py"
EXAMPLE = ROOT / "config.example.json"
TESTS = ROOT / "tests" / "test_agent.py"

HELPER = '''class CloudflareChallengeTimeout(TimeoutError):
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
            print("\\a[ACTION REQUIRED] Complete the Cloudflare verification in the browser window.")

        remaining = timeout_sec - elapsed
        if remaining <= 0:
            raise CloudflareChallengeTimeout(
                f"Cloudflare verification did not clear within {timeout_sec:g} seconds. "
                "The browser will remain open for manual review; Watchman will not reload the page."
            )
        await asyncio.sleep(min(poll_interval_sec, remaining))


'''

OLD_WAIT = '''async def wait_for_movie_and_click(
    page: Any,
    movie_title: str,
    poll_interval_sec: float,
    max_polls: int | None = None,
    *,
    click: bool = True,
) -> None:
    """Poll the portal until the target movie appears, optionally clicking it."""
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
'''

NEW_WAIT = '''async def wait_for_movie_and_click(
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
'''

TESTS_APPEND = '''

class _FakeBodyLocator:
    def __init__(self, messages: list[str]) -> None:
        self.messages = messages
        self.calls = 0

    async def inner_text(self, timeout: int = 2000) -> str:
        index = min(self.calls, len(self.messages) - 1)
        self.calls += 1
        return self.messages[index]


class _FakeIframeLocator:
    async def count(self) -> int:
        return 0


class _FakeChallengePage:
    def __init__(self, messages: list[str]) -> None:
        self.body = _FakeBodyLocator(messages)

    def locator(self, selector: str):
        if selector == "body":
            return self.body
        return _FakeIframeLocator()


def test_wait_if_cloudflare_challenged_waits_until_verification_clears() -> None:
    page = _FakeChallengePage(["Just a moment...", "Welcome"])

    asyncio.run(
        agent.wait_if_cloudflare_challenged(
            page, timeout_sec=1, poll_interval_sec=0.001, prompt_after_sec=0.5
        )
    )

    assert page.body.calls >= 2


def test_wait_if_cloudflare_challenged_times_out_without_reloading() -> None:
    page = _FakeChallengePage(["Just a moment..."])

    import pytest

    with pytest.raises(agent.CloudflareChallengeTimeout):
        asyncio.run(
            agent.wait_if_cloudflare_challenged(
                page, timeout_sec=0.01, poll_interval_sec=0.001, prompt_after_sec=0.005
            )
        )


def test_cloudflare_hard_block_is_not_treated_as_a_retryable_challenge() -> None:
    page = _FakeChallengePage(["Error 1020: You have been blocked"])

    import pytest

    with pytest.raises(agent.CloudflareAccessBlocked):
        asyncio.run(agent.wait_if_cloudflare_challenged(page))
'''


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one {label} match; found {count}. No files were written.")
    return text.replace(old, new, 1)


def main() -> None:
    paths = (AGENT, CONFIG, EXAMPLE, TESTS)
    missing = [str(path.relative_to(ROOT)) for path in paths if not path.is_file()]
    if missing:
        raise SystemExit("Run this script from the Watchman repository root. Missing: " + ", ".join(missing))

    # Prepare every edit in memory first. A mismatch aborts before any file is changed.
    agent = AGENT.read_text(encoding="utf-8")
    agent = replace_once(
        agent,
        "from watchman.seats import select_adjacent_seats\n\n\nasync def _wait_until_closed",
        "from watchman.seats import select_adjacent_seats\n\n\n" + HELPER + "async def _wait_until_closed",
        "agent helper insertion point",
    )
    agent = replace_once(agent, OLD_WAIT, NEW_WAIT, "movie polling function")

    agent = replace_once(
        agent,
        '''    await page.goto(config["booking_url"], wait_until="domcontentloaded")
    await wait_for_movie_and_click(
        page,
        movie_title=config["movie_title"],
        poll_interval_sec=config["poll_interval_sec"],
        click=False,
    )''',
        '''    await page.goto(config["booking_url"], wait_until="domcontentloaded")
    await wait_if_cloudflare_challenged(page, timeout_sec=config.get("cloudflare_wait_timeout_sec", 45))
    await wait_for_movie_and_click(
        page,
        movie_title=config["movie_title"],
        poll_interval_sec=config["poll_interval_sec"],
        click=False,
        cloudflare_timeout_sec=config.get("cloudflare_wait_timeout_sec", 45),
    )''',
        "alert-only navigation flow",
    )
    agent = replace_once(
        agent,
        '''    await page.goto(config["booking_url"], wait_until="domcontentloaded")

    # 1. Poll until the target movie appears on the portal''',
        '''    await page.goto(config["booking_url"], wait_until="domcontentloaded")
    await wait_if_cloudflare_challenged(page, timeout_sec=config.get("cloudflare_wait_timeout_sec", 45))

    # 1. Poll until the target movie appears on the portal''',
        "booking navigation flow",
    )
    agent = replace_once(
        agent,
        '''        poll_interval_sec=config["poll_interval_sec"],
    )

    # 2. Select branch, date, and showtime''',
        '''        poll_interval_sec=config["poll_interval_sec"],
        cloudflare_timeout_sec=config.get("cloudflare_wait_timeout_sec", 45),
    )

    # 2. Select branch, date, and showtime''',
        "booking movie polling call",
    )
    agent = replace_once(
        agent,
        '''                await page.goto(config["booking_url"], wait_until="domcontentloaded")
                print(''',
        '''                await page.goto(config["booking_url"], wait_until="domcontentloaded")
                await wait_if_cloudflare_challenged(
                    page, timeout_sec=config.get("cloudflare_wait_timeout_sec", 45)
                )
                print(''',
        "login navigation flow",
    )
    agent = replace_once(
        agent,
        '''            return await execute_booking_flow(page, context, config)
        finally:''',
        '''            return await execute_booking_flow(page, context, config)
        except (CloudflareChallengeTimeout, CloudflareAccessBlocked) as err:
            print(f"\\n{err}\\n")
            print("Close the browser after reviewing or completing verification. No automatic reload will be attempted.")
            await _wait_until_closed(context)
            return []
        finally:''',
        "challenge error handling",
    )

    config = CONFIG.read_text(encoding="utf-8")
    config = replace_once(
        config,
        '    "poll_interval_sec": 15,\n',
        '    "poll_interval_sec": 30,\n    "cloudflare_wait_timeout_sec": 45,\n',
        "default polling interval",
    )
    config = replace_once(
        config,
        '    config["poll_interval_sec"] = float(config["poll_interval_sec"])\n',
        '    config["poll_interval_sec"] = float(config["poll_interval_sec"])\n'
        '    config["cloudflare_wait_timeout_sec"] = float(config["cloudflare_wait_timeout_sec"])\n',
        "Cloudflare timeout conversion",
    )
    config = replace_once(
        config,
        '    if config["poll_interval_sec"] <= 0:\n        raise ValueError("poll_interval_sec must be greater than 0.")\n',
        '    if config["poll_interval_sec"] <= 0:\n        raise ValueError("poll_interval_sec must be greater than 0.")\n'
        '    if config["cloudflare_wait_timeout_sec"] <= 0:\n'
        '        raise ValueError("cloudflare_wait_timeout_sec must be greater than 0.")\n',
        "Cloudflare timeout validation",
    )

    example = EXAMPLE.read_text(encoding="utf-8")
    example = replace_once(
        example,
        '  "poll_interval_sec": 15,\n',
        '  "poll_interval_sec": 30,\n  "cloudflare_wait_timeout_sec": 45,\n',
        "example configuration polling interval",
    )

    tests = TESTS.read_text(encoding="utf-8")
    if "test_wait_if_cloudflare_challenged_waits_until_verification_clears" in tests:
        raise RuntimeError("Cloudflare tests already appear to be installed. No files were written.")
    tests += TESTS_APPEND

    # Only write after all expected source anchors have been verified.
    AGENT.write_text(agent, encoding="utf-8")
    CONFIG.write_text(config, encoding="utf-8")
    EXAMPLE.write_text(example, encoding="utf-8")
    TESTS.write_text(tests, encoding="utf-8")

    print("Updated:")
    for path in paths:
        print(f" - {path.relative_to(ROOT)}")
    print("Next: run pytest, then test the headed browser manually on your normal network.")


if __name__ == "__main__":
    main()
