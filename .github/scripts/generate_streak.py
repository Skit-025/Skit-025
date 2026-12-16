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
    pill_border = "#D97757" if curr > 0 else "#2A2A32"

    # Left Chronometer Dial (center 126, 144, r=45)
    r_dial = 45
    circumference = 2 * math.pi * r_dial
    ratio = min(1.0, curr / longest) if longest > 0 else 0.0
    pct_of_peak = round(ratio * 100)
    dash_filled = round(circumference * ratio, 2)
    dash_empty = round(circumference - dash_filled, 2)

    angle_rad = -math.pi / 2 + 2 * math.pi * ratio
    tip_x = round(126 + r_dial * math.cos(angle_rad), 2)
    tip_y = round(144 + r_dial * math.sin(angle_rad), 2)
    tip_dot = (
        f'<circle cx="{tip_x}" cy="{tip_y}" r="4" fill="none" stroke="#D97757" stroke-width="1.5" class="sonar-1"/>'
        f'<circle cx="{tip_x}" cy="{tip_y}" r="4" fill="none" stroke="#C8B69E" stroke-width="1.2" class="sonar-2"/>'
        f'<circle cx="{tip_x}" cy="{tip_y}" r="4" fill="#EDE9E2" stroke="#D97757" stroke-width="2" class="dot"/>'
        if ratio > 0.01
        else ""
    )

    # Linear progress bar mirroring the progressive circle (x=210..456, width=246)
    bar_w = 246
    fill_w = max(6.0, round(bar_w * ratio, 1)) if curr > 0 else 0.0
    curr_bar_svg = (
        f'<rect x="210" y="201" width="{fill_w}" height="5" rx="2.5" fill="url(#arcGrad)"/>'
        f'<rect x="211" y="201.6" width="{max(0.0, fill_w - 2):.1f}" height="1.2" rx="0.6" fill="#FFFFFF" fill-opacity="0.35"/>'
        f'<circle cx="{210 + fill_w:.1f}" cy="203.5" r="3" fill="#EDE9E2" stroke="#D97757" stroke-width="1.5" class="dot"/>'
        if fill_w > 0
        else ""
    )

    # Comparative 12-segment meter in the middle ribbon (x=766..932, step=14, dash=10 4)
    lit_segs = round(ratio * 12)
    meter_end = 766 + lit_segs * 14 - 4 if lit_segs > 0 else 766
    meter_lit = (
        f'<line x1="766" y1="240" x2="{meter_end}" y2="240" stroke="url(#arcGrad)" stroke-width="5" stroke-dasharray="10 4" class="meter-pulse"/>'
        if lit_segs > 0
        else ""
    )

    # 30-day glossy waveform bars (x=48..932, 30 bars, baseline y=306, max_h=26)
    recent = stats["recent_30"]
    max_recent = max((c for _, c in recent), default=1) or 1
    padded = [("—", 0)] * max(0, 30 - len(recent)) + list(recent)
    streak_start_idx = 30 - curr if (curr > 0 and stats["current_active_today"]) else (29 - curr if curr > 0 else 30)

    bars_svg = []
    for i, (_, cnt) in enumerate(padded):
        x = 48 + i * 29.6
        delay = round(i * 0.09, 2)
        if cnt == 0:
            bars_svg.append(
                f'<rect x="{x:.1f}" y="303" width="22" height="3" rx="1.5" fill="#1E1E26" class="seq-bar" style="animation-delay: {delay}s"/>'
            )
        else:
            h = max(6, round((cnt / max_recent) * 26))
            y = 306 - h
            in_streak = i >= streak_start_idx
            is_today = i == 29
            grad_id = "url(#barGlossHot)" if in_streak else "url(#barGlossSand)"
            op = "1" if is_today else (f"{0.72 + 0.28 * (cnt / max_recent):.2f}" if in_streak else f"{0.38 + 0.52 * (cnt / max_recent):.2f}")
            cls = "seq-bar seq-today" if is_today else "seq-bar"
            bars_svg.append(
                f'<g class="{cls}" style="animation-delay: {delay}s">'
                f'<rect x="{x:.1f}" y="{y}" width="22" height="{h}" rx="3" fill="{grad_id}" fill-opacity="{op}"/>'
                f'<rect x="{x + 1.5:.1f}" y="{y + 0.8}" width="19" height="1.4" rx="0.7" fill="#FFFFFF" fill-opacity="0.32"/>'
                f'</g>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 330" width="100%" height="100%">
  <defs>
    <clipPath id="clip"><rect width="980" height="330" rx="12"/></clipPath>
    <clipPath id="pillClip"><rect x="814" y="29" width="118" height="22" rx="11"/></clipPath>
    <clipPath id="leftZoneClip"><rect x="48" y="72" width="428" height="142" rx="10"/></clipPath>
    <clipPath id="rightZoneClip"><rect x="504" y="72" width="428" height="142" rx="10"/></clipPath>
    <clipPath id="ribbonClip"><rect x="48" y="224" width="884" height="32" rx="6"/></clipPath>

    <!-- Glossy Obsidian Card & High-Contrast Specular Glint Gradients -->
    <linearGradient id="glintGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="28%" stop-color="#EDE9E2" stop-opacity="0.14"/>
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.52"/>
      <stop offset="72%" stop-color="#EDE9E2" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="glintSoft" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="30%" stop-color="#EDE9E2" stop-opacity="0.08"/>
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.28"/>
      <stop offset="70%" stop-color="#EDE9E2" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="bgGloss" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#17171C"/>
      <stop offset="38%" stop-color="#0E0E11"/>
      <stop offset="100%" stop-color="#0A0A0C"/>
    </linearGradient>
    <linearGradient id="glassSheen" x1="0%" y1="0%" x2="85%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.065"/>
      <stop offset="35%" stop-color="#FFFFFF" stop-opacity="0.015"/>
      <stop offset="60%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="100%" stop-color="#D97757" stop-opacity="0.025"/>
    </linearGradient>
    <linearGradient id="ribbonGloss" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#1C1C23"/>
      <stop offset="50%" stop-color="#121216"/>
      <stop offset="100%" stop-color="#0E0E12"/>
    </linearGradient>
    <radialGradient id="dialFace" cx="35%" cy="30%" r="70%">
      <stop offset="0%" stop-color="#22222A"/>
      <stop offset="55%" stop-color="#121216"/>
      <stop offset="100%" stop-color="#0B0B0E"/>
    </radialGradient>
    <radialGradient id="dialGlowL" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#D97757" stop-opacity="0.26"/>
      <stop offset="60%" stop-color="#D97757" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="#0D0D0F" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="dialGlowR" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#C8B69E" stop-opacity="0.20"/>
      <stop offset="60%" stop-color="#C8B69E" stop-opacity="0.04"/>
      <stop offset="100%" stop-color="#0D0D0F" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="arcGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#F29B7B"/>
      <stop offset="50%" stop-color="#D97757"/>
      <stop offset="100%" stop-color="#C8B69E"/>
    </linearGradient>
    <linearGradient id="peakGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#EDE9E2"/>
      <stop offset="55%" stop-color="#C8B69E"/>
      <stop offset="100%" stop-color="#8C7B65"/>
    </linearGradient>
    <linearGradient id="barGlossHot" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#F39A7C"/>
      <stop offset="45%" stop-color="#D97757"/>
      <stop offset="100%" stop-color="#8F4127"/>
    </linearGradient>
    <linearGradient id="barGlossSand" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#E6D8C5"/>
      <stop offset="50%" stop-color="#C8B69E"/>
      <stop offset="100%" stop-color="#786A57"/>
    </linearGradient>

    <style>
      .serif {{ font-family: 'Georgia', 'Palatino Linotype', 'Book Antiqua', serif; }}
      .mono  {{ font-family: 'JetBrains Mono', 'SF Mono', Consolas, monospace; }}
      @keyframes pulseDot   {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.25; }} }}
      @keyframes orbitFast  {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
      @keyframes orbitRev   {{ from {{ transform: rotate(360deg); }} to {{ transform: rotate(0deg); }} }}
      @keyframes dashFlow   {{ to {{ stroke-dashoffset: -48; }} }}
      @keyframes axisPulse  {{ 0% {{ stroke-dashoffset: 140; opacity: 0; }} 50% {{ opacity: 1; }} 100% {{ stroke-dashoffset: -140; opacity: 0; }} }}
      @keyframes sonarPing  {{ 0% {{ r: 4; stroke-opacity: 0.95; }} 100% {{ r: 16; stroke-opacity: 0; }} }}
      @keyframes barReveal  {{ 0% {{ opacity: 0; transform: scaleY(0); }} 8% {{ opacity: 1; transform: scaleY(1.1); }} 14%, 78% {{ opacity: 1; transform: scaleY(1); }} 90%, 100% {{ opacity: 0; transform: scaleY(0); }} }}
      @keyframes glowBreath {{ 0%, 100% {{ opacity: 0.6; }} 50% {{ opacity: 1; }} }}
      @keyframes numBreath  {{ 0%, 100% {{ opacity: 0.9; }} 50% {{ opacity: 1; }} }}
      @keyframes glintPill  {{ 0%, 100% {{ transform: translateX(-90px) skewX(-24deg); opacity: 0; }} 3% {{ opacity: 1; }} 18% {{ transform: translateX(150px) skewX(-24deg); opacity: 0; }} }}
      @keyframes glintZone  {{ 0%, 100% {{ transform: translateX(-180px) skewX(-24deg); opacity: 0; }} 3% {{ opacity: 1; }} 22% {{ transform: translateX(480px) skewX(-24deg); opacity: 0; }} }}
      @keyframes glintRib   {{ 0%, 100% {{ transform: translateX(-220px) skewX(-24deg); opacity: 0; }} 3% {{ opacity: 1; }} 22% {{ transform: translateX(960px) skewX(-24deg); opacity: 0; }} }}
      @keyframes rimShine   {{ 0%, 26%, 100% {{ stroke-opacity: 0.16; }} 11% {{ stroke-opacity: 0.85; }} }}

      .dot          {{ animation: pulseDot 1.8s ease-in-out infinite; }}
      .reticle-l    {{ animation: orbitFast 14s linear infinite; transform-origin: 126px 144px; }}
      .reticle-l-in {{ animation: orbitRev 18s linear infinite; transform-origin: 126px 144px; }}
      .reticle-r    {{ animation: orbitRev 18s linear infinite; transform-origin: 586px 144px; }}
      .ticks-breath {{ animation: glowBreath 2.8s ease-in-out infinite; }}
      .inner-flow   {{ stroke-dasharray: 6 6; animation: dashFlow 2.5s linear infinite; }}
      .axis-flow    {{ stroke-dasharray: 22 118; animation: axisPulse 2.6s linear infinite; }}
      .sonar-1      {{ animation: sonarPing 2.2s cubic-bezier(0.2, 0.8, 0.3, 1) infinite; }}
      .sonar-2      {{ animation: sonarPing 2.2s cubic-bezier(0.2, 0.8, 0.3, 1) 1.1s infinite; }}
      .meter-pulse  {{ animation: glowBreath 2s ease-in-out infinite; }}
      .seq-bar      {{ opacity: 0; transform-box: fill-box; transform-origin: 50% 100%; animation: barReveal 6s ease-out infinite; }}
      .seq-today    {{ filter: drop-shadow(0 0 5px #D97757); }}
      .num-breath   {{ animation: numBreath 2.6s ease-in-out infinite; }}

      /* High-Visibility Sequential Glossy Shine Relay (5.6s cycle: Pill -> Left Chamber -> Right Chamber -> Ribbon) */
      .shine-pill   {{ animation: glintPill 5.6s ease-in-out 0s infinite; }}
      .shine-zone-l {{ animation: glintZone 5.6s ease-in-out 1.1s infinite; }}
      .rim-l        {{ animation: rimShine 5.6s ease-in-out 1.1s infinite; }}
      .shine-zone-r {{ animation: glintZone 5.6s ease-in-out 2.4s infinite; }}
      .rim-r        {{ animation: rimShine 5.6s ease-in-out 2.4s infinite; }}
      .shine-rib    {{ animation: glintRib 5.6s ease-in-out 3.7s infinite; }}
    </style>
  </defs>
  <g clip-path="url(#clip)">
    <!-- Glossy Obsidian Base + Diagonal Specular Sheen -->
    <rect width="980" height="330" fill="url(#bgGloss)"/>
    <polygon points="0,0 640,0 320,330 0,330" fill="url(#glassSheen)"/>
    <line x1="20" y1="1.5" x2="960" y2="1.5" stroke="#FFFFFF" stroke-opacity="0.11" stroke-width="1"/>

    <!-- Registration Crosshairs -->
    <g stroke="#3F3F46" stroke-width="1">
      <line x1="18" y1="24" x2="28" y2="24"/><line x1="23" y1="19" x2="23" y2="29"/>
      <line x1="952" y1="24" x2="962" y2="24"/><line x1="957" y1="19" x2="957" y2="29"/>
      <line x1="18" y1="306" x2="28" y2="306"/><line x1="23" y1="301" x2="23" y2="311"/>
      <line x1="952" y1="306" x2="962" y2="306"/><line x1="957" y1="301" x2="957" y2="311"/>
    </g>

    <!-- Header -->
    <circle cx="48" cy="40" r="3.8" fill="{status_color}" class="dot"/>
    <text x="60" y="45" fill="#EDE9E2" font-size="23" class="serif">Contribution Streak</text>
    <text x="802" y="44" fill="#6E6B65" font-size="10" class="mono" text-anchor="end">FIG 04 — TEMPORAL CADENCE  ·  {USERNAME.upper()}</text>
    <rect x="814" y="29" width="118" height="22" rx="11" fill="#17171D" stroke="{pill_border}" stroke-opacity="0.75" stroke-width="1" class="ticks-breath"/>
    <g clip-path="url(#pillClip)">
      <rect x="814" y="29" width="44" height="22" fill="url(#glintGrad)" class="shine-pill"/>
    </g>
    <line x1="824" y1="30" x2="922" y2="30" stroke="#FFFFFF" stroke-opacity="0.16" stroke-width="1"/>
    <text x="873" y="43.5" fill="{status_color}" font-size="9.5" font-weight="700" class="mono" text-anchor="middle" letter-spacing="0.8">{status_label}</text>

    <line x1="48"  y1="62" x2="104" y2="62" stroke="#D97757" stroke-width="2"/>
    <line x1="112" y1="62" x2="932" y2="62" stroke="#26262E" stroke-width="1"/>

    <!-- ═══════════════  LEFT CHAMBER: GLOSSY CURRENT STREAK DIAL  ═══════════════ -->
    <circle cx="126" cy="144" r="70" fill="url(#dialGlowL)" class="ticks-breath"/>
    <circle cx="126" cy="144" r="45" fill="url(#dialFace)"/>
    <path d="M 92 120 A 42 42 0 0 1 160 120" fill="none" stroke="#FFFFFF" stroke-width="1.8" class="rim-l"/>
    <circle cx="126" cy="144" r="60" fill="none" stroke="#2A2A32" stroke-width="4" stroke-dasharray="1.5 11.1" class="ticks-breath"/>
    <g class="reticle-l">
      <circle cx="126" cy="144" r="53" fill="none" stroke="#383844" stroke-width="1" stroke-dasharray="14 8 3 8"/>
      <circle cx="126" cy="91" r="2.5" fill="#F29B7B"/>
      <circle cx="179" cy="144" r="2" fill="#EDE9E2"/>
      <circle cx="126" cy="197" r="2.5" fill="#C8B69E"/>
    </g>
    <circle cx="126" cy="144" r="37" fill="none" stroke="#2E2E38" stroke-width="1" stroke-dasharray="4 6" class="reticle-l-in"/>
    <circle cx="126" cy="144" r="{r_dial}" fill="none" stroke="#18181F" stroke-width="6"/>
    <circle cx="126" cy="144" r="{r_dial}" fill="none" stroke="url(#arcGrad)" stroke-width="6" stroke-linecap="round"
            stroke-dasharray="{dash_filled} {dash_empty}" transform="rotate(-90 126 144)" class="ticks-breath"/>
    {tip_dot}
    <text x="126" y="150" fill="#EDE9E2" font-size="26" font-weight="700" class="mono num-breath" text-anchor="middle">{curr}</text>
    <text x="126" y="165" fill="#D97757" font-size="8" class="mono" text-anchor="middle" letter-spacing="1.6">ACTIVE</text>

    <text x="210" y="102" fill="#D97757" font-size="10" class="mono" letter-spacing="1.6">◆  CURRENT STREAK</text>
    <text x="210" y="154" fill="#EDE9E2" font-size="48" font-weight="700" class="mono num-breath">{curr} <tspan font-size="13" fill="#8C8982" font-weight="400">DAYS</tspan></text>
    <text x="210" y="175" fill="#6E6B65" font-size="10" class="mono">{curr_range}</text>
    <text x="210" y="193" fill="#8C8982" font-size="9.5" class="mono" letter-spacing="0.6">{pct_of_peak}% OF ALL-TIME RECORD</text>
    <rect x="210" y="201" width="246" height="5" rx="2.5" fill="#18181F" stroke="#262630" stroke-width="0.8"/>
    {curr_bar_svg}
    <g clip-path="url(#leftZoneClip)">
      <rect x="48" y="72" width="130" height="142" fill="url(#glintSoft)" class="shine-zone-l"/>
    </g>

    <!-- Central Axis Divider + Data Conduit -->
    <line x1="490" y1="80" x2="490" y2="208" stroke="#24242C" stroke-width="1"/>
    <line x1="490" y1="80" x2="490" y2="208" stroke="#D97757" stroke-width="1.5" class="axis-flow"/>
    <circle cx="490" cy="144" r="7" fill="none" stroke="#D97757" stroke-opacity="0.35" stroke-width="1" class="ticks-breath"/>
    <circle cx="490" cy="144" r="3" fill="#D97757" class="dot"/>

    <!-- ═══════════════  RIGHT CHAMBER: GLOSSY LONGEST STREAK DIAL  ═══════════════ -->
    <circle cx="586" cy="144" r="70" fill="url(#dialGlowR)" class="ticks-breath"/>
    <circle cx="586" cy="144" r="45" fill="url(#dialFace)"/>
    <path d="M 552 120 A 42 42 0 0 1 620 120" fill="none" stroke="#FFFFFF" stroke-width="1.8" class="rim-r"/>
    <circle cx="586" cy="144" r="60" fill="none" stroke="#2A2825" stroke-width="4" stroke-dasharray="1.5 11.1" class="ticks-breath"/>
    <g class="reticle-r">
      <circle cx="586" cy="144" r="53" fill="none" stroke="#3B362F" stroke-width="1" stroke-dasharray="18 10 2 10"/>
      <circle cx="586" cy="91" r="2.5" fill="#EDE9E2"/>
      <circle cx="586" cy="197" r="2.5" fill="#D97757"/>
    </g>
    <circle cx="586" cy="144" r="{r_dial}" fill="none" stroke="url(#peakGrad)" stroke-width="6" class="ticks-breath"/>
    <circle cx="586" cy="144" r="37" fill="none" stroke="#3F3A32" stroke-width="1.2" class="inner-flow"/>
    <text x="586" y="150" fill="#C8B69E" font-size="26" font-weight="700" class="mono num-breath" text-anchor="middle">{longest}</text>
    <text x="586" y="165" fill="#8C8982" font-size="8" class="mono" text-anchor="middle" letter-spacing="1.6">PEAK</text>

    <text x="670" y="102" fill="#C8B69E" font-size="10" class="mono" letter-spacing="1.6">◆  LONGEST STREAK EVER</text>
    <text x="670" y="154" fill="#C8B69E" font-size="48" font-weight="700" class="mono num-breath">{longest} <tspan font-size="13" fill="#8C8982" font-weight="400">DAYS</tspan></text>
    <text x="670" y="178" fill="#6E6B65" font-size="10" class="mono">{long_range}</text>
    <text x="670" y="198" fill="#8C8982" font-size="9.5" class="mono" letter-spacing="0.6">ALL-TIME PERSONAL BEST</text>
    <g clip-path="url(#rightZoneClip)">
      <rect x="504" y="72" width="130" height="142" fill="url(#glintSoft)" class="shine-zone-r"/>
    </g>

    <!-- ═══════════════  MIDDLE GLOSSY TELEMETRY RIBBON  ═══════════════ -->
    <line x1="48" y1="218" x2="932" y2="218" stroke="#222228" stroke-width="1"/>
    <rect x="48" y="224" width="884" height="32" rx="6" fill="url(#ribbonGloss)" stroke="#262630" stroke-width="1"/>
    <g clip-path="url(#ribbonClip)">
      <rect x="48" y="224" width="160" height="32" fill="url(#glintGrad)" class="shine-rib"/>
    </g>
    <line x1="56" y1="225" x2="924" y2="225" stroke="#FFFFFF" stroke-opacity="0.09" stroke-width="1"/>

    <text x="66"  y="244" fill="#6E6B65" font-size="9.5" class="mono">ALL-TIME CONTRIBS</text>
    <text x="192" y="244" fill="#EDE9E2" font-size="13" font-weight="700" class="mono">{stats['total_contribs']:,}</text>

    <line x1="262" y1="231" x2="262" y2="249" stroke="#262630" stroke-width="1"/>
    <text x="282" y="244" fill="#6E6B65" font-size="9.5" class="mono">ACTIVE DAYS</text>
    <text x="372" y="244" fill="#C8B69E" font-size="13" font-weight="700" class="mono">{stats['active_days']:,}</text>

    <line x1="436" y1="231" x2="436" y2="249" stroke="#262630" stroke-width="1"/>
    <text x="456" y="244" fill="#6E6B65" font-size="9.5" class="mono">BEST SINGLE DAY</text>
    <text x="568" y="244" fill="#D97757" font-size="13" font-weight="700" class="mono">{stats['best_day']:,}</text>

    <line x1="620" y1="231" x2="620" y2="249" stroke="#262630" stroke-width="1"/>
    <text x="640" y="244" fill="#6E6B65" font-size="9.5" class="mono">VS RECORD</text>
    <line x1="766" y1="240" x2="930" y2="240" stroke="#1E1E26" stroke-width="5" stroke-dasharray="10 4"/>
    {meter_lit}

    <!-- ═══════════════  BOTTOM: GLOSSY 30-DAY STREAK WAVEFORM  ═══════════════ -->
    <text x="48"  y="273" fill="#6E6B65" font-size="9.5" class="mono" letter-spacing="1.2">30-DAY STREAK WAVEFORM</text>
    <text x="932" y="273" fill="#8C8982" font-size="9.5" class="mono" text-anchor="end">T-30D  ·  PEAK {max_recent}/DAY  ·  TODAY</text>
    {''.join(bars_svg)}
    <line x1="48" y1="307" x2="932" y2="307" stroke="#262630" stroke-width="1"/>
  </g>
  <rect x="0.75" y="0.75" width="978.5" height="328.5" rx="11.5" fill="none" stroke="#282832" stroke-width="1.5"/>
</svg>"""


if __name__ == "__main__":
    token = os.environ["GITHUB_TOKEN"]
    os.makedirs("assests", exist_ok=True)
    days = fetch_all_contribution_days(token)
    stats = compute_streaks(days)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(build_svg(stats))
