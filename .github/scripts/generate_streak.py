import json
import math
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
            "best_day": 0,
            "recent_30": [],
        }

    total_contribs = sum(c for _, c in days)
    active_days = sum(1 for _, c in days if c > 0)
    best_day = max(c for _, c in days)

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
    _, last_cnt = days[-1]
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
        "best_day": best_day,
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

    # Chronometer Dial (r=48, center=(132, 148))
    r_dial = 48
    circumference = 2 * math.pi * r_dial
    ratio = min(1.0, curr / longest) if longest > 0 else 0.0
    pct_of_peak = round(ratio * 100)
    dash_filled = round(circumference * ratio, 2)
    dash_empty = round(circumference - dash_filled, 2)

    # Tip dot coordinates along the arc (starting from -90 deg / top)
    angle_rad = -math.pi / 2 + 2 * math.pi * ratio
    tip_x = round(132 + r_dial * math.cos(angle_rad), 2)
    tip_y = round(148 + r_dial * math.sin(angle_rad), 2)
    tip_dot = (
        f'<circle cx="{tip_x}" cy="{tip_y}" r="3.8" fill="#EDE9E2" stroke="#D97757" stroke-width="2"/>'
        if ratio > 0.01
        else ""
    )

    # Comparative 16-segment hardware meter (x=518..738, step=14, dash=10 4)
    lit_segs = round(ratio * 16)
    meter_end = 518 + lit_segs * 14 - 4 if lit_segs > 0 else 518
    meter_lit = (
        f'<line x1="518" y1="201" x2="{meter_end}" y2="201" stroke="#D97757" stroke-width="5" stroke-dasharray="10 4"/>'
        if lit_segs > 0
        else ""
    )

    # 30-day waveform bars (x=48..932, 30 bars, baseline y=282, max_h=28)
    recent = stats["recent_30"]
    max_recent = max((c for _, c in recent), default=1) or 1
    padded = [("—", 0)] * max(0, 30 - len(recent)) + list(recent)
    streak_start_idx = 30 - curr if (curr > 0 and stats["current_active_today"]) else (29 - curr if curr > 0 else 30)

    bars_svg = []
    for i, (_, cnt) in enumerate(padded):
        x = 48 + i * 29.6
        if cnt == 0:
            bars_svg.append(
                f'<rect x="{x:.1f}" y="279" width="22" height="3" rx="1.2" fill="#1C1C22"/>'
            )
        else:
            h = max(5, round((cnt / max_recent) * 28))
            y = 282 - h
            in_streak = i >= streak_start_idx
            is_today = i == 29
            fill = "#D97757" if in_streak else "#C8B69E"
            op = "1" if is_today else (f"{0.65 + 0.35 * (cnt / max_recent):.2f}" if in_streak else f"{0.30 + 0.50 * (cnt / max_recent):.2f}")
            cls = ' class="peak-bar"' if is_today else ""
            bars_svg.append(
                f'<rect x="{x:.1f}" y="{y}" width="22" height="{h}" rx="2" fill="{fill}" fill-opacity="{op}"{cls}/>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 310" width="100%" height="100%">
  <defs>
    <clipPath id="clip"><rect width="980" height="310" rx="12"/></clipPath>
    <radialGradient id="dialGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#D97757" stop-opacity="0.16"/>
      <stop offset="65%" stop-color="#D97757" stop-opacity="0.03"/>
      <stop offset="100%" stop-color="#0D0D0F" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="arcGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#D97757"/>
      <stop offset="100%" stop-color="#C8B69E"/>
    </linearGradient>
    <style>
      .serif {{ font-family: 'Georgia', 'Palatino Linotype', 'Book Antiqua', serif; }}
      .mono  {{ font-family: 'JetBrains Mono', 'SF Mono', Consolas, monospace; }}
      @keyframes pulseDot  {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.25; }} }}
      @keyframes orbitSlow {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
      @keyframes barGlow   {{ 0%, 100% {{ fill-opacity: 0.82; }} 50% {{ fill-opacity: 1; }} }}
      .dot          {{ animation: pulseDot 2.2s ease-in-out infinite; }}
      .reticle-spin {{ animation: orbitSlow 28s linear infinite; transform-origin: 132px 148px; }}
      .peak-bar     {{ animation: barGlow 2.4s ease-in-out infinite; }}
    </style>
  </defs>
  <g clip-path="url(#clip)">
    <!-- Matte Obsidian Paper -->
    <rect width="980" height="310" fill="#0D0D0F"/>

    <!-- Registration Crosshairs -->
    <g stroke="#3F3F46" stroke-width="1">
      <line x1="18" y1="24" x2="28" y2="24"/><line x1="23" y1="19" x2="23" y2="29"/>
      <line x1="952" y1="24" x2="962" y2="24"/><line x1="957" y1="19" x2="957" y2="29"/>
      <line x1="18" y1="286" x2="28" y2="286"/><line x1="23" y1="281" x2="23" y2="291"/>
      <line x1="952" y1="286" x2="962" y2="286"/><line x1="957" y1="281" x2="957" y2="291"/>
    </g>

    <!-- Header -->
    <circle cx="48" cy="41" r="3.8" fill="{status_color}" class="dot"/>
    <text x="60" y="46" fill="#EDE9E2" font-size="23" class="serif">Contribution Streak</text>
    <text x="932" y="45" fill="#6E6B65" font-size="10.5" class="mono" text-anchor="end">FIG 04 — TEMPORAL CADENCE  ·  {USERNAME.upper()}  ·  {status_label}</text>
    <line x1="48"  y1="62" x2="104" y2="62" stroke="#D97757" stroke-width="2"/>
    <line x1="112" y1="62" x2="932" y2="62" stroke="#222226" stroke-width="1"/>

    <!-- Zone 1: Chronometer Dial + Current Streak -->
    <circle cx="132" cy="148" r="72" fill="url(#dialGlow)"/>
    <circle cx="132" cy="148" r="64" fill="none" stroke="#222228" stroke-width="4" stroke-dasharray="1.5 11.8"/>
    <circle cx="132" cy="148" r="56" fill="none" stroke="#27272E" stroke-width="1" stroke-dasharray="14 8 3 8" class="reticle-spin"/>
    <circle cx="132" cy="148" r="{r_dial}" fill="none" stroke="#18181D" stroke-width="6"/>
    <circle cx="132" cy="148" r="{r_dial}" fill="none" stroke="url(#arcGrad)" stroke-width="6" stroke-linecap="round"
            stroke-dasharray="{dash_filled} {dash_empty}" transform="rotate(-90 132 148)"/>
    {tip_dot}
    <text x="132" y="154" fill="#EDE9E2" font-size="28" font-weight="700" class="mono" text-anchor="middle">{curr}</text>
    <text x="132" y="170" fill="#D97757" font-size="8.5" class="mono" text-anchor="middle" letter-spacing="1.6">DAYS</text>

    <text x="222" y="102" fill="#D97757" font-size="10" class="mono" letter-spacing="1.4">◆  CURRENT STREAK</text>
    <text x="222" y="148" fill="#EDE9E2" font-size="42" font-weight="700" class="mono">{curr} <tspan font-size="13" fill="#8C8982" font-weight="400">DAYS</tspan></text>
    <text x="222" y="172" fill="#6E6B65" font-size="10" class="mono">{curr_range}</text>
    <text x="222" y="196" fill="#8C8982" font-size="9.5" class="mono" letter-spacing="0.8">{pct_of_peak}% OF ALL-TIME PEAK</text>

    <!-- Center Divider -->
    <line x1="488" y1="78" x2="488" y2="212" stroke="#222226" stroke-width="1"/>

    <!-- Zone 2: Longest Streak Ever + All-Time Telemetry -->
    <text x="518" y="102" fill="#C8B69E" font-size="10" class="mono" letter-spacing="1.4">◆  LONGEST STREAK EVER</text>
    <text x="518" y="148" fill="#C8B69E" font-size="42" font-weight="700" class="mono">{longest} <tspan font-size="13" fill="#8C8982" font-weight="400">DAYS</tspan></text>
    <text x="518" y="172" fill="#6E6B65" font-size="10" class="mono">{long_range}</text>

    <!-- Comparative 16-Segment Meter -->
    <line x1="518" y1="201" x2="738" y2="201" stroke="#1C1C22" stroke-width="5" stroke-dasharray="10 4"/>
    {meter_lit}

    <!-- Far-Right All-Time Stack -->
    <text x="932" y="98"  fill="#6E6B65" font-size="9" class="mono" text-anchor="end" letter-spacing="1">ALL-TIME CONTRIBS</text>
    <text x="932" y="118" fill="#EDE9E2" font-size="18" font-weight="700" class="mono" text-anchor="end">{stats['total_contribs']:,}</text>
    <text x="932" y="142" fill="#6E6B65" font-size="9" class="mono" text-anchor="end" letter-spacing="1">ACTIVE DAYS</text>
    <text x="932" y="161" fill="#C8B69E" font-size="16" font-weight="700" class="mono" text-anchor="end">{stats['active_days']:,}</text>
    <text x="932" y="185" fill="#6E6B65" font-size="9" class="mono" text-anchor="end" letter-spacing="1">BEST SINGLE DAY</text>
    <text x="932" y="204" fill="#D97757" font-size="15" font-weight="700" class="mono" text-anchor="end">{stats['best_day']:,}</text>

    <!-- Zone 3: 30-Day Streak Waveform -->
    <line x1="48" y1="226" x2="932" y2="226" stroke="#222226" stroke-width="1"/>
    <text x="48"  y="244" fill="#6E6B65" font-size="9.5" class="mono" letter-spacing="1.2">30-DAY STREAK WAVEFORM</text>
    <text x="932" y="244" fill="#8C8982" font-size="9.5" class="mono" text-anchor="end">T-30D  ·  PEAK {max_recent}/DAY  ·  TODAY</text>
    {''.join(bars_svg)}
    <line x1="48" y1="283" x2="932" y2="283" stroke="#1E1E24" stroke-width="1"/>
  </g>
  <rect x="0.75" y="0.75" width="978.5" height="308.5" rx="11.5" fill="none" stroke="#222226" stroke-width="1.5"/>
</svg>"""


if __name__ == "__main__":
    token = os.environ["GITHUB_TOKEN"]
    os.makedirs("assests", exist_ok=True)
    days = fetch_all_contribution_days(token)
    stats = compute_streaks(days)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(build_svg(stats))
