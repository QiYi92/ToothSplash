"""Windows / Debian 12 launcher for Tooth Splash."""

import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "linear")
import argparse
import sys
import time

import pygame as pg
from game import Round, Aim, W, H, SCORE, QUEST, LEVELS
from ranking import Ranks
from controls import Gun, mouse
from art import (
    Art,
    ASSETS,
    PLAY,
    QUEST_BTN,
    RANK_BTN,
    BACK,
    REPLAY,
    HOME,
    PAUSED_HOME,
    QUIT_GAME,
    LOBBY,
    SOUND,
    PAUSE,
    camera_preview,
    PREVIEW,
    preparation,
    optical_cursor,
    optical_hint,
    label,
)


class Audio:
    def __init__(self, mute):
        self.muted = mute
        self.sounds = {}
        self.flowing = False
        try:
            pg.mixer.init(44100, -16, 2, 512)
            pg.mixer.set_reserved(1)
            for key, vol in [('jet', 0.44), ('pop', 0.83), ('win', 0.58)]:
                sound = pg.mixer.Sound(str(ASSETS / (key + '.wav')))
                sound.set_volume(vol)
                self.sounds[key] = sound
        except (pg.error, OSError):
            self.sounds.clear()
            self.muted = True

    def play(self, name):
        if self.sounds and not self.muted:
            self.sounds[name].play()

    def flow(self, on):
        if not self.sounds:
            return
        on = on and not self.muted
        if on != self.flowing:
            self.flowing = on
            if on:
                pg.mixer.Channel(0).play(self.sounds['jet'], loops=-1, fade_ms=30)
            else:
                pg.mixer.Channel(0).fadeout(45)

    def toggle(self):
        if self.sounds:
            self.muted = not self.muted
            if self.muted:
                pg.mixer.stop()
            else:
                self.play('pop')


class App:
    def __init__(self, args):
        self.args = args
        self.optical = getattr(args, 'lightgun', False)
        self.camera = None
        self.debug = getattr(args, 'camera_debug', False)
        self.preview_camera = None
        self.gun = Gun(args.udp) if args.udp else None
        pg.display.init()
        pg.font.init()
        pg.display.set_caption('冲牙大作战')
        self.fullscreen = args.fullscreen
        self.open_display()
        self.saved_size = self.display.get_size()
        self.saved_pos = None
        self.window = (
            pg.Window.from_display_module()
            if hasattr(getattr(pg, 'Window', None), 'from_display_module')
            else None
        )
        if self.window and not self.fullscreen and os.name == 'nt':
            # Start on the landscape primary display even if the cursor is on a portrait display.
            dw, dh = pg.display.get_desktop_sizes()[0]
            w, h = self.saved_size
            scale = min(1, (dw - 32) / w, (dh - 80) / h)
            ww, wh = round(w * scale), round(h * scale)
            self.window.size = (ww, wh)
            self.window.position = ((dw - ww) // 2, (dh - wh) // 2)
        self.art = Art(args.lite)
        self.audio = Audio(args.mute)
        self.scene = 'menu'
        self.running = True
        self.block = False
        self.aim = Aim(0.5, 0.5)
        self.pos = (640, 360)
        self.skip_focus = 0
        self.left_down = False
        self.space = False
        self.stats = False
        self.ranks = Ranks(getattr(args, 'database', None))
        self.times = []
        self.rank = None
        self.g = None
        pg.key.stop_text_input()
        self.reading = None
        self.wait_for_aim = False
        self.prepare = 0
        self.last_lock = 0
        if self.optical or (self.debug and sys.platform.startswith('linux')):
            from lightgun.camera import Camera
            sensor = Camera(self.viewport, preview=self.debug, track=self.optical)
            if self.optical:
                self.camera = sensor
                self.reading = self.camera.read()
            if self.debug:
                self.preview_camera = sensor

    def open_display(self):
        flags = pg.FULLSCREEN if self.fullscreen else pg.RESIZABLE
        dw, dh = map(int, getattr(self.args, 'resolution', '1280x720').split('x'))
        self.display = pg.display.set_mode((dw, dh), pg.SCALED | flags, vsync=0)
        rect = self.display.get_rect()
        if self.optical:
            from lightgun.rim import BOX
            # Match the 22 px stroke centred on BOX in the 1920 × 1080 V1.3 demo.
            l, t, _, _ = BOX
            scale = dw/1920
            x, y = round((l-11)*scale), round((t-11)*scale)
            self.border = rect.inflate(-2*x, -2*y)
            self.stroke = round(22*scale)
            rect = self.border.inflate(-2*self.stroke, -2*self.stroke)
            # A transparent blue falloff over the artwork preserves the narrow
            # white ridge seen by V1.3, even when a bright tooth touches the edge.
            self.edges = []
            depth = round(32*scale)
            tint = pg.Surface((1, depth), pg.SRCALPHA)
            for i in range(depth):
                alpha = round(216 * min(1, (depth-i)/(depth*.65)))
                tint.set_at((0,i), (0, 65, 164, alpha))
            for angle, length, at in ((0,rect.w,(0,0)), (180,rect.w,(0,rect.h-depth)),
                                      (90,rect.h,(0,0)), (-90,rect.h,(rect.w-depth,0))):
                self.edges.append((pg.transform.rotate(pg.transform.scale(tint,(length,depth)),angle), at))
        self.viewport = (rect.x/dw, rect.y/dh, rect.w/dw, rect.h/dh)
        self.output = self.display.subsurface(rect)
        self.screen = self.output if rect.size == (W,H) else pg.Surface((W,H)).convert()

    def present(self):
        dst = self.output
        if self.debug:
            rgb = self.preview_camera.preview_frame() if self.preview_camera else None
            camera_preview(self.screen, rgb)
            # Keep the reticle above the inset when aiming at the lower right.
            if self.scene == 'playing' and self.aim.valid and PREVIEW.inflate(80,80).collidepoint(self.aim.point):
                self.art.cursor(self.screen, self.aim, self.g.aim_at(self.aim), self.optical)
            elif self.scene == 'menu' and self.camera and self.reading.point:
                u,v = self.reading.point
                optical_cursor(self.screen, (u*W,v*H))
        if self.screen is not dst:
            pg.transform.scale(self.screen, dst.get_size(), dst)
        if self.optical:
            for strip, at in self.edges:
                dst.blit(strip, at)
            pg.draw.rect(self.display, 'white', self.border, self.stroke)
        pg.display.flip()

    def pointer(self, pos):
        x, y = self.output.get_offset()
        return ((pos[0]-x)*W//self.output.get_width(), (pos[1]-y)*H//self.output.get_height())

    def close(self):
        self.audio.flow(False)
        if self.camera:
            self.camera.close()
        elif self.preview_camera:
            self.preview_camera.close()
        if self.gun:
            self.gun.sock.close()

    def transition(self, scene):
        self.audio.flow(False)
        self.scene = scene
        self.block = True
        self.aim.trigger = False
        if self.camera and scene == 'playing':
            # Don't reuse an observation made on a menu, even on resume.
            self.camera.invalidate()
            self.wait_for_aim = True
            self.prepare = 2.0 if self.g.time == 0 else 0
            self.aim = Aim(.5, .5, False, False)

    def start(self, level=0):
        if level <= 1:
            self.times = []
        self.g = Round(level=level)
        self.rank = None
        self.art.particles.clear()
        self.art.numbers.clear()
        self.audio.play('pop')
        self.transition('playing')

    def finish(self):
        g = self.g
        scene = 'finished'
        if g.mode == SCORE:
            self.rank = self.ranks.record(SCORE, g.points)
        elif g.cleared:
            self.times.append(round(g.time * 1000))
            if g.level < len(LEVELS):
                scene = 'next'
            else:
                self.rank = self.ranks.record(QUEST, sum(self.times))
        else:
            scene = 'failed'
        self.transition(scene)
        if scene != 'failed':
            self.audio.play('win')

    def confirm(self):
        if self.scene == 'paused':
            self.transition('playing')
        elif self.scene == 'next':
            self.start(self.g.level + 1)
        elif self.scene == 'menu':
            self.start()
        elif self.scene in ('finished', 'failed'):
            self.start(1 if self.g.mode == QUEST else 0)
        elif self.scene == 'ranking':
            self.transition('menu')

    def toggle_display(self):
        if self.window and not self.fullscreen:
            self.saved_size = self.window.size
            self.saved_pos = self.window.position
        pg.display.toggle_fullscreen()
        self.fullscreen = not self.fullscreen
        if self.window and not self.fullscreen:
            self.window.size = self.saved_size
            if self.saved_pos is None:
                dw, dh = pg.display.get_desktop_sizes()[0]
                self.saved_pos = (max(0, (dw - W) // 2), max(30, (dh - H) // 2))
            self.window.position = self.saved_pos
        self.skip_focus = time.monotonic() + 0.3

    def click(self, pos):
        if self.scene in ('menu', 'playing'):
            if SOUND.collidepoint(pos):
                self.audio.toggle()
                self.block = True
            elif PAUSE.collidepoint(pos):
                if self.scene == 'playing':
                    self.transition('paused')
                else:
                    self.toggle_display()
            elif self.scene == 'menu':
                if LOBBY.collidepoint(pos):
                    self.running = False
                elif PLAY.collidepoint(pos):
                    self.start()
                elif QUEST_BTN.collidepoint(pos):
                    self.start(1)
                elif RANK_BTN.collidepoint(pos):
                    self.transition('ranking')
        elif self.scene == 'ranking':
            if BACK.collidepoint(pos):
                self.transition('menu')
        elif REPLAY.collidepoint(pos):
            self.confirm()
        elif self.optical and self.scene == 'paused':
            if QUIT_GAME.collidepoint(pos):
                self.running = False
            elif PAUSED_HOME.collidepoint(pos):
                self.transition('menu')
        elif HOME.collidepoint(pos):
            self.transition('menu')

    def handle(self, e):
        if e.type == pg.QUIT:
            self.running = False
        elif e.type == pg.WINDOWFOCUSLOST:
            self.left_down = self.space = False
            if self.scene == 'playing' and time.monotonic() > self.skip_focus:
                self.transition('paused')
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 3 and self.camera and self.scene == 'playing':
            self.transition('paused')
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
            self.left_down = True
            self.click(self.pointer(e.pos))
        elif e.type == pg.MOUSEBUTTONUP and e.button == 1:
            self.left_down = False
        elif e.type == pg.KEYUP and e.key == pg.K_SPACE:
            self.space = False
        elif e.type == pg.KEYDOWN:
            if e.key == pg.K_F11:
                self.toggle_display()
            elif e.key == pg.K_F3:
                self.stats = not self.stats
            elif e.key == pg.K_m:
                self.audio.toggle()
            elif e.key == pg.K_r and self.scene in ('playing', 'paused', 'finished', 'failed', 'next'):
                self.start(1 if self.g.mode == QUEST else 0)
            elif e.key == pg.K_SPACE:
                self.space = True
            elif e.key == pg.K_RETURN:
                self.confirm()
            elif self.scene == 'menu' and e.key in (pg.K_1, pg.K_2, pg.K_3):
                self.click((PLAY, QUEST_BTN, RANK_BTN)[e.key - pg.K_1].center)
            elif e.key in (pg.K_ESCAPE, pg.K_p):
                if self.scene == 'playing':
                    self.transition('paused')
                elif self.scene == 'paused':
                    self.transition('playing')
                elif e.key == pg.K_ESCAPE:
                    if self.scene == 'menu':
                        self.running = False
                    else:
                        self.transition('menu')

    def frame(self, dt, pos):
        if self.camera:
            self.display.fill('#050b15')
            self.reading = self.camera.read()
        pos = self.pointer(pos)
        self.pos = pos
        self.art.clock += dt
        ui = SOUND.collidepoint(pos) or PAUSE.collidepoint(pos)
        playing = self.scene == 'playing'
        visible = self.optical or not playing or ui
        if pg.mouse.get_visible() != visible:
            pg.mouse.set_visible(visible)
        held = self.left_down or self.space
        if self.camera:
            point = self.reading.point if playing else None
            if point:
                self.prepare = max(0, self.prepare - dt)
                self.wait_for_aim = self.prepare > 0
                self.last_lock = time.monotonic()
            if playing and self.wait_for_aim:
                dt = 0
            aim = Aim(*point, not self.wait_for_aim, True) if point else Aim(.5, .5, False, False)
        else:
            aim = self.gun.sample(held) if self.gun else mouse(pos, held and not ui)
            if not held and not aim.trigger:
                self.block = False
            if not playing or self.block or not aim.valid:
                aim.trigger = False
        if self.scene in ('menu', 'ranking'):
            self.art.menu(self.screen, self)
            if self.scene == 'menu' and self.camera and self.reading.point:
                u, v = self.reading.point
                optical_cursor(self.screen, (u*W, v*H))
            return
        if playing:
            self.aim = aim
            self.audio.flow(aim.trigger)
            remaining = dt
            while remaining > 1e-7 and not self.g.done:
                h = min(remaining, 1 / 60)
                self.g.step(h, aim)
                remaining -= h
                for name, t, value in self.g.events:
                    if name == 'pop':
                        self.art.burst(self.g, t, value)
                    self.audio.play('pop')
            if self.g.done:
                self.finish()
                playing = False
        self.art.field(
            self.screen, self.g, self.aim, pos, self.audio.muted, dt if playing else 0,
            playing and not self.wait_for_aim,
            optical=self.optical,
        )
        if self.camera and playing and self.wait_for_aim and aim.valid:
            preparation(self.screen, aim, self.prepare)
        elif self.camera and playing and not aim.valid:
            if self.wait_for_aim or time.monotonic() - self.last_lock > .5:
                optical_hint(self.screen, self.reading, self.wait_for_aim)
        if self.gun and playing and not aim.valid:
            label(self.screen, '等待水枪坐标', 22, 640, 310, stroke=3)
        if not playing:
            self.art.modal(self.screen, self)
        if self.args.rim and playing and not self.optical:
            pg.draw.rect(self.screen, 'white', (13, 9, 1254, 702), 14)

    def run(self):
        clock = pg.time.Clock()
        while self.running:
            dt = min(0.25, clock.tick(30 if self.args.lite else 60) * 0.001)
            for event in pg.event.get():
                self.handle(event)
            if not self.running:
                break
            self.frame(dt, pg.mouse.get_pos())
            if self.stats:
                label(self.screen, f'{clock.get_fps():.1f} FPS', 17, 85, 685, stroke=2)
                if self.camera:
                    label(self.screen, f'V1.3   {self.reading.edges} EDGES', 17, 1135, 515 if self.debug else 685, stroke=2)
            self.present()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--fullscreen', action='store_true')
    parser.add_argument('--resolution', default='1280x720',
                        choices=('960x540', '1280x720', '1600x900', '1920x1080'))
    parser.add_argument('--lite', action='store_true', help='30 fps and fewer particles')
    parser.add_argument('--mute', action='store_true')
    parser.add_argument('--camera-debug', action='store_true', help='Live USB camera inset')
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--udp', type=int, help='optional localhost gun input port')
    inputs.add_argument('--lightgun', action='store_true', help='V1.3 USB camera with auto fire')
    parser.add_argument('--rim', action='store_true', help='draw local tracker white rim')
    app = None
    try:
        app = App(parser.parse_args())
        app.run()
    finally:
        if app:
            app.close()
        pg.quit()


if __name__ == '__main__':
    main()
