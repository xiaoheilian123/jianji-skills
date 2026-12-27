"""Run with jianji/python.exe -I -B -X utf8. No model or network needed."""
import sys
from pathlib import Path
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import assets
import speak


class VoiceTest(unittest.TestCase):
    def test_text(self):
        self.assertEqual(speak.validate_text('清晨的第一班车'), '清晨的第一班车。')
        self.assertEqual(speak.validate_text('请听《清晨的第一班车》！'), '请听《清晨的第一班车》！')
        for s in ('', '  ', '!!!', '这是AI', '123'):
            with self.assertRaises(ValueError):
                speak.validate_text(s)

    def test_output(self):
        with tempfile.TemporaryDirectory() as name:
            p = Path(name) / '人声.wav'
            self.assertEqual(speak.output_paths(p,2),[p,p.with_name('人声_02.wav')])
            with self.assertRaises(ValueError):
                speak.output_paths(p.with_suffix('.mp3'),1)
            p.with_name('人声_02.json').touch()
            with self.assertRaises(FileExistsError):
                speak.output_paths(p,2)
            p.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):
                speak.output_paths(p,1)
            self.assertEqual(p.read_bytes(),b'keep')

    def test_path(self):
        with tempfile.TemporaryDirectory() as d:
            for leaf in ('../x', '/x', 'D:/x', r'a\..\x', 'x:a'):
                with self.assertRaises(ValueError):
                    assets.checked_path(Path(d),leaf)
            self.assertEqual(assets.checked_path(Path(d),'a/chinese.py'),Path(d)/'a/chinese.py')

    def test_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'data'
            p.write_bytes(b'abc')
            spec = dict(bytes=3,sha256='ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
            assets.verify(p,spec)
            for b in (b'bad',b'abc0'):
                p.write_bytes(b)
                with self.assertRaises(ValueError):
                    assets.verify(p,spec)


if __name__=='__main__':
    unittest.main()

