"""V1.3 integration. Uses a private score database and never opens the USB camera."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(os.getenv('ALITA_ROOT') or Path(__file__).resolve().parents[2])
if not (ROOT / 'lightgun/camera.py').is_file():
    if __name__ == '__main__':
        raise SystemExit('请先将 ALITA_ROOT 指向 ALITA-GameBox 源码目录')
    raise unittest.SkipTest('需要 ALITA_ROOT 才能运行光枪集成测试')
sys.path.insert(0, str(ROOT))
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
from main import App, pg, PLAY, QUEST_BTN, PAUSE, SOUND, PAUSED_HOME, QUIT_GAME, REPLAY, PREVIEW
from game import W, H, Round
from lightgun.camera import Tracking, Tracker
from lightgun.motion import grid, order


class Fixture(Tracking):
    def __init__(self, viewport, preview=False, track=True):
        super().__init__(viewport, preview)

    def close(self):
        pass


class TestOptical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        args = SimpleNamespace(database=Path(cls.tmp.name)/'temp.db', lightgun=True,
                               resolution=os.getenv('TEST_RESOLUTION', '1280x720'),
                               fullscreen=False, lite=True, mute=True, udp=None, rim=False)
        with patch('lightgun.camera.Camera', Fixture):
            cls.app = App(args)

    @classmethod
    def tearDownClass(cls):
        cls.app.close()
        pg.quit()
        cls.tmp.cleanup()

    def setUp(self):
        self.a = self.app
        self.a.camera = Fixture(self.a.viewport)
        self.cam = self.a.camera
        self.a.transition('menu')
        self.a.left_down = self.a.space = False
        self.a.frame(.03, (0,0))

    def position(self, rect):
        x, y = self.a.output.get_offset()
        w, h = self.a.output.get_size()
        return (x+round(rect.centerx*w/W), y+round(rect.centery*h/H))

    def click(self, rect):
        pos = self.position(rect)
        for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.a.handle(pg.event.Event(event, button=1, pos=pos))

    def send(self, xy):
        self.cam.feed(xy, time.monotonic(), 4 if xy else 0, .1)
        self.a.frame(1/30, self.position(SOUND))

    def ready(self, xy=(.5,.5)):
        for _ in range(9):
            self.cam.feed(xy, time.monotonic(), 4, .1)
            self.a.frame(.24,(0,0))

    def test_menu_play_pause_return(self):
        self.send((.5,.5))
        self.assertEqual(self.a.scene, 'menu')
        self.assertEqual(self.a.screen.get_at((640,360))[:3], (68,255,202))
        self.assertFalse(self.a.aim.trigger)
        self.click(PLAY)
        self.assertEqual(self.a.scene, 'playing')
        self.a.frame(.2, (720,405))
        self.assertEqual(self.a.g.time, 0)
        self.assertFalse(self.a.aim.valid)
        self.send((.5,.5))
        self.assertAlmostEqual(self.a.aim.point[0], 640)
        self.assertFalse(self.a.aim.trigger)
        self.assertEqual(self.a.g.time,0)
        self.assertEqual(self.a.screen.get_at((640,360))[:3], (68,255,202))
        self.ready()
        self.assertTrue(self.a.aim.trigger)
        self.assertIn(self.a.screen.get_at((640,360))[:3], [(68,255,202),(255,239,86)])
        self.click(PAUSE)
        self.assertFalse(self.a.aim.trigger)
        self.send((.4,.45))
        self.assertEqual(self.a.scene, 'paused')
        self.assertFalse(self.a.aim.trigger)
        self.click(REPLAY)
        self.a.frame(.03, (720,405))
        self.assertFalse(self.a.aim.trigger)
        self.send((.5,.5))
        self.assertTrue(self.a.aim.trigger)
        self.click(PAUSE)
        self.click(PAUSED_HOME)
        self.assertEqual(self.a.scene, 'menu')
        self.assertFalse(self.a.aim.trigger)
        self.click(QUEST_BTN)
        self.ready()
        self.assertEqual(self.a.g.level, 1)
        self.assertTrue(self.a.aim.trigger)

    def test_right_click_and_exit(self):
        self.click(PLAY)
        self.send((.5,.5))
        self.assertTrue(pg.mouse.get_visible())
        self.a.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=3,pos=(340,561)))
        self.assertEqual(self.a.scene,'paused')
        self.click(QUIT_GAME)
        self.assertFalse(self.a.running)
        self.a.running = True

    def test_mapping_matches_border(self):
        a = self.a
        self.assertEqual(a.display.get_size(),tuple(map(int,a.args.resolution.split('x'))))
        inner = a.border.inflate(-2*a.stroke,-2*a.stroke)
        self.assertEqual(a.output.get_offset(), inner.topleft)
        self.assertEqual(a.output.get_size(), inner.size)
        self.assertEqual(a.pointer(inner.center),(W//2,H//2))
        a.present()
        self.assertEqual(a.display.get_at((inner.centerx,inner.top-1))[:3],(255,255,255))
        self.assertNotEqual(a.display.get_at((inner.centerx,inner.top))[:3],(5,11,21))

    def test_mapping_damage_and_loss(self):
        self.click(PLAY)
        self.a.g = Round(153)
        g = self.a.g
        spot = next(t for t in g.targets if not t.germ and t.y > 480)
        l,t,w,h = self.a.viewport
        xy = l+spot.x/W*w, t+spot.y/H*h
        self.ready(xy)
        for _ in range(48):
            self.send(xy)
            if spot not in g.targets:
                break
        self.assertGreater(g.points, 0)
        self.assertNotIn(spot, g.targets)
        self.assertFalse(self.a.left_down or self.a.space)
        # V1.3 intentionally defers an abrupt jump from the tooth to the centre.
        self.cam.invalidate()
        self.a.left_down = self.a.space = True
        for invalid in (None, (-.01,.5), (.02,.5), (.5,1), (.5,.98), (float('nan'),.4)):
            self.send((.5,.5))
            self.assertTrue(self.a.aim.trigger)
            self.send(invalid)
            self.assertFalse(self.a.aim.trigger or self.a.aim.valid)
        self.cam.feed((.5,.5),time.monotonic()-.2,4,0)
        self.a.frame(.03,(0,0))
        self.assertFalse(self.a.aim.trigger)
        self.assertEqual(self.a.reading.status, 'stale')
        self.cam.invalidate('disconnected')
        self.a.frame(.03,(0,0))
        self.assertFalse(self.a.aim.trigger)

    def test_platform_calibration(self):
        from lightgun import profile, calibrate
        path = Path(self.tmp.name)/'calibration.json'
        display = pg.Surface(calibrate.SIZE)
        with patch.object(profile, 'PROFILE', path):
            cal = Fixture((0,0,1,1))
            cal.edit('toggle')
            for i in order:
                x,y = grid[i]
                self.assertEqual(cal.read().target,(x,y))
                for n in range(10):
                    cal.feed((x/1920+.005,y/1080-.005), time.monotonic()-.36+n*.04,4,0)
                reading = cal.read()
                calibrate.draw(display,reading)
                u,v = reading.point
                self.assertEqual(display.get_at((round(u*W),round(v*H)))[:3],(68,255,202))
                cal.edit('accept')
            self.assertIsNone(cal.read().target)
            profile.save_offsets(cal.aim.offsets)
            from lightgun.camera import Camera
            with patch('lightgun.camera.Thread.start'):
                cam = Camera(self.a.viewport)
                self.assertEqual(cam.aim.offsets,cal.aim.offsets)
            self.cam.aim.offsets = cam.aim.offsets
            self.a.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_c))
            self.assertIsNone(self.cam.read().target)
            self.click(PLAY)
            self.ready((.505,.495))
            self.assertAlmostEqual(self.a.aim.u,.5)
            self.assertAlmostEqual(self.a.aim.v,.5)
            pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
            self.assertEqual(calibrate.run(display, Fixture((0,0,1,1))),10)
            self.assertEqual(profile.load_offsets(),cam.aim.offsets)
            path.write_text('[[1,2]]')
            self.assertIsNone(profile.load_offsets())

    def test_calibration_preview(self):
        from lightgun import calibrate
        display = pg.Surface(calibrate.SIZE)
        cal = Fixture((0,0,1,1), preview=True)
        cal.edit('toggle')
        for i in order:
            x,y = grid[i]
            target = round(x*2/3), round(y*2/3)
            rect = calibrate.preview_rect(target)
            self.assertFalse(rect.inflate(150,150).collidepoint(target))
            self.assertFalse(rect.colliderect(calibrate.CANCEL))
            self.assertTrue(pg.Rect(28,24,1224,672).contains(rect.inflate(10,10)))
            color = (80+i,125,190)
            rgb = bytes(color)*(640*480)
            for n in range(10):
                cal.feed((x/1920,y/1080), time.monotonic()-.36+n*.04,4,0,rgb)
            calibrate.draw(display,cal.read(),cal.preview_frame())
            self.assertEqual(display.get_at(rect.center)[:3],color)
            self.assertEqual(display.get_at(target)[:3],(68,255,202))
            cal.edit('accept')
        self.assertIsNone(cal.read().target)
        cal.edit('toggle')
        cal.feed(None,time.monotonic(),0,None,rgb)
        calibrate.draw(display,cal.read(),cal.preview_frame())
        self.assertEqual(display.get_at((1088,556))[:3],color)
        cal.invalidate('disconnected')
        calibrate.draw(display,cal.read(),cal.preview_frame())
        self.assertNotEqual(display.get_at((1088,556))[:3],color)

    def test_debug_preview(self):
        a = self.a
        a.debug = True
        a.preview_camera = self.cam
        self.cam.preview = True
        try:
            for color in [(91,120,75),(219,79,102)]:
                rgb = bytes(color)*(640*480)
                self.cam.feed(None,time.monotonic(),0,None,rgb)
                a.frame(.03,(0,0))
                a.present()
                self.assertEqual(a.screen.get_at(PREVIEW.center)[:3],color)
                inner = a.border.inflate(-2*a.stroke,-2*a.stroke)
                for pos in ((inner.right,inner.centery),(inner.centerx,inner.bottom)):
                    self.assertEqual(a.display.get_at(pos)[:3],(255,255,255))
                self.assertNotEqual(a.output.get_at((inner.w-1,inner.h-1))[:3],color)
            self.cam.feed(None,time.monotonic()-.2,0,None,rgb)
            self.assertIsNone(self.cam.preview_frame())
        finally:
            a.preview_camera = None
            a.debug = False

    @unittest.skipUnless((ROOT/'lightgun/librim.so').exists(), 'native Armbian test')
    def test_rendered_rim(self):
        # Project the real rendered scene into a synthetic 640x480 sensor.
        # Verify full lock followed by three-edge and two-edge views.
        tracker = Tracker()
        self.click(PLAY)
        self.ready()
        canvas = pg.Surface((640,480))
        def detect(u,v):
            self.a.present()
            canvas.fill('#181923')
            canvas.blit(pg.transform.smoothscale(self.a.display, (480,270)),
                        (round(320-u*480), round(240-v*270)))
            return tracker.locate(pg.image.tobytes(canvas,'RGB'),time.monotonic())
        self.assertIsNone(detect(.15,.2))
        for u,v,edges in ((.5,.5,4),(.2,.5,3),(.2,.065,2),(.8,.93,2),(.5,.5,4)):
            xy = detect(u,v)
            self.assertIsNotNone(xy, (u,v,tracker.lines))
            self.assertEqual(tracker.info[1], edges)
            self.assertLess(abs(xy[0]-u),.025)
            self.assertLess(abs(xy[1]-v),.025)
            self.cam.invalidate()
            self.send(xy)
            self.assertTrue(self.a.aim.trigger)
        self.assertIsNone(tracker.locate(bytes(640*480*3),time.monotonic()))
        self.send(None)
        self.assertFalse(self.a.aim.trigger)

if __name__ == '__main__':
    unittest.main(verbosity=2)
