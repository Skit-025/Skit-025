import html
import json
import os
import urllib.request
from collections import defaultdict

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
      totalIssueContributions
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
    total_prs = contrib["totalPullRequestContributions"]

    # Aggregate top 5 languages
    lang_bytes = defaultdict(int)
    for r in repos["nodes"]:
        for edge in r["languages"]["edges"]:
            lang_bytes[edge["node"]["name"]] += edge["size"]
    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:5]

    # Aggregate last 8 months of contributions
    monthly = defaultdict(int)
    for w in cal["weeks"]:
        for d in w["contributionDays"]:
            monthly[d["date"][:7]] += d["contributionCount"]
    months = sorted(monthly.items())[-8:]
    max_m = max((v for _, v in months), default=1) or 1

    # Build monthly bar SVG elements (x=48..450, baseline y=275, max_h=95)
    bars_svg = []
    bar_w = 34
    gap = 18
    for i, (ym, val) in enumerate(months):
        x = 48 + i * (bar_w + gap)
        h = max(4, int((val / max_m) * 92))
        y = 272 - h
        color = "#D97757" if i == len(months) - 1 else "#C8B69E"
        opacity = "1" if i == len(months) - 1 else "0.55"
        label = ym[5:]  # MM
        bars_svg.append(
            f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" rx="3" fill="{color}" fill-opacity="{opacity}"/>'
            f'<text x="{x + bar_w/2}" y="290" fill="#6E6B65" font-size="10" class="mono" text-anchor="middle">{label}</text>'
            f'<text x="{x + bar_w/2}" y="{y - 6}" fill="#8C8982" font-size="9.5" class="mono" text-anchor="middle">{val}</text>'
        )

    # Build top language segmented bars (x=540..930)
    langs_svg = []
    for i, (name, sz) in enumerate(top_langs):
        pct = round((sz / total_bytes) * 100, 1)
        y_txt = 128 + i * 38
        y_bar = y_txt + 10
        fill_w = max(8, int((pct / 100) * 380))
        color = "#D97757" if i == 0 else ("#C8B69E" if i == 1 else "#8C8982")
        langs_svg.append(
            f'<text x="540" y="{y_txt}" fill="#EDE9E2" font-size="11.5" class="mono">{html.escape(name)}</text>'
            f'<text x="920" y="{y_txt}" fill="{color}" font-size="11.5" class="mono" text-anchor="end">{pct}%</text>'
            f'<line x1="540" y1="{y_bar}" x2="920" y2="{y_bar}" stroke="#1C1C22" stroke-width="5" stroke-dasharray="13 5"/>'
            f'<line x1="540" y1="{y_bar}" x2="{540 + fill_w}" y2="{y_bar}" stroke="{color}" stroke-width="5" stroke-dasharray="13 5"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 330" width="100%" height="100%">
  <defs>
    <clipPath id="clip"><rect width="980" height="330" rx="12"/></clipPath>
    <style>
      .serif {{ font-family: 'Georgia', 'Palatino Linotype', 'Book Antiqua', serif; }}
      .mono  {{ font-family: 'JetBrains Mono', 'SF Mono', Consolas, monospace; }}
    </style>
  </defs>
  <g clip-path="url(#clip)">
    <rect width="980" height="330" fill="#0D0D0F"/>

    <!-- Crosshairs -->
    <g stroke="#3F3F46" stroke-width="1">
      <line x1="18" y1="24" x2="28" y2="24"/><line x1="23" y1="19" x2="23" y2="29"/>
      <line x1="952" y1="24" x2="962" y2="24"/><line x1="957" y1="19" x2="957" y2="29"/>
      <line x1="18" y1="306" x2="28" y2="306"/><line x1="23" y1="301" x2="23" y2="311"/>
      <line x1="952" y1="306" x2="962" y2="306"/><line x1="957" y1="301" x2="957" y2="311"/>
    </g>

    <!-- Header -->
    <text x="48" y="48" fill="#EDE9E2" font-size="24" class="serif">GitHub Telemetry</text>
    <text x="455" y="48" fill="#D97757" font-size="11" class="mono" text-anchor="end">LIVE · {USERNAME.upper()}</text>
    <line x1="48" y1="64" x2="455" y2="64" stroke="#222226" stroke-width="1"/>

    <!-- 4 Key Metrics -->
    <g class="mono">
      <text x="48"  y="92" fill="#6E6B65" font-size="10">CONTRIBS (1Y)</text>
      <text x="48"  y="114" fill="#EDE9E2" font-size="20" font-weight="700">{total_contribs}</text>

      <text x="165" y="92" fill="#6E6B65" font-size="10">REPOS</text>
      <text x="165" y="114" fill="#EDE9E2" font-size="20" font-weight="700">{total_repos}</text>

      <text x="265" y="92" fill="#6E6B65" font-size="10">STARS</text>
      <text x="265" y="114" fill="#D97757" font-size="20" font-weight="700">{total_stars}</text>

      <text x="360" y="92" fill="#6E6B65" font-size="10">PULL REQ</text>
      <text x="360" y="114" fill="#C8B69E" font-size="20" font-weight="700">{total_prs}</text>
    </g>

    <!-- 8-Month Activity Bars -->
    <text x="48" y="152" fill="#6E6B65" font-size="10" class="mono" letter-spacing="1.2">MONTHLY CONTRIBUTIONS (LAST 8M)</text>
    <line x1="48" y1="272" x2="455" y2="272" stroke="#222226" stroke-width="1"/>
    {''.join(bars_svg)}

    <!-- Vertical Divider -->
    <line x1="495" y1="36" x2="495" y2="294" stroke="#222226" stroke-width="1"/>

    <!-- Right: Top Languages -->
    <text x="540" y="48" fill="#EDE9E2" font-size="24" class="serif">Language Distribution</text>
    <text x="920" y="48" fill="#6E6B65" font-size="10.5" class="mono" text-anchor="end">BY REPO BYTES</text>
    <line x1="540" y1="64" x2="920" y2="64" stroke="#222226" stroke-width="1"/>
    {''.join(langs_svg)}
  </g>
  <rect x="0.75" y="0.75" width="978.5" height="328.5" rx="11.5" fill="none" stroke="#222226" stroke-width="1.5"/>
</svg>"""


if __name__ == "__main__":
    os.makedirs("assests", exist_ok=True)
    data = fetch_github_data()
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(build_svg(data))