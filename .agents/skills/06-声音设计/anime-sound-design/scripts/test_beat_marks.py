"""Test irregular onsets, manual locks, grouping and local audio decoding."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from beat_marks import RATE, groups, scan


def passage():
    audio = np.zeros(RATE * 2, dtype=np.float32)
    for frame in (4, 11, 16, 19, 28, 34, 39, 43, 52, 57):
        audio[round(frame * RATE / 30)] = .8
    return audio


class BeatMarks(unittest.TestCase):
    def test_grouping_preserves_offsets_and_tail(self):
        frames = [94, 101, 106, 109, 118, 124, 129, 133, 142, 147, 155, 160]
        self.assertEqual(groups(frames, 10), [
            dict(at=94, frames=frames[:10], offsets=[0,7,12,15,24,30,35,39,48,53], missing=0),
            dict(at=155, frames=[155,160], offsets=[0,5], missing=8)])
        self.assertEqual(groups([0,2], 1)[1], dict(at=2, frames=[2], offsets=[0], missing=0))

    def test_invalid_marks_and_size(self):
        for marks in ([], [-1], [False], [1.5], [2,2], [3,1]):
            with self.subTest(marks=marks), self.assertRaises(ValueError):
                groups(marks, 3)
        for size in (0, -1, True, 2.5):
            with self.subTest(size=size), self.assertRaises(ValueError):
                groups([1], size)

    def test_no_grid_or_replacement(self):
        result = scan(passage(), 3, 5, 30, 3, [93,94,110], gap=2)
        self.assertTrue(result["review_required"])
        self.assertEqual(result["locked"], [93,94,110])
        self.assertEqual(result["suggested"], [93,94,101,106,110,118,124,129,133,142,147])
        self.assertEqual(result["candidates"], [101,106,118,124,129,133,142,147])
        self.assertEqual(result["source"], [3,5])

    def test_silence_and_bad_input(self):
        silence = np.zeros(RATE * 2)
        self.assertEqual(scan(silence, 0, 2, 30, 0, [13])["suggested"], [13])
        for wav in (silence[:RATE], np.full(RATE * 2, np.nan)):
            with self.assertRaises(ValueError):
                scan(wav, 0, 2, 30, 0, [])
        for locked in ([-1], [4,4], [60]):
            with self.assertRaises(ValueError):
                scan(silence, 0, 2, 30, 0, locked)

    def test_decimal_fps_and_offset(self):
        result = scan(passage(), 1, 3, 29.97, 60, [])
        self.assertEqual(result["candidates"], [1802,1809,1814,1817,1826,1832,1837,1841,1850,1855])

    def test_shortest_window_and_block_boundaries(self):
        self.assertEqual(scan(np.zeros(RATE//20), 2, 2.05, 30, 0, [])["suggested"], [])
        audio = np.zeros(10 * RATE, dtype=np.float32)
        for second in (2, 4.096, 8.192):
            audio[round(second * RATE)] = 1
        result = scan(audio, 0, 10, 30, 0, [])
        self.assertEqual(result["candidates"], [60, 123, 246])

    def test_cli(self):
        cli = [sys.executable, "-I", "-B", "-X", "utf8", HERE/"beat_marks.py"]
        group = cli + ["group", "--frames", "39", "45", "52", "--size", "2"]
        self.assertEqual(json.loads(subprocess.check_output(group, timeout=30))["groups"],
                         groups([39,45,52], 2))
        with tempfile.TemporaryDirectory(prefix="beat_marks_") as directory:
            source = Path(directory) / "非等距.wav"
            with wave.open(str(source), "wb") as out:
                out.setparams((1, 2, RATE, 0, "NONE", ""))
                out.writeframes((np.pad(passage(), (RATE,0))*32767).astype("<i2").tobytes())
            cmd = cli + ["scan", source, "--start", "1", "--end", "3", "--fps", "30",
                         "--at", "0", "--locked", "4", "16"]
            result = json.loads(subprocess.check_output(cmd, timeout=30))
            self.assertEqual(result["suggested"], [4,11,16,19,28,34,39,43,52,57])
            self.assertAlmostEqual(result["peaks"][0]["source"], 1+11/30, delta=.012)
            for extra in (["--fps", "nan"], ["--end", "4"], ["--start", "-1"],
                          ["--at", "-1"], ["--gap", "0"]):
                result = subprocess.run(cmd + extra, capture_output=True, timeout=30)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")


if __name__ == "__main__":
    unittest.main()
