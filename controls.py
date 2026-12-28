"""Aim adapters. UDP is optional and only listens on loopback."""

import json
import math
import socket
import time

from game import Aim, W, H


def mouse(point, pressed):
    x, y = point
    return Aim(x / W, y / H, pressed, 0 <= x < W and 0 <= y < H)


class Gun:
    def __init__(self, port):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1', port))
        self.sock.setblocking(False)
        self.last = -1
        self.x = self.y = 0.5
        self.fire = None

    def sample(self, pressed):
        for _ in range(64):
            try:
                data = self.sock.recv(1024)
            except BlockingIOError:
                break
            except OSError:
                self.last = -1
                break
            try:
                obj = json.loads(data)
                x, y = float(obj['x']), float(obj['y'])
                if not math.isfinite(x + y) or not (0 <= x <= 1 and 0 <= y <= 1):
                    self.last = -1
                    continue
                self.x, self.y = x, y
                self.fire = obj.get('fire')
                self.last = time.monotonic()
            except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
                continue
        live = time.monotonic() - self.last < 0.15
        trigger = pressed if self.fire is None else self.fire is True
        return Aim(self.x, self.y, live and trigger, live)
