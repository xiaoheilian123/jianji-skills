"""Check X-opening sound cues, envelopes, stereo output and safe file creation."""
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
from x_sound import RATE, synthesize, write_x_sound


class XSoundTest(unittest.TestCase):
    def test_cues_follow_actual_samples(self):
        for n in (12000, 124800, 124925, 240000):
            with self.subTest(samples=n):
                pcm, events = synthesize(n)
                self.assertEqual(pcm.shape, (n, 2))
                self.assertEqual(pcm.dtype, np.int16)
                start, hit, tail = (round(n*i/260) for i in (5, 53, 170))
                self.assertEqual(events, [dict(kind="sweep", sample=start),
                                          dict(kind="impact", sample=hit),
                                          dict(kind="tail", sample=tail)])
                self.assertFalse(pcm[:start].any())
                self.assertTrue(pcm[start:hit].any())
                self.assertFalse(pcm[-1].any())
                self.assertTrue(tail < n)
                peak = np.argmax(abs(pcm))//2
                self.assertTrue(hit <= peak < round(.30*n))
                self.assertAlmostEqual(abs(pcm).max(), 32767*10**(-4/20), delta=1)
                energy = np.mean(np.square(pcm.astype(float)), axis=1)
                self.assertGreater(np.mean(energy[tail:tail+n//10]),
                                   20*np.mean(energy[-n//10:]))

    def test_panning_and_bass_hit(self):
        pcm, _ = synthesize(124800)
        power = pcm.astype(float)**2
        left, right = power[4800:10560].mean(axis=0)
        self.assertGreater(left, right)
        left, right = power[16320:23040].mean(axis=0)
        self.assertGreater(right, left)
        signal = pcm[25440:25440+RATE//4].mean(axis=1)
        spectrum = abs(np.fft.rfft(signal*np.hanning(len(signal))))**2
        self.assertGreater(spectrum[10:50].sum(), spectrum[50:].sum())

    def test_gain_and_mute(self):
        reference, cues = synthesize(62400)
        half, actual = synthesize(62400, gain=.5)
        self.assertEqual(actual, cues)
        np.testing.assert_allclose(half, reference*.5, atol=1)
        silence, actual = synthesize(62400, gain=0)
        self.assertEqual(actual, [])
        self.assertFalse(silence.any())

    def test_input_bounds(self):
        for n, gain in ((True, 1), (12000., 1), (11999, 1), (12*RATE+1, 1),
                        (124800, True), (124800, -.01), (124800, 1.01),
                        (124800, float("nan")), (124800, float("inf"))):
            with self.subTest(n=n, gain=gain), self.assertRaises(ValueError):
                synthesize(n, gain=gain)
        with self.assertRaises(ValueError):
            write_x_sound("test.mp3", 124800)

    def test_cli_and_file_format(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "交叉揭幕.wav"
            process = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8",
                                      HERE/"x_sound.py", path], check=True,
                                     capture_output=True, timeout=30)
            report = json.loads(process.stdout)
            pcm, cues = synthesize(124800)
            self.assertEqual(report["samples"], len(pcm))
            self.assertEqual(report["events"], cues)
            with self.assertRaises(FileExistsError):
                write_x_sound(path, 12000)
            with wave.open(str(path)) as src:
                self.assertEqual(src.getparams()[:4], (2, 2, 48000, len(pcm)))
                self.assertEqual(src.readframes(len(pcm)), pcm.tobytes())


if __name__ == "__main__":
    unittest.main()
