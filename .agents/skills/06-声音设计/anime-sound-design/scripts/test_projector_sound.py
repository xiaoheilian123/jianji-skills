"""Check projector cadence, timing, file format and collision handling."""
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from projector_sound import RATE, synthesize, write_wav


class ProjectorTest(unittest.TestCase):
    def test_timing_peak_envelope_and_seed(self):
        data = synthesize(61, "30000/1001")
        self.assertEqual(len(data), round(Fraction(61*1001*RATE, 30000)))
        self.assertEqual(data.dtype, np.int16)
        self.assertTrue(data[0] == data[-1] == 0)
        self.assertAlmostEqual(abs(data).max(), 32767*10**(-6/20), delta=1)
        np.testing.assert_array_equal(data, synthesize(61, Fraction(30000, 1001)))
        self.assertFalse(np.array_equal(data, synthesize(61, "30000/1001", seed=43)))
        self.assertEqual(len(synthesize(1, 240)), RATE//240)

    def test_mechanical_rate(self):
        for rate in (16, 24, 31):
            data = synthesize(90, 30, rate=rate)
            energy = np.square(data[RATE:2*RATE].astype(float))
            amplitude = np.abs(np.fft.rfft(energy))
            self.assertEqual(np.argmax(amplitude[8:41]) + 8, rate)

    def test_validation(self):
        for args in [(0, 24), (1, 0), (1, "1/0"), (1.1, 30), (True, 24), (1, True),
                     (601, 1), (3, 24, 0), (3, 24, float("nan")), (2, 30, 24, -1)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                synthesize(*args)

    def test_cli_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "放映机.wav"
            subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", HERE/"projector_sound.py",
                            path, "--frames", "15", "--fps", "30", "--rate", "18", "--seed", "0"],
                           check=True, capture_output=True, timeout=30)
            with self.assertRaises(FileExistsError):
                write_wav(path, 60, 30)
            with wave.open(str(path), "rb") as src:
                self.assertEqual(src.getparams()[:4], (2, 2, 48000, 24000))
                audio = np.frombuffer(src.readframes(24000), dtype="<i2").reshape(-1, 2)
            np.testing.assert_array_equal(audio[:, 0], synthesize(15, 30, 18, 0))
            np.testing.assert_array_equal(audio[:, 0], audio[:, 1])


if __name__ == "__main__":
    unittest.main()
