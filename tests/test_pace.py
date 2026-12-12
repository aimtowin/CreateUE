"""Synthetic fixtures only. No network, private files or TTS."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
from struct import pack
import tempfile
import unittest
import wave

SCRIPTS = Path(__file__).resolve().parents[1] / "createUE" / "scripts"
pace = runpy.run_path(str(SCRIPTS / "check_pace.py"))
timeline = runpy.run_path(str(SCRIPTS / "check_timeline.py"))


def rows():
    return [dict(id=f"S{i:03}", start_s=i*5, end_s=(i+1)*5, text="声"*25)
            for i in range(24)]


def plan():
    return dict(reference_s=[0, 30], pieces=[
        dict(source=str(i), start_s=i*30, end_s=i*30+30) for i in range(4)])


class TestPace(unittest.TestCase):
    def scan(self, s, p):
        return pace["measure"](s, p, 120, [0]*12001)

    def test_constant(self):
        r = self.scan(rows(), plan())
        self.assertEqual(r["alerts"], [])
        self.assertEqual(len(r["joins"]), 3)

    def test_shift_and_recovery(self):
        s = rows()
        for i in range(6, 12):
            s[i]["text"] = "声"*20
        for i in range(12, 18):
            s[i]["text"] = "声"*30
        r = self.scan(s, plan())
        ids = {x["id"] for x in r["alerts"]}
        self.assertTrue({"join-2", "join-3", "join-4"} <= ids)
        self.assertIn("window-30", ids)

    def test_internal_drift(self):
        p, s = plan(), rows()
        p["pieces"] = [dict(source="a", start_s=0, end_s=120)]
        for i in range(10, 19):
            s[i]["text"] = "声"*20
        self.assertIn("jump-50", [v["id"] for v in self.scan(s, p)["alerts"]])

    def test_missing_or_overlap(self):
        p = plan()
        p["pieces"][1]["start_s"] = 29
        with self.assertRaisesRegex(ValueError, "source range"):
            self.scan(rows(), p)
        with self.assertRaisesRegex(ValueError, "no source"):
            self.scan(rows(), dict(reference_s=[0, 30], pieces=plan()["pieces"][1:]))

    def test_pause(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "voice.wav"
            with wave.open(str(f), "wb") as w:
                w.setparams((2, 2, 48000, 0, "NONE", ""))
                w.writeframes(bytes(17*480*4) + pack("<hh", 2000, 2000)*480 + bytes(18*480*4))
            self.assertEqual(pace["silence"](f)[1][-1], 18)

    def test_review_gate(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(StringIO()):
            root = Path(d)
            a, t, p, o, r = [root/name for name in
                ("audio.wav", "timeline.json", "map.json", "report.json", "review.json")]
            with wave.open(str(a), "wb") as w:
                w.setparams((2, 2, 48000, 0, "NONE", ""))
                for _ in range(30):
                    w.writeframes(pack("<hh", 2000, 2000)*48000)
            h = pace["digest"](a)
            t.write_text(json.dumps(dict(audio_sha256=h, audio_file=a.name, source_file="script",
                                         samples_per_channel=1440000, sentences=rows()[:6])))
            p.write_text(json.dumps(dict(audio_sha256=h, reference_s=[0, 30],
                                         pieces=plan()["pieces"][:1])))
            run = pace["run"]
            self.assertEqual(run(root, t, p, o), 2)
            review = dict(review_key=json.loads(o.read_bytes())["review_key"],
                          all_joins_listened=True, full_track_listened=False,
                          intentional={}, notes="synthetic test")
            r.write_text(json.dumps(review))
            with self.assertRaisesRegex(ValueError, "listen"):
                run(root, t, p, o, r)
            review["full_track_listened"] = True
            r.write_text(json.dumps(review))
            self.assertEqual(run(root, t, p, o, r), 0)
            p.write_text(p.read_text() + "\n")
            with self.assertRaisesRegex(ValueError, "stale"):
                run(root, t, p, o, r)

    def test_subtitle(self):
        with self.assertRaisesRegex(ValueError, "one line"):
            timeline["check_srt"]("1\n00:00:00,000 --> 00:00:01,000\nA\nB", [{}], 48000)


if __name__ == "__main__":
    unittest.main()
