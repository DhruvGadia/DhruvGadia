"""Generate a public GitHub contribution card. No third-party stats provider."""
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
import json
import os
import re
import sys

USER = "DhruvGadia"
OUTPUT = Path("assets/activity-lunar-eclipse.svg")
TODAY = datetime.now(timezone.utc).date()
START = TODAY - timedelta(days=364)
DATES = [START + timedelta(days=i) for i in range(365)]


def request(url, data=None, token=None):
    headers = {"User-Agent": "Lunar-Eclipse-Profile-Activity"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data, headers=headers)
    with urlopen(req, timeout=35) as response:
        return response.read().decode("utf-8")


def graphql():
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise RuntimeError("GitHub token not provided")
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    variables = {
        "login": USER,
        "from": START.isoformat() + "T00:00:00Z",
        "to": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    data = json.loads(request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": variables}).encode(),
        token
    ))
    if data.get("errors"):
        raise RuntimeError("GitHub GraphQL contribution query unavailable")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {date.fromisoformat(day["date"]): day["contributionCount"]
            for week in weeks for day in week["contributionDays"]}


class CalendarParser(HTMLParser):
    """Fallback to GitHub's own public contribution calendar, not a proxy."""
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.counts = {}
        self.tips = {}
        self.tip = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("td", "rect") and a.get("data-date"):
            day = date.fromisoformat(a["data-date"])
            key = a.get("id") or a.get("aria-describedby")
            if key:
                self.cells[key] = day
            if a.get("data-count", "").isdigit():
                self.counts[day] = int(a["data-count"])
            elif a.get("data-level") == "0":
                self.counts[day] = 0
        if tag == "tool-tip" and a.get("for"):
            self.tip = a["for"]
            self.tips[self.tip] = ""

    def handle_data(self, text):
        if self.tip:
            self.tips[self.tip] += text

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tip = None

    def results(self):
        for key, day in self.cells.items():
            text = self.tips.get(key, "")
            match = re.search(r"\b([0-9][0-9,]*)\s+contribution", text, re.I)
            if match:
                self.counts[day] = int(match.group(1).replace(",", ""))
            elif re.search(r"\bno contributions?\b", text, re.I):
                self.counts[day] = 0
        return self.counts


def public_calendar():
    parser = CalendarParser()
    parser.feed(request(f"https://github.com/users/{USER}/contributions"
                        f"?from={START.isoformat()}&to={TODAY.isoformat()}"))
    return parser.results()


def validate(data):
    missing = [d for d in DATES if d not in data]
    if missing:
        raise ValueError(f"Contribution calendar incomplete ({len(missing)} missing days); retaining previous card")
    values = [data[d] for d in DATES]
    if any(type(v) is not int or v < 0 for v in values):
        raise ValueError("Invalid contribution counts")
    return values


def streaks(values):
    longest = run = 0
    for count in values:
        run = run + 1 if count else 0
        longest = max(longest, run)
    # Today may still be in progress. An active streak can end yesterday.
    end = len(values) - 1 - (values[-1] == 0)
    current = 0
    while end >= 0 and values[end]:
        current += 1
        end -= 1
    return current, longest


def render(values):
    total = sum(values)
    current, longest = streaks(values)
    # Align the calendar to Sunday-first weeks.
    offset = (START.weekday() + 1) % 7
    peak = max(values) or 1
    palette = ["#1a1e24", "#154666", "#237fb5", "#60ccff", "#c5f3ff"]
    tiles = []
    months = []
    seen_columns = set()
    for i, (day, count) in enumerate(zip(DATES, values)):
        col, row = divmod(i + offset, 7)
        x, y = 38 + col * 17, 159 + row * 14
        level = 0 if not count else max(1, min(4, (count * 4 + peak - 1) // peak))
        tiles.append(
            f'<rect x="{x}" y="{y}" width="12" height="11" rx="2" fill="{palette[level]}">'
            f'<title>{day.isoformat()}: {count} contributions</title></rect>'
        )
        if (i == 0 or day.day == 1) and col not in seen_columns:
            months.append(f'<text x="{x}" y="150" fill="#91ccf2" font-size="10">{day.strftime("%b")}</text>')
            seen_columns.add(col)
    stats = [(38, "Contributions", total), (372, "Current streak", current), (705, "Longest streak", longest)]
    labels = "".join(
        f'<text x="{x}" y="79" font-size="15" fill="#91ccf2">{label}</text>'
        f'<text x="{x}" y="116" font-size="31" font-weight="700" fill="#f1f5f9">{value:,}'
        f'{" days" if label.endswith("streak") else ""}</text>'
        for x, label, value in stats
    )
    legend = "".join(f'<rect x="{850 + i*17}" y="276" width="12" height="11" rx="2" fill="{c}"/>' for i,c in enumerate(palette))
    description = escape(f"Public GitHub contribution calendar for {USER}, {START} to {TODAY}: {total} contributions, current streak {current} days, longest streak {longest} days.")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="310" viewBox="0 0 1000 310" role="img" aria-labelledby="title desc">
<title id="title">GitHub activity — last 365 days</title><desc id="desc">{description}</desc>
<defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#050608"/><stop offset=".55" stop-color="#101216"/><stop offset="1" stop-color="#07090c"/></linearGradient><linearGradient id="backgroundFadeXGradient" x1="0%" y1="0%" x2="100%" y2="0%"><stop offset="0%" stop-color="white" stop-opacity="0"/><stop offset="6%" stop-color="white" stop-opacity=".5"/><stop offset="12%" stop-color="white"/><stop offset="88%" stop-color="white"/><stop offset="94%" stop-color="white" stop-opacity=".5"/><stop offset="100%" stop-color="white" stop-opacity="0"/></linearGradient><mask id="backgroundFadeX" maskUnits="userSpaceOnUse" maskContentUnits="userSpaceOnUse" x="0" y="0" width="1000" height="310" style="mask-type:alpha"><rect width="1000" height="310" fill="url(#backgroundFadeXGradient)"/></mask><linearGradient id="backgroundFadeYGradient" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" stop-color="white" stop-opacity="0"/><stop offset="9%" stop-color="white" stop-opacity=".5"/><stop offset="18%" stop-color="white"/><stop offset="82%" stop-color="white"/><stop offset="91%" stop-color="white" stop-opacity=".5"/><stop offset="100%" stop-color="white" stop-opacity="0"/></linearGradient><mask id="backgroundFadeY" maskUnits="userSpaceOnUse" maskContentUnits="userSpaceOnUse" x="0" y="0" width="1000" height="310" style="mask-type:alpha"><rect width="1000" height="310" fill="url(#backgroundFadeYGradient)"/></mask></defs>
<style>@keyframes pulse{{0%,100%{{opacity:.4}}50%{{opacity:1}}}}.signal{{animation:pulse 4s ease-in-out infinite}}@media(prefers-reduced-motion:reduce){{.signal{{animation:none}}}}</style>
<g mask="url(#backgroundFadeX)"><g mask="url(#backgroundFadeY)"><rect width="1000" height="310" fill="url(#bg)"/></g></g>
<g font-family="Roboto Condensed,Arial Narrow,Liberation Sans Narrow,Arial,sans-serif"><text x="38" y="37" fill="#f1f5f9" font-size="22" font-weight="600">GitHub activity</text><text x="962" y="36" fill="#91ccf2" font-size="13" text-anchor="end">Last 365 days · UTC</text>
<path d="M38 52H962M352 68V120M685 68V120M38 130H962" stroke="#28495d" stroke-opacity=".65"/>
{labels}{''.join(months)}{''.join(tiles)}
<circle class="signal" cx="44" cy="281" r="4" fill="#9ae4ff"/><text x="56" y="285" font-size="12" fill="#91ccf2">Data through {TODAY.isoformat()} UTC · public GitHub calendar</text>
<text x="840" y="285" font-size="11" text-anchor="end" fill="#91ccf2">Less</text>{legend}<text x="962" y="285" font-size="11" text-anchor="end" fill="#91ccf2">More</text></g></svg>
'''


def main():
    assert streaks([0, 1, 2, 0]) == (2, 2)
    assert streaks([1, 0, 0]) == (0, 1)
    assert streaks([1, 1, 0, 1]) == (1, 2)
    try:
        values = validate(graphql())
    except Exception as exc:
        print(f"GraphQL unavailable ({type(exc).__name__}); trying GitHub public calendar", file=sys.stderr)
        values = validate(public_calendar())
    result = render(values)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(result, encoding="utf-8")
    print(f"Generated {OUTPUT} from {len(values)} verified daily counts")


if __name__ == "__main__":
    main()
