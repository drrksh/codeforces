#!/usr/bin/env python3
"""Pull Codeforces stats for a handle and rewrite the stats block in README.md.

Stdlib only, so the GitHub Action needs no installs.
Usage: python scripts/update_stats.py [handle]
If the API is unreachable, the README is left untouched and the script exits 0,
so a Codeforces outage never breaks the workflow or wipes your stats.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone, timedelta

HANDLE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CF_HANDLE", "drrksh")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
START, END = "<!-- CF-STATS:START -->", "<!-- CF-STATS:END -->"
IST = timezone(timedelta(hours=5, minutes=30))

RANK_COLOURS = {
    "unrated": "808080",
    "newbie": "808080",
    "pupil": "008000",
    "specialist": "03A89E",
    "expert": "0000FF",
    "candidate master": "AA00AA",
    "master": "FF8C00",
    "international master": "FF8C00",
    "grandmaster": "FF0000",
    "international grandmaster": "FF0000",
    "legendary grandmaster": "AA0000",
}


def api(method, **params):
    url = f"https://codeforces.com/api/{method}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": f"cf-progress-log/{HANDLE}"})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.load(r)
            if data.get("status") == "OK":
                return data["result"]
            last = data.get("comment")
        except Exception as e:  # network error, Cloudflare page, bad JSON
            last = e
        time.sleep(2 + 3 * attempt)  # Codeforces allows ~1 call / 2s
    raise RuntimeError(f"{method} failed: {last}")


def problem_url(p):
    cid = p["contestId"]
    kind = "gym" if cid >= 100000 else "contest"
    return f"https://codeforces.com/{kind}/{cid}/problem/{p['index']}"


def solution_path(p):
    for ext in ("py", "cpp", "c"):
        rel = f"problems/{p['contestId']}/{p['index']}.{ext}"
        if os.path.exists(os.path.join(ROOT, rel)):
            return rel
    return None


def build_block(info, history, subs):
    rank = info.get("rank", "unrated")
    rating = info.get("rating")
    max_rating = info.get("maxRating")
    colour = RANK_COLOURS.get(rank, "808080")
    label = f"{rank} {rating}" if rating else "unrated"
    badge = (
        f"[![Codeforces](https://img.shields.io/badge/Codeforces-"
        f"{urllib.parse.quote(label)}-{colour}?style=flat-square)]"
        f"(https://codeforces.com/profile/{HANDLE})"
    )

    # first accepted submission per problem
    solved = {}
    for s in sorted(subs, key=lambda s: s["creationTimeSeconds"]):
        p = s["problem"]
        if s.get("verdict") != "OK" or "contestId" not in p:
            continue
        key = (p["contestId"], p["index"])
        solved.setdefault(key, {"problem": p, "time": s["creationTimeSeconds"]})

    now = time.time()
    last30 = sum(1 for v in solved.values() if now - v["time"] <= 30 * 86400)
    attempted = {(s["problem"].get("contestId"), s["problem"]["index"]) for s in subs}
    written_up = sum(1 for v in solved.values() if solution_path(v["problem"]))

    out = [badge, ""]
    out.append("| Rating | Max | Rated contests | Solved | Last 30 days | Written up |")
    out.append("|---|---|---|---|---|---|")
    out.append(
        f"| {rating or '—'} | {max_rating or '—'} | {len(history)} | "
        f"{len(solved)} of {len(attempted)} tried | {last30} | {written_up} |"
    )

    # solved by difficulty
    buckets = Counter(v["problem"].get("rating") for v in solved.values())
    rated = sorted(k for k in buckets if k)
    if rated or buckets.get(None):
        out += ["", "**By difficulty**", ""]
        cols = [str(k) for k in rated] + (["unrated"] if buckets.get(None) else [])
        vals = [str(buckets[k]) for k in rated] + ([str(buckets[None])] if buckets.get(None) else [])
        out.append("| " + " | ".join(cols) + " |")
        out.append("|" + "---|" * len(cols))
        out.append("| " + " | ".join(vals) + " |")

    # topics
    tags = Counter(t for v in solved.values() for t in v["problem"].get("tags", []))
    if tags:
        out += ["", "**Top topics:** " + ", ".join(f"{t} ({n})" for t, n in tags.most_common(8))]

    # recent contests
    if history:
        out += ["", "**Recent contests**", "", "| Date | Contest | Rank | Δ | Rating |", "|---|---|---|---|---|"]
        for c in reversed(history[-5:]):
            d = datetime.fromtimestamp(c["ratingUpdateTimeSeconds"], IST).strftime("%d %b %Y")
            delta = c["newRating"] - c["oldRating"]
            link = f"[{c['contestName']}](https://codeforces.com/contest/{c['contestId']})"
            out.append(f"| {d} | {link} | {c['rank']} | {delta:+d} | {c['newRating']} |")

    # recent solves
    if solved:
        out += ["", "**Recent solves**", "", "| Date | Problem | Difficulty | Notes |", "|---|---|---|---|"]
        recent = sorted(solved.values(), key=lambda v: v["time"], reverse=True)[:10]
        for v in recent:
            p = v["problem"]
            d = datetime.fromtimestamp(v["time"], IST).strftime("%d %b %Y")
            name = f"[{p['contestId']}{p['index']} · {p['name']}]({problem_url(p)})"
            sol = solution_path(p)
            notes = f"[solution]({sol})" if sol else "—"
            out.append(f"| {d} | {name} | {p.get('rating', '—')} | {notes} |")

    stamp = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")
    out += ["", f"<sub>Updated automatically from the Codeforces API · {stamp}</sub>"]
    return "\n".join(out)


def main():
    try:
        info = api("user.info", handles=HANDLE)[0]
        time.sleep(2)
        history = api("user.rating", handle=HANDLE)
        time.sleep(2)
        subs = api("user.status", handle=HANDLE)
    except RuntimeError as e:
        print(f"Codeforces API unavailable, README left as is: {e}")
        return

    with open(README, encoding="utf-8") as f:
        text = f.read()
    if START not in text or END not in text:
        sys.exit("README.md is missing the CF-STATS markers")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    new = f"{head}{START}\n{build_block(info, history, subs)}\n{END}{tail}"

    # ignore the timestamp line when deciding whether anything changed
    strip = lambda t: "\n".join(l for l in t.splitlines() if not l.startswith("<sub>Updated"))
    if strip(new) == strip(text):
        print("No change in stats.")
        return
    with open(README, "w", encoding="utf-8") as f:
        f.write(new)
    print("README updated.")


if __name__ == "__main__":
    main()
