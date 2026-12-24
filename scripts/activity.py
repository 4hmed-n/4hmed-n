"""Build the text-only activity report from GitHub's contribution records."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import subprocess
import sys


def month_start(day, delta):
    year, month = divmod(day.year * 12 + day.month - 1 + delta, 12)
    return day.replace(year=year, month=month + 1, day=1)


def fetch(end):
    months = [month_start(end, i) for i in range(-11, 1)]
    # Count commit contributions separately from the wider contribution calendar.
    fields = []
    for i, start in enumerate(months):
        stop = min(month_start(start, 1) - timedelta(days=1), end)
        fields.append(f'm{i}: contributionsCollection(from:"{start}T00:00:00Z",'
                      f'to:"{stop}T23:59:59Z") {{ totalCommitContributions }}')
    query = """
    query {
      user(login:"4hmed-n") {
        period: contributionsCollection(from:"STARTT00:00:00Z",to:"ENDT23:59:59Z") {
          totalCommitContributions totalPullRequestContributions
          totalRepositoryContributions totalIssueContributions
          totalPullRequestReviewContributions
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
        repositories(privacy:PUBLIC,ownerAffiliations:OWNER,first:100,isFork:false) {
          totalCount
          nodes { primaryLanguage { name } }
        }
        MONTHS
      }
    }""".replace("START", str(months[0])).replace("END", str(end)).replace("MONTHS", "\n".join(fields))
    result = subprocess.check_output(["gh", "api", "graphql", "--input", "-"],
                                     input=json.dumps({"query": query}).encode())
    return months, json.loads(result)["data"]["user"]


def bar(n, peak, width=14):
    if not n:
        return ""
    units = max(1, round(8 * width * n / peak))
    return "█" * (units // 8) + " ▏▎▍▌▋▊▉"[units % 8].strip()


def report(end, months, user):
    period = user["period"]
    calendar = period["contributionCalendar"]
    start = months[0]
    days = [(d["date"], d["contributionCount"]) for w in calendar["weeks"]
            for d in w["contributionDays"] if str(start) <= d["date"] <= str(end)]
    expected = [str(start + timedelta(days=i)) for i in range((end - start).days + 1)]
    if [d for d, _ in days] != expected or sum(n for _, n in days) != calendar["totalContributions"]:
        raise ValueError("Incomplete contribution calendar")
    counts = Counter()
    active = streak = longest = 0
    for day, n in days:
        counts[day[:7]] += n
        active += bool(n)
        streak = streak + 1 if n else 0
        longest = max(longest, streak)
    commits = [user[f"m{i}"]["totalCommitContributions"] for i in range(12)]
    if sum(commits) != period["totalCommitContributions"]:
        raise ValueError("Monthly commit totals disagree with GitHub")
    span = f"{start:%d %b %Y} – {end:%d %b %Y}"
    totals = [counts[str(m)[:7]] for m in months]
    def chart(series):
        return "\n".join(f"{month:%b}  {n:>4}  {bar(n, max(series), 16)}".rstrip()
                         for month, n in zip(months, series))
    summary = (f"**{sum(totals):,} contributions** · **{sum(commits):,} commits** · "
               f"**{period['totalPullRequestContributions']:,} pull requests**")
    detail = f"""# GitHub activity

[Ahmed](https://github.com/4hmed-n) · {span} · UTC

{summary}

**{active} active days** · Longest streak of {longest} days · {period['totalRepositoryContributions']} repositories created

## Contributions by month

```text
{chart(totals)}
```

## Commits by month

```text
{chart(commits)}
```

GitHub counts commits as one kind of contribution. The last month runs through {end:%d %B}.

## Public repositories by primary language

"""
    repos = user["repositories"]
    if len(repos["nodes"]) != repos["totalCount"]:
        raise ValueError("Incomplete repository list")
    langs = Counter((r["primaryLanguage"] or {}).get("name", "Unclassified") for r in repos["nodes"])
    for lang, count in sorted(langs.items(), key=lambda item: (-item[1], item[0])):
        detail += f"- **{lang}** · {count}\n"
    detail += "\nCounts exclude forks. The report refreshes every Monday.\n"
    return detail


if __name__ == "__main__":
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    text = report(yesterday, *fetch(yesterday))
    (Path(sys.argv[1]) / "README.md").write_text(text, encoding="utf-8")
