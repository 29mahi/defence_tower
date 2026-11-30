"""Pygame window for the Tower Defense game (the "View" in MVC-lite).

This file only DRAWS the game and reads mouse/keyboard input.
All rules (coins, damage, waves, maze pathfinding) live in models.py.
Everything is drawn with code, so no external image files are needed.
"""
import math
import random

import pygame

from audio_manager import AudioManager
from exceptions import GameError, InvalidPlacementError
from models import (CELL, MOVEMENT_LABELS, TIER_NAMES, TOWER_TYPES, Arrow,
                    CannonBall, Demon, DreadLord, IceShard, LaserBolt,
                    MeteorStrike)

WIDTH, HEIGHT = 1280, 720
MAP_H = 600
FPS = 60

WHITE = (240, 240, 245)
GOLD = (255, 204, 64)
RED = (235, 70, 70)
GREEN = (90, 215, 110)
ICE = (120, 220, 255)
PURPLE = (170, 80, 255)
CYAN = (90, 225, 235)
HUD_BG = (22, 26, 38)
HUD_PANEL = (38, 44, 62)

THEMES = {
    "grass": {
        "ground": (84, 150, 74), "ground2": (80, 144, 70),
        "road": (212, 184, 132), "edge": (150, 118, 76), "deco": "grass",
        "wall_top": (76, 118, 62), "wall_side": (54, 84, 46), "wall_trim": (98, 144, 78),
        "trees": ["oak", "oak", "oak", "pine", "pine"], "ambient": "fireflies",
        "accent": (110, 220, 120),
    },
    "courtyard": {
        "ground": (108, 120, 102), "ground2": (100, 112, 95),
        "road": (176, 168, 152), "edge": (110, 104, 92), "deco": "courtyard",
        "wall_top": (128, 132, 142), "wall_side": (82, 86, 98), "wall_trim": (92, 142, 82),
        "trees": ["oak", "pillar", "pillar", "oak"], "ambient": "spores",
        "accent": (150, 220, 140),
    },
    "desert": {
        "ground": (226, 200, 142), "ground2": (221, 194, 136),
        "road": (160, 130, 98), "edge": (104, 80, 58), "deco": "desert",
        "wall_top": (184, 120, 76), "wall_side": (128, 76, 46), "wall_trim": (212, 152, 98),
        "trees": ["palm", "palm", "cactus", "cactus", "rock"], "ambient": "dust",
        "accent": (255, 190, 90),
    },
    "cavern": {
        "ground": (52, 56, 82), "ground2": (46, 50, 74),
        "road": (96, 106, 144), "edge": (56, 62, 92), "deco": "cavern",
        "wall_top": (74, 78, 118), "wall_side": (42, 46, 76), "wall_trim": (100, 220, 255),
        "trees": ["crystal", "crystal", "rock"], "ambient": "crystals",
        "accent": (100, 230, 255),
    },
    "frost": {
        "ground": (198, 218, 234), "ground2": (188, 210, 228),
        "road": (132, 158, 184), "edge": (82, 108, 136), "deco": "frost",
        "wall_top": (146, 194, 224), "wall_side": (90, 138, 174), "wall_trim": (225, 245, 255),
        "trees": ["snowpine", "snowpine", "ice_rock"], "ambient": "snow",
        "accent": (150, 230, 255),
    },
    "volcanic": {
        "ground": (66, 54, 56), "ground2": (58, 48, 50),
        "road": (118, 88, 78), "edge": (74, 48, 42), "deco": "volcanic",
        "wall_top": (48, 42, 50), "wall_side": (28, 22, 28), "wall_trim": (235, 95, 40),
        "trees": ["spire", "spire", "lava_rock"], "ambient": "embers",
        "accent": (255, 120, 60),
    },
    "catacombs": {
        "ground": (62, 68, 64), "ground2": (56, 62, 58),
        "road": (138, 132, 118), "edge": (78, 74, 66), "deco": "catacombs",
        "wall_top": (84, 82, 92), "wall_side": (50, 48, 58), "wall_trim": (120, 200, 140),
        "trees": ["deadtree", "gravestone", "deadtree"], "ambient": "wisps",
        "accent": (140, 245, 165),
    },
    "citadel": {
        "ground": (44, 38, 58), "ground2": (38, 32, 52),
        "road": (92, 68, 114), "edge": (56, 36, 74), "deco": "citadel",
        "wall_top": (64, 50, 86), "wall_side": (34, 24, 50), "wall_trim": (200, 90, 240),
        "trees": ["obelisk", "obelisk", "spire"], "ambient": "shadow",
        "accent": (205, 115, 255),
    },
}

TOWER_COLORS = {"arrow": (200, 150, 80), "cannon": (110, 110, 125), "ice": ICE, "laser": PURPLE}
TIER_COLORS = {1: (200, 200, 190), 2: (255, 110, 60), 3: (190, 90, 255)}
ENEMY_HEIGHT = {"skeleton": 32, "demon": 44, "dreadlord": 64}


# ---------------------------------------------------------------------------
# Small drawing helpers (with lightweight surface caching)
# ---------------------------------------------------------------------------
_CIRCLE_CACHE = {}


def alpha_circle(surf, color, alpha, pos, radius, width=0):
    """Draw a see-through circle using a bounded cached surface when possible."""
    radius = int(radius)
    alpha = int(max(0, min(255, alpha)))
    if radius <= 0 or alpha <= 0:
        return
    # Quantize alpha to multiples of 8 for cache efficiency without visible loss
    q_alpha = (alpha // 8) * 8 if alpha < 252 else 255
    key = (color[:3], q_alpha, radius, width)
    tmp = _CIRCLE_CACHE.get(key)
    if tmp is None:
        if len(_CIRCLE_CACHE) > 512:
            _CIRCLE_CACHE.clear()
        tmp = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(tmp, (*color[:3], q_alpha), (radius + 2, radius + 2), radius, width)
        _CIRCLE_CACHE[key] = tmp
    surf.blit(tmp, (int(pos[0]) - radius - 2, int(pos[1]) - radius - 2))


def rotated_rect(cx, cy, length, width, angle, start=0.0):
    """Corners of a rectangle that starts at (cx,cy)+start and points along angle."""
    ca, sa = math.cos(angle), math.sin(angle)
    px, py = -sa * width / 2, ca * width / 2
    x1, y1 = cx + ca * start, cy + sa * start
    x2, y2 = cx + ca * (start + length), cy + sa * (start + length)
    return [(x1 + px, y1 + py), (x2 + px, y2 + py), (x2 - px, y2 - py), (x1 - px, y1 - py)]


def lerp_color(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def outlined_line(surf, color, outline, a, b, width):
    pygame.draw.line(surf, outline, a, b, width + 2)
    pygame.draw.line(surf, color, a, b, width)


# ---------------------------------------------------------------------------
# Visual effects
# ---------------------------------------------------------------------------
class Particle:
    def __init__(self, x, y, vx, vy, life, color, size, gravity=0.0, drag=0.0, square=False):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.life = self.max_life = life
        self.color, self.size = color, size
        self.gravity, self.drag = gravity, drag
        self.square = square

    def update(self, dt):
        self.vx *= max(0.0, 1 - self.drag * dt)
        self.vy *= max(0.0, 1 - self.drag * dt)
        self.vy += self.gravity * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.life -= dt
        return self.life > 0

    def draw(self, surf):
        r = self.size * (self.life / self.max_life)
        if r < 1:
            return
        if self.square:
            size = max(2, int(r) // 2 * 2)
            pygame.draw.rect(surf, self.color, (int(self.x) // 3 * 3, int(self.y) // 3 * 3, size, size))
        else:
            pygame.draw.circle(surf, self.color, (int(self.x), int(self.y)), int(r))


class FloatingText:
    def __init__(self, text, x, y, color, font, life=1.0, rise=45):
        self.image = font.render(text, True, color)
        self.shadow = font.render(text, True, (0, 0, 0))
        self.x, self.y = x, y
        self.life = self.max_life = life
        self.rise = rise

    def update(self, dt):
        self.y -= self.rise * dt
        self.life -= dt
        return self.life > 0

    def draw(self, surf):
        alpha = int(255 * min(1.0, self.life / self.max_life * 1.6))
        self.image.set_alpha(alpha)
        self.shadow.set_alpha(alpha // 2)
        rect = self.image.get_rect(center=(int(self.x), int(self.y)))
        surf.blit(self.shadow, rect.move(2, 2))
        surf.blit(self.image, rect)


class Button:
    def __init__(self, rect, label, action, hotkey=""):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.sublabel = ""
        self.action = action
        self.hotkey = hotkey
        self.enabled = True
        self.selected = False
        self.dim = False
        self.icon = None
        self.cooldown_ratio = 0.0
        self.cooldown_text = ""

    def draw(self, surf, font, small, mouse, allow_hover=True):
        hovered = allow_hover and self.enabled and self.rect.collidepoint(mouse)
        if not self.enabled:
            base = (30, 34, 46)
        elif self.selected:
            base = (66, 88, 140)
        elif hovered:
            base = (56, 64, 92)
        else:
            base = HUD_PANEL
        rect = self.rect.move(0, -2) if hovered else self.rect
        pygame.draw.rect(surf, base, rect, border_radius=9)
        pygame.draw.rect(surf, GOLD if self.selected else (78, 88, 120), rect, 2, border_radius=9)
        faded = not self.enabled or self.dim
        color = (120, 124, 140) if faded else WHITE
        sub_color = (120, 124, 140) if faded else GOLD
        if self.icon:
            self.icon(surf, (rect.x + 24, rect.centery))
            surf.blit(font.render(self.label, True, color), (rect.x + 46, rect.centery - 19))
            surf.blit(small.render(self.sublabel, True, sub_color), (rect.x + 46, rect.centery + 2))
        else:
            text = font.render(self.label, True, color)
            if self.sublabel:
                surf.blit(text, text.get_rect(center=(rect.centerx, rect.centery - 9)))
                sub = small.render(self.sublabel, True, sub_color)
                surf.blit(sub, sub.get_rect(center=(rect.centerx, rect.centery + 12)))
            else:
                surf.blit(text, text.get_rect(center=rect.center))
        if self.cooldown_ratio > 0:
            h = int(rect.height * self.cooldown_ratio)
            veil = pygame.Surface((rect.width, h), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 150))
            surf.blit(veil, (rect.x, rect.bottom - h))
            cd = font.render(self.cooldown_text, True, WHITE)
            surf.blit(cd, cd.get_rect(center=(rect.right - 22, rect.centery)))
        if self.hotkey and rect.height >= 44:
            hk = small.render(f"[{self.hotkey}]", True, (130, 140, 170))
            surf.blit(hk, (rect.right - hk.get_width() - 6, rect.bottom - hk.get_height() - 3))


# ---------------------------------------------------------------------------
# The game window
# ---------------------------------------------------------------------------
class TowerDefenseGame:
    def __init__(self, state, player_name, on_save=None, audio=None):
        self.state = state
        self.player_name = player_name
        self.on_save = on_save
        self.fullscreen = False
        self.screen = self._create_screen(fullscreen=False)
        pygame.display.set_caption(f"Tower Defense - {state.level.name}")
        self.clock = pygame.time.Clock()
        self.tiny = pygame.font.SysFont("arial", 10, bold=True)
        self.small = pygame.font.SysFont("arial", 13)
        self.font = pygame.font.SysFont("arial", 17, bold=True)
        self.mid = pygame.font.SysFont("arial", 26, bold=True)
        self.big = pygame.font.SysFont("arial", 64, bold=True)

        self.map_w = state.level.cols * CELL
        self.map_h = state.level.rows * CELL
        self.map_ox = (WIDTH - self.map_w) // 2
        self.map_oy = (MAP_H - self.map_h) // 2

        self.world = pygame.Surface((self.map_w, self.map_h))
        self.vignette = self._build_vignette()
        self.shadow = self._ellipse_surface(36, 14, 70)
        self.tree_shadow = self._ellipse_surface(40, 15, 65)
        self.enemy_shadows = {
            tier: self._ellipse_surface(20 + tier * 6, (20 + tier * 6) // 3, 80)
            for tier in (1, 2, 3)
        }
        self._dim_map = pygame.Surface((WIDTH, MAP_H), pygame.SRCALPHA)
        self._dim_full = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._frost_overlay = pygame.Surface((self.map_w, self.map_h), pygame.SRCALPHA)
        self._damage_overlay = pygame.Surface((WIDTH, MAP_H), pygame.SRCALPHA)

        self._build_gate_sprites()

        self.particles, self.texts, self.rings, self.zaps = [], [], [], []
        self.banners = []
        self.seen_kinds = set()
        self.selected_type = None
        self.selected_tower = None
        self.selected_spell = None
        self.freeze_flash = 0.0
        self.achievement_popups = []
        self.speed = 1
        self.paused = False
        self.shake = 0.0
        self.damage_flash = 0.0
        self.toast = None
        self.last_wave_seen = state.wave_manager.current
        self.overlay = 0.0
        self.anim = 0.0
        self.shown_coins = float(state.wallet.get_coins())
        self.quit_early = False
        self.settings_open = False
        self.transition_timer = 0.0
        self.transition_total = 1.25
        self.transition_info = None

        self.audio = audio if audio is not None else AudioManager()
        self.audio.play_music("data/battle_theme.wav")

        self._rebuild_zone_visuals(initial=True)
        self._build_buttons()

    def _create_screen(self, fullscreen=False):
        flags = (pygame.FULLSCREEN | pygame.SCALED) if fullscreen else (pygame.SCALED | pygame.RESIZABLE)
        try:
            return pygame.display.set_mode((WIDTH, HEIGHT), flags)
        except pygame.error:
            return pygame.display.set_mode((WIDTH, HEIGHT))

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.screen = self._create_screen(self.fullscreen)

    # ----- setup & zone rebuild ---------------------------------------------
    @staticmethod
    def _ellipse_surface(w, h, alpha):
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(surf, (0, 0, 0, alpha), surf.get_rect())
        return surf

    def _rebuild_zone_visuals(self, initial=False):
        """Rebuild terrain, maze walls, trees, ambient particles, and gate anchors for state.level."""
        lvl = self.state.level
        self.theme = THEMES.get(lvl.theme, THEMES["grass"])
        pygame.display.set_caption(f"Tower Defense - {lvl.name}")

        first, last = lvl.path_points[0], lvl.path_points[-1]
        self.entry = (
            max(40, min(self.map_w - 40, first[0])),
            max(46, min(self.map_h - 24, first[1])),
        )
        self.exit = (
            max(46, min(self.map_w - 46, last[0])),
            max(54, min(self.map_h - 24, last[1])),
        )
        self.background = self._build_background()
        self.wall_sprite = self._build_wall_sprite()
        self.trees = self._build_trees()
        self.ambient = self._build_ambient()
        if not initial:
            self.selected_tower = None
            self.selected_spell = None
            self.particles.clear()
            self.rings.clear()
            self.zaps.clear()

    def _build_buttons(self):
        top, low = MAP_H + 8, MAP_H + 66

        BTN_W = 136
        BTN_GAP = 8
        TOWER_X0 = 224

        self.tower_buttons = []
        for i, cls in enumerate(TOWER_TYPES):
            bx = TOWER_X0 + i * (BTN_W + BTN_GAP)
            btn = Button((bx, top, BTN_W, 52), cls.display_name,
                         lambda c=cls: self.select_type(c), str(i + 1))
            btn.sublabel = f"${cls.cost}"
            btn.icon = lambda s, center, c=cls: self._draw_tower_icon(s, c, center)
            btn.tower_cls = cls
            self.tower_buttons.append(btn)

        self.upgrade_btn = Button((804, top, 120, 52), "Upgrade", self.upgrade_selected, "U")
        self.sell_btn    = Button((932, top, 120, 52), "Sell",    self.sell_selected,    "S")
        self.target_btn  = Button((1060, top, 206, 52), "Target", self.cycle_targeting,  "T")

        meteor, freeze = self.state.spells
        self.meteor_btn = Button((224, low, 194, 48), "Meteor", lambda: self.select_spell(meteor), "Q")
        self.meteor_btn.sublabel = f"${meteor.cost} - aim"
        self.meteor_btn.icon = self._draw_meteor_icon
        self.meteor_btn.spell = meteor
        self.freeze_btn = Button((426, low, 194, 48), "Freeze", lambda: self.cast_freeze(freeze), "W")
        self.freeze_btn.sublabel = f"${freeze.cost} - all"
        self.freeze_btn.icon = self._draw_freeze_icon
        self.freeze_btn.spell = freeze

        self.wave_btn     = Button((628, low, 194, 48), "Next Wave", self.next_wave, "Space")
        self.speed_btn    = Button((830, low, 56, 48),  "x1",        self.toggle_speed, "F")
        self.pause_btn    = Button((894, low, 74, 48),  "Pause",     self.toggle_pause, "P")
        self.restart_btn  = Button((976, low, 74, 48),  "Restart",   self.restart_game, "R")
        self.save_btn     = Button((1058, low, 66, 48), "Save",      self.save_game,    "F5")
        self.mute_btn     = Button((1132, low, 66, 48), "Mute",      self.toggle_mute,  "M")
        self.settings_btn = Button((1206, low, 62, 48), "Opts",      self.toggle_settings, "F10")

        self.buttons = self.tower_buttons + [
            self.upgrade_btn, self.sell_btn, self.target_btn,
            self.meteor_btn, self.freeze_btn, self.wave_btn,
            self.speed_btn, self.pause_btn, self.restart_btn,
            self.save_btn, self.mute_btn, self.settings_btn,
        ]

        cx, cy = WIDTH // 2, MAP_H // 2
        self.vol_down_btn       = Button((cx - 130, cy - 22, 56, 42), "-", lambda: self.adjust_volume(-0.1))
        self.vol_up_btn         = Button((cx + 74,  cy - 22, 56, 42), "+", lambda: self.adjust_volume(0.1))
        self.settings_mute_btn  = Button((cx - 130, cy + 32, 124, 40), "Mute", self.toggle_mute, "M")
        self.settings_fs_btn    = Button((cx + 6,   cy + 32, 124, 40), "Fullscreen", self.toggle_fullscreen, "F11")
        self.settings_close_btn = Button((cx - 62,  cy + 82, 124, 38), "Close", self.toggle_settings, "Esc")
        self.settings_buttons   = [
            self.vol_down_btn, self.vol_up_btn,
            self.settings_mute_btn, self.settings_fs_btn, self.settings_close_btn,
        ]

        # Pause overlay quick actions
        self.pause_resume_btn  = Button((cx - 150, cy + 70, 140, 44), "Resume", self.toggle_pause, "P")
        self.pause_restart_btn = Button((cx + 10,  cy + 70, 140, 44), "Restart", self.restart_game, "R")
        self.pause_buttons = [self.pause_resume_btn, self.pause_restart_btn]

        # Game over quick actions
        self.over_restart_btn = Button((cx - 155, 426, 145, 46), "Play Again", self.restart_game, "R")
        self.over_exit_btn    = Button((cx + 10,  426, 145, 46), "Launcher", self._finish_game_over, "Enter")
        self.over_buttons = [self.over_restart_btn, self.over_exit_btn]

    def _finish_game_over(self):
        self._close_requested = True

    def _build_background(self):
        level, th = self.state.level, self.theme
        rng = random.Random(7 + level.seed)
        bg = pygame.Surface((self.map_w, self.map_h))
        for c in range(level.cols):
            for r in range(level.rows):
                base = th["ground"] if (c + r) % 2 == 0 else th["ground2"]
                j = rng.randint(-3, 3)
                pygame.draw.rect(bg, tuple(max(0, min(255, v + j)) for v in base),
                                 (c * CELL, r * CELL, CELL, CELL))
                if th["deco"] in ("courtyard", "citadel", "catacombs"):
                    # Subtle flagstone seams for stone-floored zones
                    seam = lerp_color(base, (0, 0, 0), 0.16)
                    pygame.draw.rect(bg, seam, (c * CELL, r * CELL, CELL, CELL), 1)

        patches = pygame.Surface((self.map_w, self.map_h), pygame.SRCALPHA)
        for _ in range(26):
            w, h = rng.randint(80, 220), rng.randint(50, 140)
            x, y = rng.randint(-60, self.map_w), rng.randint(-40, self.map_h)
            if th["deco"] in ("cavern", "citadel", "volcanic"):
                shade = (255, 255, 255, rng.randint(6, 12)) if rng.random() < 0.4 else (0, 0, 15, rng.randint(18, 32))
            else:
                shade = (255, 255, 220, rng.randint(10, 18)) if rng.random() < 0.5 else (0, 30, 0, rng.randint(12, 22))
            pygame.draw.ellipse(patches, shade, (x, y, w, h))
        bg.blit(patches, (0, 0))

        # Small decorations on free tiles (avoiding road & walls)
        for _ in range(170):
            c, r = rng.randrange(level.cols), rng.randrange(level.rows)
            if (c, r) in level.path_cells or (c, r) in level.wall_cells:
                continue
            x, y = c * CELL + rng.randint(6, 34), r * CELL + rng.randint(6, 34)
            roll = rng.random()
            if th["deco"] in ("grass", "courtyard"):
                if roll < 0.5:
                    for dx in (-3, 0, 3):
                        pygame.draw.line(bg, (58, 114, 54), (x, y), (x + dx, y - 6), 2)
                elif roll < 0.78:
                    petal = rng.choice([(250, 240, 120), (250, 150, 190), (255, 255, 255)])
                    for a in range(5):
                        ang = a * 1.256
                        pygame.draw.circle(bg, petal, (int(x + math.cos(ang) * 3), int(y + math.sin(ang) * 3)), 2)
                    pygame.draw.circle(bg, (240, 190, 40), (x, y), 2)
                else:
                    pygame.draw.ellipse(bg, (110, 110, 105), (x - 4, y - 2, 9, 6))
                    pygame.draw.ellipse(bg, (140, 140, 135), (x - 4, y - 3, 9, 6))
            elif th["deco"] == "frost":
                if roll < 0.6:
                    pygame.draw.ellipse(bg, (230, 244, 255), (x - 7, y - 2, 14, 5))
                else:
                    pygame.draw.circle(bg, (165, 215, 245), (x, y), 2)
            elif th["deco"] in ("cavern", "citadel"):
                col = th["accent"] if roll < 0.35 else lerp_color(th["ground"], (255, 255, 255), 0.15)
                pygame.draw.polygon(bg, col, [(x, y - 4), (x + 3, y + 2), (x - 3, y + 2)])
            elif th["deco"] == "volcanic":
                if roll < 0.35:
                    pygame.draw.line(bg, (230, 90, 30), (x - 5, y), (x + 5, y + 2), 2)
                else:
                    pygame.draw.ellipse(bg, (40, 32, 34), (x - 5, y - 2, 10, 6))
            else:
                if roll < 0.6:
                    pygame.draw.ellipse(bg, lerp_color(th["ground"], (0, 0, 0), 0.12), (x - 6, y - 2, 12, 5))
                else:
                    pygame.draw.ellipse(bg, (130, 112, 92), (x - 4, y - 2, 9, 6))
                    pygame.draw.ellipse(bg, (160, 142, 120), (x - 4, y - 3, 9, 6))

        # Road: render EVERY route in level.routes (supports single & dual-branch mazes)
        layers = (
            (CELL + 8, lerp_color(th["edge"], (0, 0, 0), 0.45), 5),
            (CELL + 6, th["edge"], 0),
            (CELL - 6, th["road"], 0),
        )
        for width, color, drop in layers:
            for route in level.routes:
                pts = [(int(x), int(y)) for x, y in route]
                for a, b in zip(pts, pts[1:]):
                    pygame.draw.line(bg, color, (a[0], a[1] + drop), (b[0], b[1] + drop), width)
                for p in pts:
                    pygame.draw.rect(bg, color, (p[0] - width // 2, p[1] - width // 2 + drop, width, width))

        darker = lerp_color(th["road"], (0, 0, 0), 0.16)
        lighter = lerp_color(th["road"], (255, 255, 255), 0.18)
        for c, r in level.path_cells:
            for _ in range(3):
                pygame.draw.circle(bg, darker, (c * CELL + rng.randint(8, 32), r * CELL + rng.randint(8, 32)), 1)
            pygame.draw.circle(bg, lighter, (c * CELL + rng.randint(8, 32), r * CELL + rng.randint(8, 32)), 1)
            if th["deco"] in ("courtyard", "cavern", "frost", "volcanic", "citadel", "catacombs"):
                # Cobble / stone paving line accent
                pygame.draw.rect(bg, darker, (c * CELL + 6, r * CELL + 6, CELL - 12, CELL - 12), 1, border_radius=3)
        return bg

    def _build_wall_sprite(self):
        """Create a crisp 2.5D themed maze wall block sprite (CELL x CELL+10)."""
        th = self.theme
        w, h = CELL, CELL + 10
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        top_col = th["wall_top"]
        side_col = th["wall_side"]
        trim_col = th["wall_trim"]
        dark_outline = lerp_color(side_col, (0, 0, 0), 0.45)

        # Ground contact shadow
        pygame.draw.rect(surf, (0, 0, 0, 75), (2, h - 8, w - 2, 8), border_radius=3)
        # Front extruded wall face
        pygame.draw.rect(surf, side_col, (1, 14, w - 2, h - 18), border_radius=4)
        # Top cap face
        pygame.draw.rect(surf, top_col, (1, 2, w - 2, CELL - 10), border_radius=4)
        # Highlight bevel + trim
        pygame.draw.line(surf, lerp_color(top_col, (255, 255, 255), 0.25), (4, 4), (w - 5, 4), 2)
        pygame.draw.rect(surf, dark_outline, (1, 2, w - 2, h - 6), 2, border_radius=4)
        # Stone brick mortar / accent detail
        pygame.draw.line(surf, dark_outline, (3, 18), (w - 4, 18), 1)
        pygame.draw.line(surf, dark_outline, (w // 2, 18), (w // 2, h - 8), 1)
        pygame.draw.line(surf, dark_outline, (w // 3, 2), (w // 3, 18), 1)
        pygame.draw.line(surf, dark_outline, (2 * w // 3, 2), (2 * w // 3, 18), 1)
        if th["deco"] in ("cavern", "citadel", "volcanic", "frost", "courtyard"):
            pygame.draw.rect(surf, trim_col, (6, 7, 7, 4), border_radius=2)
            pygame.draw.rect(surf, trim_col, (w - 15, 11, 8, 3), border_radius=1)
        return surf

    def _build_vignette(self):
        v = pygame.Surface((self.map_w, self.map_h), pygame.SRCALPHA)
        steps = 60
        for i in range(steps):
            alpha = int(115 * (1 - i / steps) ** 2.2)
            pygame.draw.rect(v, (0, 0, 10, alpha), (i, i, self.map_w - 2 * i, self.map_h - 2 * i), 1)
        return v

    def _build_trees(self):
        trees = []
        for c, r in sorted(self.state.level.tree_cells):
            rng = random.Random(c * 131 + r * 17 + self.state.level.seed)
            style = rng.choice(self.theme["trees"])
            x = c * CELL + CELL // 2 + rng.randint(-4, 4)
            y = r * CELL + CELL - 6
            trees.append((x, y, style, rng.uniform(0, math.tau), rng.uniform(0.9, 1.15)))
        return trees

    def _build_ambient(self):
        rng = random.Random(3 + self.state.level.seed)
        return [[rng.uniform(0, self.map_w), rng.uniform(0, self.map_h), rng.uniform(0, math.tau),
                 rng.uniform(0.6, 1.4)] for _ in range(28)]

    def _build_gate_sprites(self):
        """Pre-render detailed static castle stonework for both Spawn and Exit gates."""
        # 1) Enemy Spawn Gatehouse ("BREACH GATE" - Dark Obsidian & Iron Siege Fortress)
        sw, sh = 96, 92
        sg = pygame.Surface((sw, sh), pygame.SRCALPHA)
        cx, gy = sw // 2, sh - 16
        dark_stone = (56, 54, 68)
        mid_stone = (78, 76, 94)
        trim_dark = (28, 26, 36)
        iron = (42, 44, 52)
        iron_hi = (98, 102, 116)

        # Cobble threshold apron
        pygame.draw.ellipse(sg, (26, 20, 28, 170), (cx - 40, gy - 6, 80, 22))
        pygame.draw.rect(sg, (64, 54, 64), (cx - 26, gy - 4, 52, 14), border_radius=4)
        pygame.draw.rect(sg, (120, 40, 60), (cx - 24, gy - 2, 48, 10), 1, border_radius=3)

        # Twin flanking dark siege towers
        for sx in (-1, 1):
            tx = cx + sx * 27 - 11
            pygame.draw.rect(sg, dark_stone, (tx, gy - 48, 22, 52), border_radius=3)
            pygame.draw.rect(sg, mid_stone, (tx + 2, gy - 46, 18, 46), border_radius=2)
            # Crenelated battlements on tower top
            for b in range(3):
                pygame.draw.rect(sg, mid_stone, (tx - 1 + b * 8, gy - 56, 6, 9), border_radius=1)
                pygame.draw.rect(sg, trim_dark, (tx - 1 + b * 8, gy - 56, 6, 9), 1, border_radius=1)
            # Brick lines & iron bands
            for by in range(gy - 40, gy, 10):
                pygame.draw.line(sg, trim_dark, (tx + 2, by), (tx + 20, by), 1)
            pygame.draw.rect(sg, iron, (tx, gy - 20, 22, 4))
            pygame.draw.rect(sg, trim_dark, (tx, gy - 48, 22, 52), 2, border_radius=3)
            # Narrow arrow slit
            pygame.draw.rect(sg, (18, 10, 16), (tx + 9, gy - 36, 4, 11), border_radius=1)

        # Central arch wall & battlements
        pygame.draw.rect(sg, dark_stone, (cx - 18, gy - 44, 36, 46))
        pygame.draw.rect(sg, mid_stone, (cx - 16, gy - 42, 32, 16))
        for b in range(4):
            pygame.draw.rect(sg, mid_stone, (cx - 17 + b * 9, gy - 50, 7, 7), border_radius=1)
            pygame.draw.rect(sg, trim_dark, (cx - 17 + b * 9, gy - 50, 7, 7), 1, border_radius=1)

        # Deep dark arched gateway opening
        pygame.draw.rect(sg, (14, 8, 20), (cx - 15, gy - 26, 30, 30),
                         border_top_left_radius=15, border_top_right_radius=15)
        pygame.draw.rect(sg, iron_hi, (cx - 16, gy - 27, 32, 31), 2,
                         border_top_left_radius=16, border_top_right_radius=16)

        # Open iron-banded oak siege doors folded outward
        for sx in (-1, 1):
            dx = cx - 19 if sx == -1 else cx + 12
            pygame.draw.rect(sg, (66, 42, 32), (dx, gy - 22, 7, 25), border_radius=2)
            pygame.draw.line(sg, iron_hi, (dx + 1, gy - 16), (dx + 6, gy - 16), 2)
            pygame.draw.line(sg, iron_hi, (dx + 1, gy - 8), (dx + 6, gy - 8), 2)

        # Skull / dread rune keystone above arch
        pygame.draw.circle(sg, (205, 195, 185), (cx, gy - 34), 5)
        pygame.draw.circle(sg, trim_dark, (cx, gy - 34), 5, 1)
        pygame.draw.circle(sg, (210, 40, 60), (cx - 2, gy - 35), 1)
        pygame.draw.circle(sg, (210, 40, 60), (cx + 2, gy - 35), 1)
        self.spawn_gate_sprite = sg

        # 2) Royal Castle Exit Gatehouse ("CASTLE GATE" - Bright Stone, Gold & Royal Spires)
        ew, eh = 104, 102
        eg = pygame.Surface((ew, eh), pygame.SRCALPHA)
        ecx, egy = ew // 2, eh - 16
        stone_hi = (196, 198, 210)
        stone_mid = (162, 166, 180)
        stone_edge = (96, 100, 116)
        royal_blue = (46, 86, 168)
        royal_dark = (28, 52, 112)
        gold_trim = (242, 194, 62)

        # Royal causeway apron
        pygame.draw.ellipse(eg, (20, 26, 42, 130), (ecx - 44, egy - 6, 88, 22))
        pygame.draw.rect(eg, (148, 150, 164), (ecx - 26, egy - 3, 52, 13), border_radius=4)
        pygame.draw.rect(eg, gold_trim, (ecx - 24, egy - 1, 48, 9), 1, border_radius=3)

        # Twin flanking royal watchtowers with conical slate-blue spires
        for sx in (-1, 1):
            tx = ecx + sx * 30 - 11
            pygame.draw.rect(eg, stone_mid, (tx, egy - 52, 22, 56), border_radius=3)
            pygame.draw.rect(eg, stone_hi, (tx + 2, egy - 50, 10, 52), border_radius=2)
            for by in range(egy - 42, egy, 10):
                pygame.draw.line(eg, stone_edge, (tx + 2, by), (tx + 20, by), 1)
            # Corbels & rampart ledge
            pygame.draw.rect(eg, stone_hi, (tx - 2, egy - 55, 26, 6), border_radius=2)
            pygame.draw.rect(eg, stone_edge, (tx - 2, egy - 55, 26, 6), 1, border_radius=2)
            # Conical royal roof spire
            roof = [(tx - 3, egy - 55), (tx + 25, egy - 55), (tx + 11, egy - 78)]
            pygame.draw.polygon(eg, royal_blue, roof)
            pygame.draw.polygon(eg, royal_dark, [(tx + 11, egy - 55), (tx + 25, egy - 55), (tx + 11, egy - 78)])
            pygame.draw.polygon(eg, (22, 34, 68), roof, 2)
            pygame.draw.circle(eg, gold_trim, (tx + 11, egy - 79), 3)
            pygame.draw.rect(eg, stone_edge, (tx, egy - 52, 22, 56), 2, border_radius=3)
            # Window slit
            pygame.draw.rect(eg, (48, 56, 84), (tx + 9, egy - 38, 4, 10), border_radius=2)

        # Central curtain wall + keep pediment
        pygame.draw.rect(eg, stone_mid, (ecx - 20, egy - 48, 40, 50))
        pygame.draw.rect(eg, stone_hi, (ecx - 18, egy - 46, 36, 18))
        for b in range(4):
            pygame.draw.rect(eg, stone_hi, (ecx - 18 + b * 10, egy - 55, 7, 8), border_radius=1)
            pygame.draw.rect(eg, stone_edge, (ecx - 18 + b * 10, egy - 55, 7, 8), 1, border_radius=1)
        pygame.draw.rect(eg, stone_edge, (ecx - 20, egy - 48, 40, 50), 2)

        # Warm sanctuary archway with golden trim & oak-and-brass doors
        pygame.draw.rect(eg, (255, 206, 98), (ecx - 15, egy - 28, 30, 32),
                         border_top_left_radius=15, border_top_right_radius=15)
        pygame.draw.rect(eg, (108, 72, 42), (ecx - 12, egy - 25, 24, 29),
                         border_top_left_radius=12, border_top_right_radius=12)
        pygame.draw.line(eg, (70, 44, 24), (ecx, egy - 24), (ecx, egy + 3), 2)
        pygame.draw.rect(eg, gold_trim, (ecx - 16, egy - 29, 32, 33), 2,
                         border_top_left_radius=16, border_top_right_radius=16)

        # Royal Heraldic Shield & Crown crest above arch
        shield = [(ecx - 6, egy - 42), (ecx + 6, egy - 42), (ecx + 5, egy - 34), (ecx, egy - 30), (ecx - 5, egy - 34)]
        pygame.draw.polygon(eg, royal_blue, shield)
        pygame.draw.polygon(eg, gold_trim, shield, 2)
        pygame.draw.circle(eg, gold_trim, (ecx, egy - 37), 2)
        self.exit_gate_sprite = eg

    # ----- player actions ---------------------------------------------------
    def select_type(self, cls):
        self.selected_tower = None
        self.selected_spell = None
        self.selected_type = None if self.selected_type is cls else cls

    def select_spell(self, spell):
        if not spell.ready:
            self.show_toast(f"{spell.name} is recharging ({spell.remaining:.0f}s left).")
            return
        self.selected_type = self.selected_tower = None
        self.selected_spell = None if self.selected_spell is spell else spell

    def cast_freeze(self, spell):
        try:
            self.state.cast_spell(spell)
        except GameError as err:
            self.show_toast(str(err))

    def cycle_targeting(self):
        if not self.selected_tower:
            self.show_toast("Click one of your towers first.")
            return
        mode = self.state.cycle_targeting(self.selected_tower)
        self.show_toast(f"{self.selected_tower.display_name} now targets: {mode.name}", good=True)

    def save_game(self):
        if self.on_save is None:
            self.show_toast("Saving is only available from the launcher.")
            return
        try:
            self.on_save(self.state)
        except GameError as err:
            self.show_toast(str(err))
        except OSError:
            self.show_toast("Could not write the save file.")
        else:
            self.show_toast("Game saved! Use 'Continue' in the launcher to come back.", good=True)

    def upgrade_selected(self):
        if not self.selected_tower:
            self.show_toast("Click one of your towers first.")
            return
        try:
            self.state.upgrade_tower(self.selected_tower)
        except GameError as err:
            self.show_toast(str(err))

    def sell_selected(self):
        if not self.selected_tower:
            self.show_toast("Click one of your towers first.")
            return
        self.state.sell_tower(self.selected_tower)
        self.selected_tower = None

    def next_wave(self):
        wm = self.state.wave_manager
        if not self.state.start_next_wave():
            self.show_toast("All waves are already sent!" if wm.current >= wm.total_waves
                            else "Wait - this wave is still arriving!")

    def toggle_speed(self):
        self.speed = {1: 2, 2: 3, 3: 1}[self.speed]

    def toggle_pause(self):
        if not self.state.game_over:
            self.paused = not self.paused

    def restart_game(self):
        """Reset the match cleanly back to Wave 1 on the active campaign & difficulty."""
        self.state.reset()
        self.paused = False
        self.settings_open = False
        self.overlay = 0.0
        self.shake = 0.0
        self.damage_flash = 0.0
        self.freeze_flash = 0.0
        self.transition_timer = 0.0
        self.transition_info = None
        self.toast = None
        self.banners.clear()
        self.seen_kinds.clear()
        self.achievement_popups.clear()
        self.last_wave_seen = 0
        self.selected_type = None
        self.selected_tower = None
        self.selected_spell = None
        self.shown_coins = float(self.state.wallet.get_coins())
        self._rebuild_zone_visuals(initial=False)
        self.show_toast(f"Match restarted in {self.state.level.name}!", good=True)

    def _current_volume(self):
        if pygame.mixer.get_init():
            return pygame.mixer.music.get_volume()
        return 0.0 if self.audio.is_muted else self.audio.music_volume

    def toggle_mute(self):
        self.audio.toggle_mute()

    def adjust_volume(self, delta):
        new_vol = round(max(0.0, min(1.0, self._current_volume() + delta)), 2)
        self.audio.set_volume(new_vol)

    def toggle_settings(self):
        self.settings_open = not self.settings_open

    def show_toast(self, text, good=False):
        self.toast = [text, 2.4, good]

    def add_banner(self, text, life, color):
        self.banners.append([text, life, color, life])

    # ----- input -----------------------------------------------------------
    def _handle_input(self):
        """Returns False when the game window should close."""
        self._close_requested = False
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit_early = not self.state.game_over
                return False
            if self.state.game_over:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_r:
                        self.restart_game()
                        continue
                    if self.overlay > 0.6 and event.key in (
                        pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE, pygame.K_SPACE
                    ):
                        return False
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.overlay > 0.6:
                    hit_btn = False
                    for btn in self.over_buttons:
                        if btn.enabled and btn.rect.collidepoint(event.pos):
                            btn.action()
                            hit_btn = True
                            break
                    if self._close_requested:
                        return False
                    if not hit_btn:
                        return False
                continue

            if event.type == pygame.KEYDOWN:
                key = event.key
                if key == pygame.K_F11:
                    self.toggle_fullscreen()
                elif key == pygame.K_F10:
                    self.toggle_settings()
                elif key == pygame.K_m:
                    self.toggle_mute()
                elif key == pygame.K_ESCAPE:
                    if self.settings_open:
                        self.settings_open = False
                    elif self.selected_type or self.selected_tower or self.selected_spell:
                        self.selected_type = self.selected_tower = self.selected_spell = None
                    else:
                        self.quit_early = True
                        return False
                elif self.settings_open:
                    continue
                elif key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                    idx = key - pygame.K_1
                    if idx < len(TOWER_TYPES):
                        self.select_type(TOWER_TYPES[idx])
                elif key == pygame.K_u:
                    self.upgrade_selected()
                elif key == pygame.K_t:
                    self.cycle_targeting()
                elif key == pygame.K_q:
                    self.select_spell(self.state.spells[0])
                elif key == pygame.K_w:
                    self.cast_freeze(self.state.spells[1])
                elif key == pygame.K_F5:
                    self.save_game()
                elif key == pygame.K_s:
                    self.sell_selected()
                elif key == pygame.K_SPACE:
                    self.next_wave()
                elif key == pygame.K_f:
                    self.toggle_speed()
                elif key == pygame.K_p:
                    self.toggle_pause()
                elif key == pygame.K_r:
                    self.restart_game()
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 3:
                    self.selected_type = self.selected_tower = self.selected_spell = None
                elif event.button == 1:
                    self._on_click(event.pos)
        return not self._close_requested

    def _on_click(self, pos):
        if self.settings_open:
            for btn in self.settings_buttons:
                if btn.enabled and btn.rect.collidepoint(pos):
                    btn.action()
                    return
            return
        if self.paused:
            for btn in self.pause_buttons:
                if btn.enabled and btn.rect.collidepoint(pos):
                    btn.action()
                    return
            # Still allow Pause/Restart/Mute/Opts HUD buttons while paused
            if pos[1] >= MAP_H:
                for btn in (self.pause_btn, self.restart_btn, self.save_btn, self.mute_btn, self.settings_btn):
                    if btn.enabled and btn.rect.collidepoint(pos):
                        btn.action()
                        return
            return
        if pos[1] >= MAP_H:
            for btn in self.buttons:
                if btn.enabled and btn.rect.collidepoint(pos):
                    btn.action()
                    return
            return
        mx, my = pos[0] - self.map_ox, pos[1] - self.map_oy
        if not (0 <= mx < self.map_w and 0 <= my < self.map_h):
            return
        if self.selected_spell:
            try:
                self.state.cast_spell(self.selected_spell, mx, my)
            except GameError as err:
                self.show_toast(str(err))
            else:
                self.selected_spell = None
            return
        col, row = mx // CELL, my // CELL
        if self.selected_type:
            try:
                self.state.place_tower(self.selected_type, col, row)
            except GameError as err:
                self.show_toast(str(err))
            return
        self.selected_tower = self.state.tower_at(col, row)

    # ----- turning model events into effects -------------------------------
    def _burst(self, x, y, color, count, speed, size, life=0.6, gravity=0.0, square=False):
        for _ in range(count):
            ang = random.uniform(0, math.tau)
            spd = random.uniform(speed * 0.3, speed)
            self.particles.append(Particle(x, y, math.cos(ang) * spd, math.sin(ang) * spd,
                                           random.uniform(life * 0.5, life), color,
                                           random.uniform(size * 0.6, size), gravity, 3, square))

    def _kill_effect(self, enemy):
        if enemy.kind == "skeleton":
            self.audio.play_sound("sfx_skeleton", 80, volume_scale=0.6)
        elif enemy.kind == "demon":
            self.audio.play_sound("sfx_demon", 140, volume_scale=0.7)
        elif enemy.kind == "dreadlord":
            self.audio.play_sound("sfx_dreadlord", 250, volume_scale=0.9)

        ox, oy = enemy.visual_offset()
        x, y = enemy.x + ox, enemy.y + oy - ENEMY_HEIGHT[enemy.kind] / 2 + 8

        if isinstance(enemy, DreadLord):
            self._burst(x, y, (150, 60, 255), 40, 280, 8, 0.9)
            self._burst(x, y, (30, 0, 50), 20, 120, 10, 1.2, gravity=-60)
            self._burst(x, y, (255, 255, 255), 10, 200, 4, 0.5)
            self.rings.append([x, y, 120, 0.7, 0.7, PURPLE])
            self.shake = max(self.shake, 10)
        elif isinstance(enemy, Demon):
            self._burst(x, y, (255, 150, 40), 18, 200, 6, 0.6)
            self._burst(x, y, (220, 40, 30), 12, 140, 6, 0.7)
            self._burst(x, y, (255, 220, 120), 10, 60, 3, 1.0, gravity=-80)
        else:
            self._burst(x, y, (236, 230, 208), 14, 170, 4, 0.7, gravity=300)
            self._burst(x, y, (150, 140, 120), 8, 60, 6, 0.6)
        self.texts.append(FloatingText(f"+{enemy.reward}", x, y - 12, GOLD, self.font))

    def _process_events(self):
        for ev in self.state.events:
            kind = ev[0]
            if kind == "shoot":
                tower = ev[1]
                sfx_map = {
                    "arrow": ("sfx_arrow", 50, 0.45),
                    "cannon": ("sfx_cannon", 80, 0.65),
                    "ice": ("sfx_ice", 80, 0.5),
                    "laser": ("sfx_laser", 65, 0.4),
                }
                if tower.kind in sfx_map:
                    sname, cd, vscale = sfx_map[tower.kind]
                    self.audio.play_sound(sname, cd, volume_scale=vscale)
                mx, my = tower.muzzle()
                my -= 6
                self._burst(mx, my, TOWER_COLORS[tower.kind], 4, 80, 3, 0.25)
                if tower.kind == "cannon":
                    self._burst(mx, my, (200, 200, 200), 5, 40, 5, 0.5)
                elif tower.kind == "laser":
                    self._burst(mx, my, (255, 180, 255), 3, 160, 2, 0.15)
            elif kind == "hit":
                self._burst(ev[1], ev[2], ev[3], 6, 120, 3, 0.3)
                self.audio.play_sound("sfx_hit", 110, volume_scale=0.35)
            elif kind == "explosion":
                x, y, r = ev[1], ev[2], ev[3]
                self._burst(x, y, (255, 200, 60), 18, 220, 6, 0.5)
                self._burst(x, y, (255, 110, 40), 12, 160, 7, 0.6)
                self._burst(x, y, (110, 110, 110), 10, 60, 8, 0.9, gravity=-40)
                self.rings.append([x, y, r, 0.35, 0.35, (255, 220, 120)])
                self.shake = max(self.shake, 3)
            elif kind == "frost":
                self._burst(ev[1], ev[2], ICE, 10, 110, 3, 0.45)
                self.rings.append([ev[1], ev[2], 24, 0.3, 0.3, ICE])
            elif kind == "laser_hit":
                x, y = ev[1], ev[2]
                self._burst(x, y, (255, 160, 255), 5, 180, 2, 0.2)
                self._burst(x, y, (200, 80, 255), 3, 80, 3, 0.25)
            elif kind == "kill":
                self._kill_effect(ev[1])
            elif kind == "leak":
                enemy = ev[1]
                self.shake = max(self.shake, 8)
                self.damage_flash = 0.6
                self.rings.append([self.exit[0], self.exit[1] - 10, 56, 0.4, 0.4, RED])
                self.texts.append(FloatingText(f"-{enemy.damage_to_base} lives", self.exit[0],
                                               self.exit[1] - 58, RED, self.font, 1.3))
            elif kind == "zap":
                self.zaps.append([ev[1], ev[2] - 40, ev[3], ev[4] - 8, 0.4])
                self.texts.append(FloatingText("STUNNED!", ev[3], ev[4] - 30, PURPLE, self.small))
            elif kind == "build":
                t = ev[1]
                self._burst(t.x, t.y + 10, (180, 160, 120), 14, 90, 5, 0.5)
                self.rings.append([t.x, t.y, 30, 0.3, 0.3, WHITE])
            elif kind == "upgrade":
                t = ev[1]
                for _ in range(16):
                    self.particles.append(Particle(t.x + random.uniform(-16, 16), t.y + 10, 0,
                                                   random.uniform(-90, -40), 0.8, GOLD, 3))
                self.texts.append(FloatingText(f"LEVEL {t.level}!", t.x, t.y - 28, GOLD, self.font))
            elif kind == "sell":
                t = ev[1]
                self._burst(t.x, t.y, (200, 200, 200), 12, 100, 4)
                self.texts.append(FloatingText(f"+{t.sell_value}", t.x, t.y - 10, GOLD, self.font))
            elif kind == "wave_clear":
                extra = f"  (+{ev[3]} interest)" if ev[3] else ""
                self.add_banner(f"Wave {ev[1]} cleared!  +{ev[2]} coins{extra}", 2.2, GREEN)
            elif kind == "zone_change":
                prev_name, new_level, reclaimed = ev[1], ev[2], ev[3]
                self._rebuild_zone_visuals(initial=False)
                self.transition_timer = self.transition_total
                self.transition_info = (
                    prev_name,
                    new_level.name,
                    new_level.subtitle,
                    MOVEMENT_LABELS.get(new_level.movement_pattern, "Steady March"),
                    reclaimed,
                )
                if reclaimed > 0:
                    self.show_toast(
                        f"Relocated to {new_level.name}! +{reclaimed} coins refunded (100%)",
                        good=True,
                    )
            elif kind == "crit":
                self.texts.append(FloatingText("CRIT!", ev[1], ev[2] - 30, (255, 120, 60), self.font, 0.7))
            elif kind == "summon":
                x, y = ev[1], ev[2]
                self._burst(x, y + 6, (120, 255, 150), 14, 120, 4, 0.6)
                self._burst(x, y + 6, (90, 70, 50), 10, 80, 5, 0.6)
                self.rings.append([x, y + 6, 34, 0.5, 0.5, (120, 255, 150)])
                self.texts.append(FloatingText("RISE!", x, y - 64, (140, 255, 160), self.small))
            elif kind == "meteor_cast":
                self.rings.append([ev[1], ev[2], ev[3], 0.7, 0.7, (255, 120, 40)])
            elif kind == "meteor_hit":
                x, y, r = ev[1], ev[2], ev[3]
                self._burst(x, y, (255, 220, 90), 30, 320, 8, 0.6)
                self._burst(x, y, (255, 100, 30), 24, 220, 9, 0.8)
                self._burst(x, y, (80, 70, 70), 16, 90, 11, 1.2, gravity=-50)
                self.rings.append([x, y, r * 1.3, 0.5, 0.5, (255, 180, 80)])
                self.shake = max(self.shake, 12)
            elif kind == "freeze":
                self.freeze_flash = 1.0
                for _ in range(80):
                    self.particles.append(Particle(random.uniform(0, self.map_w), random.uniform(-40, self.map_h),
                                                   random.uniform(-20, 20), random.uniform(30, 90),
                                                   random.uniform(1.5, 3), (230, 248, 255), 3))
            elif kind == "achievement":
                self.achievement_popups.append([ev[1], 4.0])
            elif kind == "targeting":
                t = ev[1]
                self.texts.append(FloatingText(ev[2].upper(), t.x, t.y - 34, ICE, self.small, 0.9))
        self.state.events.clear()

        wm = self.state.wave_manager
        if wm.current != self.last_wave_seen:
            self.last_wave_seen = wm.current
            zone_name = self.state.level.name
            if wm.wave_has(wm.current, "dreadlord"):
                self.add_banner(f"Wave {wm.current}: {zone_name} - DREAD LORDS!", 2.5, TIER_COLORS[3])
                self.shake = max(self.shake, 6)
            else:
                self.add_banner(f"Wave {wm.current}: {zone_name}", 1.9, WHITE)
        for enemy in self.state.enemies:
            if enemy.kind not in self.seen_kinds:
                self.seen_kinds.add(enemy.kind)
                if enemy.tier > 1:
                    self.add_banner(f"Tier {TIER_NAMES[enemy.tier]}: {enemy.display_name} has appeared!",
                                    2.4, TIER_COLORS[enemy.tier])

    def _update_effects(self, dt):
        active_sim = not self.paused and not self.settings_open and not self.state.game_over
        eff_dt = dt if active_sim else 0.0

        self.particles = [p for p in self.particles if p.update(eff_dt)] if active_sim else self.particles
        if active_sim:
            self.texts = [t for t in self.texts if t.update(dt)]
            for ring in self.rings:
                ring[3] -= dt
            self.rings = [r for r in self.rings if r[3] > 0]
            for zap in self.zaps:
                zap[4] -= dt
            self.zaps = [z for z in self.zaps if z[4] > 0]

        self.shake = max(0.0, self.shake - dt * 25)
        self.freeze_flash = max(0.0, self.freeze_flash - dt * 0.8)
        self.damage_flash = max(0.0, self.damage_flash - dt)
        if self.transition_timer > 0:
            self.transition_timer = max(0.0, self.transition_timer - dt)

        for popup in self.achievement_popups[:1]:
            popup[1] -= dt
        self.achievement_popups = [p for p in self.achievement_popups if p[1] > 0]

        if self.toast:
            self.toast[1] -= dt
            if self.toast[1] <= 0:
                self.toast = None
        if self.banners and active_sim:
            self.banners[0][1] -= dt
            if self.banners[0][1] <= 0:
                self.banners.pop(0)

        target = self.state.wallet.get_coins()
        self.shown_coins += (target - self.shown_coins) * min(1.0, dt * 10)

        if active_sim:
            for e in self.state.enemies:
                if e.kind == "skeleton":
                    self.audio.play_sound("sfx_walk_skeleton", 650, volume_scale=0.35)
                top = e.y + 8 - ENEMY_HEIGHT[e.kind]
                if isinstance(e, DreadLord) and random.random() < 0.3:
                    self.particles.append(Particle(
                        e.x + random.uniform(-16, 16), e.y + random.uniform(-6, 6),
                        random.uniform(-10, 10), random.uniform(-50, -20), 1.0,
                        random.choice([(90, 30, 150), (40, 10, 60), (160, 80, 255)]),
                        random.uniform(3, 6),
                    ))
                elif isinstance(e, Demon) and random.random() < 0.12:
                    self.particles.append(Particle(
                        e.x + random.uniform(-8, 8), top + 20,
                        random.uniform(-10, 10), random.uniform(-40, -20), 0.7,
                        (255, 170, 60), 2,
                    ))

            # Breach gate embers when a wave is actively spawning
            if self.state.wave_manager.in_progress and random.random() < 0.45:
                ex, ey = self.entry
                self.particles.append(Particle(
                    ex + random.uniform(-14, 14), ey + random.uniform(-24, 4),
                    random.uniform(-18, 18), random.uniform(-45, -15), 0.8,
                    random.choice([(255, 90, 60), (220, 40, 180), (255, 180, 70)]), 4,
                ))

        for mote in self.ambient:
            mote[2] += dt * mote[3]
            amb = self.theme["ambient"]
            if amb == "dust":
                mote[0] = (mote[0] + dt * 30 * mote[3]) % self.map_w
            elif amb == "snow":
                mote[0] = (mote[0] + math.sin(mote[2]) * dt * 14) % self.map_w
                mote[1] = (mote[1] + dt * 26 * mote[3]) % self.map_h
            elif amb == "embers":
                mote[0] = (mote[0] + math.cos(mote[2]) * dt * 10) % self.map_w
                mote[1] = (mote[1] - dt * 24 * mote[3]) % self.map_h
            else:
                mote[0] = (mote[0] + math.cos(mote[2] * 0.7) * dt * 12) % self.map_w
                mote[1] = (mote[1] + math.sin(mote[2]) * dt * 10) % self.map_h

        if self.state.game_over:
            self.overlay = min(1.0, self.overlay + dt * 1.2)
            if self.state.victory and random.random() < 0.6:
                self.particles.append(Particle(
                    random.uniform(0, self.map_w), -10,
                    random.uniform(-30, 30), random.uniform(80, 160), 4.0,
                    random.choice([GOLD, GREEN, ICE, (255, 120, 180)]), 5,
                ))

    def _update_buttons(self):
        coins = self.state.wallet.get_coins()
        for btn in self.tower_buttons:
            btn.selected = self.selected_type is btn.tower_cls
            btn.dim = coins < btn.tower_cls.cost
        tower = self.selected_tower
        self.upgrade_btn.enabled = self.sell_btn.enabled = tower is not None
        if tower:
            self.upgrade_btn.sublabel = f"${tower.upgrade_cost}" if tower.can_upgrade() else "MAX"
            self.upgrade_btn.dim = tower.can_upgrade() and coins < tower.upgrade_cost
            self.sell_btn.sublabel = f"+${tower.sell_value}"
        else:
            self.upgrade_btn.sublabel = self.sell_btn.sublabel = ""
        wm = self.state.wave_manager
        if wm.current >= wm.total_waves:
            self.wave_btn.label, self.wave_btn.enabled = "Final wave!", False
        elif wm.in_progress:
            self.wave_btn.label, self.wave_btn.enabled = f"Wave {wm.current} arriving", False
        else:
            self.wave_btn.enabled = True
            self.wave_btn.label = (f"Next wave ({math.ceil(wm.countdown)}s)"
                                   if not self.state.enemies else "Next Wave")
        if tower:
            self.target_btn.enabled = True
            self.target_btn.label = f"Target: {tower.targeting.name}"
            self.target_btn.sublabel = "click to change"
        else:
            self.target_btn.enabled = False
            self.target_btn.label, self.target_btn.sublabel = "Target", "select a tower"
        for btn in (self.meteor_btn, self.freeze_btn):
            spell = btn.spell
            btn.cooldown_ratio = spell.cooldown_ratio
            btn.cooldown_text = f"{math.ceil(spell.remaining)}s" if not spell.ready else ""
            btn.dim = coins < spell.cost
            btn.selected = self.selected_spell is spell
        self.save_btn.dim = not self.state.can_save()
        self.speed_btn.label = f"x{self.speed}"
        self.speed_btn.selected = self.speed > 1
        self.pause_btn.selected = self.paused
        self.mute_btn.label = "Unmute" if self.audio.is_muted else "Mute"
        self.mute_btn.selected = self.audio.is_muted
        self.settings_btn.selected = self.settings_open
        self.settings_mute_btn.label = "Unmute" if self.audio.is_muted else "Mute"
        self.settings_mute_btn.selected = self.audio.is_muted
        self.settings_fs_btn.selected = self.fullscreen
        self.settings_fs_btn.label = "Windowed" if self.fullscreen else "Fullscreen"

    # ----- drawing: scenery & castle gates ----------------------------------
    def _draw_wall(self, surf, cell):
        c, r = cell
        surf.blit(self.wall_sprite, (c * CELL, r * CELL - 6))

    def _draw_path_chevrons(self, surf):
        """Animated subtle chevrons along every active maze route to show enemy flow."""
        wm = self.state.wave_manager
        active_build = not wm.in_progress and not self.state.enemies and not self.state.game_over
        alpha = 155 if active_build else 65
        col = self.theme["accent"]
        spacing = 54.0
        offset = (self.anim * 28.0) % spacing
        for route in self.state.level.routes:
            for (x1, y1), (x2, y2) in zip(route, route[1:]):
                seg_len = math.hypot(x2 - x1, y2 - y1)
                if seg_len < 24:
                    continue
                dx, dy = (x2 - x1) / seg_len, (y2 - y1) / seg_len
                px, py = -dy, dx
                dist = offset
                while dist < seg_len - 12:
                    if dist > 12:
                        cx, cy = x1 + dx * dist, y1 + dy * dist
                        tip = (cx + dx * 5, cy + dy * 5)
                        lpt = (cx - dx * 3 + px * 5, cy - dy * 3 + py * 5)
                        rpt = (cx - dx * 3 - px * 5, cy - dy * 3 - py * 5)
                        alpha_circle(surf, col, alpha // 2, (cx, cy), 6)
                        pygame.draw.lines(surf, col, False, [lpt, tip, rpt], 2)
                    dist += spacing

    def _draw_spawn_gate(self, surf):
        """Detailed Dark Fortress Breach Gatehouse (enemy entry)."""
        ex, ey = int(self.entry[0]), int(self.entry[1])
        spawning = self.state.wave_manager.in_progress
        t = self.anim
        pulse = (math.sin(t * (7.0 if spawning else 3.2)) + 1.0) / 2.0

        # Ground glow behind doorway
        glow_r = 46 + (8 if spawning else 0) + pulse * 5
        alpha_circle(surf, (215, 45, 95), 45 + 45 * pulse + (35 if spawning else 0), (ex, ey - 14), glow_r)

        # Static fortress gatehouse base
        sw, sh = self.spawn_gate_sprite.get_size()
        top_left_x = ex - sw // 2
        top_left_y = ey - sh + 16
        surf.blit(self.spawn_gate_sprite, (top_left_x, top_left_y))

        # Animated swirling dark portal energy inside the arch
        arch_cx, arch_cy = ex, ey - 8
        alpha_circle(surf, (170, 35, 190), 90 + 70 * pulse, (arch_cx, arch_cy), 12)
        alpha_circle(surf, (255, 90, 120), 110 + 70 * pulse, (arch_cx, arch_cy), 6)

        # Spiked iron portcullis (rattles slightly higher when spawning)
        lift = 5 + math.sin(t * 14) * 1.5 if spawning else 0
        bar_top = int(ey - 25 - lift * 0.5)
        bar_bot = int(ey - 10 - lift)
        for bx in range(ex - 11, ex + 12, 5):
            pygame.draw.line(surf, (130, 136, 152), (bx, bar_top), (bx, bar_bot), 2)
            pygame.draw.polygon(surf, (180, 186, 202), [(bx - 2, bar_bot), (bx + 2, bar_bot), (bx, bar_bot + 4)])
        pygame.draw.line(surf, (96, 102, 118), (ex - 13, bar_bot - 5), (ex + 13, bar_bot - 5), 2)

        # Twin flickering crimson/amber braziers on flanking towers
        for sx in (-27, 27):
            fx = ex + sx
            fy = ey - 32
            flick = math.sin(t * 13 + sx) * 2.0
            alpha_circle(surf, (255, 110, 40), 75 + 30 * pulse, (fx, fy - 4), 12)
            pygame.draw.polygon(surf, (255, 90, 30), [(fx - 4, fy), (fx + 4, fy), (fx + flick * 0.5, fy - 11 - abs(flick))])
            pygame.draw.polygon(surf, (255, 220, 90), [(fx - 2, fy), (fx + 2, fy), (fx, fy - 7)])
            # Tattered crimson siege pennant on tower top
            py = ey - 54
            pygame.draw.line(surf, (50, 50, 60), (fx, py), (fx, py - 14), 2)
            w_off = math.sin(t * 6 + sx) * 2
            pygame.draw.polygon(surf, (190, 35, 55), [(fx, py - 14), (fx + 12, py - 10 + w_off), (fx, py - 6)])

        # Clear label tag
        tag = self.tiny.render("SPAWN", True, (255, 170, 175))
        tag_bg = pygame.Rect(0, 0, tag.get_width() + 8, tag.get_height() + 4)
        tag_bg.center = (ex, ey + 15)
        pygame.draw.rect(surf, (26, 12, 20), tag_bg, border_radius=4)
        pygame.draw.rect(surf, (185, 50, 75), tag_bg, 1, border_radius=4)
        surf.blit(tag, tag.get_rect(center=tag_bg.center))

    def _draw_castle_gate(self, surf):
        """Detailed Royal Sanctuary Castle Gatehouse (destination/exit to defend)."""
        cx, cy = int(self.exit[0]), int(self.exit[1])
        t = self.anim
        shake_x = int(math.sin(t * 55) * 3) if self.damage_flash > 0.1 else 0
        dx = cx + shake_x

        # Warm sanctuary glow (flashes red if breached)
        glow_col = RED if self.damage_flash > 0.15 else (255, 210, 100)
        glow_alpha = 140 * self.damage_flash if self.damage_flash > 0.1 else 55
        alpha_circle(surf, glow_col, glow_alpha, (dx, cy - 16), 54)

        ew, eh = self.exit_gate_sprite.get_size()
        surf.blit(self.exit_gate_sprite, (dx - ew // 2, cy - eh + 16))

        if self.damage_flash > 0.05:
            alpha_circle(surf, RED, 120 * self.damage_flash, (dx, cy - 20), 38)

        # Warm flickering golden wall lanterns
        for sx in (-17, 17):
            lx, ly = dx + sx, cy - 18
            glow = (math.sin(t * 9 + sx) + 1.0) / 2.0
            alpha_circle(surf, (255, 215, 95), 60 + 35 * glow, (lx, ly), 9)
            pygame.draw.circle(surf, (255, 240, 160), (lx, ly), 2)

        # Waving royal pennant on the central keep
        pole_x, pole_top = dx, cy - 78
        pygame.draw.line(surf, (220, 200, 130), (pole_x, cy - 52), (pole_x, pole_top), 2)
        pygame.draw.circle(surf, GOLD, (pole_x, pole_top), 3)
        wave = math.sin(t * 5.5) * 3
        flag_col = RED if self.damage_flash > 0.1 else (46, 98, 200)
        pygame.draw.polygon(
            surf, flag_col,
            [(pole_x, pole_top + 1), (pole_x + 22, pole_top + 4 + wave),
             (pole_x + 17, pole_top + 9 + wave * 0.7), (pole_x + 22, pole_top + 14 + wave),
             (pole_x, pole_top + 14)],
        )
        pygame.draw.polygon(
            surf, GOLD,
            [(pole_x, pole_top + 1), (pole_x + 22, pole_top + 4 + wave),
             (pole_x + 17, pole_top + 9 + wave * 0.7), (pole_x + 22, pole_top + 14 + wave),
             (pole_x, pole_top + 14)],
            1,
        )

        # Clear label tag
        tag_col = (255, 160, 160) if self.damage_flash > 0.1 else GOLD
        tag = self.tiny.render("CASTLE", True, tag_col)
        tag_bg = pygame.Rect(0, 0, tag.get_width() + 8, tag.get_height() + 4)
        tag_bg.center = (dx, cy + 16)
        pygame.draw.rect(surf, (18, 26, 46), tag_bg, border_radius=4)
        pygame.draw.rect(surf, GOLD if self.damage_flash <= 0.1 else RED, tag_bg, 1, border_radius=4)
        surf.blit(tag, tag.get_rect(center=tag_bg.center))

    def _draw_tree(self, surf, tree):
        x, y, style, phase, size = tree
        sway = math.sin(self.anim * 1.4 + phase) * 1.6
        surf.blit(self.tree_shadow, (x - 12, y - 8))
        if style in ("oak", "pine", "snowpine"):
            pygame.draw.rect(surf, (88, 58, 36), (x - 3, y - 16, 7, 16))
            pygame.draw.line(surf, (60, 40, 24), (x + 2, y - 15), (x + 2, y - 1), 2)
        if style == "oak":
            s = size
            blobs = [(0, -24, 15, (40, 92, 44)), (-9, -27, 11, (48, 108, 50)), (9, -28, 11, (48, 108, 50)),
                     (0, -35, 12, (60, 128, 58)), (-4, -38, 7, (82, 152, 72))]
            for i, (dx, dy, r, col) in enumerate(blobs):
                k = 0.4 + i * 0.2
                pygame.draw.circle(surf, col, (int(x + dx * s + sway * k), int(y + dy * s)), int(r * s))
            pygame.draw.circle(surf, (110, 178, 94), (int(x - 6 + sway), int(y - 40 * s)), 3)
        elif style in ("pine", "snowpine"):
            s = size
            layers = (
                [(26, -12, (46, 88, 96)), (21, -24, (58, 108, 118)), (15, -35, (215, 238, 250))]
                if style == "snowpine"
                else [(26, -12, (34, 84, 52)), (21, -24, (40, 98, 60)), (15, -35, (50, 116, 70))]
            )
            for i, (w, dy, col) in enumerate(layers):
                k = 0.3 + i * 0.4
                top = (x + sway * (k + 0.5), y + (dy - 18) * s)
                pygame.draw.polygon(surf, col, [(x - w / 2 * s + sway * k, y + dy * s),
                                                (x + w / 2 * s + sway * k, y + dy * s), top])
                pygame.draw.line(surf, lerp_color(col, (255, 255, 255), 0.25),
                                 (x - w / 4 * s + sway * k, y + (dy - 3) * s), top, 1)
        elif style == "palm":
            top_x, top_y = x + 10 + sway, y - 44 * size
            for i in range(8):
                t = i / 7
                px = x + (top_x - x) * t * t
                py = y + (top_y - y) * t
                pygame.draw.circle(surf, (120, 86, 52) if i % 2 else (140, 102, 62), (int(px), int(py)), 4)
            for i in range(6):
                ang = -math.pi / 2 + (i - 2.5) * 0.75 + sway * 0.03
                tip = (top_x + math.cos(ang) * 22, top_y + math.sin(ang) * 10 + 9)
                mid = (top_x + math.cos(ang) * 12, top_y + math.sin(ang) * 10 - 3)
                pygame.draw.polygon(surf, (52, 128, 62), [(top_x, top_y), mid, tip, (mid[0], mid[1] + 5)])
            pygame.draw.circle(surf, (96, 70, 40), (int(top_x), int(top_y + 3)), 3)
        elif style == "cactus":
            g, gd = (72, 146, 74), (50, 112, 54)
            pygame.draw.rect(surf, g, (x - 5, y - 36, 11, 36), border_radius=5)
            pygame.draw.rect(surf, g, (x - 15, y - 26, 6, 14), border_radius=3)
            pygame.draw.rect(surf, g, (x - 15, y - 15, 12, 6), border_radius=3)
            pygame.draw.rect(surf, g, (x + 9, y - 30, 6, 12), border_radius=3)
            pygame.draw.rect(surf, g, (x + 4, y - 21, 11, 6), border_radius=3)
            pygame.draw.line(surf, gd, (x + 2, y - 33), (x + 2, y - 2), 2)
            pygame.draw.circle(surf, (250, 120, 160), (x, y - 37), 3)
        elif style == "crystal":
            glow = (math.sin(self.anim * 2.5 + phase) + 1) / 2
            alpha_circle(surf, CYAN, 35 + 30 * glow, (x, y - 18), 20)
            pygame.draw.polygon(surf, (60, 165, 220), [(x - 8, y), (x - 3, y - 30), (x + 3, y - 26), (x + 7, y)])
            pygame.draw.polygon(surf, (145, 235, 255), [(x - 3, y), (x + 4, y - 36), (x + 11, y - 14), (x + 7, y)])
            pygame.draw.polygon(surf, (190, 110, 255), [(x - 13, y), (x - 10, y - 18), (x - 4, y)])
        elif style in ("spire", "obelisk"):
            col_main = (46, 36, 58) if style == "obelisk" else (52, 44, 46)
            col_rune = PURPLE if style == "obelisk" else (245, 105, 45)
            pygame.draw.polygon(surf, col_main, [(x - 9, y), (x - 6, y - 34), (x, y - 44), (x + 6, y - 34), (x + 9, y)])
            pygame.draw.polygon(surf, (22, 18, 26), [(x - 9, y), (x - 6, y - 34), (x, y - 44), (x + 6, y - 34), (x + 9, y)], 2)
            pygame.draw.line(surf, col_rune, (x, y - 30), (x, y - 10), 2)
        elif style == "pillar":
            pygame.draw.rect(surf, (132, 134, 144), (x - 8, y - 28, 16, 28), border_radius=2)
            pygame.draw.rect(surf, (162, 164, 174), (x - 10, y - 32, 20, 6), border_radius=2)
            pygame.draw.rect(surf, (84, 128, 74), (x - 8, y - 18, 10, 6), border_radius=2)
        elif style == "deadtree":
            pygame.draw.line(surf, (68, 56, 50), (x, y), (x - 1, y - 26), 5)
            pygame.draw.line(surf, (68, 56, 50), (x, y - 16), (x - 11, y - 28), 3)
            pygame.draw.line(surf, (68, 56, 50), (x, y - 20), (x + 12, y - 32), 3)
        elif style == "gravestone":
            pygame.draw.rect(surf, (112, 114, 122), (x - 8, y - 22, 16, 22), border_top_left_radius=8, border_top_right_radius=8)
            pygame.draw.rect(surf, (64, 66, 74), (x - 8, y - 22, 16, 22), 2, border_top_left_radius=8, border_top_right_radius=8)
            pygame.draw.line(surf, (70, 72, 80), (x, y - 17), (x, y - 7), 2)
            pygame.draw.line(surf, (70, 72, 80), (x - 4, y - 14), (x + 4, y - 14), 2)
        elif style == "ice_rock":
            pygame.draw.polygon(surf, (128, 182, 218), [(x - 14, y), (x - 9, y - 18), (x + 2, y - 22), (x + 14, y)])
            pygame.draw.polygon(surf, (210, 240, 255), [(x - 9, y - 18), (x + 2, y - 22), (x + 6, y - 8), (x - 4, y - 6)])
        elif style == "lava_rock":
            pygame.draw.ellipse(surf, (56, 44, 46), (x - 14, y - 16, 28, 18))
            pygame.draw.line(surf, (240, 100, 40), (x - 6, y - 10), (x + 5, y - 5), 2)
        else:   # rock
            pygame.draw.ellipse(surf, (110, 96, 80), (x - 14, y - 16, 28, 18))
            pygame.draw.ellipse(surf, (140, 124, 104), (x - 12, y - 18, 22, 14))
            pygame.draw.ellipse(surf, (120, 106, 90), (x + 2, y - 10, 14, 10))

    def _draw_ambient(self, surf):
        amb = self.theme["ambient"]
        for x, y, phase, spd in self.ambient:
            if amb == "fireflies":
                glow = (math.sin(phase * 3) + 1) / 2
                if glow > 0.3:
                    alpha_circle(surf, (255, 240, 120), 60 * glow, (x, y), 5)
                    pygame.draw.circle(surf, (255, 255, 200), (int(x), int(y)), 1)
            elif amb == "snow":
                pygame.draw.circle(surf, (240, 248, 255), (int(x), int(y)), 2)
            elif amb == "embers":
                alpha_circle(surf, (255, 110, 40), 55, (x, y), 4)
                pygame.draw.circle(surf, (255, 210, 100), (int(x), int(y)), 1)
            elif amb in ("crystals", "wisps", "shadow", "spores"):
                col = self.theme["accent"]
                glow = (math.sin(phase * 2.5) + 1) / 2
                if glow > 0.25:
                    alpha_circle(surf, col, 55 * glow, (x, y), 5)
                    pygame.draw.circle(surf, col, (int(x), int(y)), 1)
            else:
                pygame.draw.circle(surf, (250, 235, 200), (int(x), int(y + math.sin(phase) * 6)), 1)

    # ----- drawing: towers & icons -----------------------------------------
    def _draw_tower_icon(self, surf, cls, center):
        x, y = center
        pygame.draw.rect(surf, (105, 105, 118), (x - 14, y - 14, 28, 28), border_radius=6)
        if cls.kind == "arrow":
            pygame.draw.circle(surf, (150, 100, 55), (x, y), 9)
            pygame.draw.line(surf, (70, 45, 20), (x, y), (x, y - 14), 3)
            pygame.draw.line(surf, (70, 45, 20), (x - 8, y - 7), (x + 8, y - 7), 3)
        elif cls.kind == "cannon":
            pygame.draw.circle(surf, (60, 60, 70), (x, y), 10)
            pygame.draw.rect(surf, (30, 30, 36), (x - 4, y - 16, 8, 14))
        elif cls.kind == "laser":
            pygame.draw.circle(surf, (100, 30, 160), (x, y), 9)
            pygame.draw.circle(surf, PURPLE, (x, y), 5)
            pygame.draw.line(surf, (255, 180, 255), (x, y), (x, y - 14), 3)
            pygame.draw.circle(surf, (255, 220, 255), (x, y - 14), 2)
        else:
            pts = [(x + math.cos(a * math.pi / 4 - math.pi / 2) * (11 if a % 2 == 0 else 5),
                    y + math.sin(a * math.pi / 4 - math.pi / 2) * (11 if a % 2 == 0 else 5)) for a in range(8)]
            pygame.draw.polygon(surf, (170, 235, 255), pts)

    def _draw_meteor_icon(self, surf, center):
        x, y = center
        for i in range(4):
            pygame.draw.line(surf, (255, 150 - i * 25, 40), (x + 2 + i * 3, y - 2 - i * 3), (x + 12 + i * 3, y - 12 - i * 3), 3)
        pygame.draw.circle(surf, (120, 90, 80), (x - 2, y + 2), 8)
        pygame.draw.circle(surf, (160, 120, 100), (x - 4, y), 3)

    def _draw_freeze_icon(self, surf, center):
        x, y = center
        for i in range(3):
            a = i * math.pi / 3
            dx, dy = math.cos(a) * 11, math.sin(a) * 11
            pygame.draw.line(surf, (200, 240, 255), (x - dx, y - dy), (x + dx, y + dy), 3)
        pygame.draw.circle(surf, WHITE, (x, y), 3)

    def _draw_meteor(self, surf, m):
        k = m.progress
        sx, sy = m.x + 160, m.y - 360
        x, y = sx + (m.x - sx) * k, sy + (m.y - sy) * k
        alpha_circle(surf, (255, 80, 30), 40 + 80 * k, (m.x, m.y), m.radius * (0.3 + 0.7 * k), 2)
        alpha_circle(surf, (255, 80, 30), 25 * k, (m.x, m.y), m.radius)
        for i in range(6):
            t = i / 6
            tx, ty = x + (sx - x) * t * 0.25, y + (sy - y) * t * 0.25
            alpha_circle(surf, (255, 200 - i * 25, 60), 180 - i * 25, (tx, ty), 12 - i * 1.5)
        pygame.draw.circle(surf, (90, 70, 64), (int(x), int(y)), 11)
        pygame.draw.circle(surf, (140, 110, 96), (int(x - 3), int(y - 3)), 4)

    def _draw_tower(self, surf, t):
        x, base_y = int(t.x), int(t.y)
        surf.blit(self.shadow, (x - 14, base_y + 10))
        pygame.draw.rect(surf, (74, 74, 88), (x - 17, base_y + 2, 34, 14), border_radius=4)
        for i in range(3):
            pygame.draw.line(surf, (58, 58, 70), (x - 17 + 6 + i * 11, base_y + 4),
                             (x - 17 + 6 + i * 11, base_y + 14), 1)
        pygame.draw.rect(surf, (122, 122, 136), (x - 17, base_y - 20, 34, 28), border_radius=6)
        pygame.draw.rect(surf, (84, 84, 98), (x - 17, base_y - 20, 34, 28), 2, border_radius=6)
        for i in range(t.level):
            pygame.draw.circle(surf, GOLD, (x - 8 + i * 8, base_y + 9), 3)
            pygame.draw.circle(surf, (150, 110, 20), (x - 8 + i * 8, base_y + 9), 3, 1)

        y = base_y - 6
        recoil = t.recoil * 4
        ca, sa = math.cos(t.angle), math.sin(t.angle)
        if t.kind == "arrow":
            pygame.draw.circle(surf, (150, 100, 55), (x, y), 12)
            pygame.draw.polygon(surf, (90, 60, 30), rotated_rect(x, y, 20 - recoil, 4, t.angle))
            bx, by = x + ca * (9 - recoil), y + sa * (9 - recoil)
            px, py = -sa * 11, ca * 11
            pull = (x - ca * (2 + recoil * 1.5), y - sa * (2 + recoil * 1.5))
            pygame.draw.line(surf, (70, 45, 20), (bx + px, by + py), (bx - px, by - py), 3)
            pygame.draw.lines(surf, (235, 225, 200), False, [(bx + px, by + py), pull, (bx - px, by - py)], 1)
        elif t.kind == "cannon":
            pygame.draw.circle(surf, (64, 64, 74), (x, y), 13)
            pygame.draw.polygon(surf, (30, 30, 36), rotated_rect(x, y, 19 - recoil, 10, t.angle, 2 - recoil))
            pygame.draw.circle(surf, (96, 96, 108), (x, y), 7)
            pygame.draw.circle(surf, (130, 130, 145), (x - 2, y - 2), 2)
        elif t.kind == "laser":
            pulse = (math.sin(self.anim * 6 + t.x) + 1) / 2
            alpha_circle(surf, PURPLE, 50 + 70 * pulse, (x, y - 2), 16)
            pygame.draw.circle(surf, (80, 20, 130), (x, y), 12)
            pygame.draw.circle(surf, (140, 50, 200), (x, y), 8)
            pygame.draw.circle(surf, (220, 160, 255), (x, y), 4)
            pygame.draw.polygon(surf, (60, 10, 100), rotated_rect(x, y, 20 - recoil, 5, t.angle, 2))
            pygame.draw.polygon(surf, (200, 100, 255), rotated_rect(x, y, 18 - recoil, 2, t.angle, 2))
            mx2 = x + ca * (20 - recoil)
            my2 = y + sa * (20 - recoil)
            alpha_circle(surf, (255, 200, 255), 120 + 80 * pulse, (mx2, my2), 5)
            pygame.draw.circle(surf, (255, 255, 255), (int(mx2), int(my2)), 2)
        else:
            glow = (math.sin(self.anim * 3 + t.x) + 1) / 2
            alpha_circle(surf, ICE, 40 + 60 * glow, (x, y - 4), 17)
            spin = self.anim * 0.8
            cy = y - 4 + math.sin(self.anim * 2 + t.x) * 2
            pts = [(x + math.cos(spin + a * math.pi / 4) * (14 if a % 2 == 0 else 6),
                    cy + math.sin(spin + a * math.pi / 4) * (14 if a % 2 == 0 else 6)) for a in range(8)]
            pygame.draw.polygon(surf, (175, 238, 255), pts)
            pygame.draw.polygon(surf, (60, 150, 205), pts, 2)
        if t.is_stunned:
            alpha_circle(surf, PURPLE, 80, (x, y), 20)
            for _ in range(3):
                a = random.uniform(0, math.tau)
                pygame.draw.line(surf, (230, 180, 255), (x + math.cos(a) * 8, y + math.sin(a) * 8),
                                 (x + math.cos(a + 0.4) * 20, y + math.sin(a + 0.4) * 20), 2)

    # ----- drawing: enemies -------------------------------------------------
    def _draw_enemy(self, surf, e):
        ox, oy = e.visual_offset()
        x = e.x + ox
        feet = e.y + oy + 8
        facing = 1 if math.cos(e.heading) >= -0.1 else -1
        height = ENEMY_HEIGHT[e.kind]
        shadow = self.enemy_shadows[e.tier]
        surf.blit(shadow, (x - shadow.get_width() / 2, feet - shadow.get_height() / 2))

        if isinstance(e, DreadLord):
            hover = math.sin(e.anim_time * 2.2) * 3 - 5
            self._draw_dreadlord(surf, e, x, feet + hover, facing)
            feet += hover
        elif isinstance(e, Demon):
            self._draw_demon(surf, e, x, feet, facing)
        else:
            self._draw_skeleton(surf, e, x, feet, facing)

        center = (x, feet - height / 2)
        if e.is_slowed:
            alpha_circle(surf, ICE, 80, center, height / 2)
            for i in range(3):
                a = self.anim * 2 + i * 2.1
                pygame.draw.circle(surf, (220, 250, 255),
                                   (int(center[0] + math.cos(a) * height / 2.4),
                                    int(center[1] + math.sin(a) * height / 2.4)), 2)
        if e.hit_flash > 0:
            alpha_circle(surf, WHITE, 150, center, height / 2.3)

        w = {1: 26, 2: 34, 3: 50}[e.tier]
        bx, by = x - w / 2, feet - height - 10
        tier_col = TIER_COLORS[e.tier]
        pygame.draw.rect(surf, (25, 10, 15), (bx - 1, by - 1, w + 2, 7), border_radius=3)
        pygame.draw.rect(surf, lerp_color(RED, GREEN, e.hp_ratio * 1.3 - 0.15),
                         (bx, by, max(1, w * e.hp_ratio), 5), border_radius=3)
        if e.tier > 1:
            badge = self.tiny.render(TIER_NAMES[e.tier], True, tier_col)
            surf.blit(badge, (bx - badge.get_width() - 3, by - 3))

    def _draw_skeleton(self, s, e, x, fy, f):
        p = e.anim_time * (17 if e.dashing > 0 else 11)
        bob = abs(math.sin(p)) * 2
        bone, dark = (238, 232, 210), (78, 70, 56)
        hip = (x, fy - 11 - bob)
        shoulder = (x, fy - 20 - bob)
        if e.dashing > 0:
            for i in range(3):
                yy = fy - 22 + i * 6
                pygame.draw.line(s, (255, 255, 255), (x - f * 12, yy), (x - f * 24, yy), 2)
        back_foot = (x - math.sin(p) * 5, fy)
        outlined_line(s, (200, 194, 172), dark, hip, back_foot, 2)
        back_hand = (x - math.sin(p) * 5 - 3 * f, fy - 11 - bob)
        outlined_line(s, (200, 194, 172), dark, shoulder, back_hand, 2)
        pygame.draw.ellipse(s, (40, 34, 30), (x - 6, fy - 22 - bob, 12, 10))
        outlined_line(s, bone, dark, hip, (x, fy - 22 - bob), 2)
        for yy, w in ((-20.5, 6), (-17.5, 6), (-14.5, 4)):
            pygame.draw.line(s, bone, (x - w, fy + yy - bob), (x + w, fy + yy - bob), 2)
        pygame.draw.ellipse(s, bone, (x - 5, fy - 13 - bob, 10, 5))
        front_foot = (x + math.sin(p) * 5, fy)
        outlined_line(s, bone, dark, hip, front_foot, 2)
        pygame.draw.circle(s, bone, (int(front_foot[0] + 2 * f), int(fy)), 2)
        hand = (x + 6 * f + math.sin(p) * 2, fy - 13 - bob)
        outlined_line(s, bone, dark, shoulder, hand, 2)
        club_tip = (hand[0] + 6 * f, hand[1] - 10)
        outlined_line(s, (222, 212, 180), dark, hand, club_tip, 3)
        pygame.draw.circle(s, (222, 212, 180), (int(club_tip[0]), int(club_tip[1])), 4)
        pygame.draw.circle(s, dark, (int(club_tip[0]), int(club_tip[1])), 4, 1)
        hx, hy = x + f, fy - 27 - bob
        pygame.draw.circle(s, bone, (int(hx), int(hy)), 7)
        pygame.draw.circle(s, dark, (int(hx), int(hy)), 7, 1)
        pygame.draw.rect(s, bone, (hx - 4, hy + 4, 8, 4), border_radius=1)
        pygame.draw.rect(s, dark, (hx - 4, hy + 4, 8, 4), 1, border_radius=1)
        for tx in (-2, 0, 2):
            pygame.draw.line(s, dark, (hx + tx, hy + 4), (hx + tx, hy + 7), 1)
        for ex in (-2.5, 2.5):
            pygame.draw.circle(s, (20, 16, 14), (int(hx + ex + f), int(hy - 1)), 2)
        pygame.draw.circle(s, (130, 255, 150), (int(hx + 2.5 * f + f), int(hy - 1)), 1)
        pygame.draw.line(s, dark, (hx + f, hy + 1), (hx + f, hy + 2), 1)

    def _draw_demon(self, s, e, x, fy, f):
        p = e.anim_time * 9
        bob = abs(math.sin(p)) * 2
        skin, skin_dark = (196, 44, 40), (112, 18, 22)
        armor, horn = (50, 40, 52), (236, 222, 192)
        alpha_circle(s, (255, 70, 30), 40, (x, fy - 2), 14)
        flap = math.sin(e.anim_time * 7)
        root = (x - 2 * f, fy - 28 - bob)
        for k, scale in ((1, 1.0), (-1, 0.75)):
            tip = (x - (18 * scale) * f + k * 3, fy - 40 - bob - flap * 4 * scale)
            outer = (x - 22 * scale * f, fy - 26 - bob)
            inner = (x - 10 * scale * f, fy - 20 - bob)
            pygame.draw.polygon(s, (70, 12, 26), [root, tip, outer, inner])
            pygame.draw.polygon(s, (150, 32, 44), [root, tip, outer, inner], 1)
        t0 = (x - 4 * f, fy - 14 - bob)
        t1 = (x - 12 * f, fy - 10)
        t2 = (x - 17 * f, fy - 17 + math.sin(p) * 2)
        pygame.draw.lines(s, skin_dark, False, [t0, t1, t2], 3)
        pygame.draw.polygon(s, skin_dark, [t2, (t2[0] - 5 * f, t2[1] - 2), (t2[0] - 1 * f, t2[1] - 6)])
        hip_y = fy - 14 - bob
        for sign, col in ((-1, skin_dark), (1, (150, 28, 30))):
            foot = (x + sign * math.sin(p) * 5, fy - 2)
            knee = ((x + foot[0]) / 2 - 2 * f, (hip_y + foot[1]) / 2)
            pygame.draw.lines(s, col, False, [(x, hip_y), knee, foot], 5)
            pygame.draw.rect(s, (20, 14, 14), (foot[0] - 3, fy - 3, 7, 4))
        pygame.draw.line(s, skin_dark, (x - 5 * f, fy - 28 - bob), (x - 8 * f - math.sin(p) * 3, fy - 18 - bob), 4)
        torso = [(x - 8, fy - 30 - bob), (x + 8, fy - 30 - bob), (x + 5, fy - 14 - bob), (x - 5, fy - 14 - bob)]
        pygame.draw.polygon(s, skin, torso)
        pygame.draw.polygon(s, armor, [(x - 6, fy - 29 - bob), (x + 6, fy - 29 - bob),
                                       (x + 4, fy - 20 - bob), (x - 4, fy - 20 - bob)])
        pygame.draw.line(s, (200, 150, 40), (x - 5, fy - 16 - bob), (x + 5, fy - 16 - bob), 2)
        for sx in (-1, 1):
            pygame.draw.polygon(s, (120, 116, 130), [(x + sx * 6, fy - 31 - bob), (x + sx * 11, fy - 29 - bob),
                                                     (x + sx * 12, fy - 35 - bob)])
        hand = (x + 9 * f, fy - 20 - bob)
        pygame.draw.line(s, skin, (x + 5 * f, fy - 28 - bob), hand, 4)
        shaft_top = (hand[0] + 2 * f, hand[1] - 24)
        pygame.draw.line(s, (60, 46, 46), (hand[0] - 1 * f, hand[1] + 9), shaft_top, 2)
        prong = (200, 200, 212)
        pygame.draw.line(s, prong, (shaft_top[0] - 5, shaft_top[1] + 2), (shaft_top[0] + 5, shaft_top[1] + 2), 2)
        for dx in (-5, 0, 5):
            pygame.draw.line(s, prong, (shaft_top[0] + dx, shaft_top[1] + 2), (shaft_top[0] + dx, shaft_top[1] - 5), 2)
        hx, hy = x + f, fy - 35 - bob
        pygame.draw.circle(s, skin, (int(hx), int(hy)), 7)
        pygame.draw.circle(s, skin_dark, (int(hx), int(hy)), 7, 1)
        for sx in (-1, 1):
            horn_pts = [(hx + sx * 2, hy - 5), (hx + sx * 7, hy - 3), (hx + sx * 12, hy - 10),
                        (hx + sx * 11, hy - 17), (hx + sx * 9, hy - 10)]
            pygame.draw.polygon(s, horn, horn_pts)
            pygame.draw.polygon(s, (70, 50, 40), horn_pts, 1)
            pygame.draw.line(s, (40, 30, 26), (hx + sx * 11, hy - 14), (hx + sx * 11, hy - 17), 2)
        pygame.draw.line(s, skin_dark, (hx - 5, hy - 3), (hx - 1, hy - 1), 2)
        pygame.draw.line(s, skin_dark, (hx + 5, hy - 3), (hx + 1, hy - 1), 2)
        for sx in (-1, 1):
            ex = hx + sx * 3 + f
            alpha_circle(s, (255, 220, 60), 45, (ex, hy), 2)
            pygame.draw.line(s, (255, 240, 100), (ex - sx, hy), (ex + sx, hy + 1), 2)
        pygame.draw.arc(s, (40, 0, 0), (hx - 4, hy + 1, 8, 5), math.pi, math.tau, 2)
        pygame.draw.line(s, WHITE, (hx - 2, hy + 3), (hx - 2, hy + 5), 1)
        pygame.draw.line(s, WHITE, (hx + 2, hy + 3), (hx + 2, hy + 5), 1)

    def _draw_dreadlord(self, s, e, x, fy, f):
        pulse = (math.sin(self.anim * 4 + e.x * 0.01) + 1) / 2
        alpha_circle(s, (130, 40, 220), 35 + 40 * pulse, (x, fy - 28), 30 + pulse * 4)
        alpha_circle(s, (20, 0, 35), 90, (x, fy - 26), 20)
        wave = self.anim * 5
        cape = [(x - 8, fy - 46), (x + 8, fy - 46)]
        for i in range(6):
            t = i / 5
            cape.append((x + 12 - t * 28 - f * 8 + math.sin(wave + t * 4) * 2,
                         fy - 2 + math.sin(wave + i) * 3))
        pygame.draw.polygon(s, (22, 10, 32), cape)
        pygame.draw.lines(s, (150, 70, 220), False, cape[2:], 2)
        robe = [(x - 7, fy - 44), (x + 7, fy - 44), (x + 12, fy - 8), (x - 12, fy - 8)]
        pygame.draw.polygon(s, (46, 32, 64), robe)
        for i in range(6):
            hx0 = x - 12 + i * 4
            pygame.draw.polygon(s, (46, 32, 64), [(hx0, fy - 9), (hx0 + 4, fy - 9),
                                                  (hx0 + 2, fy - 2 + math.sin(wave + i) * 2)])
        rune = lerp_color((120, 40, 200), (230, 160, 255), pulse)
        pygame.draw.line(s, rune, (x, fy - 40), (x, fy - 12), 2)
        for ry in (fy - 34, fy - 26, fy - 18):
            pygame.draw.rect(s, rune, (x - 2, ry, 4, 3))
        pygame.draw.circle(s, (220, 220, 230), (int(x), int(fy - 30)), 3)
        for sx in (-1, 1):
            pygame.draw.polygon(s, (66, 66, 82), [(x + sx * 4, fy - 46), (x + sx * 13, fy - 44),
                                                  (x + sx * 12, fy - 38), (x + sx * 4, fy - 40)])
            pygame.draw.polygon(s, (170, 170, 190), [(x + sx * 7, fy - 45), (x + sx * 9, fy - 45),
                                                     (x + sx * 9, fy - 53)])
            pygame.draw.polygon(s, (170, 170, 190), [(x + sx * 10, fy - 44), (x + sx * 12, fy - 44),
                                                     (x + sx * 14, fy - 50)])
        shaft_bottom = (x + 13 * f, fy - 4)
        shaft_top = (x + 10 * f, fy - 62)
        pygame.draw.line(s, (54, 38, 32), shaft_bottom, shaft_top, 3)
        blade = [shaft_top, (shaft_top[0] - 12 * f, shaft_top[1] - 5), (shaft_top[0] - 22 * f, shaft_top[1] + 4),
                 (shaft_top[0] - 12 * f, shaft_top[1] + 1), (shaft_top[0], shaft_top[1] + 5)]
        alpha_circle(s, (170, 80, 255), 60 + 50 * pulse, (shaft_top[0] - 10 * f, shaft_top[1]), 12)
        pygame.draw.polygon(s, (205, 208, 220), blade)
        pygame.draw.polygon(s, (120, 60, 200), blade, 1)
        pygame.draw.line(s, (36, 26, 50), (x + 6 * f, fy - 40), (x + 12 * f, fy - 32), 4)
        pygame.draw.circle(s, (90, 90, 106), (int(x + 12 * f), int(fy - 32)), 3)
        hx, hy = x + f, fy - 50
        pygame.draw.polygon(s, (28, 18, 40), [(hx, hy - 13), (hx - 10, hy + 4), (hx + 10, hy + 4)])
        pygame.draw.circle(s, (28, 18, 40), (int(hx), int(hy)), 9)
        pygame.draw.circle(s, (210, 210, 220), (int(hx + f), int(hy + 1)), 5)
        for sx in (-1, 1):
            ex = hx + f + sx * 2
            alpha_circle(s, (255, 30, 30), 70 + 60 * pulse, (ex, hy), 3)
            pygame.draw.circle(s, (255, 60, 40), (int(ex), int(hy)), 1)
        pygame.draw.circle(s, (20, 12, 20), (int(hx + f), int(hy + 2)), 1)
        pygame.draw.line(s, (60, 50, 60), (hx - 2 + f, hy + 4), (hx + 2 + f, hy + 4), 1)
        for i in range(5):
            cx = hx - 8 + i * 4
            pygame.draw.polygon(s, (180, 146, 40), [(cx - 2, hy - 8), (cx + 2, hy - 8),
                                                    (cx, hy - 14 - (3 if i == 2 else 0))])

    # ----- drawing: projectiles and previews -------------------------------
    def _draw_projectile(self, surf, p):
        y_off = -6
        if isinstance(p, Arrow):
            for i, (tx, ty) in enumerate(p.trail[-5:]):
                pygame.draw.circle(surf, (255, 240, 190), (int(tx), int(ty + y_off)), 1 + i // 2)
            ca, sa = math.cos(p.angle), math.sin(p.angle)
            px, py = p.x, p.y + y_off
            pygame.draw.line(surf, (110, 70, 30), (px - ca * 12, py - sa * 12), (px, py), 3)
            pygame.draw.polygon(surf, (220, 220, 230), [(px + ca * 5, py + sa * 5),
                                                         (px - sa * 4, py + ca * 4),
                                                         (px + sa * 4, py - ca * 4)])
        elif isinstance(p, CannonBall):
            for i, (tx, ty) in enumerate(p.trail):
                alpha_circle(surf, (120, 120, 120), 20 + i * 10, (tx, ty + y_off), 2 + i // 2)
            pygame.draw.circle(surf, (25, 25, 30), (int(p.x), int(p.y + y_off)), 6)
            pygame.draw.circle(surf, (120, 120, 130), (int(p.x - 2), int(p.y + y_off - 2)), 2)
        elif isinstance(p, IceShard):
            for i, (tx, ty) in enumerate(p.trail):
                alpha_circle(surf, ICE, 30 + i * 18, (tx, ty + y_off), 1 + i // 2)
            ca, sa = math.cos(p.angle), math.sin(p.angle)
            px, py = p.x, p.y + y_off
            pygame.draw.polygon(surf, (210, 245, 255), [(px + ca * 8, py + sa * 8), (px - sa * 4, py + ca * 4),
                                                         (px - ca * 6, py - sa * 6), (px + sa * 4, py - ca * 4)])
        elif isinstance(p, LaserBolt):
            ca, sa = math.cos(p.angle), math.sin(p.angle)
            px, py = p.x, p.y + y_off
            for i, (tx, ty) in enumerate(p.trail[-6:]):
                alpha_circle(surf, PURPLE, 15 + i * 20, (tx, ty + y_off), 2 + i // 2)
            pygame.draw.line(surf, (255, 100, 255), (int(px - ca * 10), int(py - sa * 10)),
                             (int(px + ca * 6), int(py + sa * 6)), 3)
            pygame.draw.line(surf, (255, 220, 255), (int(px - ca * 7), int(py - sa * 7)),
                             (int(px + ca * 4), int(py + sa * 4)), 1)
            pygame.draw.circle(surf, (255, 255, 255), (int(px), int(py)), 2)

    def _draw_zap(self, surf, zap):
        x1, y1, x2, y2, _ = zap
        points = [(x1, y1)]
        for i in range(1, 8):
            t = i / 8
            points.append((x1 + (x2 - x1) * t + random.uniform(-8, 8), y1 + (y2 - y1) * t + random.uniform(-8, 8)))
        points.append((x2, y2))
        pygame.draw.lines(surf, (150, 60, 255), False, points, 6)
        pygame.draw.lines(surf, (240, 210, 255), False, points, 2)

    def _draw_placement_preview(self, surf):
        if self.paused or self.settings_open or self.state.game_over:
            return
        mx, my = pygame.mouse.get_pos()
        mx -= self.map_ox
        my -= self.map_oy
        if not self.selected_type or not (0 <= mx < self.map_w and 0 <= my < self.map_h):
            return
        col, row = mx // CELL, my // CELL
        try:
            self.state.level.check_placement(col, row, self.state.towers)
            ok = self.state.wallet.can_afford(self.selected_type.cost)
        except InvalidPlacementError:
            ok = False
        color = GREEN if ok else RED
        tile = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
        tile.fill((*color, 90))
        surf.blit(tile, (col * CELL, row * CELL))
        cx, cy = col * CELL + CELL // 2, row * CELL + CELL // 2
        alpha_circle(surf, color, 35, (cx, cy), self.selected_type.base_range)
        alpha_circle(surf, color, 140, (cx, cy), self.selected_type.base_range, 2)
        self._draw_tower_icon(surf, self.selected_type, (cx, cy))

    def _draw_spell_preview(self, surf):
        if not self.selected_spell or self.paused or self.settings_open or self.state.game_over:
            return
        mx, my = pygame.mouse.get_pos()
        mx -= self.map_ox
        my -= self.map_oy
        if not (0 <= mx < self.map_w and 0 <= my < self.map_h):
            return
        r = self.selected_spell.radius
        pulse = (math.sin(self.anim * 8) + 1) / 2
        alpha_circle(surf, (255, 110, 40), 40 + 30 * pulse, (mx, my), r)
        alpha_circle(surf, (255, 170, 80), 200, (mx, my), r, 2)
        pygame.draw.line(surf, (255, 200, 120), (mx - 8, my), (mx + 8, my), 2)
        pygame.draw.line(surf, (255, 200, 120), (mx, my - 8), (mx, my + 8), 2)

    def _draw_tower_info(self, surf, t):
        alpha_circle(surf, WHITE, 30, (t.x, t.y), t.range)
        alpha_circle(surf, WHITE, 120, (t.x, t.y), t.range, 2)
        line1 = self.small.render(str(t), True, WHITE)
        mouse = pygame.mouse.get_pos()
        if t.can_upgrade() and self.upgrade_btn.rect.collidepoint(mouse):
            line2_txt = (f"Next Lv{t.level + 1}: DMG {t.damage * 1.4:.0f} | "
                         f"RNG {t.range * 1.1:.0f} | {t.fire_rate * 1.15:.1f}/s (${t.upgrade_cost})")
            line2_col = GREEN
        else:
            line2_txt = f"Kills {t.kills}  |  Damage {t.damage_dealt:.0f}  |  Target: {t.targeting.name}"
            line2_col = GOLD
        line2 = self.small.render(line2_txt, True, line2_col)
        box = pygame.Rect(0, 0, max(line1.get_width(), line2.get_width()) + 16, 42)
        box.midbottom = (t.x, t.y - 28)
        box.clamp_ip(pygame.Rect(0, 0, self.map_w, self.map_h))
        panel = pygame.Surface(box.size, pygame.SRCALPHA)
        pygame.draw.rect(panel, (15, 18, 28, 225), panel.get_rect(), border_radius=6)
        surf.blit(panel, box)
        surf.blit(line1, line1.get_rect(midtop=(box.centerx, box.y + 5)))
        surf.blit(line2, line2.get_rect(midtop=(box.centerx, box.y + 22)))

    # ----- drawing: screen overlays & HUD ----------------------------------
    def _draw_top_info(self):
        s = self.state
        wm = s.wave_manager
        display_wave = wm.current if (wm.in_progress or s.enemies) else min(wm.total_waves, wm.current + 1)
        pat_label = MOVEMENT_LABELS.get(s.level.movement_pattern, "Steady March")

        # Top-left Zone / Wave HUD badge
        zone_line = f"WAVE {display_wave}/{wm.total_waves}  •  {s.level.name}"
        sub_line = f"Pattern: {pat_label}"
        next_num = wm.current if (wm.in_progress or s.enemies) else wm.current + 1
        summary = wm.wave_summary(next_num)
        if summary and not s.game_over:
            names = {"skeleton": "Skel", "demon": "Demon", "dreadlord": "DreadLord"}
            enemies_str = ", ".join(f"{cnt}x {names.get(k, k)}" for k, cnt in summary)
            sub_line += f"   |   {'Wave' if wm.in_progress else 'Next'}: {enemies_str}"

        ztxt = self.font.render(zone_line, True, GOLD)
        stxt = self.small.render(sub_line, True, WHITE)
        zw = max(ztxt.get_width(), stxt.get_width()) + 24
        zpanel = pygame.Surface((zw, 44), pygame.SRCALPHA)
        pygame.draw.rect(zpanel, (12, 16, 26, 175), zpanel.get_rect(), border_radius=8)
        pygame.draw.rect(zpanel, (*self.theme["accent"], 190), zpanel.get_rect(), 1, border_radius=8)
        self.screen.blit(zpanel, (10, 8))
        self.screen.blit(ztxt, (22, 11))
        self.screen.blit(stxt, (22, 32))

        # Top-right Player / Campaign / Audio status
        info = f"{self.player_name}  |  {s.base_level.name}  |  {s.difficulty}"
        text = self.small.render(info, True, WHITE)
        panel = pygame.Surface((text.get_width() + 16, 22), pygame.SRCALPHA)
        pygame.draw.rect(panel, (0, 0, 0, 145), panel.get_rect(), border_radius=6)
        x = WIDTH - panel.get_width() - 8
        self.screen.blit(panel, (x, 8))
        self.screen.blit(text, (x + 8, 11))

        music_label = "Audio: MUTED [M]" if self.audio.is_muted else f"Audio: ON  |  Speed: x{self.speed}"
        music_color = (255, 130, 130) if self.audio.is_muted else GREEN
        mtext = self.small.render(music_label, True, music_color)
        mpanel = pygame.Surface((mtext.get_width() + 16, 20), pygame.SRCALPHA)
        pygame.draw.rect(mpanel, (0, 0, 0, 145), mpanel.get_rect(), border_radius=6)
        mx = WIDTH - mpanel.get_width() - 8
        self.screen.blit(mpanel, (mx, 34))
        self.screen.blit(mtext, (mx + 8, 36))

        if not wm.in_progress and not s.enemies and wm.current < wm.total_waves and not s.game_over:
            msg = (f"Build defenses for {s.level.name}! Wave {wm.current + 1} in "
                   f"{math.ceil(wm.countdown)}s (SPACE to start)")
            t = self.font.render(msg, True, WHITE)
            box = t.get_rect(center=(WIDTH // 2, MAP_H - 22)).inflate(22, 10)
            panel = pygame.Surface(box.size, pygame.SRCALPHA)
            pygame.draw.rect(panel, (10, 14, 24, 175), panel.get_rect(), border_radius=8)
            pygame.draw.rect(panel, (*self.theme["accent"], 180), panel.get_rect(), 1, border_radius=8)
            self.screen.blit(panel, box)
            self.screen.blit(t, t.get_rect(center=box.center))

    def _draw_zone_transition(self):
        if self.transition_timer <= 0 or not self.transition_info:
            return
        prev_name, new_name, subtitle, pat_label, reclaimed = self.transition_info
        k = self.transition_timer / self.transition_total
        alpha = int(215 * min(1.0, k * 2.2))

        self._dim_map.fill((10, 14, 24, alpha))
        self.screen.blit(self._dim_map, (0, 0))

        card_w, card_h = 540, 148
        card = pygame.Rect((WIDTH - card_w) // 2, (MAP_H - card_h) // 2, card_w, card_h)
        csurf = pygame.Surface(card.size, pygame.SRCALPHA)
        c_alpha = int(240 * min(1.0, k * 2.4))
        pygame.draw.rect(csurf, (20, 26, 42, c_alpha), csurf.get_rect(), border_radius=14)
        pygame.draw.rect(csurf, (*self.theme["accent"], c_alpha), csurf.get_rect(), 2, border_radius=14)
        self.screen.blit(csurf, card)

        wm = self.state.wave_manager
        hdr = self.small.render(f"ENTERING WAVE {wm.current + 1} OF {wm.total_waves}", True, self.theme["accent"])
        title = self.mid.render(new_name, True, GOLD)
        sub = self.small.render(subtitle or f"Departing {prev_name}", True, WHITE)
        pat = self.small.render(f"Movement Pattern: {pat_label}", True, ICE)
        hdr.set_alpha(c_alpha)
        title.set_alpha(c_alpha)
        sub.set_alpha(c_alpha)
        pat.set_alpha(c_alpha)
        self.screen.blit(hdr, hdr.get_rect(center=(card.centerx, card.y + 24)))
        self.screen.blit(title, title.get_rect(center=(card.centerx, card.y + 52)))
        self.screen.blit(sub, sub.get_rect(center=(card.centerx, card.y + 82)))
        self.screen.blit(pat, pat.get_rect(center=(card.centerx, card.y + 106)))
        if reclaimed > 0:
            rec = self.small.render(f"+{reclaimed} coins reclaimed from previous towers (100% refund)", True, GREEN)
            rec.set_alpha(c_alpha)
            self.screen.blit(rec, rec.get_rect(center=(card.centerx, card.y + 128)))

    def _draw_toast(self):
        if not self.toast:
            return
        text, life, good = self.toast
        img = self.font.render(text, True, WHITE)
        box = img.get_rect(center=(WIDTH // 2, 72)).inflate(28, 14)
        slide = min(1.0, (2.4 - life) * 8)
        box.y -= int((1 - slide) * 20)
        panel = pygame.Surface(box.size, pygame.SRCALPHA)
        alpha = int(230 * min(1.0, life * 3))
        fill, edge = ((40, 140, 70), (140, 255, 170)) if good else ((170, 40, 40), (255, 140, 140))
        pygame.draw.rect(panel, (*fill, alpha), panel.get_rect(), border_radius=10)
        pygame.draw.rect(panel, (*edge, alpha), panel.get_rect(), 2, border_radius=10)
        self.screen.blit(panel, box)
        img.set_alpha(alpha)
        self.screen.blit(img, img.get_rect(center=box.center))

    def _draw_achievement_popup(self):
        if not self.achievement_popups:
            return
        ach, life = self.achievement_popups[0]
        slide = min(1.0, (4.0 - life) * 5, life * 3)
        box = pygame.Rect(0, 0, 330, 58)
        box.topleft = (12 - int((1 - slide) * 360), 60)
        panel = pygame.Surface(box.size, pygame.SRCALPHA)
        pygame.draw.rect(panel, (30, 26, 12, 235), panel.get_rect(), border_radius=10)
        pygame.draw.rect(panel, (*GOLD, 255), panel.get_rect(), 2, border_radius=10)
        self.screen.blit(panel, box)
        cx, cy = box.x + 30, box.y + 29
        pygame.draw.polygon(self.screen, GOLD, [(cx - 11, cy - 14), (cx + 11, cy - 14), (cx + 7, cy + 2), (cx - 7, cy + 2)])
        pygame.draw.rect(self.screen, GOLD, (cx - 3, cy + 2, 6, 7))
        pygame.draw.rect(self.screen, GOLD, (cx - 9, cy + 9, 18, 4))
        self.screen.blit(self.small.render("ACHIEVEMENT UNLOCKED", True, GOLD), (box.x + 56, box.y + 8))
        self.screen.blit(self.font.render(ach.title, True, WHITE), (box.x + 56, box.y + 24))

    def _draw_banner(self):
        if not self.banners or self.state.game_over or self.transition_timer > 0.3:
            return
        text, life, color, total = self.banners[0]
        grow = min(1.0, (total - life) * 4)
        img = self.mid.render(text, True, color)
        img = pygame.transform.rotozoom(img, 0, 0.6 + 0.5 * grow)
        img.set_alpha(int(255 * min(1.0, life * 2.5)))
        rect = img.get_rect(center=(WIDTH // 2, MAP_H // 2 - 130))
        shadow = self.mid.render(text, True, (0, 0, 0))
        shadow = pygame.transform.rotozoom(shadow, 0, 0.6 + 0.5 * grow)
        shadow.set_alpha(int(150 * min(1.0, life * 2.5)))
        self.screen.blit(shadow, rect.move(3, 3))
        self.screen.blit(img, rect)

    def _draw_hud(self, mouse):
        s = self.screen
        allow_hover = not self.settings_open and not self.state.game_over
        pygame.draw.rect(s, HUD_BG, (0, MAP_H, WIDTH, HEIGHT - MAP_H))
        pygame.draw.line(s, (78, 90, 125), (0, MAP_H), (WIDTH, MAP_H), 2)
        y = MAP_H
        pygame.draw.circle(s, GOLD, (24, y + 24), 10)
        pygame.draw.circle(s, (200, 150, 30), (24, y + 24), 7)
        s.blit(self.small.render("$", True, (255, 240, 180)), (21, y + 16))
        s.blit(self.mid.render(str(int(round(self.shown_coins))), True, GOLD), (40, y + 9))
        hx, hy = 138, y + 22
        heart = RED if self.damage_flash <= 0 else WHITE
        pygame.draw.circle(s, heart, (hx - 4, hy - 2), 5)
        pygame.draw.circle(s, heart, (hx + 4, hy - 2), 5)
        pygame.draw.polygon(s, heart, [(hx - 9, hy), (hx + 9, hy), (hx, hy + 10)])
        s.blit(self.mid.render(str(self.state.lives), True, WHITE), (152, y + 9))
        wm = self.state.wave_manager
        s.blit(self.font.render(f"Wave {wm.current}/{wm.total_waves}", True, (190, 200, 230)), (14, y + 52))
        s.blit(self.font.render(f"Score {self.state.score}", True, (190, 200, 230)), (14, y + 76))
        s.blit(self.small.render(f"Kills {self.state.kills}", True, (150, 160, 190)), (122, y + 55))
        s.blit(self.small.render(f"+{self.state.wallet.interest()} interest", True, (150, 160, 190)), (122, y + 79))
        for btn in self.buttons:
            if self.paused and btn not in (self.pause_btn, self.restart_btn, self.save_btn, self.mute_btn, self.settings_btn):
                btn.draw(s, self.font, self.small, mouse, allow_hover=False)
            else:
                btn.draw(s, self.font, self.small, mouse, allow_hover=allow_hover)

    def _draw_overlays(self):
        mouse = pygame.mouse.get_pos()
        if self.paused and not self.settings_open and not self.state.game_over:
            self._dim_map.fill((0, 0, 0, 130))
            self.screen.blit(self._dim_map, (0, 0))
            t = self.big.render("PAUSED", True, WHITE)
            self.screen.blit(t, t.get_rect(center=(WIDTH // 2, MAP_H // 2 - 20)))
            h = self.font.render("Press P to resume, R to restart, or Esc to quit", True, (200, 210, 230))
            self.screen.blit(h, h.get_rect(center=(WIDTH // 2, MAP_H // 2 + 28)))
            for btn in self.pause_buttons:
                btn.draw(self.screen, self.font, self.small, mouse)

        if self.settings_open and not self.state.game_over:
            self._dim_map.fill((0, 0, 0, 150))
            self.screen.blit(self._dim_map, (0, 0))
            cx, cy = WIDTH // 2, MAP_H // 2
            panel = pygame.Rect(cx - 180, cy - 115, 360, 245)
            pygame.draw.rect(self.screen, HUD_BG, panel, border_radius=12)
            pygame.draw.rect(self.screen, GOLD, panel, 2, border_radius=12)
            title = self.mid.render("SETTINGS", True, GOLD)
            self.screen.blit(title, title.get_rect(center=(cx, cy - 86)))
            vol = self._current_volume()
            pct = int(round(vol * 100))
            vol_txt = self.font.render(f"Music: {pct}%", True, WHITE)
            self.screen.blit(vol_txt, vol_txt.get_rect(center=(cx, cy - 48)))
            bar_rect = pygame.Rect(cx - 64, cy - 9, 128, 16)
            pygame.draw.rect(self.screen, (30, 34, 48), bar_rect, border_radius=6)
            fill_w = int(bar_rect.width * vol)
            if fill_w > 0:
                pygame.draw.rect(self.screen, GREEN if not self.audio.is_muted else RED,
                                 (bar_rect.x, bar_rect.y, fill_w, bar_rect.height), border_radius=6)
            pygame.draw.rect(self.screen, (90, 100, 130), bar_rect, 2, border_radius=6)
            for btn in self.settings_buttons:
                btn.draw(self.screen, self.font, self.small, mouse)

        if self.state.game_over:
            k = self.overlay
            self._dim_full.fill((5, 8, 18, int(190 * k)))
            self.screen.blit(self._dim_full, (0, 0))
            win = self.state.victory
            title = self.big.render("VICTORY!" if win else "DEFEAT", True, GOLD if win else RED)
            title = pygame.transform.rotozoom(title, 0, 0.5 + 0.5 * min(1.0, k * 1.5))
            title.set_alpha(int(255 * k))
            self.screen.blit(title, title.get_rect(center=(WIDTH // 2, 195)))
            lines = [
                f"Final Zone: {self.state.level.name}",
                f"Score: {self.state.score}",
                f"Enemies defeated: {self.state.kills}",
                f"Waves cleared: {self.state.waves_cleared}/{self.state.wave_manager.total_waves}",
                f"Lives left: {self.state.lives}",
            ]
            for i, line in enumerate(lines):
                img = self.font.render(line, True, WHITE)
                img.set_alpha(int(255 * k))
                self.screen.blit(img, img.get_rect(center=(WIDTH // 2, 265 + i * 28)))
            if k > 0.6:
                for btn in self.over_buttons:
                    btn.draw(self.screen, self.font, self.small, mouse)

    def _draw(self):
        w = self.world
        w.blit(self.background, (0, 0))
        self._draw_path_chevrons(w)
        if self.selected_tower:
            self._draw_tower_info(w, self.selected_tower)

        # DEPTH SORT: maze walls, trees, towers, enemies, spawn gate, castle gate
        drawables = [(r * CELL + CELL, self._draw_wall, (c, r)) for c, r in self.state.level.wall_cells]
        drawables += [(tree[1], self._draw_tree, tree) for tree in self.trees]
        drawables += [(t.y + 14, self._draw_tower, t) for t in self.state.towers]
        drawables += [(e.y + 8, self._draw_enemy, e) for e in self.state.enemies]
        drawables.append((self.entry[1] + 20, lambda s, _: self._draw_spawn_gate(s), None))
        drawables.append((self.exit[1] + 20, lambda s, _: self._draw_castle_gate(s), None))
        drawables.sort(key=lambda item: item[0])
        for _, draw_fn, obj in drawables:
            draw_fn(w, obj)

        for p in self.state.projectiles:
            if isinstance(p, MeteorStrike):
                self._draw_meteor(w, p)
            else:
                self._draw_projectile(w, p)
        for x, y, r, life, max_life, color in self.rings:
            k = 1 - life / max_life
            alpha_circle(w, color, 200 * (1 - k), (x, y), 6 + r * k, 3)
        for zap in self.zaps:
            self._draw_zap(w, zap)
        for p in self.particles:
            p.draw(w)
        self._draw_ambient(w)
        w.blit(self.vignette, (0, 0))
        for t in self.texts:
            t.draw(w)
        self._draw_placement_preview(w)
        self._draw_spell_preview(w)
        if self.freeze_flash > 0:
            self._frost_overlay.fill((150, 220, 255, int(70 * self.freeze_flash)))
            pygame.draw.rect(self._frost_overlay, (220, 245, 255, int(170 * self.freeze_flash)),
                             self._frost_overlay.get_rect(), 18)
            w.blit(self._frost_overlay, (0, 0))

        ox = random.uniform(-self.shake, self.shake) if self.shake > 0 else 0
        oy = random.uniform(-self.shake, self.shake) if self.shake > 0 else 0
        self.screen.fill((16, 20, 30))
        pygame.draw.rect(self.screen, (48, 56, 78),
                         (self.map_ox - 2, self.map_oy - 2, self.map_w + 4, self.map_h + 4), 2, border_radius=4)
        self.screen.blit(w, (self.map_ox + ox, self.map_oy + oy))
        if self.damage_flash > 0:
            self._damage_overlay.fill((0, 0, 0, 0))
            pygame.draw.rect(self._damage_overlay, (255, 0, 0, int(160 * self.damage_flash)),
                             self._damage_overlay.get_rect(), 14)
            self.screen.blit(self._damage_overlay, (0, 0))
        self._draw_top_info()
        self._draw_zone_transition()
        self._draw_banner()
        self._draw_toast()
        self._draw_achievement_popup()
        self._draw_hud(pygame.mouse.get_pos())
        self._draw_overlays()
        pygame.display.flip()

    # ----- main loop --------------------------------------------------------
    def step(self, dt):
        """One frame of the game (used by run() and by tests)."""
        self.anim += dt
        if not self.paused and not self.settings_open and not self.state.game_over:
            for _ in range(self.speed):
                self.state.update(dt)
                if self.state.game_over:
                    break
        self._process_events()
        self._update_effects(dt)
        self._update_buttons()
        self._draw()

    def run(self):
        running = True
        while running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            running = self._handle_input()
            if running:
                self.step(dt)
        if self.quit_early:
            result = "Quit"
        else:
            result = "Victory" if self.state.victory else "Defeat"
        return {"result": result, "score": self.state.score, "kills": self.state.kills,
                "waves": self.state.waves_cleared}


def run_game(state, player_name, on_save=None, audio=None):
    """Open the pygame window, play one game, close the window, return the result."""
    pygame.init()
    try:
        game = TowerDefenseGame(state, player_name, on_save, audio=audio)
        return game.run()
    finally:
        pygame.quit()


if __name__ == "__main__":
    import os
    from models import DataManager, GameState
    dm = DataManager(os.path.dirname(os.path.abspath(__file__)))
    print(run_game(GameState(dm.load_levels()[0], dm.load_waves(), "Normal"), "Tester"))
