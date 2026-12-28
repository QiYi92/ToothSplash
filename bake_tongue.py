"""Build the animated tongue asset from a procedural surface. Developer tool only.
Requires numpy and pygame. No data files are read.
"""

from pathlib import Path
import numpy as np
from pygame import image, Surface, SRCALPHA

# Positions in 1280 x 720 world space. A moving central groove separates two soft lobes.
FRAMES = 64
WIDTH, HEIGHT = 512, 152
y, x = np.mgrid[0:HEIGHT, 0:WIDTH].astype('float32') * 2
y += 344
x -= 512
rng = np.random.default_rng(624)
noise = rng.normal(0, 1, (HEIGHT, WIDTH)).astype('float32')


def frame(a):
    sway = np.sin(a)
    lift = (1 + np.sin(2 * a - 0.6)) * 0.5
    tip = 88 * sway * np.clip((646 - y) / 237, 0, 1) * np.exp(-((x / 341) ** 4))
    u = (x - tip) / 465
    ridge = (
        423
        - 31 * lift
        + 94 * u**4
        + 36 * u**2
        + 29 * np.exp(-19 * u**2)
        + 42 * u * np.cos(a) * (1 - u * u)
    )
    depth = np.clip((y - ridge) / 184, 0, 1.6)
    z = np.sqrt(np.maximum(0.00001, depth * (2 - depth))) * (1 - 0.5 * u * u)
    z -= 0.098 * np.exp(-125 * u * u) * np.exp(-1.8 * depth)
    # Front-facing surface gradients and a wet specular highlight.
    ny, nx = np.gradient(z * 83)
    norm = np.sqrt(1 + nx * nx + ny * ny)
    light = np.clip((0.82 + 0.27 * ny - 0.12 * nx) / norm, 0, 1)
    fx = (x - tip * 0.82) * 0.5
    fy = (y - ridge) * 0.5
    grain = noise[np.int32(fy) % HEIGHT, np.int32(fx) % WIDTH]
    gloss = np.exp(-((ny - 0.84) ** 2 * 46 + (nx - 0.015) ** 2 * 10))
    gloss *= 0.13 + 0.86 * np.exp(-((u + 0.34) ** 2) * 43) + 0.57 * np.exp(-((u - 0.35) ** 2) * 54)
    gloss *= np.clip(0.91 + 0.19 * grain, 0.1, 1.2)
    core = np.exp(-((u - 0.38) ** 2 + 0.85 * (depth - 0.57) ** 2) * 4)
    edge = np.clip(1 - depth * 6, 0, 1)
    dim = np.clip((y - 540) / 100, 0, 1) ** 2
    glow = 0.37 * light + 0.61 * z + 0.019 * grain + 0.084 * core - 0.38 * dim
    r = 140 + glow * 136 + edge * 56 + gloss * 85
    g = 4 + glow * 83 + edge * 23 + gloss * 111
    b = 52 + glow * 81 + edge * 38 + gloss * 122
    alpha = np.clip((y - ridge + 0.5) * 0.55, 0, 1) * 255
    pixels = np.clip(np.dstack((r, g, b, alpha)), 0, 255).astype('uint8')
    return image.frombytes(pixels.tobytes(), (WIDTH, HEIGHT), 'RGBA')


if __name__ == '__main__':
    sheet = Surface((WIDTH * 8, HEIGHT * 8), SRCALPHA)
    for i in range(FRAMES):
        sheet.blit(frame(i * np.pi * 2 / FRAMES), ((i % 8) * WIDTH, (i // 8) * HEIGHT))
    image.save(sheet, str(Path(__file__).parent / 'assets' / 'tongue.png'))
