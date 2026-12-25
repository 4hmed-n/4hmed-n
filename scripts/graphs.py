"""Render both profile charts from one public GitHub calendar."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import json
import math
import subprocess
import sys

QUERY = """
query($start: DateTime!, $end: DateTime!) {
  user(login:"4hmed-n") {
    contributionsCollection(from:$start,to:$end) {
      totalCommitContributions totalPullRequestReviewContributions
      totalIssueContributions totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch(start, now):
    variables = {"start": f"{start}T00:00:00Z", "end": now.isoformat()}
    raw = subprocess.check_output(["gh", "api", "graphql", "--input", "-"],
                                  input=json.dumps(dict(query=QUERY, variables=variables)).encode())
    return json.loads(raw)["data"]["user"]["contributionsCollection"]


def svg(width, height, title, content):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">
<title>{title}</title>
<g font-family="system-ui,sans-serif">
{chr(10).join(content)}
</g></svg>
"""


def skyline(calendar, start, end):
    days = [(date.fromisoformat(d["date"]), d["contributionCount"])
            for w in calendar["weeks"] for d in w["contributionDays"]]
    if ([d for d, n in days] != [start + timedelta(days=i) for i in range(365)]
            or sum(n for d, n in days) != calendar["totalContributions"]):
        raise ValueError("Incomplete contribution calendar")
    colors = ["#212d37", "#0e4429", "#006d32", "#26a641", "#39d353"]
    total = f'{calendar["totalContributions"]:,} contributions'
    span = f"{start:%d %b %Y} – {end:%d %b %Y}"
    parts = ['<rect width="900" height="306" rx="14" fill="#0d1117"/>',
             f'<text x="28" y="36" fill="#e6edf3" font-size="20" font-weight="600">{total}</text>',
             f'<text x="872" y="36" text-anchor="end" fill="#adbac7" font-size="16">{span}</text>']
    peak = max(1, max(n for d, n in days))
    first = start - timedelta(days=(start.weekday() + 1) % 7)
    labels = []
    for day, n in days:
        week, weekday = divmod((day - first).days, 7)
        x = 113 + 14 * week - 10 * weekday
        y = 121 + 1.5 * week + 9 * weekday
        scale = math.sqrt(n / peak)
        h = 3 + round(64 * scale)
        color = colors[math.ceil(scale * 4)]
        parts.append(f'<g transform="translate({x} {y-h})" fill="{color}">'
                     f'<title>{day} · {n}</title>'
                     f'<path d="M0 0l13 1.4 -9 8 -13 -1.4Z M-9 8l13 1.4 9 -8v{h}l-9 8 -13 -1.4Z"/>'
                     f'<path d="M-9 8l13 1.4v{h}l-13 -1.4Z" fill="#000" opacity=".32"/>'
                     f'<path d="M4 9.4l9 -8v{h}l-9 8Z" fill="#000" opacity=".16"/></g>')
        if day.day == 1:
            labels.append(f'<text x="{x + 10*weekday - 63}" y="{202 + week*1.5}" fill="#adbac7" font-size="14">{day:%b}</text>')
    parts.extend(labels)
    return svg(900, 306, total + " · " + span, parts)


def breakdown(data, dark):
    counts = [data[f"total{k}Contributions"] for k in ("Commit", "PullRequestReview", "Issue", "PullRequest")]
    labels = ["Commits", "Code reviews", "Issues", "Pull requests"]
    ink, green, track = ("#e6edf3", "#3FB950", "#30363d") if dark else ("#1f2328", "#1A7F37", "#d8dee4")
    # Allocate hundredths of a percent by largest remainder so displayed shares sum to 100.
    total = sum(counts)
    shares = [n * 10000 // (total or 1) for n in counts]
    if total:
        order = sorted(range(4), key=lambda i: counts[i] * 10000 % total, reverse=True)
        for i in order[:10000 - sum(shares)]:
            shares[i] += 1
    parts, title = [], []
    positions = [(163, 121), (330, 18), (497, 121), (330, 237)]
    for i, (label, n, share) in enumerate(zip(labels, counts, shares)):
        value = f"{n:,} · {share/100:.2f}%"
        title.append(f"{label} {value}")
        x, y = positions[i]
        parts.append(f'<g transform="translate(330 130) rotate({90*i})" stroke-width="9" stroke-linecap="round">'
                     f'<path d="M0 0H-70" stroke="{track}"/></g>')
        parts.append(f'<text x="{x}" y="{y}" text-anchor="middle" fill="{ink}" font-size="17">'
                     f'{label}<tspan x="{x}" dy="22" font-weight="600" fill="{green}">{value}</tspan></text>')
    for i, share in enumerate(shares):
        parts.append(f'<g transform="translate(330 130) rotate({90*i})" fill="{green}">'
                     f'<rect x="{-70*share/10000:.3f}" y="-4.5" width="{70*share/10000:.3f}" height="9"/>'
                     f'<circle cx="{-70*share/10000:.3f}" r="4.5"/></g>')
    return svg(660, 266, ", ".join(title), parts)


if __name__ == "__main__":
    now = datetime.now(timezone.utc)
    start = now.date() - timedelta(days=364)
    data = fetch(start, now)
    output = Path(sys.argv[1])
    files = {"profile-night-green.svg": skyline(data["contributionCalendar"], start, now.date()),
             "activity-dark.svg": breakdown(data, True), "activity-light.svg": breakdown(data, False)}
    for name, content in files.items():
        (output / name).write_text(content, encoding="utf-8")
