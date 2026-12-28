"""Device independent simulation of a single 60-second round."""

from dataclasses import dataclass
from math import sin, cos, hypot, pi, atan2
import random

W, H = 1280, 720
DURATION = 60
SCORE, QUEST = 'score', 'quest'
BOSS1, BOSS2, BOSS3, PEEK = 9, 10, 11, 12
# Sprite IDs in deposits.png, shapes.png and ovals.png. A nest is one of the tooth deposits.
CHOCOLATE, GUM, CARAMEL, DONUT, NEST = 15, 16, 17, 18, 19
ROD, SPIRAL, BRANCH, CYAN, PINK, SPECIAL = range(20, 26)
LONG_GERMS = (ROD, SPIRAL, SPECIAL)
HATCH_INTERVAL = 2.0
HATCH_LIMIT = 10
NEST_COOLDOWN = 12.0
# Ordinary materials and points, sampled without replacement until the bag is empty.
MATERIALS = {3: 120, 4: 80, 5: 90, CHOCOLATE: 130, GUM: 160, CARAMEL: 140, DONUT: 100}
MOBILE_SIZES = {0: 81, 1: 91, 2: 95, ROD: 95, SPIRAL: 96, BRANCH: 99, CYAN: 96, PINK: 94}
# Base quotas for moving germs, peekers, deposits and bosses. Hatchlings are counted separately.
LEVELS = ((7, 2, 7, 1), (12, 3, 10, 1), (17, 5, 14, 3))
# Maximum on screen at once. Level 0 is score attack.
CAPS = ((5, 2, 9), (4, 1, 6), (5, 2, 7), (5, 2, 8))
SPEEDS = (86, 145, 211, 285)
PEEK_RATES = (0.84, 1.06, 1.38, 1.76)
# x, tooth edge y, direction out of hiding
HIDES = (
    (346, 161, 1),
    (529, 171, 1),
    (741, 171, 1),
    (910, 159, 1),
    (342, 580, -1),
    (520, 601, -1),
    (749, 601, -1),
    (937, 577, -1),
)
# x, y, size in logical pixels. Slots follow mouth.png.
SLOTS = (
    (112, 179, 58),
    (248, 131, 78),
    (402, 119, 66),
    (627, 129, 87),
    (851, 117, 80),
    (1099, 165, 72),
    (106, 501, 73),
    (246, 604, 69),
    (421, 640, 88),
    (782, 654, 78),
    (956, 603, 75),
    (1159, 518, 71),
)

# Seconds of continuous contact, damage accumulates between hits.
CONTACT = {
    0: 0.28,
    1: 0.36,
    2: 0.43,
    3: 0.94,
    4: 0.68,
    5: 0.76,
    CHOCOLATE: 1.0,
    GUM: 1.25,
    CARAMEL: 1.10,
    DONUT: 0.84,
    NEST: 6.0,
    SPECIAL: 0.34,
    ROD: 0.30,
    CYAN: 0.32,
    SPIRAL: 0.35,
    PINK: 0.35,
    BRANCH: 0.36,
    PEEK: 0.26,
    BOSS1: 4.4,
    BOSS2: 3.7,
    BOSS3: 3.6,
}


@dataclass
class Aim:
    # normalized coordinates, origin at top left
    u: float
    v: float
    trigger: bool = False
    valid: bool = True

    @property
    def point(self):
        return self.u * W, self.v * H


@dataclass(eq=False)
class Target:
    x: float
    y: float
    kind: int
    size: int
    phase: float = 0
    vx: float = 0
    vy: float = 0
    age: float = 0
    damage: float = 0
    hit: float = 0
    falling: bool = False
    slot: int = -1
    tier: int = 0
    exposed: bool = True
    attack_at: float = 999
    countered: bool = False
    produced: int = 0
    origin: tuple = ()
    heading: float = pi / 4

    def __post_init__(self):
        if self.kind in LONG_GERMS and self.vx:
            self.heading = atan2(-self.vy, self.vx)

    def steer(self, dt, vertical):
        # Follow the swimming direction by the shortest turn, including wall rebounds.
        goal = atan2(-vertical, self.vx)
        delta = (goal - self.heading + pi) % (2 * pi) - pi
        self.heading += max(-8 * dt, min(8 * dt, delta * min(1, 12 * dt)))

    @property
    def swim_phase(self):
        rate = 10.6 if self.kind == SPECIAL else 7.2 + self.tier * 0.85
        return self.age * rate + self.phase

    @property
    def swim_angle(self):
        return self.heading + 0.13 * sin(self.swim_phase)

    @property
    def next_hatch(self):
        if self.kind != NEST or self.produced >= HATCH_LIMIT:
            return None
        return max(0.0, (self.produced + 1) * HATCH_INTERVAL - self.age)

    @property
    def germ(self):
        return self.kind != NEST and self.kind not in MATERIALS

    @property
    def boss(self):
        return self.kind in (BOSS1, BOSS2, BOSS3)

    @property
    def group(self):
        if self.kind == SPECIAL:
            return 4
        if self.boss:
            return 3
        if self.kind == PEEK:
            return 1
        return 0 if self.germ else 2

    @property
    def value(self):
        if self.boss:
            return 500
        if self.kind == NEST:
            return 2000
        if self.kind == SPECIAL:
            return 30
        if not self.germ:
            return MATERIALS[self.kind]
        if self.kind == PEEK:
            return 100 + 50 * self.tier
        return 60 + 40 * self.tier

    def aim_distance(self, x, y):
        dx, dy = x - self.x, y - self.y
        if self.kind in LONG_GERMS:
            # Follow the animated spine. The radius includes the sideways tail wave.
            theta = self.swim_angle
            ux, uy = cos(theta), -sin(theta)
            reach = self.size * 0.46
            along = max(-reach, min(reach, dx * ux + dy * uy))
            return hypot(dx - ux * along, dy - uy * along) / (self.size * 0.21 + 11)
        return hypot(dx, dy) / (self.size * 0.46 + 11)

    def peek(self):
        x, edge, direction = HIDES[self.slot]
        cycle = (self.age * PEEK_RATES[self.tier] + self.phase) % 3.5
        u = min(1, max(0, min((cycle - 0.94) / 0.48, (3.12 - cycle) / 0.48)))
        u = u * u * (3 - 2 * u)
        self.x = x + 5 * sin(cycle * 2 * pi / 3.5)
        self.y = edge + direction * (-21 + 65 * u)
        self.exposed = u >= 0.86


@dataclass
class Splat:
    x: float
    y: float
    origin: tuple
    size: int
    angle: int
    age: float = 0
    rinsed: float = 0

    @property
    def alive(self):
        return self.age < 3.4 and self.rinsed < 0.22

    @property
    def center(self):
        k = min(1, self.age / 0.23)
        return (
            self.x * k + self.origin[0] * (1 - k),
            self.y * k + self.origin[1] * (1 - k) + 6 * self.age**2,
        )


class Round:
    def __init__(self, seed=None, level=0):
        self.rng = random.Random(seed)
        self.level = level
        self.mode = QUEST if level else SCORE
        self.limits = LEVELS[level - 1] if level else None
        self.time = 0
        self.points = self.kills = self.cleaned = 0
        self.combo = self.best = 0
        self.last_hit = -10
        self.targets = []
        self.spawned = [0] * 4
        self.hatched = 0
        self.nest_ready = 0.0
        self.material_bag = []
        self.germ_bag = []
        self.next_spawn = [0.0] * 3
        self.active = None
        self.events = []
        self.splats = []
        self.washing = False
        self.tongue = 0.0
        self.tongue_dip = 0.0
        if level:
            for i in range(self.limits[3]):
                self.boss(i)
        for group, count in enumerate(CAPS[level]):
            for _ in range(count):
                self.spawn(group, initial=True)

    @property
    def left(self):
        return max(0, DURATION - self.time)

    @property
    def total(self):
        return sum(self.limits) + self.hatched if self.limits else 0

    @property
    def removed(self):
        return self.kills + self.cleaned

    @property
    def cleared(self):
        return self.mode == QUEST and self.removed == self.total

    @property
    def done(self):
        return not self.left or self.cleared

    def boss(self, i):
        size, speed = [(198, 92), (156, 356), (141, 43)][self.level - 1]
        x, y = [(640, 349), (640, 345), (296 + 344 * i, 332 + 48 * (i % 2))][self.level - 1]
        t = Target(
            x,
            y,
            BOSS1 + self.level - 1,
            size,
            i * 2.1,
            speed * (-1) ** i,
            (33, 110, 22)[self.level - 1],
            age=1,
        )
        if self.level == 3:
            t.attack_at = 2.6 + i * 2.6
        self.targets.append(t)
        self.spawned[3] += 1

    def draw_kind(self, bag, pool):
        if not bag:
            bag.extend(pool)
            self.rng.shuffle(bag)
        return bag.pop()

    def deposit(self, slots):
        free = [i for i in range(len(SLOTS)) if i not in slots]
        if self.time + 1e-8 >= self.nest_ready:
            # Prefer teeth that can fit the whole nest.
            large = [i for i in free if i in (1, 2, 5, 7, 8, 9, 10)]
            idx = self.rng.choice(large or free)
            self.nest_ready = float('inf')
            x, y, _ = SLOTS[idx]
            return Target(x, y, NEST, 98, slot=idx)
        if self.mode == SCORE and self.nest_ready < float('inf') and len(slots) >= CAPS[0][2] - 1:
            return None  # Keep one slot for the next nest.
        idx = self.rng.choice(free)
        x, y, size = SLOTS[idx]
        kind = self.draw_kind(self.material_bag, MATERIALS)
        return Target(x, y, kind, size, self.rng.uniform(-0.38, 0.38), slot=idx)

    def hatch(self, nest):
        # Each live nest owns its clock and lifetime counter. Spawned germs outlive their nest.
        nest.produced += 1
        self.hatched += 1
        direction = 1 if nest.produced % 2 else -1
        if nest.x > W * 0.75:
            direction = -1
        elif nest.x < W * 0.25:
            direction = 1
        germ = Target(
            nest.x,
            nest.y,
            SPECIAL,
            90,
            self.rng.uniform(0, 6.28),
            direction * 172,
            80 if nest.y < H / 2 else -80,
            origin=(nest.x, nest.y),
            exposed=False,
        )
        self.targets.append(germ)
        self.events.append(('hatch', germ, 0))

    def spawn(self, group, initial=False):
        if self.limits and self.spawned[group] >= self.limits[group]:
            return
        rng = self.rng
        live = [t for t in self.targets if t.group == group]
        if len(live) >= CAPS[self.level][group]:
            return
        slots = {t.slot for t in live}
        if group == 2:
            t = self.deposit(slots)
            if t is None:
                return
        else:
            tier = rng.randrange((4, 2, 3, 4)[self.level])
            if group == 1:
                idx = rng.choice(
                    [
                        i
                        for i in range(len(HIDES))
                        if i not in slots and (not live or HIDES[i][2] != HIDES[live[0].slot][2])
                    ]
                )
                phase = 1.65 if not self.spawned[1] else rng.uniform(0, 0.75)
                t = Target(0, 0, PEEK, 92, phase, slot=idx, tier=tier)
                t.peek()
            else:
                candidates = [
                    (rng.uniform(146, 1134), rng.uniform(263, 441) if initial else 195)
                    for _ in range(24)
                ]
                x, y = max(
                    candidates,
                    key=lambda p: min(
                        (hypot(p[0] - b.x, p[1] - b.y) - b.size / 2 for b in self.targets),
                        default=999,
                    ),
                )
                kind = self.draw_kind(self.germ_bag, MOBILE_SIZES)
                t = Target(
                    x,
                    y,
                    kind,
                    MOBILE_SIZES[kind],
                    rng.uniform(0, 6.28),
                    rng.choice([-1, 1]) * SPEEDS[tier],
                    rng.choice([-45, 45]),
                    falling=not initial,
                    tier=tier,
                )
        if initial and group == 0:
            t.age = 1
        self.targets.append(t)
        self.spawned[group] += 1
        self.next_spawn[group] = self.time + (0.68, 1.2, 1.04)[group]

    def hits_at(self, aim):
        if not aim.valid or self.washing:
            return []
        x, y = aim.point
        hits = []
        for t in self.targets:
            if not t.exposed:
                continue
            if t.kind == PEEK:
                _, edge, direction = HIDES[t.slot]
                if (y - edge) * direction < 0:
                    continue
            d = t.aim_distance(x, y)
            if d < 1:
                hits.append((d, t))
        hits.sort(key=lambda pair: pair[0])
        return [t for _, t in hits]

    def aim_at(self, aim):
        hits = self.hits_at(aim)
        return hits[0] if hits else None

    def attack(self, t):
        # Hit one tooth per arch, preferring dirty teeth and spreading successive hits.
        dirty = {target.slot for target in self.targets if not target.germ}
        for upper in (True, False):
            slots = [i for i, (_, y, _) in enumerate(SLOTS) if (y < H / 2) == upper]
            candidates = [i for i in slots if i in dirty] or slots
            free = [
                i
                for i in candidates
                if all(hypot(SLOTS[i][0] - s.x, SLOTS[i][1] - s.y) > 225 for s in self.splats)
            ]
            tx, ty, _ = SLOTS[self.rng.choice(free or candidates)]
            x = max(154, min(W - 154, tx + self.rng.uniform(-38, 38)))
            y = ty + (self.rng.uniform(47, 65) if upper else -self.rng.uniform(65, 84))
            self.splats.append(
                Splat(x, y, (t.x, t.y), self.rng.randint(373, 464), self.rng.randint(-18, 18))
            )
        self.splats = self.splats[-6:]
        self.events.append(('splat', t, 0))
        t.attack_at = self.time + 8.4
        t.countered = True

    def move(self, dt):
        live = []
        for t in tuple(self.targets):
            t.age += dt
            t.hit = max(0, t.hit - dt)
            if t.kind == NEST:
                while t.next_hatch is not None and t.next_hatch <= 1e-8:
                    self.hatch(t)
            elif t.kind == SPECIAL and not t.exposed:
                # Emerge from the source tooth before joining the moving targets.
                u = min(1.0, t.age / 0.36)
                sx, sy = t.origin
                t.x = sx + t.vx * 0.55 * u
                t.y = sy + ((289 if sy < H / 2 else 431) - sy) * u * (2 - u)
                t.steer(dt, ((289 if sy < H / 2 else 431) - sy) * 2 * (1 - u) / 0.55)
                t.exposed = u >= 1
            elif t.kind == PEEK:
                t.peek()
            elif t.germ:
                live.append(t)
        for t in live:
            slow = (1 if t.boss else 0.47) if t.hit else 1
            t.x += t.vx * slow * dt
            if t.falling:
                t.vy += 740 * dt
                t.y += t.vy * dt * slow
                if t.y >= 425:
                    t.vy, t.falling = -105, False
            else:
                amp = 15 if t.kind == BOSS3 else 60
                t.y += (t.vy + amp * sin(t.phase + 3.4 * t.age)) * dt * slow
            if t.kind == BOSS3 and self.time >= t.attack_at:
                self.attack(t)
        for t in live:
            edge = 97 + t.size * 0.40 + (93 if t.boss else 0)
            if t.x <= edge or t.x >= W - edge:
                t.x = max(edge, min(W - edge, t.x))
                t.vx = abs(t.vx) * (1 if t.x == edge else -1)
            if not t.falling:
                top, bottom = 219 + t.size * 0.51, 501 - t.size * 0.51
                if t.y < top or t.y > bottom:
                    up = t.y > bottom
                    t.y = bottom if up else top
                    v = abs(t.vy) if t.boss else self.rng.uniform(45, 104)
                    t.vy = -v if up else v
            if t.kind in LONG_GERMS:
                wave = 0 if t.falling else 60 * sin(t.phase + 3.4 * t.age)
                t.steer(dt, t.vy + wave)
        for group in range(3):
            if self.time >= self.next_spawn[group] or (
                group == 2 and self.time + 1e-8 >= self.nest_ready
            ):
                self.spawn(group)

    def step(self, dt, aim):
        self.events.clear()
        if self.done:
            return
        dt = min(dt, self.left)
        self.time = min(DURATION, self.time + dt)
        if DURATION - self.time < 1e-8:
            self.time = DURATION
        if self.time - self.last_hit > 2.1:
            self.combo = 0
        self.move(dt)
        self.washing = False
        x, y = aim.point
        for s in reversed(self.splats):
            s.age += dt
            sx, sy = s.center
            if (
                not self.washing
                and aim.valid
                and aim.trigger
                and s.age > 0.23
                and hypot(x - sx, y - sy) < s.size * 0.355 * (1 - s.rinsed * 1.6)
            ):
                s.rinsed += dt
                self.washing = True
        self.splats = [s for s in self.splats if s.alive]
        # Snapshot the jet footprint before removing any of the overlapping targets.
        hits = self.hits_at(aim) if aim.trigger else []
        self.active = None
        on_tongue = (
            aim.valid and aim.trigger and not hits and 304 < x < 976 and 410 < y < 595
        )
        self.tongue_dip += (float(on_tongue) - self.tongue_dip) * min(1, dt * 7)
        self.tongue = (self.tongue + dt * (0.28 + 0.17 * self.tongue_dip)) % 1
        for t in hits:
            t.hit = 0.09
            t.damage += dt / CONTACT[t.kind]
            if t.kind == BOSS3 and not t.countered and t.damage >= 0.24:
                self.attack(t)
            if t.damage >= 1 - 1e-9:
                self.targets.remove(t)
                self.combo += 1
                self.best = max(self.best, self.combo)
                self.last_hit = self.time
                if t.germ:
                    self.kills += 1
                else:
                    self.cleaned += 1
                self.points += t.value
                self.events.append(('pop', t, t.value))
                # Refill a vacated slot after a short delay, including after long idle periods.
                if t.kind == NEST and self.mode == SCORE:
                    self.nest_ready = self.time + NEST_COOLDOWN
                if t.group < 3 and self.next_spawn[t.group] <= self.time:
                    self.next_spawn[t.group] = self.time + (0.36, 0.65, 0.84)[t.group]
            elif self.active is None:
                self.active = t
