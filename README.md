# Star Cineplex Ticket Watchman

Playwright seat-watcher and checkout pre-filler for Star Cineplex (`ticket.cineplexbd.com`). It monitors for a movie listing, selects branch/date/showtime and contiguous preferred seats, advances to the checkout/payment screen, triggers desktop sound + Telegram HTML alerts, and **stops before the payment gateway** so you complete payment manually.

## Setup

1. Activate the virtual environment and install dependencies (already provisioned in `.venv`):
   ```powershell
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   playwright install chromium
   ```

2. Create your local config and secrets:
   ```powershell
   Copy-Item config.example.json config.json
   Copy-Item .env.example .env
   ```
   Edit `config.json` with your target movie, branch, date, showtime, seat count, and preferred rows. Optionally add `TG_BOT_TOKEN`, `TG_CHAT_ID`, and `ALERT_SOUND_PATH` to `.env`.

## Calibration & Usage

1. **Pre-warm your login session** (sign in manually once so `cineplex_profile/` caches cookies):
   ```powershell
   .\.venv\Scripts\python.exe main.py --login
   ```
2. **Test desktop sound + Telegram alert**:
   ```powershell
   .\.venv\Scripts\python.exe main.py --test-alert
   ```
3. **Inspect live DOM selectors** before a major release:
   Open `https://ticket.cineplexbd.com/home` on an active showtime, inspect an available seat element, and update `seat_available_selector` and `seat_id_attribute` in `config.json` if needed.
4. **Run the watcher**:
   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```
   Or run in **alert-only mode** (if login/registration is gated by Cloudflare inside Playwright and you want to complete login/seat selection/payment in your regular browser):
   ```powershell
   .\.venv\Scripts\python.exe main.py --alert-only --movie "Avengers: Doomsday"
   ```
   You can also override fields via CLI flags:
   ```powershell
   .\.venv\Scripts\python.exe main.py --movie "Avengers: Doomsday" --branch "Bashundhara Shopping Mall" --date "18 Dec" --showtime "07:00 PM" --seats 2 --rows H,G,I,F
   ```

## Tests

```powershell
.\.venv\Scripts\pytest.exe
```
