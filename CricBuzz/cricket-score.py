from datetime import datetime
import re
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


CRICBUZZ_URL = "https://www.cricbuzz.com/"
LIVE_MATCHES_URL = "https://www.cricbuzz.com/cricket-match/live-scores"
INDIA_RESULTS_URL = "https://www.cricbuzz.com/cricket-team/india/2/results"
INDIA_MATCH_SELECTOR = (
    'main a[href*="/ind-vs-"], main a[href*="-vs-ind-"]'
)
MATCH_SELECTOR = 'main a[href^="/live-cricket-scores/"]:has(.text-cbLive)'
SCORE_SELECTOR = "main div.flex.flex-col:has(> .text-cbTxtLive):visible"
TEAM_SLUG_PATTERN = re.compile(
    r"/live-cricket-scores/\d+/([a-z0-9]+)-vs-([a-z0-9]+)-",
    re.IGNORECASE
)


def get_match_format(description, match_url=""):
    description_upper = description.upper()
    match_url_lower = match_url.lower()
    if "plunket-shield" in match_url_lower:
        return "Test Match"
    test_pattern = r"\b(?:\d+(?:ST|ND|RD|TH)\s*)?TEST(?:\s*MATCH)?\b"
    if re.search(test_pattern, description_upper):
        return "Test Match"
    if re.search(r"\bODI\b", description_upper):
        return "ODI"
    if re.search(r"\bT20(?:I)?\b", description_upper):
        return "T20"
    return "Cricket Match"


def get_screenshot_prefix(team_names, match_description, match_url=""):
    if len(team_names) >= 2:
        teams = f"{team_names[0]} VS {team_names[1]}"
    else:
        teams = "Cricket"

    teams = re.sub(r'[<>:"/\\|?*]', "", teams)
    teams = re.sub(r"\s+", " ", teams).strip()
    return f"{teams} {get_match_format(match_description, match_url)}"


def get_team_names(match_url):
    match = TEAM_SLUG_PATTERN.search(match_url)
    if match is None:
        return []
    return [match.group(1).upper(), match.group(2).upper()]


def fulfill_cricbuzz_document(route):
    request = route.request
    response = urlopen(
        Request(
            request.url,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-US,en;q=0.9"
            }
        ),
        timeout=30
    )
    route.fulfill(
        status=response.status,
        headers={"content-type": response.headers.get("content-type")},
        body=response.read()
    )


def get_result_status(card_text):
    status_lines = []
    for line in card_text.splitlines():
        line = line.strip()
        if re.search(r"\b(WON|DRAW|TIED|NO RESULT|ABANDONED)\b", line, re.I):
            status_lines.append(line)
    for line in status_lines:
        if re.search(r"\bWON\s+BY\b", line, re.I):
            return line
    return status_lines[0] if status_lines else ""


def get_last_match_result(page):
    response = page.goto(
        INDIA_RESULTS_URL,
        wait_until="domcontentloaded",
        timeout=30000
    )
    if response is not None and response.status >= 400:
        raise RuntimeError(
            f"Could not access recent match results (HTTP {response.status})."
        )

    india_matches = page.locator(INDIA_MATCH_SELECTOR)
    india_matches.first.wait_for(state="attached", timeout=10000)
    cards = india_matches.all()
    for card in cards:
        title = card.get_attribute("title")
        if not title:
            continue
        title_upper = title.upper()
        if re.search(
            r"\b(COMPLETE|WON|DRAW|TIED|NO RESULT|ABANDONED)\b",
            title_upper
        ):
            continue
        href = card.get_attribute("href")
        if not href:
            continue
        match_url = urljoin(INDIA_RESULTS_URL, href)
        team_names = get_team_names(match_url)
        if "IND" not in team_names or len(team_names) != 2:
            continue
        status = ""
        for candidate in cards:
            if candidate.get_attribute("href") != href:
                continue
            candidate_status = get_result_status(candidate.inner_text())
            if not candidate_status:
                continue
            if not status or re.search(r"\bWON\s+BY\b", candidate_status, re.I):
                status = candidate_status
            if re.search(r"\bWON\s+BY\b", status, re.I):
                break
        description = title.strip()
        if status:
            description = f"{description.rsplit(' - ', 1)[0]}\n{status}"
        return {
            "url": match_url,
            "description": description,
            "team_names": team_names
        }
    raise RuntimeError("No recent match result was found.")


def get_live_matches(page):
    page.route(
        "https://www.cricbuzz.com/**",
        fulfill_cricbuzz_document
    )
    root_response = page.goto(
        CRICBUZZ_URL,
        wait_until="domcontentloaded",
        timeout=30000
    )
    if root_response is not None and root_response.status >= 400:
        raise RuntimeError(
            f"Could not access Cricbuzz (HTTP {root_response.status})."
        )

    response = page.goto(
        LIVE_MATCHES_URL,
        wait_until="domcontentloaded",
        timeout=30000
    )
    if response is not None and response.status >= 400:
        raise RuntimeError(f"Could not access live matches (HTTP {response.status}).")

    page.locator("main").wait_for(state="visible", timeout=10000)
    matches = []
    seen_urls = set()
    for card in page.locator(MATCH_SELECTOR).all():
        href = card.get_attribute("href")
        if not href:
            continue
        match_url = urljoin(LIVE_MATCHES_URL, href)
        if match_url in seen_urls:
            continue
        seen_urls.add(match_url)
        lines = [
            line.strip() for line in card.inner_text().splitlines() if line.strip()
        ]
        matches.append({
            "url": match_url,
            "description": " | ".join(lines),
            "is_india": any(line.upper() in {"IND", "INDIA"} for line in lines),
            "team_names": get_team_names(match_url)
        })
    return matches


def get_cricket_score():
    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=True
        )

        page = browser.new_page(
            viewport={"width": 1440, "height": 900}
        )
        team_names = []
        match_description = ""
        match_url = ""

        try:
            print("Finding live matches on Cricbuzz...")
            matches = get_live_matches(page)
            if not matches:
                print("No live matches are available right now.")
                return

            india_match = next((match for match in matches if match["is_india"]), None)
            if india_match is not None:
                print(f"\nIndia live match found: {india_match['description']}")
                selected_match = india_match
            else:
                while True:
                    check_result = input(
                        "\nNo India match found. Would you like to check "
                        "the last match result? (y/n): "
                    ).strip().lower()
                    if check_result in {"y", "yes"}:
                        print("\nFinding the last match result...")
                        selected_match = get_last_match_result(page)
                        match_url = selected_match["url"]
                        match_description = selected_match["description"]
                        team_names = selected_match["team_names"]
                        print(f"\nLast match result:\n{match_description}")
                        return
                    if check_result in {"n", "no"}:
                        break
                    print("Please enter y or n.")

                print("\nNo India live match found. Choose another live match:")
                for match_number, match in enumerate(matches, start=1):
                    print(f"{match_number}. {match['description']}")

                while True:
                    choice = input("\nChoose a match number (or q to quit): ").strip()
                    if choice.lower() == "q":
                        return
                    try:
                        match_number = int(choice)
                    except ValueError:
                        print("Please enter a number from the list.")
                        continue
                    if 1 <= match_number <= len(matches):
                        selected_match = matches[match_number - 1]
                        break
                    print(f"Please choose a number between 1 and {len(matches)}.")

            match_url = selected_match["url"]
            match_description = selected_match["description"]
            team_names = selected_match["team_names"]
            response = page.goto(
                match_url,
                wait_until="domcontentloaded",
                timeout=30000
            )

            if response is not None and response.status >= 400:
                print(f"\nCould not access the match page (HTTP {response.status}).")
                return

            print("Waiting for live score...")

            score_element = page.locator(SCORE_SELECTOR).first

            score_element.wait_for(
                state="visible",
                timeout=10000
            )

            score_lines = []
            team_rows = score_element.locator(":scope > div:first-child > div")
            for team_row in team_rows.all():
                fields = team_row.locator(":scope > div > div")
                team = fields.nth(0).inner_text().strip()
                score = "".join(fields.nth(1).inner_text().split())
                score_lines.extend([team, score])

            status = score_element.locator(":scope > .text-cbTxtLive").inner_text().strip()
            score_lines.append(status)

            print("\nLatest Cricket Score:")
            print("\n".join(score_lines))

        except PlaywrightTimeoutError:
            print("\nCould not load the score for the selected match.")

        except (EOFError, KeyboardInterrupt):
            print("\nMatch selection cancelled.")

        except Exception as error:
            print(f"\nError: {error}")

        finally:
            screenshot_prefix = get_screenshot_prefix(
                team_names,
                match_description,
                match_url
            )
            screenshot_path = (
                f"{screenshot_prefix}_"
                f"{datetime.now():%Y-%m-%d_%H-%M-%S_%f}.png"
            )
            try:
                page.screenshot(
                    path=screenshot_path,
                    full_page=True
                )
                print(f"\nScreenshot saved as {screenshot_path}")
            finally:
                browser.close()


if __name__ == "__main__":
    get_cricket_score()
