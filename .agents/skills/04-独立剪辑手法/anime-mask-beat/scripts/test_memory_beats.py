"""Synthetic pulses and end-to-end CLI checks for the 16-beat helper."""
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
from memory_beats import RATE, candidates


def passage():
    audio = np.zeros(8 * RATE, dtype=np.float32)
    offsets = [0.] + [.5 * i + (-1)**i * .045 for i in range(1, 16)] + [8.]
    for t in offsets[:-1]:
        audio[round(t * RATE)] = .8
    return audio, offsets


class MemoryBeats(unittest.TestCase):
    def test_waves_move_interior_cuts(self):
        audio, offsets = passage()
        self.assertTrue(np.allclose(candidates(audio, 8.), offsets, atol=.015))

    def test_inconclusive(self):
        incomplete, _ = passage()
        incomplete[3*RATE:4*RATE] = 0
        for samples in (np.zeros(8*RATE), np.ones(RATE), incomplete,
                        np.random.default_rng(2).normal(size=8*RATE)):
            with self.assertRaises(ValueError):
                candidates(samples, 8.)

    def test_cli(self):
        audio, offsets = passage()
        with tempfile.TemporaryDirectory(prefix="memory_beats_") as directory:
            source = Path(directory) / "节拍.wav"
            with wave.open(str(source), "wb") as out:
                out.setparams((1, 2, RATE, 0, "NONE", ""))
                out.writeframes((np.pad(audio, (RATE, 0))*32767).astype("<i2").tobytes())
            cmd = [sys.executable, "-I", "-B", "-X", "utf8", HERE / "memory_beats.py",
                   source, "--start", "1", "--end", "9"]
            for extra, at in (([], 1), (["--at", "0"], 0)):
                result = json.loads(subprocess.check_output(cmd + extra, timeout=30))
                self.assertEqual(result["source"], [1, 9])
                self.assertTrue(result["review_required"])
                self.assertEqual((result["beats"][0], result["beats"][-1]), (at, at + 8))
                self.assertTrue(np.allclose(result["beats"], np.add(offsets, at), atol=.015))
            for extra in (["--at", "-1"], ["--at", "nan"], ["--end", "0"], ["--end", "10"]):
                result = subprocess.run(cmd + extra, capture_output=True, timeout=30)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")


if __name__ == "__main__":
    unittest.main()
