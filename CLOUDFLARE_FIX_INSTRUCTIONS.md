# Applying the Watchman Cloudflare verification fix

1. Download `apply_cloudflare_fix.py` and copy it into the root of your locally cloned `watchman` repository (beside `main.py` and `pyproject.toml`).
2. From that repository root, run:

   ```powershell
   python apply_cloudflare_fix.py
   ```

3. Run the test suite:

   ```powershell
   .\.venv\Scripts\pytest.exe
   ```

4. Start the headed browser and complete any Cloudflare verification manually if prompted.

The patch adds challenge detection, waits without refreshing during verification, prompts for manual interaction, treats a hard access block such as error 1020 as non-retryable, and keeps the browser open after a timeout or block. It changes the default movie-listing poll interval from 15 to 30 seconds and adds `cloudflare_wait_timeout_sec` (default 45) to the configuration.

The patch intentionally does not add browser-fingerprint masking or attempt to click/solve Turnstile. Those measures can undermine the site's access controls and are not needed for a human-in-the-loop flow.

The script validates every expected source-code anchor before writing any file. It aborts without changing files if the checked-out source differs from the version it was prepared for.
