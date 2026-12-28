"""Run with python test_game.py. Optional --preview DIR saves QA frames."""

import os
import socket
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
from main import App, pg
from art import PLAY, QUEST_BTN, REPLAY, HOME, RANK_BTN, BACK, PAUSE
from game import (
    Aim,
    Round,
    Target,
    W,
    H,
    PEEK,
    PEEK_RATES,
    SPEEDS,
    QUEST,
    SCORE,
    LEVELS,
    CAPS,
    HIDES,
    BOSS3,
    SLOTS,
    NEST,
    SPECIAL,
    CONTACT,
    MATERIALS,
    HATCH_LIMIT,
    MOBILE_SIZES,
    LONG_GERMS,
)
from controls import Gun
from ranking import Ranks

out = None


def aim(x, y):
    return Aim(x / W, y / H, True)


def target_pos(g):
    for s in g.splats:
        if s.age >= 0.23:
            return s.center
    options = [t for t in g.targets if t.exposed]
    if not options:
        return (640, 355)
    target = max(options, key=lambda t: (t.damage > 0, t.boss, t.kind == PEEK, not t.germ))
    return target.x, target.y


class Tests(unittest.TestCase):
    def test_peek(self):
        for tier, rate in enumerate(PEEK_RATES):
            for slot in range(len(HIDES)):
                g = Round(24)
                t = Target(0, 0, PEEK, 92, slot=slot, tier=tier)
                g.targets = [t]
                g.next_spawn = [999] * 3
                t.peek()
                x, edge, direction = HIDES[slot]
                for _ in range(24):
                    g.step(1 / 60, aim(x, edge + direction * 9))
                self.assertFalse(t.exposed)
                self.assertEqual(t.damage, 0)
                self.assertTrue(0 < 46 + direction * (t.y - edge) < 46)
                t.age = 1.62 / rate
                t.peek()
                self.assertTrue(t.exposed)
                self.assertIsNone(g.aim_at(aim(t.x, edge - direction)))
                for _ in range(18):
                    g.step(1 / 60, aim(t.x, t.y))
                self.assertEqual(g.kills, 1)
                self.assertEqual(g.points, 100 + tier * 50)

    def test_score_attack(self):
        g = Round(333)
        for i in range(3600):
            for t in g.targets:
                if t.group == 0:
                    self.assertEqual(abs(t.vx), SPEEDS[t.tier])
                    self.assertEqual(t.value, 60 + 40 * t.tier)
            # Alternate between mobile germs, peekers and deposits to exercise all refill paths.
            focus = (i // 300) % 3
            target = next((t for t in g.targets if t.group == focus and t.exposed), None)
            point = (target.x, target.y) if target else target_pos(g)
            g.step(1 / 60, aim(*point))
            if i == 1800:
                earlier = g.spawned[:]
        self.assertTrue(g.done)
        self.assertFalse(g.cleared)
        self.assertTrue(all(g.spawned[i] > earlier[i] for i in range(3)))
        self.assertGreater(g.cleaned, len(SLOTS))
        self.assertEqual(g.time, 60)
        points = g.points
        g.step(0.02, aim(0, 0))
        self.assertEqual(g.points, points)

    def test_levels(self):
        for level, limits in enumerate(LEVELS, 1):
            for seed in [1, 20, 55, 3305]:
                g = Round(seed, level)
                self.assertEqual(g.spawned[3], limits[3])
                while not g.done:
                    g.step(1 / 30, aim(*target_pos(g)))
                    self.assertLessEqual(len(g.targets), sum(CAPS[level]) + limits[3] + g.hatched)
                    self.assertTrue(all(a <= b for a, b in zip(g.spawned, limits)))
                self.assertEqual(tuple(g.spawned), limits)
                self.assertTrue(g.cleared)
                self.assertFalse(g.targets)
                self.assertGreater(g.left, 0)
                old = g.time
                g.step(0.01, Aim(0, 0))
                self.assertEqual(g.time, old)
        bosses = [next(t for t in Round(1, i).targets if t.boss) for i in (1, 2, 3)]
        self.assertTrue(bosses[0].size > bosses[1].size > bosses[2].size)
        self.assertTrue(abs(bosses[1].vx) > abs(bosses[0].vx) > abs(bosses[2].vx))

    def test_splat_covers_both_tooth_rows(self):
        for seed in range(50):
            g = Round(seed, 3)
            boss = next(t for t in g.targets if t.kind == BOSS3)
            g.attack(boss)
            self.assertEqual(len(g.splats), 2)
            for upper, stain in zip((True, False), g.splats):
                self.assertTrue(373 <= stain.size <= 464)
                row = [(x, y) for x, y, _ in SLOTS if (y < H / 2) == upper]
                dirty = [(t.x, t.y) for t in g.targets if not t.germ and (t.y < H / 2) == upper]
                stain.age = 0.3
                x, y = stain.center
                self.assertTrue(
                    any(
                        (x - tx) ** 2 + (y - ty) ** 2 < (stain.size * 0.27) ** 2
                        for tx, ty in (dirty or row)
                    )
                )
            g.targets = [boss]
            g.splats.clear()
            g.attack(boss)
            self.assertEqual(len(g.splats), 2)

    def test_splat(self):
        g = Round(19, 3)
        b = next(t for t in g.targets if t.kind == BOSS3)
        for _ in range(55):
            g.step(1 / 60, aim(b.x, b.y))
        self.assertTrue(g.splats)
        for _ in range(18):
            g.step(1 / 60, Aim(0, 0))
        stain = g.splats[-1]
        for _ in range(14):
            g.step(1 / 60, aim(*stain.center))
        self.assertNotIn(stain, g.splats)
        self.assertTrue(g.splats)
        for _ in range(220):
            g.step(1 / 60, Aim(0, 0))
        self.assertFalse(g.splats)

    def test_nest_timing_and_score(self):
        for fps in (30, 60):
            g = Round(5)
            n = next(t for t in g.targets if t.kind == NEST)
            for frame in range(1, 6 * fps + 1):
                g.step(1 / fps, aim(n.x, n.y))
                self.assertEqual(n.produced, frame // (2 * fps))
                self.assertEqual(n in g.targets, frame < 6 * fps)
            self.assertEqual(g.points, 2000)
            self.assertEqual(g.cleaned, 1)
            self.assertEqual(sum(t.kind == SPECIAL for t in g.targets), 3)
            for _ in range(13 * fps):
                g.step(1 / fps, Aim(0, 0))
            self.assertEqual(n.produced, 3)
            self.assertEqual(g.hatched, 3)
            next_nest = next(t for t in g.targets if t.kind == NEST)
            self.assertEqual(next_nest.produced, 0)
            for _ in range(3 * fps):
                g.step(1 / fps, Aim(0, 0))
            self.assertEqual(next_nest.produced, 2)

    def test_nest_cap_and_progress(self):
        g = Round(22, 1)
        n = next(t for t in g.targets if t.kind == NEST)
        for _ in range(60):
            g.step(1 / 30, aim(n.x, n.y))
        self.assertAlmostEqual(n.damage, 1 / 3)
        for _ in range(24 * 30):
            g.step(1 / 30, Aim(0, 0))
        self.assertAlmostEqual(n.damage, 1 / 3)
        self.assertEqual(n.produced, 10)
        self.assertEqual(g.total, sum(LEVELS[0]) + 10)
        for _ in range(120):
            g.step(1 / 30, aim(n.x, n.y))
        self.assertNotIn(n, g.targets)
        self.assertEqual(g.hatched, HATCH_LIMIT)
        self.assertFalse(g.cleared)
        while not g.done:
            g.step(1 / 30, aim(*target_pos(g)))
        self.assertTrue(g.cleared)
        self.assertEqual(g.removed, g.total)

    def test_materials_and_shapes(self):
        g = Round(9)
        self.assertTrue(set(MATERIALS).issubset({t.kind for t in g.targets}))
        self.assertTrue(min(CONTACT[k] for k in MATERIALS) > 0.44)
        kinds = {t.kind for t in g.targets if t.group == 0}
        while g.germ_bag:
            g.targets.remove(next(t for t in g.targets if t.group == 0))
            g.spawn(0)
            kinds.add(g.targets[-1].kind)
        self.assertEqual(kinds, set(MOBILE_SIZES))
        for k in LONG_GERMS:
            t = Target(400, 300, k, 96)
            self.assertLess(t.aim_distance(437, 263), 1)
            self.assertGreater(t.aim_distance(437, 337), 1)

    def test_overlap(self):
        g = Round(5)
        a = Target(630, 340, 0, 80, vx=100)
        b = Target(650, 340, SPECIAL, 90, vx=-100)
        hidden = Target(640, 340, PEEK, 92, slot=0, exposed=False)
        g.targets = [a, b, hidden]
        g.next_spawn = [60] * 3
        g.nest_ready = 60
        g.step(0.1, aim(640, 340))
        self.assertEqual((a.x, b.x, a.vx, b.vx), (640, 640, 100, -100))
        self.assertAlmostEqual(a.damage, 0.1 / CONTACT[0])
        self.assertAlmostEqual(b.damage, 0.1 / CONTACT[SPECIAL])
        self.assertEqual(hidden.damage, 0)
        g.step(0.05, aim(640, 340))
        self.assertGreater(a.x, b.x)
        a.damage = b.damage = 0.99
        g.step(0.01, aim(640, 340))
        self.assertEqual((g.kills, g.combo, g.points), (2, 2, 60 + 30))
        self.assertEqual(len(g.events), 2)
        self.assertIsNone(g.active)

    def test_boss_contact(self):
        for level, seconds in enumerate((4.4, 3.7, 3.6), 1):
            g = Round(9, level)
            b = next(t for t in g.targets if t.boss)
            for _ in range(round(60 * seconds) - 1):
                g.step(1 / 60, aim(b.x, b.y))
            self.assertIn(b, g.targets)
            g.step(1 / 60, aim(b.x, b.y))
            self.assertNotIn(b, g.targets)

    def test_swimming(self):
        for kind in LONG_GERMS:
            for fps in (30, 60):
                t = Target(400, 300, kind, 96, vx=140)
                self.assertLess(t.aim_distance(455, 300), 1)
                self.assertGreater(t.aim_distance(400, 355), 1)
                t.vx = -140
                t.steer(1 / fps, 0)
                self.assertLess(abs(t.heading), 0.3)
                for _ in range(fps):
                    t.steer(1 / fps, 0)
                self.assertAlmostEqual(abs(t.heading), 3.14159, places=3)
                t.vx = 0
                for _ in range(fps):
                    t.steer(1 / fps, -120)
                self.assertGreater(t.aim_distance(455, 300), 1)
                self.assertLess(t.aim_distance(400, 355), 1)

    def test_target_overlays(self):
        from art import Art, font, lettering

        # The previous app closed SDL. Font objects cannot survive a restart.
        font.cache_clear()
        lettering.cache_clear()
        self.addCleanup(font.cache_clear)
        self.addCleanup(lettering.cache_clear)
        pg.init()
        self.addCleanup(pg.quit)
        pg.display.set_mode((W, H))
        art = Art(lite=True)
        dst = pg.Surface((W, H), pg.SRCALPHA)
        g = Round(111)
        bg = '#00000000'
        for kind in (*MOBILE_SIZES, SPECIAL, BOSS3, PEEK, *MATERIALS, NEST):
            t = Target(640, 300, kind, 100, age=1, slot=6)
            g.targets = [t]
            for damage in (0, 0.4):
                dst.fill(bg)
                t.damage = damage
                art.targets(dst, g)
                if t.germ:
                    # First pixels of the filled bar, below the highlight.
                    shade = '#ff3d6e' if t.boss else '#ffb82e' if kind == SPECIAL else '#5ff53d'
                    self.assertEqual(dst.get_at((620, 242)) == pg.Color(shade), bool(damage), kind)
                else:
                    # The space below a deposit stays empty, including during rinsing.
                    for t.hit in (0, 0.08):
                        dst.fill(bg)
                        art.targets(dst, g)
                        region = dst.subsurface((580, 356, 120, 50))
                        self.assertEqual(region.get_bounding_rect().width, 0)
            if kind == PEEK:
                t.exposed = False
                dst.fill(bg)
                art.targets(dst, g)
                self.assertEqual(dst.get_at((620, 242)), pg.Color(bg))
            elif kind == NEST:
                art.burst(g, t, t.value)
                self.assertFalse(art.numbers)
        for kind in LONG_GERMS:
            self.assertNotEqual(
                pg.image.tobytes(art.wave_frame(kind, 0), 'RGBA'),
                pg.image.tobytes(art.wave_frame(kind, 4), 'RGBA'),
            )

    def test_ten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.db'
            ranks = Ranks(path)
            for i in range(18):
                ranks.record(SCORE, i * 10 + 1)
                ranks.record(QUEST, 40000 + i)
            ranks = Ranks(path)
            self.assertEqual(ranks.rows[SCORE], list(range(171, 71, -10)))
            self.assertEqual(ranks.rows[QUEST], list(range(40000, 40010)))
            self.assertIsNone(ranks.record(SCORE, 10))
            self.assertEqual(ranks.comparison(SCORE, None), (10, 81))
            self.assertIsNone(ranks.record(QUEST, 40010))
            self.assertEqual(ranks.comparison(QUEST, None), (10, 40009))
            self.assertEqual(ranks.record(QUEST, 40000), 2)
            self.assertEqual(ranks.comparison(QUEST, 2), (1, 40000))
            self.assertEqual(ranks.comparison(QUEST, 10), (9, 40007))
            self.assertEqual(ranks.record(SCORE, 91), 10)
            self.assertEqual(ranks.comparison(SCORE, 10), (9, 91))
            self.assertIsNone(ranks.record(SCORE, 91))
            self.assertEqual(ranks.comparison(SCORE, None), (10, 91))

    def test_anonymous_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.db'
            ranks = Ranks(path)
            self.assertIsNone(ranks.record(SCORE, 0))
            self.assertIsNone(ranks.comparison(SCORE, None))
            for mode, first, second in [(SCORE, 9110, 8000), (QUEST, 71798, 75000)]:
                self.assertEqual(ranks.record(mode, first), 1)
                self.assertIsNone(ranks.comparison(mode, 1))
                self.assertEqual(ranks.record(mode, second), 2)
                self.assertEqual(ranks.comparison(mode, 2), (1, first))
            db = sqlite3.connect(path)
            try:
                columns = [row[1] for row in db.execute("PRAGMA table_info(results)")]
                self.assertEqual(columns, ['id', 'mode', 'value'])
            finally:
                db.close()

    def test_existing_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'old.db'
            db = sqlite3.connect(path)
            try:
                with db:
                    db.execute(
                        "CREATE TABLE results (id INTEGER PRIMARY KEY, mode TEXT, name TEXT, value INTEGER)"
                    )
                    db.execute(
                        "INSERT INTO results(mode,name,value) VALUES (?, 'old', 9110)", (SCORE,)
                    )
                ranks = Ranks(path)
                self.assertEqual(ranks.rows[SCORE], [9110])
                self.assertEqual(ranks.record(SCORE, 8000), 2)
                self.assertEqual(ranks.comparison(SCORE, 2), (1, 9110))
                self.assertEqual(
                    db.execute("SELECT name FROM results WHERE value=8000").fetchone(), (None,)
                )
            finally:
                db.close()

    def test_udp(self):
        gun = Gun(0)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            addr = gun.sock.getsockname()
            sender.sendto(b'bad', addr)
            sender.sendto(b'{"x":0.4,"y":0.7,"fire":true}', addr)
            self.assertTrue(gun.sample(False).trigger)
            gun.last -= 0.2
            self.assertFalse(gun.sample(True).trigger)
        gun.sock.close()

    def test_app(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(pg.quit)
        path = Path(tmp.name) / 'qa.db'
        app = App(
            SimpleNamespace(
                fullscreen=False, lite=False, udp=None, mute=False, rim=False, database=path
            )
        )

        def snap(name):
            if out:
                pg.image.save(app.screen, str(out / (name + '.png')))

        def click(rect):
            pt = rect.center
            app.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=pt))
            app.frame(0.016, pt)
            app.handle(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=pt))
            app.frame(0.016, pt)

        app.frame(0.02, (300, 400))
        snap('home')
        click(pg.Rect(25, 20, 242, 58))
        self.assertEqual(app.scene, 'menu')
        click(PLAY)
        self.assertEqual(app.scene, 'playing')
        app.g = Round(153)
        g = app.g
        app.left_down = True
        spot = next(t for t in g.targets if t.kind in MATERIALS)
        for i in range(round(30 * CONTACT[spot.kind]) + 2):
            app.frame(1 / 30, (spot.x, spot.y))
        self.assertEqual(g.cleaned, 1)
        app.left_down = False
        app.frame(0.03, (0, 0))
        self.assertFalse(app.audio.flowing)
        click(PAUSE)
        stamp = g.time
        app.frame(1, (0, 0))
        self.assertEqual(g.time, stamp)
        snap('pause')
        click(REPLAY)
        g.time = 59.9
        app.frame(0.2, (0, 0))
        self.assertEqual(app.scene, 'finished')
        self.assertEqual(len(app.ranks.rows[SCORE]), 1)
        self.assertEqual(app.rank, 1)
        snap('score-end')
        for value in (9110, 8000, 7700, 7600, 7300, 6800, 6300, 6100, 5700, 5500, 5100):
            click(REPLAY)
            app.g.points = value
            app.g.time = 59.95
            app.frame(0.1, (0, 0))
            if value == 8000:
                self.assertEqual(app.rank, 2)
                self.assertEqual(app.ranks.comparison(SCORE, app.rank), (1, 9110))
                snap('score-2')
        self.assertIsNone(app.rank)
        self.assertEqual(app.ranks.comparison(SCORE, app.rank), (10, 5500))
        snap('score-unranked')
        click(HOME)
        click(QUEST_BTN)
        app.g.time = 59.95
        app.frame(0.1, (0, 0))
        self.assertEqual(app.scene, 'failed')
        self.assertFalse(app.ranks.rows[QUEST])
        click(REPLAY)
        for level in (1, 2, 3):
            self.assertEqual(app.g.level, level)
            app.g = Round(86, level)
            app.left_down = True
            for i in range(610):
                app.frame(0.1, target_pos(app.g))
                if i == 8:
                    snap('fight' + str(level))
                if i == 40:
                    snap('action' + str(level))
                if app.scene != 'playing':
                    break
            snap('end' + str(level))
            self.assertEqual(len(app.times), level)
            if level < 3:
                self.assertEqual(app.scene, 'next')
                self.assertFalse(app.ranks.rows[QUEST])
                click(REPLAY)
        self.assertEqual(app.scene, 'finished')
        self.assertEqual(Ranks(path).rows[QUEST][0], sum(app.times))
        self.assertEqual(len(app.ranks.rows[QUEST]), 1)
        best = sum(app.times)
        for j in range(1, 12):
            app.start(3)
            app.times = [20000, 25000]
            app.g.time = (best - 45000 + j * 500) / 1000
            app.g.kills = app.g.total
            app.frame(0.01, (0, 0))
            if j == 1:
                self.assertEqual(app.rank, 2)
                self.assertEqual(app.ranks.comparison(QUEST, app.rank), (1, best))
                snap('quest-2')
        self.assertIsNone(app.rank)
        self.assertEqual(app.ranks.comparison(QUEST, app.rank), (10, best + 9 * 500))
        snap('quest-unranked')
        click(HOME)
        click(RANK_BTN)
        self.assertEqual(app.scene, 'ranking')
        snap('ranking')
        click(BACK)
        self.assertEqual(app.scene, 'menu')


if __name__ == '__main__':
    out = Path(sys.argv[2]) if '--preview' in sys.argv else None
    if out:
        out.mkdir(exist_ok=True)
    unittest.main(argv=sys.argv[:1], verbosity=2)
