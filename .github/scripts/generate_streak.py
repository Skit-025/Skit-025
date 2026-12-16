import json
import os
import urllib.request
from datetime import datetime, timezone

USERNAME = "Skit-025"
OUT_PATH = "assests/streak-stats.svg"

YEARS_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionYears
    }
  }
}
"""


def graphql_request(query, variables, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Skit-025-Streak-Generator",
        },
    )
    with urllib.request.urlopen(req) as resp:
        payload = json.loads(resp.read().decode())
    if "errors" in payload:
        raise RuntimeError(payload["errors"])
    return payload["data"]


def fetch_all_contribution_days(token):
    years_data = graphql_request(YEARS_QUERY, {"login": USERNAME}, token)
    years = sorted(years_data["user"]["contributionsCollection"]["contributionYears"])
    if not years:
        return []

    aliases = []
    for y in years:
        aliases.append(
            f'y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{y}-12-31T23:59:59Z") {{ '
            f'contributionCalendar {{ weeks {{ contributionDays {{ contributionCount date }} }} }} }}'
        )
    all_years_query = f"query($login: String!) {{ user(login: $login) {{ {' '.join(aliases)} }} }}"
    res = graphql_request(all_years_query, {"login": USERNAME}, token)["user"]

    day_map = {}
    for y in years:
        cal = res[f"y{y}"]["contributionCalendar"]
        for week in cal["weeks"]:
            for day in week["contributionDays"]:
                d_str = day["date"]
                cnt = day["contributionCount"]
                if d_str not in day_map or cnt > day_map[d_str]:
                    day_map[d_str] = cnt

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return [(d, day_map[d]) for d in sorted(day_map) if d <= today_str]


def compute_streaks(days):
    """Compute current streak, longest streak ever, and supporting totals from sorted (date, count) pairs."""
    if not days:
        return {
            "current_streak": 0,
            "current_start": None,
            "current_end": None,
            "current_active_today": False,
            "longest_streak": 0,
            "longest_start": None,
            "longest_end": None,
            "total_contribs": 0,
            "active_days": 0,
            "recent_30": [],
        }

    total_contribs = sum(c for _, c in days)
    active_days = sum(1 for _, c in days if c > 0)

    # Longest streak ever
    longest = 0
    longest_start = None
    longest_end = None
    run = 0
    run_start = None
    for d_str, cnt in days:
        if cnt > 0:
            if run == 0:
                run_start = d_str
            run += 1
            if run >= longest:
                longest = run
                longest_start = run_start
                longest_end = d_str
        else:
            run = 0
            run_start = None

    # Current streak: include today if > 0; otherwise allow yesterday to keep streak alive
    last_date, last_cnt = days[-1]
    active_today = last_cnt > 0
    idx = len(days) - 1
    if not active_today and len(days) >= 2 and days[-2][1] > 0:
        idx = len(days) - 2

    current = 0
    current_start = None
    current_end = None
    if idx >= 0 and days[idx][1] > 0:
        current_end = days[idx][0]
        while idx >= 0 and days[idx][1] > 0:
            current_start = days[idx][0]
            current += 1
            idx -= 1

    return {
        "current_streak": current,
        "current_start": current_start,
        "current_end": current_end,
        "current_active_today": active_today,
        "longest_streak": longest,
        "longest_start": longest_start,
        "longest_end": longest_end,
        "total_contribs": total_contribs,
        "active_days": active_days,
        "recent_30": days[-30:],
    }


def fmt_date(d_str):
    if not d_str:
        return "—"
    return datetime.strptime(d_str, "%Y-%m-%d").strftime("%b %d, %Y").upper()


def fmt_range(start_str, end_str):
    if not start_str or not end_str:
        return "NO ACTIVE WINDOW"
    if start_str == end_str:
        return fmt_date(start_str)
    return f"{fmt_date(start_str)}  →  {fmt_date(end_str)}"


def build_svg(stats):
    curr = stats["current_streak"]
    longest = stats["longest_streak"]
    curr_range = fmt_range(stats["current_start"], stats["current_end"])
    long_range = fmt_range(stats["longest_start"], stats["longest_end"])

    status_label = "ACTIVE TODAY" if stats["current_active_today"] else ("PENDING TODAY" if curr > 0 else "IDLE")
    status_color = "#D97757" if curr > 0 else "#6E6B65"

    # Ring progress: current streak relative to longest streak (or 100% if curr >= longest > 0)
    circumference = 2 * 3.14159265 * 42  # r = 42 -> ~263.89
    ratio = min(1.0, curr / longest) if longest > 0 else 0.0
    dash_filled = round(circumference * ratio, 2)
    dash_empty = round(circumference - dash_filled, 2)

    # 30-day cadence strip (x=48..932, 30 pills)
    recent = stats["recent_30"]
    max_recent = max((c for _, c in recent), default=1) or 1
    pills_svg = []
    # Pad left if fewer than 30 days
    padded = [("—", 0)] * max(0, 30 - len(recent)) + list(recent)
    for i, (_, cnt) in enumerate(padded):
        x = 48 + i * 29.6
        if cnt == 0:
            fill = "#18181D"
            op = "1"
            stroke = "#222226"
        else:
            intensity = cnt / max_recent
            fill = "#D97757" if i >= 29 - max(0, curr - 1) and curr > 0 else "#C8B69E"
            op = f"{0.40 + 0.60 * intensity:.2f}"
            stroke = "none"
        pills_svg.append(
            f'<rect x="{x:.1f}" y="216" width="23" height="10" rx="2" fill="{fill}" fill-opacity="{op}" stroke="{stroke}" stroke-width="0.8"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 260" width="100%" height="100%">
  <defs>
    <clipPath id="clip"><rect width="980" height="260" rx="12"/></clipPath>
    <style>
      .serif {{ font-family: 'Georgia', 'Palatino Linotype', 'Book Antiqua', serif; }}
      .mono  {{ font-family: 'JetBrains Mono', 'SF Mono', Consolas, monospace; }}
      @keyframes pulseDot {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.25; }} }}
      @keyframes ringGlow {{ 0%, 100% {{ stroke-opacity: 0.85; }} 50% {{ stroke-opacity: 1; }} }}
      .dot       {{ animation: pulseDot 2.2s ease-in-out infinite; }}
      .ring-live {{ animation: ringGlow 2.8s ease-in-out infinite; }}
    </style>
  </defs>
  <g clip-path="url(#clip)">
    <!-- Matte Obsidian Paper -->
    <rect width="980" height="260" fill="#0D0D0F"/>

    <!-- Registration Crosshairs -->
    <g stroke="#3F3F46" stroke-width="1">
      <line x1="18" y1="24" x2="28" y2="24"/><line x1="23" y1="19" x2="23" y2="29"/>
      <line x1="952" y1="24" x2="962" y2="24"/><line x1="957" y1="19" x2="957" y2="29"/>
      <line x1="18" y1="236" x2="28" y2="236"/><line x1="23" y1="231" x2="23" y2="241"/>
      <line x1="952" y1="236" x2="962" y2="236"/><line x1="957" y1="231" x2="957" y2="241"/>
    </g>

    <!-- Header -->
    <circle cx="48" cy="41" r="3.8" fill="{status_color}" class="dot"/>
    <text x="60" y="46" fill="#EDE9E2" font-size="23" class="serif">Contribution Streak</text>
    <text x="932" y="45" fill="#6E6B65" font-size="10.5" class="mono" text-anchor="end">ALL-TIME GRAPHQL  ·  {USERNAME.upper()}  ·  {status_label}</text>
    <line x1="48" y1="62" x2="932" y2="62" stroke="#222226" stroke-width="1"/>

    <!-- Left Zone: Current Streak + Dial -->
    <g transform="translate(106, 126)">
      <circle cx="0" cy="0" r="42" fill="none" stroke="#1C1C22" stroke-width="5"/>
      <circle cx="0" cy="0" r="42" fill="none" stroke="#D97757" stroke-width="5" stroke-linecap="round"
              stroke-dasharray="{dash_filled} {dash_empty}" transform="rotate(-90)" class="ring-live"/>
      <text x="0" y="7" fill="#EDE9E2" font-size="24" font-weight="700" class="mono" text-anchor="middle">{curr}</text>
      <text x="0" y="21" fill="#6E6B65" font-size="8.5" class="mono" text-anchor="middle" letter-spacing="1">DAYS</text>
    </g>

    <text x="174" y="98"  fill="#D97757" font-size="10" class="mono" letter-spacing="1.4">CURRENT STREAK</text>
    <text x="174" y="138" fill="#EDE9E2" font-size="38" font-weight="700" class="mono">{curr} <tspan font-size="14" fill="#8C8982" font-weight="400">DAYS</tspan></text>
    <text x="174" y="160" fill="#6E6B65" font-size="10" class="mono">{curr_range}</text>

    <!-- Center Divider -->
    <line x1="490" y1="78" x2="490" y2="174" stroke="#222226" stroke-width="1"/>

    <!-- Right Zone: Longest Streak Ever -->
    <text x="526" y="98"  fill="#C8B69E" font-size="10" class="mono" letter-spacing="1.4">LONGEST STREAK EVER</text>
    <text x="526" y="138" fill="#C8B69E" font-size="38" font-weight="700" class="mono">{longest} <tspan font-size="14" fill="#8C8982" font-weight="400">DAYS</tspan></text>
    <text x="526" y="160" fill="#6E6B65" font-size="10" class="mono">{long_range}</text>

    <!-- Supporting All-Time Totals (far right) -->
    <text x="932" y="98"  fill="#6E6B65" font-size="9.5" class="mono" text-anchor="end">ALL-TIME CONTRIBS</text>
    <text x="932" y="120" fill="#EDE9E2" font-size="19" font-weight="700" class="mono" text-anchor="end">{stats['total_contribs']:,}</text>
    <text x="932" y="144" fill="#6E6B65" font-size="9.5" class="mono" text-anchor="end">ACTIVE DAYS</text>
    <text x="932" y="164" fill="#8C8982" font-size="15" font-weight="700" class="mono" text-anchor="end">{stats['active_days']:,}</text>

    <!-- Bottom 30-Day Pulse Strip -->
    <line x1="48" y1="184" x2="932" y2="184" stroke="#222226" stroke-width="1"/>
    <text x="48"  y="204" fill="#6E6B65" font-size="9.5" class="mono" letter-spacing="1.2">30-DAY STREAK PULSE</text>
    <text x="932" y="204" fill="#8C8982" font-size="9.5" class="mono" text-anchor="end">T-30D  →  TODAY</text>
    {''.join(pills_svg)}
  </g>
  <rect x="0.75" y="0.75" width="978.5" height="258.5" rx="11.5" fill="none" stroke="#222226" stroke-width="1.5"/>
</svg>"""


if __name__ == "__main__":
    token = os.environ["GITHUB_TOKEN"]
    os.makedirs("assests", exist_ok=True)
    days = fetch_all_contribution_days(token)
    stats = compute_streaks(days)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(build_svg(stats))
