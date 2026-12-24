"""Render 52 weeks of GitHub contributions. Needs Python 3 and authenticated gh."""
from datetime import date, timedelta
import json
import math
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET

QUERY = """
query($who:String!) {
  user(login:$who) {
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def calendar():
    response = subprocess.check_output([
        "gh", "api", "graphql", "-f", "query=" + QUERY, "-f", "who=4hmed-n"
    ])
    collection = json.loads(response)["data"]["user"]["contributionsCollection"]
    days = [(date.fromisoformat(d["date"]), d["contributionCount"])
            for w in collection["contributionCalendar"]["weeks"]
            for d in w["contributionDays"]][-364:]
    if len(days) != 364 or any(day != days[0][0] + timedelta(days=i)
                               or not isinstance(n, int) or n < 0
                               for i, (day, n) in enumerate(days)):
        raise ValueError("Incomplete or invalid contribution calendar")
    return days


def draw(days, dark):
    bg, line, ink, text, pad, tones = (
        ("#0b1525", "#28465f", "#e8f3ff", "#afc6dc", "#345573",
         ["#588ec9", "#77bfff", "#49cabe", "#80f9d9"])
        if dark else
        ("#f7fbff", "#c5daea", "#132f48", "#446279", "#bdd4e5",
         ["#609eda", "#307bc3", "#009b93", "#006859"])
    )
    total = sum(n for _, n in days)
    span = f"{days[0][0]:%d %b %Y} - {days[-1][0]:%d %b %Y}"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="160" '
        'viewBox="0 0 1000 160" role="img">',
        f'<title>{total:,} contributions from {span}. One column per week.</title>',
        f'<rect x="1" y="1" width="998" height="158" rx="19" stroke="{line}" fill="{bg}"/>',
        '<g font-family="Segoe UI, Arial, sans-serif">',
        f'<text x="32" y="66" font-size="48" font-weight="700" fill="{ink}">{total:,}</text>',
        f'<text x="34" y="98" font-size="24" fill="{ink}">contributions</text>',
        f'<text x="34" y="130" font-size="20" fill="{text}">{days[0][0]:%b %Y} – {days[-1][0]:%b %Y}</text></g>',
    ]
    # Route the seven weekday traces from the left pads to a 52-column board.
    for row in range(7):
        y = 35 + 15 * row
        start = 80 + 8 * (row - 3)
        x = 260 + 9 * (3 - abs(row - 3))
        svg.append(f'<path d="M{x} {start}h14L317 {y}H973" stroke="{line}" '
                   'stroke-width="1.6" fill="none"/>')
        svg.append(f'<circle cx="{x}" cy="{start}" r="3" fill="{tones[1]}"/>')
    for i, (day, n) in enumerate(days):
        x, y = 328 + (i // 7) * 12.5, 35 + (i % 7) * 15
        color = tones[min(3, int(math.log2(n)))] if n else pad
        r = 4.9 if n else 2.3
        svg.append(f'<circle cx="{x:g}" cy="{y}" r="{r}" fill="{color}">'
                   f'<title>{day} · {n}</title></circle>')
    svg.append("</svg>")
    result = "\n".join(svg) + "\n"
    ET.fromstring(result)
    return result


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    days = calendar()
    for theme in ("light", "dark"):
        (out / f"activity-{theme}.svg").write_text(draw(days, theme == "dark"), encoding="utf-8")
    print("Rendered", len(days), "days through", days[-1][0])
