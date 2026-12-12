"""Read-only checks for createUE timing files. Python 3.9+."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import sys
import wave


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def millis(stamp):
    m = re.fullmatch(r"(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})", stamp)
    require(m, "Invalid SRT clock " + stamp)
    h, minute, s, ms = map(int, m.groups())
    return ((h * 60 + minute) * 60 + s) * 1000 + ms


def check_srt(text, cues, n):
    blocks = re.split(r"\n[ \t]*\n", text.strip())
    require(len(blocks) == len(cues) > 0, "SRT count")
    end = 0
    for i, (block, c) in enumerate(zip(blocks, cues), 1):
        key = f"cue {i} "
        lines = block.splitlines()
        require(len(lines) == 3, key + "must be one line")
        num, clock, line = lines
        require(num == str(i) and c["cue_id"] == i, key + "number")
        start, stop = map(millis, clock.split(" --> "))
        require(end <= start < stop <= round(n / 48), key + "bounds/overlap")
        require(round(start * .06) < round(stop * .06), key + "no visible frame")
        require(line.strip() and line == c["text"] and "\u6559" not in line, key + "text")
        for k, t in (("start_s", start), ("end_s", stop)):
            require(abs(c[k] * 1000 - t) <= .50001, key + k)
        require(0 <= c["speech_start_s"] < c["speech_end_s"] <= n / 48000 + .0005,
                key + "speech bounds")
        require(c["speech_end_s"] > start / 1000 and c["speech_start_s"] < stop / 1000,
                key + "no speech intersection")
        end = stop


def check_sentences(d):
    cues, sentences = d["subtitles"], d["sentences"]
    require(len(cues) == d["subtitle_count"], "subtitle_count")
    require(len(sentences) == d["sentence_count"] > 0, "sentence_count")
    edge = 0
    ids = []
    seen = set()
    owner = {c["cue_id"]: c["sentence_id"] for c in cues}
    for s in sentences:
        key = s["id"]
        require(key not in seen, key + " duplicated")
        seen.add(key)
        require(edge == s["cut_start_f"] <= s["start_f"] < s["end_f"] <= s["cut_end_f"],
                key + " cut gap or speech outside cut")
        for prefix in ("", "cut_"):
            for t in ("start", "end"):
                k = prefix + t
                require(abs(s[k + "_s"] * 60 - s[k + "_f"]) <= .5001, key + " " + k)
        require(s["srt_ids"] and all(owner[j] == key for j in s["srt_ids"]), key + " SRT map")
        ids.extend(s["srt_ids"])
        edge = s["cut_end_f"]
    require(ids == list(range(1, len(cues) + 1)), "subtitle coverage")
    require(edge == d["total_frames"], "last sentence cut")


def check_shots(q, d, stage):
    for k in ("fps", "total_frames", "sentence_count", "subtitle_count", "audio_sha256"):
        require(q[k] == d[k], "timings.json differs in " + k)
    require(q["subtitle_cues"] == d["subtitles"], "stale subtitle_cues")
    shots = q["shots"]
    require(len(shots) == q["shot_count"] > 0, "shot_count")
    if stage == 6:
        require(q["transition_count"] == len(shots) - 1, "transition count")
    edge = pos = 0
    seen = set()
    for i, x in enumerate(shots):
        key = x["id"]
        require(key not in seen, key + " duplicated")
        seen.add(key)
        a, b = x["start_f"], x["end_f"]
        require(a == edge < b and x["frames"] == b - a, key + " shot gap/length")
        require(x["clauses"] and d["sentences"][pos]["cut_start_f"] == a, key + " first cut")
        for c in x["clauses"]:
            s = d["sentences"][pos]
            require(all(c[k] == s[k] for k in ("id", "text", "srt_ids")), key + " clause map")
            for t in ("start", "end"):
                require(a + c["local_" + t + "_f"] == s[t + "_f"], key + " local " + t)
                require(abs(c["global_" + t + "_s"] - s[t + "_s"]) < .00051, key + " time")
            pos += 1
        require(d["sentences"][pos - 1]["cut_end_f"] == b, key + " last cut")
        if stage == 6:
            tr = x.get("transition_in")
            if i == 0:
                require(tr is None, "unexpected first transition")
            else:
                require(tr and tr["source"] == i and tr["target"] == i+1, key + " transition pair")
                lo, hi = tr["start_f"], tr["end_f"]
                require(a <= lo <= hi <= b and tr["preset"], key + " transition bounds")
                require(hi > lo or tr["preset"] == "continue", key + " empty transition")
        edge = b
    require(edge == d["total_frames"] and pos == len(d["sentences"]), "shot coverage")


def run(root, timeline, stage):
    if timeline is None:
        candidates = list(root.glob("逐句*.json"))
        require(len(candidates) == 1, "specify --timeline for the approved JSON")
        timeline = candidates[0]
    d = json.loads(timeline.read_bytes())
    audio = root / d["audio_file"]
    require(digest(root / d["source_file"]) == d["source_sha256"], "source hash")
    require(digest(audio) == d["audio_sha256"], "WAV hash")
    with wave.open(str(audio), "rb") as wav:
        n = wav.getnframes()
        require(wav.getframerate() == d["sample_rate_hz"] == 48000 and
                wav.getnchannels() == 2 and wav.getsampwidth() == 2, "WAV format")
    require(d["fps"] == 60 and n == d["samples_per_channel"], "fps/samples")
    require(abs(n / 800 - d["total_frames"]) <= .50001, "frame count")
    require(abs(n/48000 - d["total_duration_s"]) <= .00051, "duration")
    check_sentences(d)
    check_srt((root / d["subtitle_file"]).read_text(encoding="utf-8"), d["subtitles"], n)
    if stage >= 5:
        import runpy
        pace = runpy.run_path(str(Path(__file__).with_name("check_pace.py")))
        qa = root / "qa"
        pace["run"](root, timeline, qa/"pace_plan.json", qa/"pace_report.json", qa/"pace_review.json")
        check_shots(json.loads((root / "qa/timings.json").read_bytes()), d, stage)
    print(f"PASS stage {stage} | {n} samples/channel | {d['total_frames']} frames | "
          f"{d['sentence_count']} sentences | {d['subtitle_count']} cues")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--timeline", type=Path)
    ap.add_argument("--stage", type=int, choices=[4, 5, 6], required=True)
    args = ap.parse_args()
    try:
        run(args.episode, args.timeline, args.stage)
    except (OSError, ValueError, TypeError, KeyError, IndexError, wave.Error, EOFError) as e:
        sys.exit("FAIL " + str(e))
