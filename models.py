"""Game logic for Tower Defense (the "Model" in MVC-lite).

This file has NO pygame or tkinter code. It only describes what the game
objects are and how they behave, so it can be tested without any window.

OOP concepts used here:
  * Class & Object      - every game thing (tower, enemy, spell) is an object
  * Encapsulation       - Wallet.__coins and Enemy.__hp are private
  * Inheritance         - Skeleton/Demon inherit from Enemy, towers from Tower, spells from Spell
  * Method overriding   - Demon.take_damage(), DreadLord.apply_slow(), Skeleton.speed
  * Abstraction         - GameObject, Enemy, Tower, Projectile, TargetingStrategy,
                          Spell and Achievement are abstract (ABC + @abstractmethod)
  * Multiple inheritance- DreadLord(Demon, Shooter)
  * Polymorphism        - GameState.update() calls obj.update() on every object;
                          each TargetingStrategy.choose() picks a target differently;
                          each Achievement.is_met() checks a different rule
  * Dunder methods      - Tower.__str__/__lt__, ScoreEntry.__lt__/__eq__/__str__,
                          Achievement.__str__, PlayerProfile.__str__
"""
import csv
import heapq
import json
import math
import os
import random
from abc import ABC, abstractmethod
from datetime import datetime

from exceptions import (CorruptedSaveError, InsufficientCoinsError,
                        InvalidPlacementError, InvalidPlayerNameError,
                        LevelFileError, MaxLevelReachedError,
                        SaveNotAllowedError, SpellOnCooldownError)

CELL = 40  # size of one map tile in pixels

DIFFICULTIES = {
    "Easy":   {"hp": 0.8,  "coins": 1.3},
    "Normal": {"hp": 1.0,  "coins": 1.0},
    "Hard":   {"hp": 1.25, "coins": 0.9},
}

INTEREST_RATE = 0.05     # coins earned on your savings after each wave
INTEREST_CAP = 25

MOVEMENT_LABELS = {
    "march":  "Steady March",
    "zigzag": "Corner Switchback",
    "rush":   "Canyon Rush",
    "split":  "Dual-Route Split",
    "weave":  "Serpentine Weave",
    "spiral": "Spiral Gauntlet",
    "surge":  "Catacomb Surge",
    "siege":  "Twin-Gate Siege",
}


def distance(ax, ay, bx, by):
    return math.hypot(bx - ax, by - ay)


def _sign(value):
    return (value > 0) - (value < 0)


# ---------------------------------------------------------------------------
# Grid Pathfinding (A* / BFS) for dynamic mazes
# ---------------------------------------------------------------------------
def find_maze_path(cols, rows, start, goal, walkable_cells):
    """Find a shortest orthogonal path from start to goal using A* with turn tie-breaking.

    Returns a list of (col, row) cells from start to goal inclusive, or None if unreachable.
    """
    if start not in walkable_cells or goal not in walkable_cells:
        return None
    if start == goal:
        return [start]

    dirs = ((1, 0), (0, 1), (-1, 0), (0, -1))
    # Priority queue items: (f_score, g_score, col, row, prev_dir_index)
    open_heap = [(abs(goal[0] - start[0]) + abs(goal[1] - start[1]), 0.0, start[0], start[1], -1)]
    best_cost = {(start[0], start[1], -1): 0.0}
    parent = {}

    goal_state = None
    while open_heap:
        _, g, c, r, prev_d = heapq.heappop(open_heap)
        if (c, r) == goal:
            goal_state = (c, r, prev_d)
            break
        if g > best_cost.get((c, r, prev_d), float("inf")):
            continue
        for d_idx, (dc, dr) in enumerate(dirs):
            nc, nr = c + dc, r + dr
            if not (0 <= nc < cols and 0 <= nr < rows):
                continue
            if (nc, nr) not in walkable_cells:
                continue
            turn_penalty = 0.01 if (prev_d != -1 and prev_d != d_idx) else 0.0
            ng = g + 1.0 + turn_penalty
            nxt_state = (nc, nr, d_idx)
            if ng < best_cost.get(nxt_state, float("inf")):
                best_cost[nxt_state] = ng
                parent[nxt_state] = (c, r, prev_d)
                h = abs(goal[0] - nc) + abs(goal[1] - nr)
                heapq.heappush(open_heap, (ng + h, ng, nc, nr, d_idx))

    if goal_state is None:
        return None

    cells = []
    cur = goal_state
    while cur is not None:
        cells.append((cur[0], cur[1]))
        cur = parent.get(cur)
    cells.reverse()
    return cells


def simplify_cell_path(cells):
    """Collapse collinear consecutive grid cells into corner waypoints."""
    if len(cells) <= 2:
        return list(cells)
    out = [cells[0]]
    for i in range(1, len(cells) - 1):
        c0, r0 = cells[i - 1]
        c1, r1 = cells[i]
        c2, r2 = cells[i + 1]
        if (c1 - c0, r1 - r0) != (c2 - c1, r2 - r1):
            out.append((c1, r1))
    out.append(cells[-1])
    return out


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------
class GameObject(ABC):
    """Anything that lives on the map and changes every frame."""

    def __init__(self, x, y, **kwargs):
        super().__init__(**kwargs)          # cooperative: needed for multiple inheritance
        self.x = float(x)
        self.y = float(y)
        self.alive = True

    @abstractmethod
    def update(self, dt, game):
        """Every child class must decide how it changes each frame."""

    def distance_to(self, other):
        return distance(self.x, self.y, other.x, other.y)


# ---------------------------------------------------------------------------
# Wallet (encapsulation)
# ---------------------------------------------------------------------------
class Wallet:
    """Keeps the player's coins private. Coins can only change through methods."""

    def __init__(self, coins=0):
        self.__coins = int(coins)

    def get_coins(self):
        return self.__coins

    def can_afford(self, amount):
        return self.__coins >= amount

    def add(self, amount):
        if amount < 0:
            raise ValueError("Cannot add a negative amount of coins.")
        self.__coins += int(amount)

    def spend(self, amount):
        if amount > self.__coins:
            raise InsufficientCoinsError(amount, self.__coins)
        self.__coins -= int(amount)

    def interest(self):
        """Coins earned for saving money: 5% of your coins, at most 25."""
        return min(INTEREST_CAP, int(self.__coins * INTEREST_RATE))

    def __str__(self):
        return f"Wallet({self.__coins} coins)"


# ---------------------------------------------------------------------------
# Enemies
# ---------------------------------------------------------------------------
class Enemy(GameObject):
    """Abstract enemy that walks along the road. Children decide their ability()."""

    kind = "enemy"
    display_name = "Enemy"
    tier = 1            # category: 1 = easy, 2 = medium, 3 = hard
    base_hp = 100
    base_speed = 60
    reward = 10
    damage_to_base = 1
    radius = 12

    def __init__(self, path, hp_scale=1.0, movement_pattern="march", **kwargs):
        if not path:
            raise ValueError("Enemy path cannot be empty.")
        super().__init__(path[0][0], path[0][1], **kwargs)
        self.path = path
        self._next_point = 1 if len(path) > 1 else 0
        self.max_hp = self.base_hp * hp_scale
        self.__hp = self.max_hp                 # private: only changed by take_damage/heal
        self._slow_factor = 1.0
        self._slow_timer = 0.0
        self.distance_travelled = 0.0
        self.reached_end = False
        self.anim_time = 0.0
        self.heading = (
            math.atan2(path[1][1] - path[0][1], path[1][0] - path[0][0])
            if len(path) > 1 else 0.0
        )
        self.hit_flash = 0.0
        self.movement_pattern = movement_pattern or "march"
        self._weave_phase = random.uniform(0.0, math.tau)
        self._turn_slow_timer = 0.0

    # ----- read-only properties (getters) -----
    @property
    def hp(self):
        return self.__hp

    @property
    def hp_ratio(self):
        return max(0.0, self.__hp / self.max_hp)

    @property
    def is_slowed(self):
        return self._slow_timer > 0

    def _pattern_speed_multiplier(self):
        """Modify movement speed cleanly according to the active wave's movement pattern."""
        pat = self.movement_pattern
        if pat == "rush":
            cycle = self.anim_time % 3.2
            return 1.42 if cycle < 0.85 else 0.94
        if pat == "zigzag":
            return 0.88 if self._turn_slow_timer > 0 else 1.12
        if pat == "surge":
            return 1.05 + 0.25 * math.sin(self.anim_time * 2.6)
        if pat == "spiral":
            return 1.06
        if pat == "siege":
            return 0.98
        return 1.0

    @property
    def speed(self):
        slow = self._slow_factor if self.is_slowed else 1.0
        return self.base_speed * slow * self._pattern_speed_multiplier()

    def visual_offset(self):
        """Return bounded (dx, dy) perpendicular visual offset for serpentine weave."""
        if self.movement_pattern != "weave":
            return (0.0, 0.0)
        # Taper smoothly near spawn and exit gates so enemies stay centered inside doorways
        fade = min(1.0, self.distance_travelled / 40.0)
        amp = 5.5 * fade
        perp = math.sin(self.distance_travelled * 0.09 + self._weave_phase) * amp
        return (-math.sin(self.heading) * perp, math.cos(self.heading) * perp)

    # ----- actions -----
    def take_damage(self, amount):
        """Reduce HP. Returns True only for the hit that kills the enemy."""
        if not self.alive:
            return False
        self.__hp -= amount
        self.hit_flash = 0.1
        if self.__hp <= 0:
            self.alive = False
            return True
        return False

    def heal(self, amount):
        self.__hp = min(self.max_hp, self.__hp + amount)

    def apply_slow(self, factor, duration):
        self._slow_factor = min(self._slow_factor, factor) if self.is_slowed else factor
        self._slow_timer = max(self._slow_timer, duration)

    def follow(self, leader, gap=12):
        """Start at the same place on the road as another enemy (used for summoning)."""
        self.x, self.y = leader.x, leader.y
        self.path = leader.path
        self._next_point = leader._next_point
        self.distance_travelled = max(0.0, leader.distance_travelled - gap)
        self.heading = leader.heading
        self.movement_pattern = leader.movement_pattern

    def _move_along_path(self, dt):
        if len(self.path) < 2:
            self.reached_end = True
            self.alive = False
            return
        step = self.speed * dt
        while step > 0 and self._next_point < len(self.path):
            tx, ty = self.path[self._next_point]
            d = distance(self.x, self.y, tx, ty)
            if d <= step:
                self.x, self.y = tx, ty
                step -= d
                self.distance_travelled += d
                self._next_point += 1
                self._turn_slow_timer = 0.22
            else:
                self.heading = math.atan2(ty - self.y, tx - self.x)
                self.x += (tx - self.x) / d * step
                self.y += (ty - self.y) / d * step
                self.distance_travelled += step
                step = 0
        if self._next_point >= len(self.path):
            self.reached_end = True
            self.alive = False

    def update(self, dt, game):
        self.anim_time += dt
        self.hit_flash = max(0.0, self.hit_flash - dt)
        if self._turn_slow_timer > 0:
            self._turn_slow_timer = max(0.0, self._turn_slow_timer - dt)
        if self._slow_timer > 0:
            self._slow_timer = max(0.0, self._slow_timer - dt)
        self._move_along_path(dt)
        if self.alive:
            self.ability(dt, game)

    @abstractmethod
    def ability(self, dt, game):
        """Each enemy type has its own special ability."""


class Skeleton(Enemy):
    """TIER I - easy to kill. Ability: a short 'bone rush' sprint every few seconds."""

    kind = "skeleton"
    display_name = "Skeleton"
    tier = 1
    base_hp = 70
    base_speed = 72
    reward = 6
    radius = 10

    def __init__(self, path, hp_scale=1.0, movement_pattern="march", **kwargs):
        super().__init__(path, hp_scale, movement_pattern=movement_pattern, **kwargs)
        self._dash_timer = 3.0
        self.dashing = 0.0

    @property
    def speed(self):                                   # overriding a property
        base = super().speed
        return base * 1.7 if self.dashing > 0 else base

    def ability(self, dt, game):
        self._dash_timer -= dt
        if self.dashing > 0:
            self.dashing = max(0.0, self.dashing - dt)
        if self._dash_timer <= 0:
            self.dashing = 0.6
            self._dash_timer = 4.5


class Demon(Enemy):
    """TIER II - one step stronger: armoured and heals itself, so it needs more hits."""

    kind = "demon"
    display_name = "Demon"
    tier = 2
    base_hp = 220
    base_speed = 50
    reward = 18
    damage_to_base = 2
    radius = 13
    armor = 0.25        # blocks 25% of every hit
    regen = 4           # HP healed per second

    def take_damage(self, amount):                     # method overriding: armour
        return super().take_damage(amount * (1 - self.armor))

    def ability(self, dt, game):
        self.heal(self.regen * dt)


class Shooter:
    """Mixin: gives an enemy the power to stun the nearest tower."""

    def __init__(self, shoot_range=160, shoot_cooldown=4.0, stun_time=2.0, **kwargs):
        super().__init__(**kwargs)
        self.shoot_range = shoot_range
        self.shoot_cooldown = shoot_cooldown
        self.stun_time = stun_time
        self._shoot_timer = shoot_cooldown

    def try_shoot(self, dt, game):
        self._shoot_timer -= dt
        if self._shoot_timer > 0:
            return
        targets = [t for t in game.towers
                   if not t.is_stunned and distance(self.x, self.y, t.x, t.y) <= self.shoot_range]
        if targets:
            tower = min(targets, key=lambda t: distance(self.x, self.y, t.x, t.y))
            tower.stun(self.stun_time)
            game.events.append(("zap", self.x, self.y, tower.x, tower.y))
            self._shoot_timer = self.shoot_cooldown


class DreadLord(Demon, Shooter):
    """TIER III - hardest to kill.

    MULTIPLE INHERITANCE: gets armour + healing from Demon AND
    dark magic that stuns towers from Shooter.
    It also raises Skeletons from the ground every few seconds (necromancy).
    """

    kind = "dreadlord"
    display_name = "Dread Lord"
    tier = 3
    base_hp = 800
    base_speed = 34
    reward = 70
    damage_to_base = 5
    radius = 16
    armor = 0.35
    regen = 6
    summon_every = 9.0

    def __init__(self, path, hp_scale=1.0, movement_pattern="march"):
        super().__init__(path, hp_scale, movement_pattern=movement_pattern,
                         shoot_range=150, shoot_cooldown=4.5, stun_time=2.0)
        self._summon_timer = 5.0

    def apply_slow(self, factor, duration):            # method overriding: resists ice
        super().apply_slow(max(factor, 0.75), duration * 0.5)

    def ability(self, dt, game):
        super().ability(dt, game)      # Demon: heal
        self.try_shoot(dt, game)       # Shooter: stun a tower
        self._summon(dt, game)         # its own: raise skeletons

    def _summon(self, dt, game):
        self._summon_timer -= dt
        if self._summon_timer > 0:
            return
        if self._next_point >= len(self.path):
            return
        self._summon_timer = self.summon_every
        minion = Skeleton(self.path, self.max_hp / self.base_hp, movement_pattern=self.movement_pattern)
        minion.follow(self)
        minion.reward = 3                                           # summoned ones pay less
        game.spawn_enemy(minion)
        game.events.append(("summon", self.x, self.y))


ENEMY_TYPES = {cls.kind: cls for cls in (Skeleton, Demon, DreadLord)}
TIER_NAMES = {1: "I", 2: "II", 3: "III"}


# ---------------------------------------------------------------------------
# Projectiles
# ---------------------------------------------------------------------------
class Projectile(GameObject):
    """Abstract bullet that flies to a target. Children decide on_hit()."""

    speed = 420

    def __init__(self, x, y, target, damage, source=None):
        super().__init__(x, y)
        self.target = target
        self.damage = damage
        self.source = source             # the tower that fired it (for kill stats)
        self.tx, self.ty = target.x, target.y
        self.angle = math.atan2(self.ty - y, self.tx - x)
        self.trail = []

    def update(self, dt, game):
        if self.target.alive:
            self.tx, self.ty = self.target.x, self.target.y
        self.trail.append((self.x, self.y))
        if len(self.trail) > 8:
            self.trail.pop(0)
        d = distance(self.x, self.y, self.tx, self.ty)
        step = self.speed * dt
        if d <= step:
            self.x, self.y = self.tx, self.ty
            self.alive = False
            self.on_hit(game)
        else:
            self.angle = math.atan2(self.ty - self.y, self.tx - self.x)
            self.x += (self.tx - self.x) / d * step
            self.y += (self.ty - self.y) / d * step

    @abstractmethod
    def on_hit(self, game):
        """What happens when the projectile lands."""


class Arrow(Projectile):
    speed = 520
    crit = False

    def on_hit(self, game):
        if self.target.alive:
            game.damage_enemy(self.target, self.damage, self.source)
            if self.crit:
                game.events.append(("crit", self.x, self.y))
            game.events.append(("hit", self.x, self.y, (255, 230, 150)))


class CannonBall(Projectile):
    speed = 300

    def __init__(self, x, y, target, damage, splash, source=None):
        super().__init__(x, y, target, damage, source)
        self.splash = splash

    def on_hit(self, game):
        for enemy in list(game.enemies):
            if enemy.alive and distance(self.x, self.y, enemy.x, enemy.y) <= self.splash:
                game.damage_enemy(enemy, self.damage, self.source)
        game.events.append(("explosion", self.x, self.y, self.splash))


class IceShard(Projectile):
    speed = 380

    def __init__(self, x, y, target, damage, slow_factor, slow_time, source=None):
        super().__init__(x, y, target, damage, source)
        self.slow_factor = slow_factor
        self.slow_time = slow_time

    def on_hit(self, game):
        if self.target.alive:
            self.target.apply_slow(self.slow_factor, self.slow_time)
            game.damage_enemy(self.target, self.damage, self.source)
        game.events.append(("frost", self.x, self.y))


class MeteorStrike(GameObject):
    """A meteor that falls from the sky and explodes after a short delay."""

    def __init__(self, x, y, damage, radius, delay=0.7):
        super().__init__(x, y)
        self.damage = damage
        self.radius = radius
        self.delay = delay
        self.timer = delay

    @property
    def progress(self):
        return 1 - self.timer / self.delay

    def update(self, dt, game):
        self.timer -= dt
        if self.timer <= 0:
            for enemy in list(game.enemies):
                if enemy.alive and distance(self.x, self.y, enemy.x, enemy.y) <= self.radius:
                    game.damage_enemy(enemy, self.damage)
            game.events.append(("meteor_hit", self.x, self.y, self.radius))
            self.alive = False


# ---------------------------------------------------------------------------
# Targeting strategies (abstraction + polymorphism)
# ---------------------------------------------------------------------------
class TargetingStrategy(ABC):
    """Decides WHICH enemy in range a tower shoots at."""

    name = "?"

    @abstractmethod
    def choose(self, tower, enemies):
        """Return one enemy from the (non-empty) list."""


class FirstTarget(TargetingStrategy):
    name = "First"

    def choose(self, tower, enemies):           # closest to the castle
        return max(enemies, key=lambda e: e.distance_travelled)


class LastTarget(TargetingStrategy):
    name = "Last"

    def choose(self, tower, enemies):           # just came out of the gate
        return min(enemies, key=lambda e: e.distance_travelled)


class StrongestTarget(TargetingStrategy):
    name = "Strongest"

    def choose(self, tower, enemies):           # highest tier, then most HP
        return max(enemies, key=lambda e: (e.tier, e.hp))


class ClosestTarget(TargetingStrategy):
    name = "Closest"

    def choose(self, tower, enemies):
        return min(enemies, key=tower.distance_to)


TARGETING_MODES = [FirstTarget(), LastTarget(), StrongestTarget(), ClosestTarget()]


# ---------------------------------------------------------------------------
# Towers
# ---------------------------------------------------------------------------
class Tower(GameObject):
    """Abstract tower. Every child must implement shoot()."""

    kind = "tower"
    display_name = "Tower"
    cost = 50
    base_range = 120
    base_damage = 10
    base_fire_rate = 1.0       # shots per second
    max_level = 3

    def __init__(self, col, row):
        super().__init__(col * CELL + CELL / 2, row * CELL + CELL / 2)
        self.col = col
        self.row = row
        self.level = 1
        self.range = self.base_range
        self.damage = self.base_damage
        self.fire_rate = self.base_fire_rate
        self.total_spent = self.cost
        self.angle = -math.pi / 2
        self.recoil = 0.0
        self.kills = 0
        self.damage_dealt = 0.0
        self.targeting_index = 0
        self._cooldown = 0.0
        self._stun_timer = 0.0

    @property
    def targeting(self):
        return TARGETING_MODES[self.targeting_index]

    def cycle_targeting(self):
        self.targeting_index = (self.targeting_index + 1) % len(TARGETING_MODES)
        return self.targeting

    @property
    def is_stunned(self):
        return self._stun_timer > 0

    def stun(self, seconds):
        self._stun_timer = max(self._stun_timer, seconds)

    @property
    def upgrade_cost(self):
        return int(self.cost * 0.8 * self.level)

    @property
    def sell_value(self):
        return int(self.total_spent * 0.6)

    def can_upgrade(self):
        return self.level < self.max_level

    def apply_upgrade(self):
        if not self.can_upgrade():
            raise MaxLevelReachedError(f"{self.display_name} is already at max level ({self.max_level}).")
        self.total_spent += self.upgrade_cost
        self.level += 1
        self.damage *= 1.4
        self.range *= 1.1
        self.fire_rate *= 1.15

    def find_target(self, enemies):
        in_range = [e for e in enemies if e.alive and self.distance_to(e) <= self.range]
        if not in_range:
            return None
        return self.targeting.choose(self, in_range)       # polymorphism

    def muzzle(self):
        return (self.x + math.cos(self.angle) * 20, self.y + math.sin(self.angle) * 20)

    def update(self, dt, game):
        self.recoil = max(0.0, self.recoil - dt * 6)
        if self._stun_timer > 0:
            self._stun_timer = max(0.0, self._stun_timer - dt)
            return
        self._cooldown = max(0.0, self._cooldown - dt)
        target = self.find_target(game.enemies)
        if target is None:
            return
        self.angle = math.atan2(target.y - self.y, target.x - self.x)
        if self._cooldown <= 0:
            game.projectiles.extend(self.shoot(target))
            self._cooldown = 1 / self.fire_rate
            self.recoil = 1.0
            game.events.append(("shoot", self))

    @abstractmethod
    def shoot(self, target):
        """Return a list of new projectiles aimed at target."""

    def to_dict(self):
        return {"kind": self.kind, "col": self.col, "row": self.row, "level": self.level,
                "kills": self.kills, "damage_dealt": round(self.damage_dealt, 1),
                "targeting": self.targeting_index}

    def __str__(self):
        return (f"{self.display_name} Lv{self.level} | DMG {self.damage:.0f} | "
                f"RNG {self.range:.0f} | {self.fire_rate:.1f}/s")

    def __lt__(self, other):
        """Towers compare by damage per second (lets us sort them)."""
        return self.damage * self.fire_rate < other.damage * other.fire_rate


class ArrowTower(Tower):
    kind = "arrow"
    display_name = "Arrow"
    description = "Fast shots, 15% critical hits"
    cost = 50
    base_range = 125
    base_damage = 18
    base_fire_rate = 1.6
    crit_chance = 0.15

    def shoot(self, target):
        mx, my = self.muzzle()
        crit = random.random() < self.crit_chance
        arrow = Arrow(mx, my, target, self.damage * (2 if crit else 1), self)
        arrow.crit = crit
        return [arrow]


class CannonTower(Tower):
    kind = "cannon"
    display_name = "Cannon"
    description = "Slow, splash damage"
    cost = 90
    base_range = 110
    base_damage = 40
    base_fire_rate = 0.6

    @property
    def splash(self):
        return 50 + 8 * (self.level - 1)

    def shoot(self, target):
        mx, my = self.muzzle()
        return [CannonBall(mx, my, target, self.damage, self.splash, self)]


class IceTower(Tower):
    kind = "ice"
    display_name = "Ice"
    description = "Slows enemies (Dread Lords resist)"
    cost = 70
    base_range = 105
    base_damage = 8
    base_fire_rate = 1.0

    def shoot(self, target):
        slow = max(0.3, 0.5 - 0.1 * (self.level - 1))
        mx, my = self.muzzle()
        return [IceShard(mx, my, target, self.damage, slow, 2.0, self)]


class LaserBolt(Projectile):
    """An ultra-fast bolt of laser energy that deals instant, piercing damage."""
    speed = 900

    def on_hit(self, game):
        if self.target.alive:
            game.damage_enemy(self.target, self.damage, self.source)
        game.events.append(("laser_hit", self.x, self.y))


class LaserTower(Tower):
    """High-cost tower that fires a rapid, piercing laser beam for steady DPS."""
    kind = "laser"
    display_name = "Laser"
    description = "High-cost, rapid laser - steady piercing damage"
    cost = 150
    base_range = 140
    base_damage = 22
    base_fire_rate = 3.5   # very fast: 3.5 shots/s = near-continuous beam feel

    def shoot(self, target):
        mx, my = self.muzzle()
        return [LaserBolt(mx, my, target, self.damage, self)]

    def __str__(self):
        return (f"{self.display_name} Lv{self.level} | DMG {self.damage:.0f} | "
                f"RNG {self.range:.0f} | {self.fire_rate:.1f}/s | Piercing beam")


TOWER_TYPES = [ArrowTower, CannonTower, IceTower, LaserTower]
TOWER_BY_KIND = {cls.kind: cls for cls in TOWER_TYPES}


def tower_from_dict(data):
    """Rebuild a tower from saved data (used when continuing a game)."""
    cls = TOWER_BY_KIND[data["kind"]]
    tower = cls(int(data["col"]), int(data["row"]))
    for _ in range(int(data["level"]) - 1):
        tower.apply_upgrade()
    tower.kills = int(data.get("kills", 0))
    tower.damage_dealt = float(data.get("damage_dealt", 0))
    tower.targeting_index = int(data.get("targeting", 0)) % len(TARGETING_MODES)
    return tower


# ---------------------------------------------------------------------------
# Spells (abstraction + inheritance + custom exception)
# ---------------------------------------------------------------------------
class Spell(ABC):
    """A power the player can cast. It costs coins and must recharge after use."""

    name = "Spell"
    cost = 0
    cooldown = 20.0
    needs_target = False

    def __init__(self):
        self._timer = 0.0

    @property
    def ready(self):
        return self._timer <= 0

    @property
    def remaining(self):
        return max(0.0, self._timer)

    @property
    def cooldown_ratio(self):
        return self.remaining / self.cooldown

    def update(self, dt):
        if self._timer > 0:
            self._timer = max(0.0, self._timer - dt)

    def cast(self, game, x=None, y=None):
        if not self.ready:
            raise SpellOnCooldownError(self.name, self.remaining)
        game.wallet.spend(self.cost)          # may raise InsufficientCoinsError
        self._timer = self.cooldown
        self.apply(game, x, y)

    @abstractmethod
    def apply(self, game, x, y):
        """What the spell actually does."""


class MeteorSpell(Spell):
    name = "Meteor"
    cost = 60
    cooldown = 25.0
    needs_target = True
    damage = 180
    radius = 75

    def apply(self, game, x, y):
        game.projectiles.append(MeteorStrike(x, y, self.damage, self.radius))
        game.events.append(("meteor_cast", x, y, self.radius))


class FreezeSpell(Spell):
    name = "Freeze"
    cost = 40
    cooldown = 30.0

    def apply(self, game, x, y):
        for enemy in game.enemies:
            enemy.apply_slow(0.3, 3.5)      # polymorphism: Dread Lords resist (overridden)
        game.events.append(("freeze",))


# ---------------------------------------------------------------------------
# Level (map / maze zone) and waves
# ---------------------------------------------------------------------------
class Level:
    """Represents a playable map or wave zone with terrain, maze walls, and A* path(s)."""

    def __init__(self, name, cols, rows, path=None, start_coins=230, lives=20,
                 theme="grass", trees=24, seed=1, maze=None, subtitle="",
                 movement="march", zone_order=None):
        self.name = name
        self.subtitle = subtitle
        self.cols = int(cols)
        self.rows = int(rows)
        self.start_coins = int(start_coins)
        self.lives = int(lives)
        self.theme = theme
        self.movement_pattern = movement or "march"
        self.zone_order = list(zone_order) if zone_order is not None else None
        self.maze_rows = list(maze) if maze is not None else None
        self.seed = int(seed)
        self.trees_count = int(trees)

        self.wall_cells = set()
        self.routes = []           # list of pixel-coordinate waypoint lists
        self.route_cells = []      # list of (col, row) cell lists per route
        self.explicit_trees = set()

        if maze is not None:
            self._init_from_maze(maze)
        else:
            if not path or len(path) < 2:
                raise LevelFileError(f"Map '{name}' needs at least 2 path points.")
            self.waypoints = [tuple(p) for p in path]
            pts = [(c * CELL + CELL / 2, r * CELL + CELL / 2) for c, r in self.waypoints]
            self.routes = [pts]
            self.path_points = pts
            self.path_cells = self._compute_path_cells()
            self.route_cells = [self._ordered_cells_from_waypoints(self.waypoints)]
            self.entry_cell = self.waypoints[0]
            self.exit_cell = self.waypoints[-1]

        self.tree_cells = self._place_trees(self.trees_count, self.seed)

    def _init_from_maze(self, maze):
        if len(maze) != self.rows:
            raise LevelFileError(f"Zone '{self.name}': maze must have {self.rows} rows, got {len(maze)}.")
        starts = []
        exits = []
        road_tiles = set()
        open_tiles = set()
        checkpoints = {}
        branch_a = []
        branch_b = []

        for r, row_str in enumerate(maze):
            if len(row_str) != self.cols:
                raise LevelFileError(
                    f"Zone '{self.name}': maze row {r} has length {len(row_str)}, expected {self.cols}."
                )
            for c, ch in enumerate(row_str):
                if ch == "#":
                    self.wall_cells.add((c, r))
                elif ch == "T":
                    self.explicit_trees.add((c, r))
                elif ch == "S":
                    starts.append((c, r))
                    road_tiles.add((c, r))
                elif ch == "E":
                    exits.append((c, r))
                    road_tiles.add((c, r))
                elif ch == "+":
                    road_tiles.add((c, r))
                elif ch == "A":
                    branch_a.append((c, r))
                    road_tiles.add((c, r))
                elif ch == "B":
                    branch_b.append((c, r))
                    road_tiles.add((c, r))
                elif ch in "123456789":
                    checkpoints.setdefault(int(ch), []).append((c, r))
                    road_tiles.add((c, r))
                elif ch == ".":
                    open_tiles.add((c, r))
                else:
                    raise LevelFileError(f"Zone '{self.name}': unknown maze tile '{ch}' at ({c},{r}).")

        if len(starts) != 1 or len(exits) != 1:
            raise LevelFileError(f"Zone '{self.name}': maze must have exactly one 'S' and one 'E'.")

        start = starts[0]
        exit_pos = exits[0]
        self.entry_cell = start
        self.exit_cell = exit_pos

        has_explicit_road = any(ch == "+" for row_str in maze for ch in row_str)
        base_walkable = road_tiles if has_explicit_road else (road_tiles | open_tiles)

        def solve_sequence(stops, forbidden=()):
            walkable = base_walkable - set(forbidden)
            full_cells = []
            for a, b in zip(stops, stops[1:]):
                seg = find_maze_path(self.cols, self.rows, a, b, walkable)
                if seg is None:
                    raise LevelFileError(
                        f"Zone '{self.name}': no valid maze path between {a} and {b}."
                    )
                if full_cells:
                    full_cells.extend(seg[1:])
                else:
                    full_cells.extend(seg)
            return full_cells

        ordered_cp = []
        for k in sorted(checkpoints):
            ordered_cp.extend(checkpoints[k])

        if branch_a and branch_b:
            seq_a = [start] + branch_a + ordered_cp + [exit_pos]
            seq_b = [start] + branch_b + ordered_cp + [exit_pos]
            cells_a = solve_sequence(seq_a, forbidden=branch_b)
            cells_b = solve_sequence(seq_b, forbidden=branch_a)
            all_route_cells = [cells_a, cells_b]
        else:
            seq = [start] + ordered_cp + [exit_pos]
            all_route_cells = [solve_sequence(seq)]

        self.route_cells = all_route_cells
        self.path_cells = set()
        self.routes = []
        for cells in all_route_cells:
            self.path_cells.update(cells)
            wp = simplify_cell_path(cells)
            self.routes.append([(c * CELL + CELL / 2, r * CELL + CELL / 2) for c, r in wp])

        self.waypoints = simplify_cell_path(all_route_cells[0])
        self.path_points = self.routes[0]

    def _ordered_cells_from_waypoints(self, waypoints):
        cells = []
        for (c1, r1), (c2, r2) in zip(waypoints, waypoints[1:]):
            dc, dr = _sign(c2 - c1), _sign(r2 - r1)
            c, r = c1, r1
            if self.in_bounds(c, r) and (not cells or cells[-1] != (c, r)):
                cells.append((c, r))
            while (c, r) != (c2, r2):
                c += dc
                r += dr
                if self.in_bounds(c, r):
                    cells.append((c, r))
        return cells

    def _compute_path_cells(self):
        cells = set()
        for (c1, r1), (c2, r2) in zip(self.waypoints, self.waypoints[1:]):
            if c1 != c2 and r1 != r2:
                raise LevelFileError(f"Map '{self.name}': path segments must be straight lines.")
            dc, dr = _sign(c2 - c1), _sign(r2 - r1)
            c, r = c1, r1
            cells.add((c, r))
            while (c, r) != (c2, r2):
                c += dc
                r += dr
                cells.add((c, r))
        return {(c, r) for c, r in cells if self.in_bounds(c, r)}

    def _place_trees(self, count, seed):
        """Pick tree spots: not on/next to the road, not on walls, not near gates."""
        rng = random.Random(seed)
        ends = [self.entry_cell, self.exit_cell]
        free = []
        for c in range(self.cols):
            for r in range(self.rows):
                if (c, r) in self.wall_cells or (c, r) in self.path_cells or (c, r) in self.explicit_trees:
                    continue
                near_road = min(max(abs(c - pc), abs(r - pr)) for pc, pr in self.path_cells)
                near_end = min(max(abs(c - ec), abs(r - er)) for ec, er in ends)
                if near_road >= 2 and near_end >= 2:
                    free.append((c, r))
        rng.shuffle(free)
        chosen = set(free[:count]) | self.explicit_trees
        return chosen

    def in_bounds(self, col, row):
        return 0 <= col < self.cols and 0 <= row < self.rows

    def check_placement(self, col, row, towers):
        if not self.in_bounds(col, row):
            raise InvalidPlacementError("You can't build outside the map.")
        if (col, row) in self.path_cells:
            raise InvalidPlacementError("You can't build on the road!")
        if (col, row) in self.wall_cells:
            raise InvalidPlacementError("You can't build on a maze wall!")
        if (col, row) in self.tree_cells:
            raise InvalidPlacementError("An obstacle is in the way!")
        if any(t.col == col and t.row == row for t in towers):
            raise InvalidPlacementError("There is already a tower here.")

    @classmethod
    def from_dict(cls, data):
        try:
            return cls(
                data["name"],
                data.get("cols", 24),
                data.get("rows", 14),
                path=data.get("path"),
                start_coins=data.get("start_coins", 230),
                lives=data.get("lives", 20),
                theme=data.get("theme", "grass"),
                trees=data.get("trees", 20),
                seed=data.get("seed", 1),
                maze=data.get("maze"),
                subtitle=data.get("subtitle", ""),
                movement=data.get("movement", "march"),
                zone_order=data.get("zone_order"),
            )
        except KeyError as missing:
            raise LevelFileError(f"A map/zone is missing the field {missing}.") from None
        except (TypeError, ValueError):
            raise LevelFileError("A map/zone has a wrong value type.") from None


class WaveManager:
    """Turns waves.json data into enemies, one by one, over time across wave routes."""

    def __init__(self, waves, routes, hp_multiplier, movement_pattern="march"):
        self.waves = waves
        # Accept either a single path [(x, y), ...] or multiple routes [[(x, y), ...], ...]
        if routes and isinstance(routes[0][0], (int, float)):
            self.routes = [routes]
        else:
            self.routes = list(routes)
        self.hp_multiplier = hp_multiplier
        self.movement_pattern = movement_pattern or "march"
        self.current = 0                 # how many waves have started
        self._queue = []                 # [(spawn_time, enemy_kind, route_idx), ...]
        self._clock = 0.0
        self.auto_delay = 14.0
        self.countdown = 10.0            # time before the first wave starts by itself

    def set_routes(self, routes, movement_pattern="march"):
        if routes and isinstance(routes[0][0], (int, float)):
            self.routes = [routes]
        else:
            self.routes = list(routes)
        self.movement_pattern = movement_pattern or "march"

    @property
    def total_waves(self):
        return len(self.waves)

    @property
    def in_progress(self):
        return bool(self._queue)

    @property
    def all_spawned(self):
        return self.current >= self.total_waves and not self._queue

    def wave_has(self, number, kind):
        if 1 <= number <= self.total_waves:
            return any(g["type"] == kind for g in self.waves[number - 1]["groups"])
        return False

    def wave_summary(self, number):
        """Return compact list of (kind, total_count) for the given 1-based wave number."""
        if not (1 <= number <= self.total_waves):
            return []
        counts = {}
        for g in self.waves[number - 1]["groups"]:
            counts[g["type"]] = counts.get(g["type"], 0) + int(g["count"])
        return list(counts.items())

    def start_next_wave(self):
        if self._queue or self.current >= self.total_waves:
            return False
        t = 0.0
        queue = []
        route_count = max(1, len(self.routes))
        spawn_seq = 0
        for group in self.waves[self.current]["groups"]:
            for _ in range(int(group["count"])):
                route_idx = spawn_seq % route_count
                queue.append((t, group["type"], route_idx))
                t += float(group.get("interval", 1.0))
                spawn_seq += 1
            t += 1.0
        self._queue = queue
        self._clock = 0.0
        self.current += 1
        self.countdown = self.auto_delay
        return True

    def _pop_ready_enemies(self):
        new_enemies = []
        hp_scale = self.hp_multiplier * (1 + 0.10 * (self.current - 1))
        while self._queue and self._queue[0][0] <= self._clock:
            _, kind, route_idx = self._queue.pop(0)
            path = self.routes[route_idx % len(self.routes)]
            new_enemies.append(
                ENEMY_TYPES[kind](path, hp_scale, movement_pattern=self.movement_pattern)
            )
        return new_enemies

    def update(self, dt, enemies_alive):
        new_enemies = []
        if self._queue:
            self._clock += dt
            new_enemies = self._pop_ready_enemies()
        elif enemies_alive == 0 and self.current < self.total_waves:
            self.countdown -= dt
            if self.countdown <= 0:
                if self.start_next_wave():
                    new_enemies = self._pop_ready_enemies()
        return new_enemies


# ---------------------------------------------------------------------------
# Player profile and achievements
# ---------------------------------------------------------------------------
class PlayerProfile:
    """Lifetime statistics of one player, saved in saves/profiles.json."""

    def __init__(self, name, games=0, wins=0, best_score=0, kills=None,
                 spells_cast=0, towers_built=0, achievements=None):
        self.name = name
        self.games = int(games)
        self.wins = int(wins)
        self.best_score = int(best_score)
        self.kills = {kind: 0 for kind in ENEMY_TYPES}
        self.kills.update({k: int(v) for k, v in (kills or {}).items() if k in ENEMY_TYPES})
        self.spells_cast = int(spells_cast)
        self.towers_built = int(towers_built)
        self.achievements = set(achievements or [])

    def total_kills(self, kind=None):
        return sum(self.kills.values()) if kind is None else self.kills.get(kind, 0)

    @property
    def win_rate(self):
        return 0.0 if self.games == 0 else self.wins / self.games * 100

    def record_game(self, game, result):
        """Add this session's stats to the profile. Only finished games count as 'played'."""
        if result in ("Victory", "Defeat"):
            self.games += 1
        if result == "Victory":
            self.wins += 1
        self.best_score = max(self.best_score, game.score)
        for kind, count in game.kills_by_kind.items():
            self.kills[kind] = self.kills.get(kind, 0) + count
        self.spells_cast += game.spells_cast
        self.towers_built += game.towers_built

    def to_dict(self):
        return {"name": self.name, "games": self.games, "wins": self.wins,
                "best_score": self.best_score, "kills": self.kills,
                "spells_cast": self.spells_cast, "towers_built": self.towers_built,
                "achievements": sorted(self.achievements)}

    @classmethod
    def from_dict(cls, data):
        return cls(data["name"], data.get("games", 0), data.get("wins", 0), data.get("best_score", 0),
                   data.get("kills", {}), data.get("spells_cast", 0), data.get("towers_built", 0),
                   data.get("achievements", []))

    def __str__(self):
        return f"{self.name}: {self.games} games, {self.wins} wins, {self.total_kills()} kills"


class Achievement(ABC):
    """A goal the player can unlock. Each child checks a different rule."""

    def __init__(self, key, title, description):
        self.key = key
        self.title = title
        self.description = description

    @abstractmethod
    def is_met(self, game):
        """Return True when the goal is reached (lifetime stats + this game)."""

    def __str__(self):
        return f"{self.title} - {self.description}"


class KillAchievement(Achievement):
    def __init__(self, key, title, description, count, kind=None):
        super().__init__(key, title, description)
        self.count = count
        self.kind = kind

    def is_met(self, game):
        before = game.profile.total_kills(self.kind)
        now = sum(game.kills_by_kind.values()) if self.kind is None else game.kills_by_kind.get(self.kind, 0)
        return before + now >= self.count


class TowerAchievement(Achievement):
    def __init__(self, key, title, description, count=0, level=0):
        super().__init__(key, title, description)
        self.count = count
        self.level = level

    def is_met(self, game):
        if self.level:
            return any(t.level >= self.level for t in game.towers)
        return len(game.towers) >= self.count


class SpellAchievement(Achievement):
    def __init__(self, key, title, description, count):
        super().__init__(key, title, description)
        self.count = count

    def is_met(self, game):
        return game.profile.spells_cast + game.spells_cast >= self.count


class VictoryAchievement(Achievement):
    def __init__(self, key, title, description, difficulty=None, flawless=False):
        super().__init__(key, title, description)
        self.difficulty = difficulty
        self.flawless = flawless

    def is_met(self, game):
        if not game.victory:
            return False
        if self.difficulty and game.difficulty != self.difficulty:
            return False
        return not self.flawless or game.lives == game.base_level.lives


ACHIEVEMENTS = [
    KillAchievement("first_blood", "First Blood", "Defeat your first enemy", 1),
    KillAchievement("bone_collector", "Bone Collector", "Defeat 100 Skeletons (all games)", 100, "skeleton"),
    KillAchievement("demon_hunter", "Demon Hunter", "Defeat 25 Demons (all games)", 25, "demon"),
    KillAchievement("dread_slayer", "Dread Slayer", "Defeat a Dread Lord", 1, "dreadlord"),
    TowerAchievement("architect", "Architect", "Have 10 towers at the same time", count=10),
    TowerAchievement("maxed_out", "Maxed Out", "Upgrade a tower to level 3", level=3),
    SpellAchievement("wizard", "Wizard", "Cast 10 spells (all games)", 10),
    VictoryAchievement("victor", "Defender", "Win a game"),
    VictoryAchievement("untouchable", "Untouchable", "Win without losing a single life", flawless=True),
    VictoryAchievement("champion", "Champion", "Win on Hard difficulty", difficulty="Hard"),
]


# ---------------------------------------------------------------------------
# The whole game
# ---------------------------------------------------------------------------
class GameState:
    def __init__(self, level, waves, difficulty="Normal", profile=None):
        if difficulty not in DIFFICULTIES:
            difficulty = "Normal"
        self.base_level = level
        self.waves_data = waves
        self.difficulty = difficulty
        self.profile = profile or PlayerProfile("Guest")
        self.wave_levels = self._build_wave_levels(level, waves)
        self.reset()

    @staticmethod
    def _build_wave_levels(base_level, waves):
        """Build the per-wave Level sequence using wave zone configs and optional map zone_order."""
        parsed_zones = []
        for idx, wave in enumerate(waves):
            if "maze" in wave:
                zone = Level.from_dict({
                    "name": wave.get("name", f"Zone {idx + 1}"),
                    "subtitle": wave.get("subtitle", ""),
                    "cols": wave.get("cols", base_level.cols),
                    "rows": wave.get("rows", base_level.rows),
                    "start_coins": base_level.start_coins,
                    "lives": base_level.lives,
                    "theme": wave.get("theme", base_level.theme),
                    "trees": wave.get("trees", base_level.trees_count),
                    "seed": wave.get("seed", base_level.seed + idx),
                    "maze": wave["maze"],
                    "movement": wave.get("movement", "march"),
                })
                parsed_zones.append(zone)
            else:
                parsed_zones.append(None)

        if base_level.zone_order and all(z is not None for z in parsed_zones):
            ordered = []
            for z_idx in base_level.zone_order:
                if 0 <= z_idx < len(parsed_zones):
                    ordered.append(parsed_zones[z_idx])
            while len(ordered) < len(waves):
                ordered.append(parsed_zones[len(ordered) % len(parsed_zones)])
            return ordered

        out = []
        for idx in range(len(waves)):
            if idx == 0 and base_level.maze_rows is not None:
                out.append(base_level)
            elif parsed_zones[idx] is not None:
                out.append(parsed_zones[idx])
            else:
                out.append(base_level)
        return out

    def reset(self):
        """Reset all runtime match state back to Wave 1 (used on init and Restart)."""
        settings = DIFFICULTIES[self.difficulty]
        self.level = self.wave_levels[0]
        self.wallet = Wallet(int(self.base_level.start_coins * settings["coins"]))
        self.lives = self.base_level.lives
        self.score = 0
        self.kills = 0
        self.kills_by_kind = {kind: 0 for kind in ENEMY_TYPES}
        self.spells_cast = 0
        self.towers_built = 0
        self.towers = []
        self.enemies = []
        self.projectiles = []
        self.spells = [MeteorSpell(), FreezeSpell()]
        self.events = []                 # messages for the view (sounds, particles...)
        self.wave_manager = WaveManager(
            self.waves_data,
            self.level.routes,
            settings["hp"],
            self.level.movement_pattern,
        )
        self.waves_cleared = 0
        self.game_over = False
        self.victory = False
        self._achievement_timer = 0.0

    # ----- player actions -----
    def place_tower(self, tower_cls, col, row):
        self.level.check_placement(col, row, self.towers)   # may raise InvalidPlacementError
        self.wallet.spend(tower_cls.cost)                    # may raise InsufficientCoinsError
        tower = tower_cls(col, row)
        self.towers.append(tower)
        self.towers_built += 1
        self.events.append(("build", tower))
        return tower

    def upgrade_tower(self, tower):
        if not tower.can_upgrade():
            raise MaxLevelReachedError(f"{tower.display_name} tower is already at max level.")
        self.wallet.spend(tower.upgrade_cost)
        tower.apply_upgrade()
        self.events.append(("upgrade", tower))

    def sell_tower(self, tower):
        self.towers.remove(tower)
        self.wallet.add(tower.sell_value)
        self.events.append(("sell", tower))

    def cycle_targeting(self, tower):
        mode = tower.cycle_targeting()
        self.events.append(("targeting", tower, mode.name))
        return mode

    def cast_spell(self, spell, x=None, y=None):
        spell.cast(self, x, y)          # may raise SpellOnCooldownError / InsufficientCoinsError
        self.spells_cast += 1

    def tower_at(self, col, row):
        for tower in self.towers:
            if tower.col == col and tower.row == row:
                return tower
        return None

    def start_next_wave(self):
        return self.wave_manager.start_next_wave()

    def spawn_enemy(self, enemy):
        self.enemies.append(enemy)

    def _relocate_to_wave_zone(self, wave_idx):
        """Advance to the next wave's zone/maze and refund existing towers 100%."""
        next_level = self.wave_levels[wave_idx]
        if next_level is self.level:
            return
        reclaimed = sum(t.total_spent for t in self.towers)
        if reclaimed > 0:
            self.wallet.add(reclaimed)
        prev_name = self.level.name
        self.towers.clear()
        self.projectiles.clear()
        self.level = next_level
        self.wave_manager.set_routes(self.level.routes, self.level.movement_pattern)
        self.events.append(("zone_change", prev_name, self.level, reclaimed))

    # ----- called by projectiles and spells -----
    def damage_enemy(self, enemy, amount, source=None):
        hp_before = enemy.hp
        killed = enemy.take_damage(amount)
        if source is not None:
            source.damage_dealt += max(0.0, hp_before - max(enemy.hp, 0.0))
        if killed:
            self.wallet.add(enemy.reward)
            self.score += enemy.reward * 10
            self.kills += 1
            self.kills_by_kind[enemy.kind] = self.kills_by_kind.get(enemy.kind, 0) + 1
            if source is not None:
                source.kills += 1
            self.events.append(("kill", enemy))

    # ----- saving rules -----
    def can_save(self):
        return not (self.game_over or self.enemies or self.wave_manager.in_progress)

    def check_can_save(self):
        if self.game_over:
            raise SaveNotAllowedError("The game is over - nothing to save.")
        if self.enemies or self.wave_manager.in_progress:
            raise SaveNotAllowedError("You can only save between waves.")

    def to_save_dict(self, player):
        self.check_can_save()
        return {"version": 2, "player": player, "map": self.base_level.name,
                "difficulty": self.difficulty, "coins": self.wallet.get_coins(),
                "lives": self.lives, "score": self.score, "kills": self.kills,
                "wave": self.waves_cleared,
                "towers": [t.to_dict() for t in self.towers],
                "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M")}

    @classmethod
    def from_save_dict(cls, data, levels, waves, profile=None):
        try:
            level = next((lvl for lvl in levels if lvl.name == data["map"]), None)
            if level is None:
                raise CorruptedSaveError(f"The saved map '{data['map']}' no longer exists.")
            state = cls(level, waves, data["difficulty"], profile)
            state.wallet = Wallet(int(data["coins"]))
            state.lives = int(data["lives"])
            state.score = int(data["score"])
            state.kills = int(data["kills"])
            wave = int(data["wave"])
            if not 0 <= wave < state.wave_manager.total_waves or state.lives <= 0:
                raise CorruptedSaveError("The save file has impossible values.")
            state.wave_manager.current = state.waves_cleared = wave
            state.level = state.wave_levels[min(wave, len(state.wave_levels) - 1)]
            state.wave_manager.set_routes(state.level.routes, state.level.movement_pattern)
            for tower_data in data["towers"]:
                tower = tower_from_dict(tower_data)
                state.level.check_placement(tower.col, tower.row, state.towers)
                state.towers.append(tower)
        except (KeyError, ValueError, TypeError, InvalidPlacementError, MaxLevelReachedError):
            raise CorruptedSaveError("The save file is damaged and can't be loaded.") from None
        return state

    # ----- achievements -----
    def _check_achievements(self):
        for achievement in ACHIEVEMENTS:
            if achievement.key not in self.profile.achievements and achievement.is_met(self):
                self.profile.achievements.add(achievement.key)
                self.events.append(("achievement", achievement))

    # ----- main update (POLYMORPHISM) -----
    def update(self, dt):
        if self.game_over:
            return
        self.enemies.extend(self.wave_manager.update(dt, len(self.enemies)))
        for spell in self.spells:
            spell.update(dt)

        # One loop, many types: each object runs ITS OWN update()
        for obj in self.towers + self.enemies + self.projectiles:
            obj.update(dt, self)

        for enemy in self.enemies:
            if enemy.reached_end:
                self.lives -= enemy.damage_to_base
                self.events.append(("leak", enemy))
        self.enemies = [e for e in self.enemies if e.alive]
        self.projectiles = [p for p in self.projectiles if p.alive]

        wm = self.wave_manager
        if not wm.in_progress and not self.enemies and self.waves_cleared < wm.current:
            self.waves_cleared = wm.current
            bonus = 30 + 5 * wm.current
            interest = self.wallet.interest()
            self.wallet.add(bonus + interest)
            self.score += bonus * 5
            self.events.append(("wave_clear", wm.current, bonus, interest))
            if wm.current < wm.total_waves and self.lives > 0:
                self._relocate_to_wave_zone(wm.current)

        if self.lives <= 0:
            self.lives = 0
            self.game_over = True
            self.victory = False
        elif wm.all_spawned and not self.enemies:
            self.game_over = True
            self.victory = True
            self.score += self.lives * 50

        self._achievement_timer -= dt
        if self._achievement_timer <= 0 or self.game_over:
            self._achievement_timer = 0.5
            self._check_achievements()


# ---------------------------------------------------------------------------
# Scores and files
# ---------------------------------------------------------------------------
def validate_player_name(name):
    name = name.strip()
    if not name:
        raise InvalidPlayerNameError("Please type your name before playing.")
    if len(name) > 15:
        raise InvalidPlayerNameError("Name is too long (max 15 characters).")
    if not all(ch.isalnum() or ch in " _-" for ch in name):
        raise InvalidPlayerNameError("Use only letters, numbers, spaces, '-' or '_'.")
    return name


class ScoreEntry:
    FIELDS = ["player", "score", "map", "difficulty", "waves", "result", "date"]

    def __init__(self, player, score, map_name, difficulty, waves, result, date=None):
        self.player = player
        self.score = int(score)
        self.map_name = map_name
        self.difficulty = difficulty
        self.waves = int(waves)
        self.result = result
        self.date = date or datetime.now().strftime("%Y-%m-%d %H:%M")

    def __lt__(self, other):
        return self.score < other.score

    def __eq__(self, other):
        return isinstance(other, ScoreEntry) and self.score == other.score

    def __str__(self):
        return f"{self.player}: {self.score} pts ({self.result}, {self.map_name})"

    def to_row(self):
        return {"player": self.player, "score": self.score, "map": self.map_name,
                "difficulty": self.difficulty, "waves": self.waves,
                "result": self.result, "date": self.date}

    @classmethod
    def from_row(cls, row):
        return cls(row["player"], row["score"], row["map"], row["difficulty"],
                   row["waves"], row["result"], row["date"])


class DataManager:
    """Reads and writes every file the game uses."""

    def __init__(self, base_dir):
        self.data_dir = os.path.join(base_dir, "data")
        self.save_dir = os.path.join(base_dir, "saves")
        os.makedirs(self.save_dir, exist_ok=True)
        self.leaderboard_path = os.path.join(self.save_dir, "leaderboard.csv")
        self.settings_path = os.path.join(self.save_dir, "settings.json")
        self.save_game_path = os.path.join(self.save_dir, "save_game.json")
        self.profiles_path = os.path.join(self.save_dir, "profiles.json")

    # ----- game data (read-only) -----
    def _load_json(self, filename):
        path = os.path.join(self.data_dir, filename)
        file = None
        try:
            file = open(path, encoding="utf-8")
            data = json.load(file)
        except FileNotFoundError:
            raise LevelFileError(f"Could not find '{filename}' in the data folder.") from None
        except json.JSONDecodeError as err:
            raise LevelFileError(f"'{filename}' is broken (line {err.lineno}): {err.msg}") from None
        else:
            return data
        finally:
            if file is not None:
                file.close()

    def load_levels(self):
        data = self._load_json("maps.json")
        levels = [Level.from_dict(item) for item in data.get("levels", [])]
        if not levels:
            raise LevelFileError("maps.json does not contain any maps.")
        return levels

    def load_waves(self):
        data = self._load_json("waves.json")
        waves = data.get("waves", [])
        if not waves:
            raise LevelFileError("waves.json does not contain any waves.")
        for number, wave in enumerate(waves, start=1):
            groups = wave.get("groups", [])
            if not groups:
                raise LevelFileError(f"Wave {number}: 'groups' cannot be empty.")
            for group in groups:
                if group.get("type") not in ENEMY_TYPES:
                    raise LevelFileError(f"Wave {number}: unknown enemy type '{group.get('type')}'.")
                if not isinstance(group.get("count"), int) or group["count"] <= 0:
                    raise LevelFileError(f"Wave {number}: 'count' must be a positive whole number.")
                interval = group.get("interval", 1.0)
                if not isinstance(interval, (int, float)) or interval < 0:
                    raise LevelFileError(f"Wave {number}: 'interval' must be a non-negative number.")
            if "maze" in wave:
                # Validate maze connectivity at load time so broken configs fail fast
                Level.from_dict({
                    "name": wave.get("name", f"Wave {number}"),
                    "cols": wave.get("cols", 24),
                    "rows": wave.get("rows", 14),
                    "theme": wave.get("theme", "grass"),
                    "maze": wave["maze"],
                    "movement": wave.get("movement", "march"),
                })
        return waves

    # ----- leaderboard (CSV) -----
    def load_leaderboard(self, top=10):
        entries = []
        try:
            with open(self.leaderboard_path, newline="", encoding="utf-8") as file:
                for row in csv.DictReader(file):
                    try:
                        entries.append(ScoreEntry.from_row(row))
                    except (KeyError, ValueError, TypeError):
                        continue           # skip a damaged row instead of crashing
        except FileNotFoundError:
            return []                      # first run: no scores yet
        entries.sort(reverse=True)         # uses ScoreEntry.__lt__
        return entries[:top]

    def save_score(self, entry):
        is_new = not os.path.exists(self.leaderboard_path)
        with open(self.leaderboard_path, "a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=ScoreEntry.FIELDS)
            if is_new:
                writer.writeheader()
            writer.writerow(entry.to_row())

    # ----- launcher settings (JSON) -----
    def load_settings(self):
        try:
            with open(self.settings_path, encoding="utf-8") as file:
                return json.load(file)
        except (FileNotFoundError, json.JSONDecodeError):
            return {"player": "", "difficulty": "Normal", "map_index": 0}

    def save_settings(self, settings):
        with open(self.settings_path, "w", encoding="utf-8") as file:
            json.dump(settings, file, indent=2)

    # ----- saved game (JSON) -----
    def has_saved_game(self):
        return os.path.exists(self.save_game_path)

    def save_game(self, state, player):
        data = state.to_save_dict(player)          # may raise SaveNotAllowedError
        temp_path = self.save_game_path + ".tmp"   # write to a temp file first: a crash
        with open(temp_path, "w", encoding="utf-8") as file:   # can't leave half a save
            json.dump(data, file, indent=2)
        os.replace(temp_path, self.save_game_path)

    def read_saved_game(self):
        """Returns the saved data as a dict, or raises CorruptedSaveError."""
        try:
            with open(self.save_game_path, encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            raise CorruptedSaveError("There is no saved game.") from None
        except json.JSONDecodeError:
            raise CorruptedSaveError("The save file is damaged and can't be loaded.") from None
        if not isinstance(data, dict) or "player" not in data:
            raise CorruptedSaveError("The save file is damaged and can't be loaded.")
        return data

    def delete_saved_game(self):
        try:
            os.remove(self.save_game_path)
        except FileNotFoundError:
            pass

    # ----- player profiles (JSON) -----
    def _load_profiles(self):
        try:
            with open(self.profiles_path, encoding="utf-8") as file:
                data = json.load(file)
            return data if isinstance(data, dict) else {}
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def load_profile(self, name):
        data = self._load_profiles().get(name.lower())
        if data is None:
            return PlayerProfile(name)
        try:
            return PlayerProfile.from_dict(data)
        except (KeyError, ValueError, TypeError):
            return PlayerProfile(name)       # damaged entry: start fresh instead of crashing

    def save_profile(self, profile):
        profiles = self._load_profiles()
        profiles[profile.name.lower()] = profile.to_dict()
        with open(self.profiles_path, "w", encoding="utf-8") as file:
            json.dump(profiles, file, indent=2)
