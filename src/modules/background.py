"""背景渲染：用户调配的溶液底色、晶体切面与柔光层、闪烁星点、珠光颗粒、搅拌。"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any

import pygame

from . import chemistry as chem
from .config_store import DEFAULT_PROFILE, DEFAULT_RECIPE

RGB = tuple[int, int, int]


@dataclass
class Particle:
    """悬浮的珠光反光颗粒。"""

    x: float
    y: float
    vx: float
    vy: float
    radius: float
    alpha: float
    phase: float


@dataclass
class Star:
    """静止闪烁的小星点（部分带四芒十字星芒）。"""

    x: float
    y: float
    radius: float
    alpha: float
    phase: float
    speed: float
    sparkle: bool
    color: RGB


class Background:
    """全屏溶液背景：底色 = 蒸馏水 + 药剂加权混色，再按温度连续偏移。"""

    def __init__(
        self,
        settings: dict[str, Any],
        profile: dict[str, Any] | None = None,
        width: int | None = None,
        height: int | None = None,
        seed: int = 20261214,
    ) -> None:
        self.settings = settings
        self.width = int(width or settings["display"]["width"])
        self.height = int(height or settings["display"]["height"])
        self.rng = random.Random(seed)
        self.recipe: dict[str, int] = dict(DEFAULT_RECIPE)
        self.particles: list[Particle] = []
        self.stars: list[Star] = []
        self.time = 0.0
        self._overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        self._grad_key: tuple[RGB, RGB, RGB, int, int] | None = None
        self._grad_surface: pygame.Surface | None = None
        self._fx_key: tuple[RGB, int, int] | None = None
        self._fx_surface: pygame.Surface | None = None
        self.apply_profile(profile)

    # ------------------------------------------------------------------ 配置同步

    def apply_profile(self, profile: dict[str, Any] | None) -> None:
        """从用户偏好同步药剂配方、颗粒数量与星点数量。"""
        bg = (profile or {}).get("background", {})
        recipe = bg.get("recipe") or DEFAULT_RECIPE
        self.recipe = {key: int(recipe.get(key, 0) or 0) for key in DEFAULT_RECIPE}
        default_particles = int(DEFAULT_PROFILE["background"]["particles"])
        try:
            count = int(bg.get("particles", default_particles))
        except (TypeError, ValueError):
            count = default_particles
        self.set_particles(count)
        default_stars = int(DEFAULT_PROFILE["background"]["stars"])
        try:
            star_count = int(bg.get("stars", default_stars))
        except (TypeError, ValueError):
            star_count = default_stars
        self.set_stars(star_count)

    def set_recipe(self, recipe: dict[str, int]) -> None:
        self.recipe = {key: int(recipe.get(key, 0) or 0) for key in DEFAULT_RECIPE}

    def set_particles(self, count: int) -> None:
        count = max(0, min(80, int(count)))
        while len(self.particles) > count:
            self.particles.pop()
        while len(self.particles) < count:
            self.particles.append(self._new_particle())

    def set_stars(self, count: int) -> None:
        count = max(0, min(80, int(count)))
        while len(self.stars) > count:
            self.stars.pop()
        while len(self.stars) < count:
            self.stars.append(self._new_star())

    def _new_particle(self) -> Particle:
        return Particle(
            x=self.rng.uniform(0.0, float(self.width)),
            y=self.rng.uniform(0.0, float(self.height)),
            vx=self.rng.uniform(-8.0, 8.0),
            vy=self.rng.uniform(-11.0, 5.0),
            radius=self.rng.uniform(2.0, 4.4),
            alpha=self.rng.uniform(0.45, 0.95),
            phase=self.rng.uniform(0.0, math.tau),
        )

    def _new_star(self) -> Star:
        tint_roll = self.rng.random()
        if tint_roll < 0.45:
            color: RGB = (255, 248, 232)
        elif tint_roll < 0.8:
            color = (222, 232, 255)
        else:
            color = (242, 214, 255)
        return Star(
            x=self.rng.uniform(0.0, float(self.width)),
            y=self.rng.uniform(0.0, float(self.height)),
            radius=self.rng.uniform(1.0, 2.6),
            alpha=self.rng.uniform(0.45, 1.0),
            phase=self.rng.uniform(0.0, math.tau),
            speed=self.rng.uniform(0.9, 2.8),
            sparkle=self.rng.random() < 0.42,
            color=color,
        )

    # ------------------------------------------------------------------ 动画与搅拌

    def update(self, dt: float) -> None:
        if dt <= 0.0:
            return
        self.time += dt
        w, h = float(self.width), float(self.height)
        for p in self.particles:
            p.x = (p.x + p.vx * dt) % w
            p.y = (p.y + p.vy * dt) % h

    def stir(
        self,
        cx: float,
        cy: float,
        dx: float,
        dy: float,
        radius: float = 170.0,
    ) -> float:
        """玻璃棒在 (cx, cy) 处按位移 (dx, dy) 搅拌，返回受影响颗粒的权重和。"""
        w, h = float(self.width), float(self.height)
        r2 = radius * radius
        influence = 0.0
        for p in self.particles:
            rx = p.x - cx
            ry = p.y - cy
            d2 = rx * rx + ry * ry
            if d2 > r2 or d2 < 1e-6:
                continue
            weight = 1.0 - math.sqrt(d2) / radius
            torque = dx * ry - dy * rx
            angle = (0.10 if torque >= 0.0 else -0.10) * (0.35 + weight)
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            nx = rx * cos_a - ry * sin_a
            ny = rx * sin_a + ry * cos_a
            p.x = (cx + nx + dx * 0.45 * weight) % w
            p.y = (cy + ny + dy * 0.45 * weight) % h
            influence += weight
        return influence

    # ------------------------------------------------------------------ 渲染

    def base_color(self, temp: float | None = None) -> RGB:
        """当前溶液底色；给定温度时按冷热连续偏移。"""
        base = chem.mix_solution_color(self.recipe)
        if temp is not None:
            tcfg = self.settings["temperature"]
            base = chem.shift_color_for_temperature(
                base,
                float(temp),
                float(tcfg["comfort_min"]),
                float(tcfg["comfort_max"]),
                float(tcfg["min"]),
                float(tcfg["max"]),
            )
        return base

    def _gradient(self, top: RGB, mid: RGB, bottom: RGB) -> pygame.Surface:
        key = (top, mid, bottom, self.width, self.height)
        if self._grad_key == key and self._grad_surface is not None:
            return self._grad_surface
        strip = pygame.Surface((1, self.height))
        last = max(1, self.height - 1)
        split = 0.42
        for y in range(self.height):
            t = y / last
            if t <= split:
                color = chem.lerp_color(top, mid, t / split)
            else:
                color = chem.lerp_color(mid, bottom, (t - split) / (1.0 - split))
            strip.set_at((0, y), color)
        self._grad_surface = pygame.transform.smoothscale(
            strip, (self.width, self.height)
        )
        self._grad_key = key
        return self._grad_surface

    @staticmethod
    def _glow(
        surface: pygame.Surface,
        center: tuple[int, int],
        radius: int,
        color: RGB,
        peak_alpha: int,
    ) -> None:
        """在 SRCALPHA 表面用叠加混合画一团柔和径向光斑。"""
        radius = max(2, int(radius))
        blob = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        layers = 6
        for k in range(layers, 0, -1):
            frac = k / layers
            r = max(1, int(radius * frac))
            a = int(peak_alpha * (1.0 - frac) ** 1.6 + peak_alpha * 0.08)
            pygame.draw.circle(blob, (*color, max(0, min(255, a))), (radius, radius), r)
        surface.blit(
            blob,
            (center[0] - radius, center[1] - radius),
            special_flags=pygame.BLEND_RGBA_ADD,
        )

    def _fx_layer(self, base: RGB) -> pygame.Surface:
        """按底色缓存的装饰层：柔光光斑 + 晶体切面 + 顶部液面高光。"""
        key = (base, self.width, self.height)
        if self._fx_key == key and self._fx_surface is not None:
            return self._fx_surface
        w, h = self.width, self.height
        fx = pygame.Surface((w, h), pygame.SRCALPHA)
        rnd = random.Random((base[0] << 16) ^ (base[1] << 8) ^ base[2] ^ 0x5A17)
        # 偏紫的珠光主光斑，分布在四角与中部
        glow_cool = chem.lerp_color(chem.lighten(base, 0.28), (156, 116, 246), 0.58)
        glow_warm = chem.lerp_color(chem.lighten(base, 0.26), (240, 146, 222), 0.44)
        blobs = [
            (0.08, 0.10, 0.30, glow_cool, 46),
            (0.92, 0.14, 0.26, glow_warm, 38),
            (0.16, 0.86, 0.28, glow_warm, 32),
            (0.86, 0.84, 0.32, glow_cool, 42),
            (0.50, 0.48, 0.24, glow_cool, 28),
            (0.68, 0.34, 0.16, glow_warm, 28),
            (0.30, 0.38, 0.16, glow_cool, 22),
        ]
        span = max(w, h)
        for fx_x, fx_y, fr, fcol, fa in blobs:
            self._glow(
                fx,
                (int(w * fx_x), int(h * fx_y)),
                int(span * fr),
                fcol,
                fa,
            )
        # 晶体切面：低透明度的多边形棱面，营造晶液/云母般折射
        facet_light = chem.lighten(base, 0.62)
        facet_pale = chem.lerp_color(facet_light, (214, 196, 255), 0.35)
        for index in range(10):
            cx = rnd.uniform(0.04, 0.96) * w
            cy = rnd.uniform(0.04, 0.96) * h
            size = rnd.uniform(0.035, 0.09) * min(w, h)
            angle = rnd.uniform(0.0, math.tau)
            verts = [
                (
                    cx
                    + math.cos(angle + k * math.tau / 3 + rnd.uniform(-0.2, 0.2))
                    * size
                    * rnd.uniform(0.7, 1.2),
                    cy
                    + math.sin(angle + k * math.tau / 3 + rnd.uniform(-0.2, 0.2))
                    * size
                    * rnd.uniform(0.7, 1.2),
                )
                for k in range(3)
            ]
            alpha = rnd.randint(11, 22)
            fcol = facet_pale if index % 2 else facet_light
            pygame.draw.polygon(fx, (*fcol, alpha), verts)
            pygame.draw.line(fx, (*facet_pale, alpha + 12), verts[0], verts[1], 1)
            pygame.draw.line(fx, (*facet_pale, alpha), verts[1], verts[2], 1)
        # 顶部柔和液面高光
        sheen = chem.lighten(base, 0.62)
        pygame.draw.ellipse(
            fx,
            (*sheen, 24),
            pygame.Rect(int(w * 0.04), -int(h * 0.22), int(w * 0.92), int(h * 0.32)),
        )
        pygame.draw.ellipse(
            fx,
            (*sheen, 16),
            pygame.Rect(int(w * 0.18), -int(h * 0.16), int(w * 0.64), int(h * 0.22)),
        )
        self._fx_key = key
        self._fx_surface = fx
        return fx

    def render(self, surface: pygame.Surface, temp: float | None = None) -> None:
        """把背景画到 surface：三段渐变 + 晶体柔光层 + 闪烁星点 + 珠光颗粒。"""
        base = self.base_color(temp)
        top = chem.lerp_color(chem.lighten(base, 0.22), (176, 150, 244), 0.20)
        mid = chem.lerp_color(base, (86, 66, 170), 0.12)
        bottom = chem.lerp_color(chem.darken(base, 0.54), (26, 18, 52), 0.38)
        grad = self._gradient(top, mid, bottom)
        surface.blit(grad, (0, 0))
        surface.blit(self._fx_layer(base), (0, 0))

        overlay = self._overlay
        overlay.fill((0, 0, 0, 0))
        # 星点：闪烁小光点 + 四芒十字星
        for s in self.stars:
            wave = 0.5 + 0.5 * math.sin(self.time * s.speed * 2.0 + s.phase)
            twinkle = 0.28 + 0.72 * wave
            a = int(max(0, min(255, 255 * s.alpha * twinkle)))
            if a <= 2:
                continue
            x, y = int(s.x), int(s.y)
            r = s.radius
            if s.sparkle:
                ray = max(3, int(round(r * (2.6 + 1.6 * wave))))
                ray_color = (*chem.lighten(s.color, 0.4), int(a * 0.75))
                pygame.draw.line(overlay, ray_color, (x - ray, y), (x + ray, y), 1)
                pygame.draw.line(overlay, ray_color, (x, y - ray), (x, y + ray), 1)
                diag = max(1, ray // 3)
                dim = (*s.color, int(a * 0.45))
                pygame.draw.line(
                    overlay, dim, (x - diag, y - diag), (x + diag, y + diag), 1
                )
                pygame.draw.line(
                    overlay, dim, (x - diag, y + diag), (x + diag, y - diag), 1
                )
                pygame.draw.circle(
                    overlay, (*s.color, a), (x, y), max(1, int(round(r)))
                )
                pygame.draw.circle(overlay, (255, 255, 255, a), (x, y), 1)
            else:
                pygame.draw.circle(
                    overlay, (*s.color, a), (x, y), max(1, int(round(r)))
                )
                if r >= 1.8:
                    pygame.draw.circle(
                        overlay, (255, 255, 255, int(a * 0.8)), (x, y), 1
                    )

        # 珠光颗粒：外圈柔光 + 主球体 + 偏心高光点
        glow = chem.lighten(base, 0.58)
        for p in self.particles:
            twinkle = 0.62 + 0.38 * math.sin(self.time * 2.2 + p.phase)
            a_outer = int(max(0, min(255, 70 * p.alpha * twinkle)))
            a_main = int(max(0, min(255, 225 * p.alpha * twinkle)))
            pos = (int(p.x), int(p.y))
            radius = max(1, int(round(p.radius)))
            pygame.draw.circle(overlay, (*glow, a_outer), pos, radius + 4)
            pygame.draw.circle(overlay, (*glow, int(a_outer * 1.3)), pos, radius + 2)
            pygame.draw.circle(overlay, (232, 240, 255, a_main), pos, radius)
            hi = (
                int(p.x - radius * 0.35),
                int(p.y - radius * 0.38),
            )
            pygame.draw.circle(
                overlay,
                (255, 255, 255, min(255, a_main + 25)),
                hi,
                max(1, radius // 2),
            )
        surface.blit(overlay, (0, 0))
