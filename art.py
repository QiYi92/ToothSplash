"""Cached artwork, labels, effects and UI for a 1280x720 logical canvas."""

import os
from pathlib import Path
from functools import lru_cache
from math import sin, cos, pi, atan2, degrees, hypot, ceil
import random
import pygame as pg
from game import (
    W,
    H,
    SLOTS,
    SCORE,
    QUEST,
    HIDES,
    PEEK,
    NEST,
    SPECIAL,
    LONG_GERMS,
    SPIRAL,
    BRANCH,
)
from ranking import LIMIT, clock_text

ASSETS = Path(__file__).resolve().parent / 'assets'
WHITE = '#ffffff'
INK = '#0a346e'
AQUA = '#62fffe'
GOLD = '#ffef56'
FONTS = [
    os.getenv('TOOTH_FONT', ''),
    'C:/Windows/Fonts/msyhbd.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
    '/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf',
]
FONT = next((s for s in FONTS if Path(s).is_file()), None)
PLAY = pg.Rect(371, 465, 258, 87)
QUEST_BTN = pg.Rect(651, 465, 258, 87)
RANK_BTN = pg.Rect(533, 569, 214, 61)
BACK = pg.Rect(510, 626, 260, 61)
REPLAY = pg.Rect(485, 438, 310, 77)
HOME = pg.Rect(511, 538, 258, 54)
QUIT_GAME = pg.Rect(655, 538, 185, 54)
PAUSED_HOME = pg.Rect(440, 538, 185, 54)
SOUND = pg.Rect(1107, 18, 62, 62)
PAUSE = pg.Rect(1190, 18, 62, 62)
LOBBY = pg.Rect(22, 22, 164, 55)
PREVIEW = pg.Rect(1044, 536, 208, 156)


def center(dst, img, x, y):
    dst.blit(img, img.get_rect(center=(round(x), round(y))))


def fit(img, size):
    w, h = img.get_size()
    scale = size / max(w, h)
    return pg.transform.smoothscale(img, (max(1, round(w * scale)), max(1, round(h * scale))))


@lru_cache(40)
def font(size):
    f = pg.font.Font(FONT, size)
    if FONT and 'msyh' not in FONT:
        f.set_bold(True)
    return f


@lru_cache(180)
def lettering(s, size, color=WHITE, outline=INK, stroke=0):
    f = font(size)
    face = f.render(str(s), True, color)
    if not stroke:
        return face
    back = f.render(str(s), True, outline)
    surf = pg.Surface((face.get_width() + stroke * 2, face.get_height() + stroke * 3), pg.SRCALPHA)
    for a in range(16):
        center(
            surf,
            back,
            surf.get_width() / 2 + cos(a * pi / 8) * stroke,
            surf.get_height() / 2 + sin(a * pi / 8) * stroke,
        )
    surf.blit(face, (stroke, stroke))
    return surf


def label(dst, s, size, x, y, color=WHITE, stroke=0, outline=INK):
    center(dst, lettering(s, size, color, outline, stroke), x, y)


def optical_hint(dst, reading, waiting):
    messages = {
        'connecting': '正在连接光枪摄像头',
        'disconnected': '光枪已断开，请重新连接 USB',
        'unavailable': '定位模块未就绪，请检查安装',
        'busy': '摄像头暂时不可用，正在重试',
        'stale': '等待摄像头恢复画面',
        'outside': '请将光枪移回游戏画面',
    }
    message = messages.get(reading.status, '请水平对准屏幕中央，让镜头看到完整白框')
    y = 330 if waiting else 667
    if waiting:
        pg.draw.rect(dst, '#09234c', (364, 271, 552, 132), border_radius=24)
        pg.draw.rect(dst, '#49dbff', (364, 271, 552, 132), 3, border_radius=24)
        label(dst, '光枪模式', 24, 640, 299, AQUA)
        label(dst, '锁定后准备 2 秒，倒计时结束自动喷水', 18, 640, 373, GOLD)
        y = 336
    label(dst, message, 21, 640, y, WHITE, 3)


def camera_preview(dst, rgb):
    outer = PREVIEW.inflate(8,8)
    pg.draw.rect(dst, '#09234c', outer, border_radius=6)
    pg.draw.rect(dst, '#37bad7', outer, 2, border_radius=6)
    if rgb is None:
        label(dst, '等待光枪摄像头', 17, *PREVIEW.center, AQUA)
        return
    image = pg.image.frombuffer(rgb, (640,480), 'RGB')
    dst.blit(pg.transform.scale(image, PREVIEW.size), PREVIEW)


def optical_cursor(dst, point, on_target=False):
    x, y = map(round, point)
    color = GOLD if on_target else '#44ffca'
    for col, width in (('#06264b', 7), (color, 3)):
        pg.draw.circle(dst, col, (x, y), 22 + width//2, width)
        for dx, dy in ((1,0), (-1,0), (0,1), (0,-1)):
            pg.draw.line(dst, col, (x+dx*9, y+dy*9), (x+dx*29, y+dy*29), width)
    pg.draw.circle(dst, '#06264b', (x, y), 7)
    pg.draw.circle(dst, color, (x, y), 4)


def preparation(dst, aim, left):
    rect = pg.Rect(443, 108, 394, 54)
    pg.draw.rect(dst, '#09234c', rect, border_radius=27)
    pg.draw.rect(dst, AQUA, rect, 2, border_radius=27)
    label(dst, f'准备瞄准    {max(1,ceil(left))}    秒后自动喷水', 22, 640, 134, WHITE)
    optical_cursor(dst, aim.point)


def star(dst, x, y, r, fill, tips=4, ratio=0.38):
    pg.draw.polygon(
        dst,
        fill,
        [
            (
                x + sin(i * pi / tips) * r * (ratio if i % 2 else 1),
                y - cos(i * pi / tips) * r * (ratio if i % 2 else 1),
            )
            for i in range(2 * tips)
        ],
    )


def gradient(dst, rect, a, b, r):
    rect = pg.Rect(rect)
    s = pg.Surface(rect.size, pg.SRCALPHA)
    pg.draw.rect(s, WHITE, s.get_rect(), border_radius=r)
    v = pg.Surface((1, rect.h), pg.SRCALPHA)
    for i in range(rect.h):
        v.set_at((0, i), pg.Color(a).lerp(pg.Color(b), i / (rect.h - 1)))
    s.blit(pg.transform.scale(v, rect.size), (0, 0), special_flags=pg.BLEND_RGBA_MULT)
    dst.blit(s, rect)


@lru_cache(32)
def pill(w, h, kind):
    s = pg.Surface((w, h + 7), pg.SRCALPHA)
    r = h // 2
    pg.draw.rect(s, (6, 24, 81, 110), (0, 6, w, h), border_radius=r)
    pg.draw.rect(s, WHITE, (0, 0, w, h), border_radius=r)
    light, dark, edge = {
        'gold': ('#fff370', '#ffaf08', '#ed7203'),
        'hot': ('#fffda5', '#ffcf10', '#fb8704'),
        'blue': ('#4adfff', '#009eed', '#1463c6'),
        'hud': ('#1967b0', '#093579', '#09245e'),
    }[kind]
    stroke = 3 if kind == 'hud' else 5
    pg.draw.rect(s, edge, (stroke, stroke, w - 2 * stroke, h - 2 * stroke), border_radius=r)
    gradient(
        s,
        (stroke, stroke, w - 2 * stroke, h - 2 * stroke - (3 if kind == 'hud' else 7)),
        light,
        dark,
        r,
    )
    pg.draw.arc(s, '#ffffff', (10, 8, h - 17, h - 18), 1.83, 2.58, 3)
    return s


def button(dst, rect, title, pos, secondary=False):
    hot = rect.collidepoint(pos)
    y = rect.y - (3 if hot else 0)
    dst.blit(
        pill(
            *rect.size, ('blue' if not hot else 'hud') if secondary else ('hot' if hot else 'gold')
        ),
        (rect.x, y),
    )
    x = rect.centerx
    cy = y + rect.h // 2 - 3
    if secondary:
        label(dst, title, 24, x, cy, WHITE, 1)
    else:
        pg.draw.polygon(dst, '#944410', [(x - 107, cy - 15), (x - 107, cy + 15), (x - 83, cy)])
        label(dst, title, 39, x + 23, cy, '#8b390c', 1, '#fffbb2')


def bubble(d):
    d *= 3
    s = pg.Surface((d + 12, d + 12), pg.SRCALPHA)
    r = d // 2
    c = (r + 6, r + 6)
    pg.draw.circle(s, (70, 219, 255, 39), c, r)
    pg.draw.circle(s, (117, 235, 255, 191), c, r, max(1, d // 17))
    pg.draw.arc(s, (255, 255, 255, 225), (10, 10, d - 8, d - 8), 1.63, 2.72, max(1, d // 12))
    pg.draw.circle(s, WHITE, (int(r * 0.53) + 6, int(r * 0.56) + 6), max(1, d // 11))
    pg.draw.arc(s, (242, 220, 255, 190), (10, 10, d - 8, d - 8), 4.83, 5.8, 2)
    return fit(s, d // 3 + 4)


def bead(d):
    s = pg.Surface((96, 96), pg.SRCALPHA)
    for rad, color in [
        (47, (18, 157, 255, 42)),
        (40, (12, 192, 255, 130)),
        (34, (21, 222, 255, 192)),
        (27, (87, 244, 255, 227)),
    ]:
        pg.draw.circle(s, color, (48, 48), rad)
    pg.draw.ellipse(s, (255, 255, 255, 241), (24, 22, 25, 14))
    pg.draw.arc(s, (226, 255, 255, 225), (16, 16, 64, 64), 4.9, 6, 5)
    return fit(s, d)


def circle_sprite(color, radius):
    s = pg.Surface((radius * 2 + 2, radius * 2 + 2), pg.SRCALPHA)
    pg.draw.circle(s, color, (radius + 1, radius + 1), radius)
    return s


class Art:
    def __init__(self, lite=False):
        self.lite = lite
        self.cover, self.mouth = [
            pg.transform.smoothscale(pg.image.load(str(ASSETS / name)).convert(), (W, H))
            for name in ('cover.png', 'mouth.png')
        ]
        sheet = pg.image.load(str(ASSETS / 'sprites.png')).convert_alpha()
        self.sprites = []
        for i in range(9):
            x, y = i % 3, i // 3
            y0, y1 = (0, 417, 798, 1254)[y : y + 2]
            sub = sheet.subsurface(x * 418, y0, 418, y1 - y0)
            sub = sub.subsurface(sub.get_bounding_rect(100))
            self.sprites.append(fit(sub, 215 if i == 7 else 155))
        extra = pg.image.load(str(ASSETS / 'bosses.png')).convert_alpha()
        green = pg.image.load(str(ASSETS / 'green_germ.png')).convert_alpha()
        half, height = green.get_width() // 2, green.get_height()
        # Keep the original sprite IDs used by the simulation.
        for atlas, rect in (
            (extra, (0, 0, 494, 495)),
            (extra, (495, 0, 545, 495)),
            (green, (0, 0, half, height)),  # BOSS3
            (extra, (0, 512, 505, 512)),
            (green, (half, 0, half, height)),  # ink
            (extra, (1024, 512, 512, 512)),
        ):
            tile = atlas.subsurface(rect)
            self.sprites.append(fit(tile.subsurface(tile.get_bounding_rect(105)), 302))
        # Selected cells in sprite ID order, starting at CHOCOLATE and ending with SPECIAL.
        food, shapes, ovals = [
            pg.image.load(str(ASSETS / file)).convert_alpha()
            for file in ('deposits.png', 'shapes.png', 'ovals.png')
        ]
        for atlas, indices in (
            (food, (0, 1, 2, 3, 4)),
            (shapes, (0, 2, 4)),
            (ovals, (1, 3)),
            (shapes, (5,)),
        ):
            for idx in indices:
                tile = atlas.subsurface(
                    idx % 3 * 512, idx // 3 * 512, 508 if atlas is ovals else 512, 512
                )
                self.sprites.append(fit(tile.subsurface(tile.get_bounding_rect(110)), 165))
        self.tongue_sheet = pg.image.load(str(ASSETS / 'tongue.png')).convert_alpha()
        self.tooth_front = self.make_teeth()
        pg.display.set_icon(fit(self.sprites[6], 48))
        self.bubbles = {d: bubble(d) for d in range(8, 58, 2)}
        self.veil = pg.Surface((W, H))
        self.veil.fill('#051542')
        self.veil.set_alpha(165)
        self.card = pg.Surface((588, 514), pg.SRCALPHA)
        pg.draw.rect(self.card, '#053e92', (0, 7, 588, 507), border_radius=64)
        pg.draw.rect(self.card, WHITE, (0, 0, 588, 505), border_radius=64)
        gradient(self.card, (7, 7, 574, 491), '#16b8ed', '#0a398c', 56)
        self.rng = random.Random()
        self.particles = []
        self.numbers = []
        self.carry = 0
        self.clock = 0
        self.fizz = [
            (
                self.rng.randrange(W),
                self.rng.randrange(H),
                self.rng.randrange(6, 24) * 2,
                self.rng.uniform(16, 70),
            )
            for i in range(27)
        ]
        self.static_hud = pg.Surface((W, 98), pg.SRCALPHA)
        hud = self.static_hud
        for x, w in [(27, 246), (535, 210), (775, 307)]:
            hud.blit(pill(w, 64, 'hud'), (x, 16))
        for r, col in [(27, '#fd8b05'), (24, '#fff4af'), (21, '#ffcf08')]:
            star(hud, 64, 47, r, col, 5, 0.58)
        pg.draw.rect(hud, WHITE, (567, 23, 12, 6), border_radius=2)
        pg.draw.circle(hud, WHITE, (573, 48), 19, 4)
        pg.draw.lines(hud, GOLD, False, [(573, 36), (573, 48), (581, 52)], 4)
        center(hud, fit(self.sprites[6], 53), 807, 47)
        self.drops = [fit(self.sprites[8], i) for i in range(2, 33)]
        self.beads = [bead(d) for d in range(4, 37)]
        self.glow = circle_sprite((108, 241, 255, 77), 24)

    @lru_cache(240)
    def sprite(self, i, d, angle=0, flash=False):
        a = pg.transform.rotozoom(self.sprites[i], angle, d / max(self.sprites[i].get_size()))
        if flash:
            a.fill((62, 66, 76), special_flags=pg.BLEND_RGB_ADD)
        return a

    @lru_cache(50)
    def shadow(self, i, d, angle):
        shape = self.sprite(i, d, angle).copy()
        shape.fill((58, 0, 35, 76), special_flags=pg.BLEND_RGBA_MULT)
        return shape

    def controls(self, dst, muted, pos, menu=False):
        for rect in (SOUND, PAUSE):
            dst.blit(pill(62, 62, 'blue' if rect.collidepoint(pos) else 'hud'), rect.topleft)
        x, y = SOUND.center
        pg.draw.polygon(
            dst,
            WHITE,
            [
                (x - 15, y - 7),
                (x - 8, y - 7),
                (x + 1, y - 15),
                (x + 1, y + 11),
                (x - 8, y + 4),
                (x - 15, y + 4),
            ],
        )
        if muted:
            for d in (5, -5):
                pg.draw.line(dst, GOLD, (x + 10 + d, y - 7), (x + 10 - d, y + 3), 3)
        else:
            for r in (10, 16):
                pg.draw.arc(dst, WHITE, (x - r, y - r - 2, r * 2, r * 2), -0.82, 0.82, 3)
        x, y = PAUSE.center
        if menu:
            for dx in (-1, 1):
                for dy in (-1, 1):
                    pg.draw.lines(
                        dst,
                        WHITE,
                        False,
                        [
                            (x + dx * 5, y - 2 + dy * 12),
                            (x + dx * 13, y - 2 + dy * 12),
                            (x + dx * 13, y - 2 + dy * 4),
                        ],
                        4,
                    )
        else:
            for dx in (-10, 3):
                pg.draw.rect(dst, WHITE, (x + dx, y - 14, 7, 24), border_radius=3)

    def make_teeth(self):
        # Foreground occlusion follows the individual curved tooth edges in world space.
        upper = [
            (140, 200),
            (185, 198),
            (207, 181),
            (219, 177),
            (234, 182),
            (258, 181),
            (284, 171),
            (305, 154),
            (329, 161),
            (350, 162),
            (397, 154),
            (418, 146),
            (428, 154),
            (450, 162),
            (485, 169),
            (544, 171),
            (616, 170),
            (631, 164),
            (640, 151),
        ]
        lower = [
            (140, 474),
            (163, 487),
            (177, 512),
            (201, 519),
            (220, 531),
            (230, 544),
            (238, 549),
            (258, 552),
            (278, 559),
            (299, 569),
            (317, 583),
            (337, 576),
            (355, 578),
            (378, 582),
            (402, 590),
            (424, 600),
            (440, 612),
            (454, 605),
            (475, 601),
            (514, 599),
            (553, 601),
            (592, 605),
            (616, 610),
            (632, 617),
            (640, 629),
        ]
        fg = pg.Surface((1024, 640), pg.SRCALPHA)
        for edge, limit in ((upper, 80), (lower, 720)):
            points = [(128, limit), (128, edge[0][1])] + edge
            points += [(1280 - x, y) for x, y in reversed(points[:-1])]
            pg.draw.polygon(fg, WHITE, [(x - 128, y - 80) for x, y in points])
        fg.blit(self.mouth, (-128, -80), special_flags=pg.BLEND_RGBA_MULT)
        return fg

    @lru_cache(6)
    def tongue_frame(self, i):
        tile = self.tongue_sheet.subsurface((i % 8) * 512, (i // 8) * 152, 512, 152)
        scale = pg.transform.scale if self.lite else pg.transform.smoothscale
        return scale(tile, (1024, 304))

    def mouth_scene(self, dst, g):
        dst.blit(self.mouth, (0, 0))
        # Depth order: tongue, peeking germs, tooth silhouette, then surface debris.
        dst.set_clip((128, 344, 1024, 289))
        dst.blit(self.tongue_frame(int(g.tongue * 64)), (128, 344 + round(g.tongue_dip * 14)))
        dst.set_clip(None)
        for t in g.targets:
            if t.kind == PEEK:
                d = HIDES[t.slot][2]
                img = self.sprite(
                    PEEK,
                    92 + round(3 * sin(t.age * 8 + t.phase)) if t.exposed else 92,
                    (180 if d > 0 else 0) + round(sin(t.age * 5) * (12 if t.hit else 6)),
                    bool(t.hit and t.exposed),
                )
                center(dst, img, t.x, t.y)
        dst.blit(self.tooth_front, (128, 80))

    def menu(self, dst, app):
        pos = app.pos
        dst.blit(self.cover, (0, 0))
        for x, y, d, speed in self.fizz:
            y = (y - self.clock * speed) % 820 - 50
            if x < 235 or x > 1045 or 320 < y < 442:
                center(dst, self.bubbles[d], x + 24 * sin(y * 0.013), y)
        for i, (x, y) in enumerate(
            [(325, 88), (1000, 100), (622, 277), (192, 337), (1099, 398), (123, 582), (864, 155)]
        ):
            r = max(0, sin(self.clock * 3 + i * 5)) ** 5 * 21
            if r > 1:
                star(dst, x, y, r, WHITE, 4, 0.22)
        if app.scene == 'ranking':
            self.ranking(dst, app)
            return
        for i, (rect, name, sub) in enumerate(
            ((PLAY, '计分模式', '60 秒速冲高分'), (QUEST_BTN, '闯关模式', '三关挑战 BOSS'))
        ):
            hot = rect.collidepoint(pos)
            y = rect.y - (4 if hot else 0)
            dst.blit(
                pill(
                    *rect.size, ('hot' if hot else 'gold') if not i else ('hud' if hot else 'blue')
                ),
                (rect.x, y),
            )
            color = WHITE if i else '#86370c'
            label(dst, name, 32, rect.centerx, y + 29, color, 1, INK if i else '#fffbb2')
            label(dst, sub, 17, rect.centerx, y + 59, color)
        dst.blit(
            pill(*RANK_BTN.size, 'blue' if RANK_BTN.collidepoint(pos) else 'hud'), RANK_BTN.topleft
        )
        center(dst, self.sprite(14, 55, -8), RANK_BTN.x + 40, RANK_BTN.centery - 3)
        label(dst, '排行榜', 27, 661, 598, GOLD, 1)
        if app.optical:
            hint = '光枪模式    鼠标选择菜单    对局中右键暂停'
            label(dst, hint, 19, 640, 666, AQUA, 2)
        else:
            label(dst, '移动鼠标瞄准    按住左键冲洗', 19, 640, 666, WHITE, 2)
        self.controls(dst, app.audio.muted, pos, True)
        button(dst, LOBBY, '返回大厅', pos, True)

    def ranking(self, dst, app):
        dst.blit(self.veil, (0, 0))
        center(dst, self.sprite(14, 78, -10), 472, 61)
        label(dst, '本机排行榜', 44, 656, 60, GOLD, 4)
        for x, mode, title, metric in (
            (120, SCORE, '计分模式', '积分'),
            (660, QUEST, '闯关模式', '三关总用时'),
        ):
            rect = pg.Rect(x, 114, 500, 488)
            pg.draw.rect(dst, WHITE, rect, border_radius=34)
            gradient(dst, rect.inflate(-9, -9), '#086cb1', '#073279', 30)
            label(dst, title, 28, x + 209, 149, WHITE, 2)
            label(dst, 'TOP 10', 24, x + 338, 149, GOLD, 2)
            rank_x, value_x = x + 124, x + 341
            label(dst, '名次', 19, rank_x, 193, AQUA)
            label(dst, metric, 19, value_x, 193, AQUA)
            rows = app.ranks.rows[mode]
            for i in range(LIMIT):
                y = 230 + i * 37
                if i % 2 == 0:
                    pg.draw.rect(dst, '#105ba3', (x + 15, y - 16, 470, 33), border_radius=14)
                if i < 3 and i < len(rows):
                    medal = (GOLD, '#d6f4ff', '#ffb284')[i]
                    pg.draw.circle(dst, medal, (rank_x, y), 15)
                    label(dst, str(i + 1), 19, rank_x, y, INK)
                else:
                    label(dst, str(i + 1), 20, rank_x, y, WHITE)
                if i >= len(rows):
                    label(dst, '—', 18, value_x, y, '#65a9df')
                else:
                    value = str(rows[i]) if mode == SCORE else clock_text(rows[i])
                    label(dst, value, 22, value_x, y, GOLD if i < 3 else WHITE)
        button(dst, BACK, '返回首页', app.pos, True)
        if app.ranks.offline:
            label(dst, '本机存档不可用', 18, 970, 655, GOLD, 2)

    def hud(self, dst, g, pos, muted, optical=False):
        dst.blit(self.static_hud, (0, 0))
        if g.mode == SCORE:
            label(dst, '得分', 21, 117, 47)
            label(dst, str(g.points), 31 if g.points < 10000 else 26, 202, 46, GOLD, 1)
            label(dst, f'细菌 {g.kills}', 21, 895, 46, '#92ffcb')
            label(dst, f'污垢 {g.cleaned}', 21, 1008, 46, GOLD)
            title = '计分模式'
            hint = '瞄准自动喷水，连续清除可达成连击' if optical else '按住鼠标左键冲洗，连续清除可达成连击'
        else:
            label(dst, f'第 {g.level} 关', 28, 168, 46, GOLD, 1)
            label(dst, '已清除', 18, 880, 35)
            label(dst, f'{g.removed} / {g.total}', 23, 1005, 34, '#92ffcb')
            pg.draw.rect(dst, '#051f5a', (844, 53, 210, 14), border_radius=7)
            w = round(206 * g.removed / g.total)
            if w:
                pg.draw.rect(dst, '#14e8ac', (846, 55, w, 10), border_radius=5)
                pg.draw.rect(dst, '#99ffe1', (848, 56, max(1, w - 4), 3), border_radius=2)
            title = ('巨拳菌王', '疾风飞菌', '绿墨三兄弟')[g.level - 1]
            hint = (
                '冲掉巨拳菌王，清空所有目标',
                '追上疾风飞菌，清空全部目标',
                '消灭三只绿墨菌，喷水可洗掉绿色墨汁',
            )[g.level - 1]
        now = ceil(g.left)
        label(dst, f'{now//60:02}:{now%60:02}', 35, 663, 45, '#ff967c' if now <= 10 else WHITE, 1)
        self.controls(dst, muted, pos)
        if g.combo >= 2:
            label(dst, f'{g.combo} 连击', 27, 403, 46, GOLD, 3, '#ba3a31')
        else:
            label(dst, title, 24, 403, 46, WHITE, 3, '#a41e56')
        if g.time < 3.0 and not g.removed and not g.active:
            label(dst, hint, 18, 640, 515, WHITE, 2, '#7e1541')

    def modal(self, dst, app):
        g, scene, pos = app.g, app.scene, app.pos
        dst.blit(self.veil, (0, 0))
        center(dst, self.card, 640, 364)
        center(dst, self.sprite(14 if scene in ('next', 'finished') else 6, 103), 640, 115)
        primary = '再玩一次'
        if scene == 'paused':
            primary = '继续游戏'
            label(dst, '游戏暂停', 42, 640, 216, GOLD, 3)
            note = '速度越快，分数越高' if g.mode == SCORE else '清空所有目标即可过关'
            label(dst, note, 26, 640, 280)
            label(dst, '黄菌探头时可以冲洗，缩回时免疫', 21, 640, 321, AQUA)
            label(dst, '结束游戏将返回大厅，本局不计分' if app.optical else '松开鼠标后，已冲洗的进度会保留', 19, 640, 357, WHITE)
            label(dst, 'F11 全屏    M 声音    R 重新开始', 19, 640, 390)
        elif scene == 'failed':
            primary = '重新闯关'
            label(dst, f'第 {g.level} 关超时', 40, 640, 218, GOLD, 3)
            label(dst, f'还剩 {g.total-g.removed} 个目标', 34, 640, 297, WHITE, 2)
            label(dst, '连续通过三关才能进入用时榜', 22, 640, 373, AQUA)
        elif scene == 'next':
            primary = '下一关'
            label(dst, f'第 {g.level} 关通过！', 40, 640, 211, GOLD, 3)
            label(dst, f'本关用时  {clock_text(app.times[-1])}', 31, 640, 276, WHITE, 2)
            label(dst, f'累计用时  {clock_text(sum(app.times))}', 23, 640, 330, AQUA)
            label(dst, ('下一关 · 疾风飞菌', '下一关 · 绿墨三兄弟')[g.level - 1], 24, 640, 389)
        else:
            self.result(dst, app)
        button(dst, REPLAY, primary, pos)
        if scene == 'paused' and app.optical:
            button(dst, PAUSED_HOME, '返回首页', pos, True)
            button(dst, QUIT_GAME, '结束游戏', pos, True)
        else:
            button(dst, HOME, '返回首页', pos, True)

    def result(self, dst, app):
        g = app.g
        score = g.mode == SCORE
        title = '本次积分' if score else '三关总用时'
        value = f'{g.points} 分' if score else clock_text(sum(app.times))
        label(dst, title, 30, 640, 190, GOLD, 2)
        label(dst, value, 50, 640, 242, WHITE, 3)
        details = (
            f'细菌 {g.kills}    污垢 {g.cleaned}    最高连击 {g.best}'
            if score
            else '  +  '.join(f'{ms/1000:.3f} 秒' for ms in app.times)
        )
        label(dst, details, 19, 640, 294, WHITE)
        pg.draw.rect(dst, '#073779', (392, 322, 496, 95), border_radius=23)
        if app.ranks.offline:
            label(dst, '成绩未保存，暂时无法排名', 22, 640, 368, WHITE)
            return
        comparison = app.ranks.comparison(g.mode, app.rank)
        rank_x = 516 if comparison else 640
        label(dst, '本次排名', 19, rank_x, 346, AQUA)
        place = f'第 {app.rank} 名' if app.rank else '未上榜'
        label(dst, place, 31, rank_x, 384, GOLD)
        if comparison:
            position, other = comparison
            pg.draw.line(dst, '#3167a2', (636, 338), (636, 401), 2)
            label(dst, f'第 {position} 名', 19, 762, 346, AQUA)
            label(dst, f'{other} 分' if score else clock_text(other), 29, 762, 384, WHITE)
        elif app.rank == 1:
            for x in (535, 745):
                star(dst, x, 379, 16, GOLD, 5, 0.54)

    def burst(self, g, t, value):
        if g.mode == SCORE and t.kind != NEST:
            self.numbers.append((t.x, t.y, value, g.time))
        for i in range(24 if not self.lite else 14):
            a = self.rng.uniform(0, 2 * pi)
            v = self.rng.uniform(80, 305)
            self.particles.append(
                [
                    t.x,
                    t.y,
                    v * cos(a),
                    v * sin(a),
                    self.rng.uniform(0.32, 0.72),
                    self.rng.uniform(8, 23),
                    i % 3 + 1,
                ]
            )

    def effects(self, dst, g, dt, aim):
        if aim.trigger and aim.valid and dt:
            self.carry += dt * (85 if self.lite else 145)
            x, y = aim.point
            while self.carry > 1:
                self.carry -= 1
                a = self.rng.uniform(0, 2 * pi)
                speed = self.rng.uniform(65, 230 if g.active else 128)
                self.particles.append(
                    [
                        x,
                        y,
                        speed * cos(a),
                        speed * sin(a) - 83,
                        self.rng.uniform(0.15, 0.41),
                        self.rng.uniform(8, 21),
                        self.rng.choice((0, 0, 1, 4)),
                    ]
                )
        alive = []
        for p in self.particles:
            p[4] -= dt
            if p[4] <= 0:
                continue
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += (450 if p[6] != 1 else 40) * dt
            x, y = p[:2]
            d = max(2, int(p[5] * min(1, p[4] * 5)))
            if p[6] == 0:
                center(dst, self.drops[d - 2], x, y)
            elif p[6] == 4:
                center(dst, self.beads[d], x, y)
            elif p[6] == 1:
                center(dst, self.bubbles[max(8, d // 2 * 2)], x, y)
            else:
                star(dst, x, y, d * 0.7, GOLD if p[6] == 2 else WHITE)
            alive.append(p)
        self.particles = alive
        self.numbers = [k for k in self.numbers if g.time - k[3] < 0.85]
        for x, y, val, start in self.numbers:
            a = (g.time - start) / 0.85
            n = lettering('+' + str(val), 39, AQUA if val == 50 else GOLD, INK, 4)
            if a > 0.65:
                n = n.copy()
                n.set_alpha(round(255 * (1 - a) / 0.35))
            center(
                dst,
                n,
                x + (57 if y < 195 and x < 1100 else -57 if y < 195 else 0),
                y + 75 - 30 * a if y < 195 else y - 38 - 79 * a,
            )

    def health(self, dst, t, g, occupied):
        width = 106 if t.boss else 58
        x = round(t.x - width / 2)
        y = round(t.y - t.size * 0.50 - 12)
        if t.kind == PEEK and HIDES[t.slot][2] > 0:
            y = round(t.y + t.size * 0.5 + 3)
        # Separate the labels when the jet hits several overlapping germs.
        above = 29 if t.boss else 0
        box = pg.Rect(x - 3, y - above - 3, width + 6 + 8 * t.tier, 15 + above)
        down = t.kind == PEEK and HIDES[t.slot][2] > 0
        while (index := box.collidelist(occupied)) >= 0:
            if down:
                box.top = occupied[index].bottom
            else:
                box.bottom = occupied[index].top
        occupied.append(box)
        y = box.top + above + 3
        if t.boss:
            if t.attack_at - g.time < 0.76:
                label(dst, '喷射！', 17, t.x, y - 17, GOLD, 2, '#ab1250')
            else:
                label(dst, 'BOSS', 16, t.x, y - 16, GOLD, 2, '#891039')
        if not t.damage:
            return
        if g.mode == SCORE and t.tier:
            for i in range(t.tier):
                px = x + width + 6 + i * 7
                pg.draw.lines(dst, GOLD, False, [(px, y), (px + 4, y + 4), (px, y + 8)], 3)
        pg.draw.rect(dst, '#551631', (x - 2, y - 2, width + 4, 12), border_radius=5)
        w = ceil(width * (1 - t.damage))
        color = '#ff7334' if t.damage >= 0.6 else ('#ff3d6e' if t.boss else '#5ff53d')
        if t.kind == SPECIAL:
            color = '#ffb82e'
        pg.draw.rect(dst, color, (x, y, w, 8), border_radius=4)
        pg.draw.rect(dst, '#fff79b', (x + 1, y + 1, max(0, w - 2), 2), border_radius=1)

    @lru_cache(3)
    def straight_body(self, kind):
        # Source art points diagonally up and right. Keep its center fixed during bending.
        img = pg.transform.rotozoom(self.sprites[kind], -45, 1)
        box = img.get_bounding_rect()
        half = max(img.get_height() // 2 - box.top, box.bottom - img.get_height() // 2)
        return img.subsurface((0, img.get_height() // 2 - half, img.get_width(), 2 * half))

    @lru_cache(72)
    def wave_frame(self, kind, step):
        # Build each pose once at high resolution. A wave travels from head to tail.
        src = self.straight_body(kind)
        w, h = src.get_size()
        f = 2 * pi * step / (16 if self.lite else 24)
        out = pg.Surface((w, h + 40), pg.SRCALPHA)
        cycles = 1.35 if kind == SPIRAL else 0.94
        for x in range(w):
            u = x / w
            # Keep the face together and let the tail whip more than the head.
            bend = min(u, 0.76)
            amp = 18 - 16 * bend
            dy = round(amp * sin(f + 2 * pi * cycles * bend))
            out.blit(src, (x, 20 + dy), (x, 0, 1, h))
        stretch = 0.055 * sin(f * 2)
        return pg.transform.smoothscale(
            out, (round(w * (1 + stretch)), round((h + 40) * (1 - stretch)))
        )

    @lru_cache(128)
    def swimmer(self, kind, step, angle, size, flash):
        frame = self.wave_frame(kind, step)
        # Mirror left-swimming germs so their facial features stay upright.
        left = 90 < angle < 270
        img = pg.transform.rotozoom(frame, 180 - angle if left else angle, size / 165)
        if left:
            img = pg.transform.flip(img, True, False)
        if flash:
            img.fill((62, 66, 76), special_flags=pg.BLEND_RGB_ADD)
        return img

    @lru_cache(112)
    def bounce(self, kind, size, angle, squash, flash):
        img = self.sprite(kind, size, angle, flash)
        if not squash:
            return img
        w, h = img.get_size()
        return pg.transform.smoothscale(img, (w + squash, h - squash))

    def targets(self, dst, g):
        for t in g.targets:
            if t.kind == PEEK:
                continue
            f = t.age * (3.8 + 0.4 * t.tier) + t.phase
            size = t.size
            x, y = t.x, t.y
            flash = bool(t.hit and int(g.time * 18) % 2)
            if t.hit:
                x += sin(g.time * 90) * 4
            if t.kind in LONG_GERMS:
                steps = 16 if self.lite else 24
                step = round(t.swim_phase * steps / (2 * pi)) % steps
                angle = degrees(t.swim_angle) + (sin(g.time * 60) * 6 if t.hit else 0)
                size = round(size * min(1, 0.26 + t.age * 4))
                img = self.swimmer(t.kind, step, round(angle / 3) * 3 % 360, size, flash)
            elif t.germ:
                lean = -6 if t.vx > 0 else 6
                angle = sin(f) * (6 if t.boss else 14 if t.kind == BRANCH else 10)
                if not t.boss:
                    angle += lean
                if t.hit:
                    angle += sin(g.time * 60) * (5 if t.boss else 11)
                size *= min(1, 0.26 + t.age * 4)
                pulse = sin(2 * f) * (2 if t.boss else 3)
                if t.hit:
                    pulse += 4 * cos(g.time * 34)
                img = self.bounce(
                    t.kind, round(size), round(angle / 3) * 3, 2 * round(pulse), flash
                )
            else:
                angle = t.phase * 58
                if t.kind == NEST:
                    size *= (1 - 0.28 * t.damage) * (1 + 0.04 * cos(pi * t.age))
                    angle = 3 * sin(3 * t.age)
                else:
                    size *= (1 - 0.45 * t.damage) * min(1, 0.42 + t.age * 3)
                if t.hit:
                    angle += sin(g.time * 60) * 11
                size, angle = round(size / 3) * 3, round(angle / 4) * 4
                center(dst, self.shadow(t.kind, size, angle), x + 3, y + 6)
                img = self.sprite(t.kind, size, angle, flash)
            center(dst, img, x, y)
        occupied = []
        for t in g.targets:
            if t.germ and t.exposed and (t.damage or t.boss):
                self.health(dst, t, g, occupied)
        dirty = {t.slot for t in g.targets if not t.germ}
        for i, (x, y, size) in enumerate(SLOTS):
            if i not in dirty:
                r = max(0, sin(3 * g.time + i * 2)) ** 9 * 22
                if r > 1:
                    star(dst, x, y, r + 2, '#7fddff', 4, 0.26)
                    star(dst, x, y, r, WHITE, 4, 0.22)

    @lru_cache(12)
    def ink(self, diameter, angle):
        return pg.transform.rotozoom(self.sprites[13], angle, diameter / 302)

    def splashes(self, dst, g):
        for s in g.splats:
            size = s.size * min(1, 0.08 + s.age * 4) * (1 - 0.43 * s.rinsed / 0.22)
            img = self.ink(max(20, round(size / 10) * 10), s.angle)
            img.set_alpha(int(243 * min(1, (3.4 - s.age) / 0.75) * (1 - 0.77 * s.rinsed / 0.22)))
            center(dst, img, *s.center)

    def gun(self, dst, g, aim):
        x, y = aim.point
        ox, oy = 640, 743
        a = min(1.04, max(-1.04, atan2(x - ox, oy - y)))
        d = hypot(x - ox, y - oy)
        # Retract the tip near the lower incisors so even close targets are visible.
        reach = min(178, d * 0.48)
        if aim.trigger:
            reach -= 2 + 2 * sin(g.time * 53)
        sx, sy = ox + reach * sin(a), oy - reach * cos(a)
        if aim.trigger and aim.valid:
            dx, dy = x - sx, y - sy
            length = max(1, hypot(dx, dy))
            bend = min(62, abs(dx) * 0.14)

            def jet(u):
                wiggle = sin(u * pi) * (
                    2.9 * sin(g.time * 35 - u * 18) + 1.6 * sin(u * 53 - g.time * 56)
                )
                return (sx + dx * u + wiggle, sy + dy * u - bend * 4 * u * (1 - u))

            line = [jet(i / 32) for i in range(33)]
            for i in range(33):
                center(dst, self.beads[18 + i % 7], *line[i])
            for width, color in ((10, '#1bcbff'), (7, '#70ffff'), (4, '#e2ffff')):
                pg.draw.lines(dst, color, False, line, width)
            count = max(4, int(length / 10))
            for i in range(count):
                u = (i + g.time * 86) % count / count
                px, py = jet(u)
                a1 = sin(i * 47 + g.time * 20)
                strength = sin(pi * u)
                px += strength * a1 * 17
                py += strength * cos(i * 83 + g.time * 23) * 15
                if i % 4 == 0:
                    center(dst, self.bubbles[14 + 2 * (i % 5)], px, py)
                elif i % 4 != 1:
                    center(dst, self.beads[8 + int((1 + a1) * 6)], px, py)
                else:
                    pg.draw.circle(dst, WHITE, (px, py), 3)
            center(dst, self.glow, x, y)
            for i in range(9):
                a1 = g.time * 6 + i * pi * 2 / 9
                r = 19 + 12 * sin(g.time * 32 + i * 27)
                pg.draw.line(
                    dst,
                    WHITE,
                    (x + 6 * cos(a1), y + 6 * sin(a1)),
                    (x + r * cos(a1), y + r * sin(a1)),
                    3,
                )
        nozzle = self.sprite(7, 210, -round(degrees(a)))
        center(dst, nozzle, sx - 102 * sin(a), sy + 102 * cos(a))

    def cursor(self, dst, aim, on_target, optical=False):
        x, y = aim.point
        if not aim.valid:
            return
        if optical:
            optical_cursor(dst, aim.point, on_target)
            return
        r = 31 if aim.trigger else 25
        color = GOLD if on_target else WHITE
        for col, w in [(INK, 5), (color, 3)]:
            if aim.trigger:
                for j in range(4):
                    a = pi / 2 * j
                    pg.draw.arc(
                        dst,
                        col,
                        (x - r - w // 2, y - r - w // 2, 2 * r + w, 2 * r + w),
                        a - 0.36,
                        a + 0.36,
                        w,
                    )
            else:
                pg.draw.circle(dst, col, (x, y), r + w // 2, w)
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                pg.draw.line(
                    dst,
                    col,
                    (x + dx * (r - 6), y + dy * (r - 6)),
                    (x + dx * (r + 7), y + dy * (r + 7)),
                    w,
                )
        pg.draw.circle(dst, INK, (x, y), 5)
        pg.draw.circle(dst, color, (x, y), 3)

    def field(self, dst, g, aim, pos, muted, dt, playing, optical=False):
        self.mouth_scene(dst, g)
        self.targets(dst, g)
        self.splashes(dst, g)
        self.gun(dst, g, aim)
        self.effects(dst, g, dt, aim)
        self.hud(dst, g, pos, muted, optical)
        if playing and (optical or not (SOUND.collidepoint(pos) or PAUSE.collidepoint(pos))):
            self.cursor(dst, aim, g.aim_at(aim), optical)
