"""Run with the optical tracking interpreter and the verified local RVM model."""
from pathlib import Path
import subprocess
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class RvmTests(unittest.TestCase):
    def test_cli_imports_renderer(self):
        output = subprocess.check_output(
            [sys.executable, "-I", "-B", "-X", "utf8", HERE / "rvm_matte.py", "--help"],
            encoding="utf8",
        )
        self.assertIn("--ratio", output)

    def test_local_model(self):
        self.assertTrue((HERE / "rvm_matte.py").is_file(), "缺少自动抠像入口")
        from rvm_matte import Rvm
        model = Rvm(1)
        rgb = np.zeros((128, 192, 3), np.uint8)
        first = model(0, rgb)
        self.assertEqual(first.shape, (128, 192))
        self.assertEqual(first.dtype, np.uint8)
        self.assertLess(first.mean(), 4)
        self.assertEqual([s.shape[1] for s in model.state], [16, 20, 40, 64])
        with self.assertRaises(ValueError):
            model(2, rgb)
        model(1, rgb)
        np.testing.assert_array_equal(model(0, rgb), first)

    def test_ratio(self):
        self.assertTrue((HERE / "rvm_matte.py").is_file(), "缺少自动抠像入口")
        from rvm_matte import Rvm
        for ratio in (0, -1, 1.1, float("nan"), True):
            with self.assertRaises(ValueError):
                Rvm(ratio)


if __name__ == "__main__":
    unittest.main()
