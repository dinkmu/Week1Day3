---
name: cricbuzz-live-score
description: Run and maintain the CricBuzz live-score command-line application, including headless Chromium navigation, India match results, screenshot naming, and troubleshooting.
---

# CricBuzz Live Score

Use this skill when working with the `CricBuzz/cricket-score.py` application.

## Purpose

The application:

- Opens Cricbuzz in headless Chromium.
- Finds live matches on the Cricbuzz live-scores page.
- Automatically selects a senior India match when available.
- Offers other live matches when no senior India match is available.
- Can show India's latest completed match result.
- Saves a full-page screenshot with team names, match format, and timestamp.

## Setup

Run commands from the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## Run

```bash
python CricBuzz/cricket-score.py
```

The browser runs in headless mode, so no Chromium window is displayed.

## Behavior

- Start at `https://www.cricbuzz.com/`.
- Navigate to `https://www.cricbuzz.com/cricket-match/live-scores`.
- Route Cricbuzz document requests through Python's HTTP client to avoid
  browser-side `403` responses.
- Select the first exact senior India match (`IND`) when one is available.
- If no senior India match is live, ask whether to check India's latest result.
- If the user declines, display a numbered live-match menu.
- Save screenshots in the current working directory.

## Screenshot Naming

Use this format:

```text
TEAM1 VS TEAM2 FORMAT_YYYY-MM-DD_HH-MM-SS_MICROSECONDS.png
```

Examples:

```text
IND VS AUS Test Match_2026-12-15_07-48-27_123456.png
IND VS NZ ODI_2026-12-15_07-48-27_123456.png
SL VS IND T20_2026-12-15_07-48-27_123456.png
```

Extract team abbreviations from the match URL slug. Detect `Test Match`, `ODI`,
or `T20` from the match description or URL.

## Troubleshooting

- If `playwright` is missing, install `requirements.txt`.
- If Chromium is missing, run `python -m playwright install chromium`.
- If Cricbuzz returns `403`, verify network access and whether the IP address
  has been blocked.
- If no matches are found, Cricbuzz may have changed its page structure.
- If the score selector times out, verify `MATCH_SELECTOR` and `SCORE_SELECTOR`.
- Preserve the existing error handling and screenshot behavior.

## Change Guidelines

- Keep the script compatible with Python 3.
- Keep `playwright` as the only third-party dependency.
- Use standard-library modules for parsing and HTTP requests.
- Keep Chromium headless.
- Preserve exact senior India matching; do not treat India A, India U19, or
  India Women as senior India.
- Validate changes with Python syntax checks and focused helper tests.
