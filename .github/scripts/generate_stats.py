import html
import json
import os
import urllib.request
from collections import defaultdict
from datetime import datetime

USERNAME = "Skit-025"
TOKEN = os.environ["GITHUB_TOKEN"]
OUT_PATH = "assests/profile-stats.svg"

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 6, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""


def fetch_github_data():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "Skit-025-Stats-Generator",
        },
    )
    with urllib.request.urlopen(req) as resp:
        payload = json.loads(resp.read().decode())
    if "errors" in payload:
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def build_svg(user):
    repos = user["repositories"]
    contrib = user["contributionsCollection"]
    cal = contrib["contributionCalendar"]

    total_repos = repos["totalCount"]
    total_stars = sum(r["stargazerCount"] for r in repos["nodes"])
    total_contribs = cal["totalContributions"]
    total_commits = contrib["totalCommitContributions"]
    total_prs = contrib["totalPullRequestContributions"]

    # Flatten days for 30d velocity, 12m cadence, and Mon-Sun rhythm
    all_days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    velocity_30d = sum(d["contributionCount"] for d in all_days[-30:])

    monthly = defaultdict(int)
    weekday_totals = [0] * 7
    for d in all_days:
        monthly[d["date"][:7]] += d["contributionCount"]
        wd = datetime.strptime(d["date"], "%Y-%m-%d").weekday()
        weekday_totals[wd] += d["contributionCount"]

    months = sorted(monthly.items())[-12:]
    max_m = max((v for _, v in months), default=1) or 1

    # 12-Month Bars + Trendline Points (baseline y=320, max_h=140)
    bars_svg = []
    pts = []
    for i, (ym, val) in enumerate(months):
        cx = 62 + i * 36
        h = max(4, int((val / max_m) * 140))
        y = 320 - h
        pts.append(f"{cx},{y}")
        is_last = i == len(months) - 1
        fill = "#D97757" if is_last else "#C8B69E"
        op = "1" if is_last else f"{0.32 + 0.42 * (val / max_m):.2f}"
        cls = ' class="peak-bar"' if is_last else ""
        lbl_fill = "#D97757" if is_last else "#6E6B65"
        bars_svg.append(
            f'<rect x="{cx - 10}" y="{y}" width="20" height="{h}" rx="2" fill="{fill}" fill-opacity="{op}"{cls}/>'
            f'<text x="{cx}" y="336" fill="{lbl_fill}" font-size="9.5" class="mono" text-anchor="middle">{ym[5:]}</text>'
        )

    pts_str = " ".join(pts)
    area_pts = f"{pts_str} {62 + (len(months)-1)*36},320 62,320" if pts else ""
    last_x, last_y = (pts[-1].split(",") if pts else ("458", "320"))

    # Weekly Rhythm (Mon-Sun)
    day_names = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
    max_wd = max(weekday_totals) or 1
    best_wd = day_names[weekday_totals.index(max_wd)]
    wd_svg = []
    for i, (dname, val) in enumerate(zip(day_names, weekday_totals)):
        x = 52 + i * 62
        is_best = val == max_wd
        fill = "#D97757" if is_best else "#C8B69E"
        op = "1" if is_best else f"{0.25 + 0.6 * (val / max_wd):.2f}"
        t_fill = "#D97757" if is_best else "#6E6B65"
        wd_svg.append(
            f'<rect x="{x}" y="394" width="44" height="6" rx="2" fill="{fill}" fill-opacity="{op}"/>'
            f'<text x="{x + 22}" y="416" fill="{t_fill}" font-size="9.5" class="mono" text-anchor="middle">{dname}</text>'
        )

    # Top 6 Languages (20-segment hardware meters, width=392: x=540..932)
    lang_bytes = defaultdict(int)
    for r in repos["nodes"]:
        for edge in r["languages"]["edges"]:
            lang_bytes[edge["node"]["name"]] += edge["size"]
    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:6]

    langs_svg = []
    for i, (name, sz) in enumerate(top_langs):
        pct = round((sz / total_bytes) * 100, 1)
        y_txt = 182 + i * 42
        y_bar = y_txt + 11
        segs = max(1, round((pct / 100) * 20))
        fill_w = segs * 20 - 6
        color = "#D97757" if i == 0 else ("#C8B69E" if i == 1 else ("#8C8982" if i < 4 else "#6E6B65"))
        langs_svg.append(
            f'<text x="540" y="{y_txt}" fill="#EDE9E2" font-size="11.5" class="mono">{html.escape(name)}</text>'
            f'<text x="932" y="{y_txt}" fill="{color}" font-size="11.5" class="mono" text-anchor="end">{pct}%</text>'
            f'<line x1="540" y1="{y_bar}" x2="932" y2="{y_bar}" stroke="#1C1C22" stroke-width="5.5" stroke-dasharray="14 6"/>'
            f'<line x1="540" y1="{y_bar}" x2="{540 + fill_w}" y2="{y_bar}" stroke="{color}" stroke-width="5.5" stroke-dasharray="14 6"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 450" width="100%" height="100%">
  <defs>
    <clipPath id="clip"><rect width="980" height="450" rx="12"/></clipPath>
    <linearGradient id="areaGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#D97757" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#D97757" stop-opacity="0.0"/>
    </linearGradient>
    <style>
      .serif {{ font-family: 'Georgia', 'Palatino Linotype', 'Book Antiqua', serif; }}
      .mono  {{ font-family: 'JetBrains Mono', 'SF Mono', Consolas, monospace; }}
      @keyframes pulseDot {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.25; }} }}
      @keyframes dashFlow {{ to {{ stroke-dashoffset: -36; }} }}
      @keyframes barGlow  {{ 0%, 100% {{ fill-opacity: 0.85; }} 50% {{ fill-opacity: 1; }} }}
      .dot       {{ animation: pulseDot 2.2s ease-in-out infinite; }}
      .trend-mov {{ stroke-dasharray: 6 6; animation: dashFlow 2.6s linear infinite; }}
      .peak-bar  {{ animation: barGlow 2.8s ease-in-out infinite; }}
    </style>
  </defs>
  <g clip-path="url(#clip)">
    <rect width="980" height="450" fill="#0D0D0F"/>
    <g stroke="#3F3F46" stroke-width="1">
      <line x1="18" y1="24" x2="28" y2="24"/><line x1="23" y1="19" x2="23" y2="29"/>
      <line x1="952" y1="24" x2="962" y2="24"/><line x1="957" y1="19" x2="957" y2="29"/>
      <line x1="18" y1="426" x2="28" y2="426"/><line x1="23" y1="421" x2="23" y2="431"/>
      <line x1="952" y1="426" x2="962" y2="426"/><line x1="957" y1="421" x2="957" y2="431"/>
    </g>

    <circle cx="48" cy="41" r="3.8" fill="#D97757" class="dot"/>
    <text x="60" y="46" fill="#EDE9E2" font-size="23" class="serif">GitHub Telemetry</text>
    <text x="932" y="45" fill="#6E6B65" font-size="10.5" class="mono" text-anchor="end">LIVE GRAPHQL  ·  {USERNAME.upper()}  ·  AUTO-SYNCED</text>
    <line x1="48" y1="62" x2="932" y2="62" stroke="#222226" stroke-width="1"/>

    <g class="mono">
      <text x="48"  y="86"  fill="#6E6B65" font-size="9.5">CONTRIBS (1Y)</text>
      <text x="48"  y="110" fill="#EDE9E2" font-size="21" font-weight="700">{total_contribs}</text>
      <text x="195" y="86"  fill="#6E6B65" font-size="9.5">COMMITS</text>
      <text x="195" y="110" fill="#D97757" font-size="21" font-weight="700">{total_commits}</text>
      <text x="330" y="86"  fill="#6E6B65" font-size="9.5">REPOS</text>
      <text x="330" y="110" fill="#EDE9E2" font-size="21" font-weight="700">{total_repos}</text>
      <text x="455" y="86"  fill="#6E6B65" font-size="9.5">STARS</text>
      <text x="455" y="110" fill="#C8B69E" font-size="21" font-weight="700">{total_stars}</text>
      <text x="580" y="86"  fill="#6E6B65" font-size="9.5">PULL REQ</text>
      <text x="580" y="110" fill="#EDE9E2" font-size="21" font-weight="700">{total_prs}</text>
      <text x="720" y="86"  fill="#6E6B65" font-size="9.5">30D VELOCITY</text>
      <text x="720" y="110" fill="#D97757" font-size="21" font-weight="700">+{velocity_30d}</text>
    </g>
    <line x1="48" y1="128" x2="932" y2="128" stroke="#222226" stroke-width="1"/>

    <text x="48" y="152" fill="#6E6B65" font-size="10" class="mono" letter-spacing="1.2">12-MONTH CONTRIBUTION CADENCE</text>
    <text x="470" y="152" fill="#C8B69E" font-size="10" class="mono" text-anchor="end">PEAK: {max_m}</text>
    <line x1="48" y1="185" x2="470" y2="185" stroke="#18181D" stroke-width="1" stroke-dasharray="3 4"/>
    <line x1="48" y1="230" x2="470" y2="230" stroke="#18181D" stroke-width="1" stroke-dasharray="3 4"/>
    <line x1="48" y1="275" x2="470" y2="275" stroke="#18181D" stroke-width="1" stroke-dasharray="3 4"/>
    <line x1="48" y1="320" x2="470" y2="320" stroke="#27272E" stroke-width="1"/>

    <polygon points="{area_pts}" fill="url(#areaGrad)"/>
    {''.join(bars_svg)}
    <polyline points="{pts_str}" fill="none" stroke="#EDE9E2" stroke-width="1.4" stroke-opacity="0.65" class="trend-mov"/>
    <circle cx="{last_x}" cy="{last_y}" r="3.5" fill="#D97757" stroke="#EDE9E2" stroke-width="1.2" class="dot"/>

    <line x1="48" y1="354" x2="470" y2="354" stroke="#222226" stroke-width="1"/>
    <text x="48" y="374" fill="#6E6B65" font-size="10" class="mono" letter-spacing="1.2">WEEKLY RHYTHM</text>
    <text x="470" y="374" fill="#D97757" font-size="10" class="mono" text-anchor="end">MOST ACTIVE: {best_wd}</text>
    {''.join(wd_svg)}

    <line x1="505" y1="146" x2="505" y2="422" stroke="#222226" stroke-width="1"/>

    <text x="540" y="152" fill="#6E6B65" font-size="10" class="mono" letter-spacing="1.2">LANGUAGE DISTRIBUTION (BY BYTES)</text>
    <text x="932" y="152" fill="#8C8982" font-size="10" class="mono" text-anchor="end">TOP 6</text>
    {''.join(langs_svg)}
  </g>
  <rect x="0.75" y="0.75" width="978.5" height="448.5" rx="11.5" fill="none" stroke="#222226" stroke-width="1.5"/>
</svg>"""


if __name__ == "__main__":
    os.makedirs("assests", exist_ok=True)
    data = fetch_github_data()
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(build_svg(data))