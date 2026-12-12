"""Rate QA for a locked narration timeline. Standard library, Python 3.9+."""
import argparse
from array import array
from bisect import bisect_left
import hashlib
import json
import math
import operator
from pathlib import Path
import re
import sys
import wave


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def silence(path):
    """Count 10 ms bins below -42 dBFS for >=180 ms, first channel."""
    low = []
    with wave.open(str(path), "rb") as w:
        need((w.getframerate(), w.getsampwidth(), w.getnchannels()) == (48000, 2, 2),
             "expected 48 kHz stereo PCM16")
        n = w.getnframes()
        threshold = 480 * (32768 * 10 ** (-42 / 20)) ** 2
        while True:
            buf = w.readframes(48000)
            if not buf:
                break
            samples = array("h", buf)
            if sys.byteorder != "little":
                samples.byteswap()
            samples = samples[::2]
            for i in range(0, len(samples) - 479, 480):
                v = samples[i:i+480]
                low.append(sum(map(operator.mul, v, v)) < threshold)
    need(len(low) == n // 480, "truncated WAV")
    prefix = [0]
    run = 0
    for i, quiet in enumerate(low + [False]):
        if not quiet:
            if 0 < run < 18:
                low[i-run:i] = [False] * run
            run = 0
        else:
            run += 1
    for quiet in low:
        prefix.append(prefix[-1] + int(quiet))
    return n, prefix


def measure(rows, plan, length, pauses):
    parts = plan["pieces"]
    need(parts and rows, "missing segments/sentences")
    prev = 0
    for p in parts:
        a, b = p["start_s"], p["end_s"]
        need(p["source"] and 0 <= prev <= a < b <= length + .002, "invalid source range")
        prev = b
    mids, units = [], []
    end = 0
    for s in rows:
        a, b = s["start_s"], s["end_s"]
        need(end <= a < b <= length + .002, "invalid speech range")
        end = b
        mid = (a+b)/2
        need(any(p["start_s"] <= mid < p["end_s"] for p in parts),
             "no source for " + s["id"])
        count = len(re.findall(r"[\u3400-\u9fff]|[a-zA-Z]+|\d+", s["text"]))
        count = plan.get("unit_overrides", {}).get(s["id"], count)
        need(isinstance(count, int) and count > 0, "check units for " + s["id"])
        mids.append(mid)
        units.append(count)

    def window(a, b, minimum=0):
        i, j = bisect_left(mids, a), bisect_left(mids, b)
        if i >= j:
            return None
        x, y = rows[i]["start_s"], rows[j-1]["end_s"]
        if y - x < minimum:
            return None
        def at(t):
            return pauses[min(round(t*100), len(pauses)-1)]
        silent = (at(y)-at(x))/100
        num = sum(units[i:j])
        need(y - x > silent, "silent speech window")
        return dict(start=x, end=y, first=rows[i]["id"], last=rows[j-1]["id"],
                    units=num, rate=round(num/(y-x), 4),
                    active=round(num/(y-x-silent), 4), pause_pct=round(100*silent/(y-x), 2))

    a, b = plan["reference_s"]
    need(0 <= a < b <= length + .002, "bad reference")
    ref = window(a, b, min(20, length*.5))
    need(ref, "insufficient reference speech")
    flags, scans, joins = [], [], []

    def compare(label, left, right, limit):
        delta = {k: round(100*(right[k]/left[k]-1), 2) for k in ("rate", "active")}
        if max(abs(x) for x in delta.values()) >= limit:
            flags.append(dict(id=label, left=left, right=right, delta_pct=delta))

    for t in range(0, math.ceil(length), 5):
        segment = window(t, t+30, 18)
        if segment:
            scans.append(segment)
            compare(f"window-{t}", ref, segment, 10)
        if t and t % 10 == 0:
            left, right = window(t-25, t, 14), window(t, t+25, 14)
            if left and right:
                compare(f"jump-{t}", left, right, 12)
    for i, p in enumerate(parts):
        a, b = p["start_s"], p["end_s"]
        piece = window(a, b, 12)
        if piece:
            compare(f"piece-{i+1}", ref, piece, 10)
        if i:
            left, right = window(a-25, a, 10), window(a, a+25, 10)
            joins.append(dict(at=a, source=p["source"], left=left, right=right))
            if left and right:
                compare(f"join-{i+1}", left, right, 12)
    return dict(reference=ref, windows=scans, joins=joins, alerts=flags)


def run(root, timeline, plan_file, output, review=None):
    d = json.loads(timeline.read_bytes())
    plan = json.loads(plan_file.read_bytes())
    audio = root / d["audio_file"]
    h = digest(audio)
    need(h == d["audio_sha256"] == plan["audio_sha256"], "stale WAV or source map")
    n, pauses = silence(audio)
    need(n == d["samples_per_channel"], "sample count mismatch")
    report = measure(d["sentences"], plan, n/48000, pauses)
    report.update(audio_sha256=h, timeline_sha256=digest(timeline), plan_sha256=digest(plan_file))
    key = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
    report["review_key"] = key
    checks = {v["id"] for v in report["alerts"]}
    if review:
        r = json.loads(review.read_bytes())
        need(r["review_key"] == key, "stale listening record")
        need(r["all_joins_listened"] is True and r["full_track_listened"] is True,
             "listen to joins and full master")
        need(isinstance(r["notes"], str) and r["notes"].strip(), "missing listening notes")
        for label in checks:
            reason = r["intentional"].get(label)
            need(isinstance(reason, str) and reason.strip(), "unresolved " + label)
        report["review_sha256"] = digest(review)
    report["status"] = "PASS" if review else "REVIEW"
    need(output.suffix.lower() == ".json" and all(output.resolve() != p.resolve()
         for p in (audio, timeline, plan_file, review, root / d["source_file"],
                   root/"qa/timings.json") if p), "unsafe report path")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+"\n").encode())
    print(report["status"], "alerts", len(checks), "joins", len(report["joins"]), output)
    return 0 if review else 2


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--timeline", required=True, type=Path)
    ap.add_argument("--plan", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--review", type=Path)
    args = ap.parse_args()
    try:
        sys.exit(run(args.episode, args.timeline, args.plan, args.out, args.review))
    except (OSError, ValueError, TypeError, KeyError, IndexError, wave.Error, EOFError) as e:
        sys.exit("FAIL " + str(e))
