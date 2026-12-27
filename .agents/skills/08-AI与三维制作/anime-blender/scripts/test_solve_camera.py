"""Recover metric motion from images rendered with known intrinsics and poses."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from solve_camera import LOCAL_BIN, pipe, solve, solve_images, tool

SIZE = (960, 540)
PLAN = dict(source="road.mov", focal=720, camera_height=1.5,
            roi=[[365, 338], [595, 338], [918, 516], [42, 516]])
K = np.array([[720., 0., 480.], [0., 720., 270.], [0., 0., 1.]])


def pose(u):
    angle = np.sin(u*np.pi)
    center = np.array([.12*angle, -1.5+.025*np.sin(u*4*np.pi), 3*u])
    R, _ = cv.Rodrigues(np.array([.012*angle, -.03*angle, .005*np.sin(u*2*np.pi)]))
    return R, center


def render(count):
    """Project three textured surfaces with different normals into each view."""
    rng = np.random.default_rng(47)
    ground = np.full((4096, 768, 3), [56, 42, 30], np.int16)
    for y in range(0, 4096, 64):
        for x in range(-64*((y//64) % 2), 768, 128):
            color = rng.integers(-14, 14) + np.array([98, 78, 57])
            ground[y:y+62, max(x, 0):x+126] = color
    for x in [80, 686]:
        ground[:, x:x+5] = (160, 221, 245)
    for _ in range(21000):
        x, y = rng.integers([0,0], [765,4093])
        ground[y:y+3,x:x+3] += rng.integers(-35, 36)
    ground = cv.GaussianBlur(ground.astype(np.uint8), (3, 3), .6)
    wall = np.full((768,4096,3), [74, 44, 32], np.uint8)
    for x in range(32,4096,128):
        wall[:,x:x+5] = [113, 75, 50]
        for y in range(30,670,148):
            c = (139, 197, 245) if rng.random() < .45 else (123, 76, 55)
            cv.rectangle(wall, (x+22, y), (x+68, y+80), c, -1)
            cv.rectangle(wall, (x+74, y), (x+116, y+80), c, -1)
    sky = np.linspace([98,42,28], [201,175,250], 280).astype(np.uint8)
    sky = np.repeat(np.pad(sky, ((0,260),(0,0)), "edge")[:,None], 960, axis=1)
    cv.circle(sky,(461,208),31,(204,239,255),-1)
    # Pixel origins and axes of the three textures in world coordinates.
    surfaces = [(ground, (-3,0,35), (1,0,0), (0,0,-1)),
                (wall, (-3,-6,3), (0,0,1), (0,1,0)),
                (wall, (3,-6,3), (0,0,1), (0,1,0))]
    for i in range(count):
        R, center = pose(i/(count-1))
        image = sky.copy()
        for tex, origin, dx, dy in surfaces:
            plane = np.column_stack((np.array(dx)/128, np.array(dy)/128, origin-center))
            cv.warpPerspective(tex, K @ R @ plane, SIZE, dst=image, borderMode=cv.BORDER_TRANSPARENT)
        yield image


def accuracy(result, count):
    delta, degrees = [], []
    assert len(result["poses"]) == count
    for n, item in enumerate(result["poses"]):
        R, center = pose(n / (count-1))
        estimate = np.array(item["R"])
        delta.append(np.linalg.norm(-estimate.T @ item["t"] - center))
        degrees.append(np.degrees(np.linalg.norm(cv.Rodrigues(estimate @ R.T)[0])))
    return dict(max_translation=max(delta), max_degrees=max(degrees))


def demo(folder, count=90):
    folder.mkdir(parents=True, exist_ok=False)
    plan = folder / "plan.json"
    plan.write_text(json.dumps(PLAN, indent=2), encoding="utf-8")
    ff = tool("ffmpeg", LOCAL_BIN)
    with pipe([ff, "-nostdin", "-v", "error", "-xerror", "-n", "-f", "rawvideo", "-pix_fmt", "bgr24",
               "-s", "960x540", "-framerate", "30", "-i", "pipe:0", "-an", "-pix_fmt", "rgb24",
               "-c:v", "png", str(folder / PLAN["source"])], writing=True) as dst:
        for image in render(count):
            dst.write(image)
    output = folder / "camera.json"
    report = solve(plan, output)
    report.update(accuracy(json.loads(output.read_text(encoding="utf-8")), count))
    print(report)
    if report["max_translation"] >= .08 or report["max_degrees"] >= .5:
        raise ValueError("Camera recovery failed known-pose tolerances")
    (folder / "quality.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


class SolveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = [cv.cvtColor(frame, cv.COLOR_BGR2GRAY) for frame in render(45)]

    def test_known_metric_motion(self):
        result = solve_images(self.images, SIZE, PLAN)
        self.assertEqual(result["principal"], [480, 270])
        error = accuracy(result, len(self.images))
        self.assertLess(error["max_translation"], .08)
        self.assertLess(error["max_degrees"], .5)

    def test_calibrated_ground_marks(self):
        plan = dict(PLAN, anchors=[[240,450,-2,6],[720,450,2,6],
                                   [360,360,-2,12],[600,360,2,12]])
        del plan["camera_height"]
        result = solve_images(self.images, SIZE, plan)
        self.assertLess(accuracy(result, len(self.images))["max_translation"], .08)

    def test_rejects_unusable_images_and_calibration(self):
        blank = np.zeros((540,960), np.uint8)
        for images, plan in [
                ([blank]*2, PLAN), ([self.images[0], blank], PLAN),
                (self.images[:2], dict(PLAN, camera_height=0)),
                (self.images[:2], dict(PLAN, roi=[[1,1],[2,1],[2,2]])),
                (self.images[:2], dict(PLAN, principal=[-10,10])),
                (self.images[:2], dict(PLAN, focal=float("nan"))),
                (self.images[:2], dict(PLAN, anchors=[]))]:
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                solve_images(images, SIZE, plan)

    def test_cli_round_trip_and_existing_output(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)/"clip"
            report = demo(folder)
            self.assertEqual((report["fps"], report["frames"]), (30, 90))
            output = folder/"camera.json"
            before = output.read_bytes()
            with self.assertRaises(ValueError):
                solve(folder/"plan.json", output)
            self.assertEqual(output.read_bytes(), before)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--demo":
        demo(Path(sys.argv[2]))
    else:
        unittest.main()
