"""背景渲染：用户调配的溶液底色、晶体切面与柔光层、闪烁星点、珠光颗粒、搅拌，
以及持续升腾的雾气与气泡（让画面不再空白）。"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from typing import Any

import pygame

from . import chemistry as chem
from .config_store import DEFAULT_PROFILE, DEFAULT_RECIPE

RGB = tuple[int, int, int]

VAPOR_MAX = 28
VAPOR_INTERVAL = 0.22
# 网页低功耗模式：动态叠加层降频重绘并精简装饰密度，静态底图整屏单次不透明贴图
LOW_POWER_OVERLAY_INTERVAL = 0.10
LOW_POWER_TEMP_STEP = 2.0
LOW_POWER_VAPOR_MAX = 14
LOW_POWER_VAPOR_INTERVAL = 0.40
LOW_POWER_GLINT_STRIDE = 3
LOW_POWER_HAZE_PUFFS = 5
LOW_POWER_SAT_STEPS = 8
LOW_POWER_BASE_CACHE = 4
LOW_POWER_PARTICLE_MAX = 24
LOW_POWER_STAR_MAX = 24
LOW_POWER_SPRITE_CACHE = 512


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


@dataclass
class Vapor:
    """背景中持续升腾的雾气或气泡（纯视觉装饰，不参与玩法）。"""

    kind: str  # "mist" | "bubble"
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    age: float
    life: float
    alpha: float
    phase: float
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
        low_power: bool = False,
    ) -> None:
        self.settings = settings
        self.width = int(width or settings["display"]["width"])
        self.height = int(height or settings["display"]["height"])
        self.low_power = bool(low_power)
        self.rng = random.Random(seed)
        self.recipe: dict[str, int] = dict(DEFAULT_RECIPE)
        self.particles: list[Particle] = []
        self.stars: list[Star] = []
        # 雾气/气泡只在 update 中生成（首帧为空，保证纯渲染的确定性）
        self.vapors: list[Vapor] = []
        self._vapor_spawn_acc = VAPOR_INTERVAL
        self.time = 0.0
        self._overlay: pygame.Surface | None = None
        self._grad_key: tuple[RGB, RGB, RGB, int, int] | None = None
        self._grad_surface: pygame.Surface | None = None
        self._fx_key: tuple[RGB, int, int] | None = None
        self._fx_surface: pygame.Surface | None = None
        self._lp_bases: dict[tuple[RGB, int, int, int], pygame.Surface] = {}
        self._lp_sprites: dict[tuple[Any, ...], pygame.Surface] = {}
        self._lp_frame: pygame.Surface | None = None
        self._lp_overlay_key: tuple[Any, ...] | None = None
        self._lp_last_draw = -1e9
        # 过饱和浑浊层的晶核闪点与雾团：归一化坐标，确定性生成
        glint_rnd = random.Random(seed ^ 0x5A17)
        self._glints: list[tuple[float, float, float, float, float]] = [
            (
                glint_rnd.uniform(0.0, 1.0),
                glint_rnd.uniform(0.0, 1.0),
                glint_rnd.uniform(2.2, 5.5),
                glint_rnd.uniform(0.0, math.tau),
                glint_rnd.uniform(0.9, 2.6),
            )
            for _ in range(52)
        ]
        self._haze_puffs: list[tuple[float, float, float]] = [
            (
                glint_rnd.uniform(0.0, 1.0),
                glint_rnd.uniform(0.0, 1.0),
                glint_rnd.uniform(0.14, 0.28),
            )
            for _ in range(9)
        ]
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
        if self.low_power:
            count = min(count, LOW_POWER_PARTICLE_MAX)
        while len(self.particles) > count:
            self.particles.pop()
        while len(self.particles) < count:
            self.particles.append(self._new_particle())

    def set_stars(self, count: int) -> None:
        count = max(0, min(80, int(count)))
        if self.low_power:
            count = min(count, LOW_POWER_STAR_MAX)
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

    def _new_vapor(self) -> Vapor:
        base = chem.mix_solution_color(self.recipe)
        palette: tuple[RGB, ...] = (
            (240, 246, 255),
            (190, 230, 255),
            (214, 196, 255),
            (170, 240, 224),
            (255, 226, 190),
        )
        tint = palette[self.rng.randrange(len(palette))]
        color: RGB = chem.lerp_color(chem.lighten(base, 0.38), tint, 0.5)
        bubble = self.rng.random() < 0.32
        if bubble:
            radius = self.rng.uniform(4.0, 11.0)
            life = self.rng.uniform(4.0, 7.5)
            vy = -self.rng.uniform(26.0, 52.0)
            vx = self.rng.uniform(-6.0, 6.0)
            alpha = self.rng.uniform(0.45, 0.85)
            y = self.rng.uniform(float(self.height) * 0.2, float(self.height) + 24.0)
        else:
            radius = self.rng.uniform(26.0, 66.0)
            life = self.rng.uniform(5.0, 9.0)
            vy = -self.rng.uniform(6.0, 16.0)
            vx = self.rng.uniform(-10.0, 10.0)
            alpha = self.rng.uniform(0.10, 0.20)
            y = self.rng.uniform(float(self.height) * 0.08, float(self.height) + 30.0)
        return Vapor(
            kind="bubble" if bubble else "mist",
            x=self.rng.uniform(0.0, float(self.width)),
            y=y,
            vx=vx,
            vy=vy,
            radius=radius,
            age=0.0,
            life=life,
            alpha=alpha,
            phase=self.rng.uniform(0.0, math.tau),
            color=color,
        )

    def update(self, dt: float) -> None:
        if dt <= 0.0:
            return
        self.time += dt
        w, h = float(self.width), float(self.height)
        for p in self.particles:
            p.x = (p.x + p.vx * dt) % w
            p.y = (p.y + p.vy * dt) % h
        kept: list[Vapor] = []
        for vapor in self.vapors:
            vapor.age += dt
            if vapor.age >= vapor.life:
                continue
            vapor.x += vapor.vx * dt
            vapor.y += vapor.vy * dt
            if vapor.kind == "bubble":
                vapor.x += math.sin(self.time * 1.8 + vapor.phase) * 12.0 * dt
            pad = vapor.radius * 2.0 + 8.0
            if vapor.x < -pad:
                vapor.x = w + pad
            elif vapor.x > w + pad:
                vapor.x = -pad
            if vapor.y < -pad and vapor.vy < 0.0:
                continue
            kept.append(vapor)
        self.vapors = kept
        vapor_max = LOW_POWER_VAPOR_MAX if self.low_power else VAPOR_MAX
        interval = LOW_POWER_VAPOR_INTERVAL if self.low_power else VAPOR_INTERVAL
        self._vapor_spawn_acc += dt
        while self._vapor_spawn_acc >= interval:
            self._vapor_spawn_acc -= interval
            if len(self.vapors) < vapor_max:
                self.vapors.append(self._new_vapor())
            else:
                self._vapor_spawn_acc = 0.0
                break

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

    # ---------------------------------------------------------- 网页低功耗路径
    # wasm 下 SRCALPHA 逐像素 alpha 混合贴图极慢（约 60 ns/px），而两张不透明表面
    # 之间的贴图不足 1 ns/px。因此低功耗路径全程使用不透明合成帧：
    #   * 静态底图（渐变 + 柔光 + 切面 + 过饱和薄雾）在 1/4 分辨率下构建并放大缓存；
    #   * 动态叠加层直接画在合成帧上：小尺寸发光元素走缓存 SRCALPHA 精灵精确混合，
    #     大面积低透明度元素按取样底色预混成实色后用 pygame.draw 直接画。

    @staticmethod
    def _lp_preblend(
        surface: pygame.Surface, pt: tuple[float, float], color: RGB, alpha: int
    ) -> RGB:
        """按取样点底色把半透明颜色预混成实色（用于在不透明表面上近似叠加）。"""
        w, h = surface.get_size()
        sx = max(0, min(w - 1, int(pt[0])))
        sy = max(0, min(h - 1, int(pt[1])))
        bg = surface.get_at((sx, sy))
        inv = 255 - alpha
        return (
            (color[0] * alpha + bg[0] * inv + 127) // 255,
            (color[1] * alpha + bg[1] * inv + 127) // 255,
            (color[2] * alpha + bg[2] * inv + 127) // 255,
        )

    def _lp_blend_circle(
        self,
        surface: pygame.Surface,
        cx: int,
        cy: int,
        radius: int,
        color: RGB,
        alpha: int,
    ) -> None:
        if alpha <= 0:
            return
        if alpha >= 255:
            pygame.draw.circle(surface, color, (cx, cy), radius)
            return
        col = self._lp_preblend(surface, (cx, cy), color, alpha)
        pygame.draw.circle(surface, col, (cx, cy), radius)

    def _lp_paint_fx(self, low: pygame.Surface, base: RGB) -> None:
        """在低分辨率底图上叠加桌面同款装饰层（柔光光斑 + 晶体切面 + 顶部液面高光）。

        与 `_fx_layer` 相同的叠加顺序与混合方式：柔光用 BLEND_RGBA_ADD 叠到
        透明层，切面与高光直接画在透明层上，最后整层 alpha 混合到底图。
        透明层只有 1/4 分辨率，一次性开销很小，观感与桌面一致。
        """
        w, h = low.get_size()
        fx = pygame.Surface((w, h), pygame.SRCALPHA)
        rnd = random.Random((base[0] << 16) ^ (base[1] << 8) ^ base[2] ^ 0x5A17)
        glow_cool = chem.lerp_color(chem.lighten(base, 0.28), (156, 116, 246), 0.58)
        glow_warm = chem.lerp_color(chem.lighten(base, 0.26), (240, 146, 222), 0.44)
        blobs = (
            (0.08, 0.10, 0.30, glow_cool, 46),
            (0.92, 0.14, 0.26, glow_warm, 38),
            (0.16, 0.86, 0.28, glow_warm, 32),
            (0.86, 0.84, 0.32, glow_cool, 42),
            (0.50, 0.48, 0.24, glow_cool, 28),
            (0.68, 0.34, 0.16, glow_warm, 28),
            (0.30, 0.38, 0.16, glow_cool, 22),
        )
        span = max(w, h)
        for fx_x, fx_y, fr, fcol, fa in blobs:
            self._glow(fx, (int(w * fx_x), int(h * fx_y)), int(span * fr), fcol, fa)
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
        low.blit(fx, (0, 0))

    def _lp_haze_layer(self, base: RGB, sat: float, lw: int, lh: int) -> pygame.Surface:
        """低分辨率过饱和薄雾层（底 + 雾絮），合成进静态底图。"""
        haze = chem.lerp_color(base, (226, 238, 252), 0.6)
        haze_pale = chem.lighten(haze, 0.28)
        hz = pygame.Surface((lw, lh), pygame.SRCALPHA)
        hz.fill((*haze, int(70 * sat)))
        span = float(min(lw, lh))
        scale = lw / float(max(1, self.width))
        for hx_n, hy_n, hr_n in self._haze_puffs[:LOW_POWER_HAZE_PUFFS]:
            r = int(hr_n * span)
            if r < 2:
                continue
            drift = math.sin(self.time * 0.35 + hx_n * 9.0) * 14.0 * scale
            px = int(hx_n * lw + drift)
            py = int(hy_n * lh - drift * 0.4)
            pygame.draw.circle(hz, (*haze, int(52 * sat)), (px, py), r)
            pygame.draw.circle(
                hz, (*haze_pale, int(44 * sat)), (px, py), max(2, int(r * 0.62))
            )
        return hz

    def _lp_base_surface(self, base: RGB, sat_key: int) -> pygame.Surface:
        """低功耗静态底图：1/4 分辨率构建渐变与装饰层，再放大为不透明整屏并缓存。"""
        key = (base, sat_key, self.width, self.height)
        cached = self._lp_bases.get(key)
        if cached is not None:
            return cached
        w, h = self.width, self.height
        lw, lh = max(1, w // 4), max(1, h // 4)
        top = chem.lerp_color(chem.lighten(base, 0.22), (176, 150, 244), 0.20)
        mid = chem.lerp_color(base, (86, 66, 170), 0.12)
        bottom = chem.lerp_color(chem.darken(base, 0.54), (26, 18, 52), 0.38)
        strip = pygame.Surface((1, lh))
        last = max(1, lh - 1)
        split = 0.42
        for y in range(lh):
            t = y / last
            if t <= split:
                color = chem.lerp_color(top, mid, t / split)
            else:
                color = chem.lerp_color(mid, bottom, (t - split) / (1.0 - split))
            strip.set_at((0, y), color)
        low = pygame.transform.smoothscale(strip, (lw, lh))
        self._lp_paint_fx(low, base)
        sat = sat_key / float(LOW_POWER_SAT_STEPS)
        if sat > 0.02:
            low.blit(self._lp_haze_layer(base, sat, lw, lh), (0, 0))
        full = pygame.transform.smoothscale(low, (w, h))
        if len(self._lp_bases) >= LOW_POWER_BASE_CACHE:
            self._lp_bases.pop(next(iter(self._lp_bases)))
        self._lp_bases[key] = full
        return full

    def _lp_sprite(
        self,
        key: tuple[Any, ...],
        size: tuple[int, int],
        draw_fn: Any,
    ) -> pygame.Surface:
        """缓存的小型 SRCALPHA 精灵（星芒、气泡描边、晶核闪光等）。"""
        sp = self._lp_sprites.get(key)
        if sp is None:
            sp = pygame.Surface(size, pygame.SRCALPHA)
            draw_fn(sp)
            if len(self._lp_sprites) >= LOW_POWER_SPRITE_CACHE:
                self._lp_sprites.clear()
            self._lp_sprites[key] = sp
        return sp

    def _draw_lp_overlay(self, frame: pygame.Surface, base: RGB, sat: float) -> None:
        """低功耗动态叠加层：把雾气/气泡/星点/晶核闪光/珠光颗粒直接画到不透明帧上。"""
        overlay = frame
        # 雾气与气泡
        for vapor in self.vapors:
            fade_in = min(1.0, vapor.age / 0.8)
            fade_out = min(
                1.0, max(0.0, (vapor.life - vapor.age) / max(0.5, vapor.life * 0.35))
            )
            k = max(0.0, min(1.0, fade_in * fade_out))
            if k <= 0.02:
                continue
            cx, cy = int(vapor.x), int(vapor.y)
            if vapor.kind == "mist":
                a = int(255 * vapor.alpha * k)
                if a <= 1:
                    continue
                r = int(vapor.radius)
                layers = ((1.0, 0.22, 0.38), (0.44, 0.45, 1.0))
                for factor, lighten, mul in layers:
                    rr = max(2, int(r * factor))
                    self._lp_blend_circle(
                        overlay,
                        cx,
                        cy,
                        rr,
                        chem.lighten(vapor.color, lighten),
                        min(255, int(a * mul)),
                    )
            else:
                r = max(
                    2, int(vapor.radius * (0.78 + 0.22 * min(1.0, vapor.age / 1.2)))
                )
                a = int(235 * vapor.alpha * k)
                if a <= 2:
                    continue
                self._lp_blend_circle(overlay, cx, cy, r, vapor.color, int(a * 0.22))
                aq = a & ~7
                ring_col = chem.lighten(vapor.color, 0.4)
                hi = (r + 1 - max(1, r // 3), r + 1 - max(1, r // 3))
                hi_r = max(1, r // 4)
                edge = 2 * r + 3

                def draw_bubble(
                    sp: pygame.Surface,
                    _r: int = r,
                    _ring: tuple[int, int, int] = ring_col,
                    _aq: int = aq,
                    _hi: tuple[int, int] = hi,
                    _hi_r: int = hi_r,
                    _c: int = r + 1,
                ) -> None:
                    pygame.draw.circle(sp, (*_ring, int(_aq * 0.85)), (_c, _c), _r, 1)
                    pygame.draw.circle(sp, (255, 255, 255, int(_aq * 0.85)), _hi, _hi_r)

                sp = self._lp_sprite(
                    ("bub", vapor.color, r, aq), (edge, edge), draw_bubble
                )
                overlay.blit(sp, (cx - r - 1, cy - r - 1))
        # 星点
        for s in self.stars:
            wave = 0.5 + 0.5 * math.sin(self.time * s.speed * 2.0 + s.phase)
            twinkle = 0.28 + 0.72 * wave
            a = int(max(0, min(255, 255 * s.alpha * twinkle)))
            if a <= 2:
                continue
            x, y = int(s.x), int(s.y)
            r = s.radius
            aq = a & ~7
            if s.sparkle:
                ray = max(3, int(round(r * (2.6 + 1.6 * wave))))
                rint = max(1, int(round(r)))
                side = 2 * ray + 3
                c = ray + 1

                def draw_sparkle(
                    sp: pygame.Surface,
                    _c: int = c,
                    _ray: int = ray,
                    _rint: int = rint,
                    _col: tuple[int, int, int] = s.color,
                    _aq: int = aq,
                ) -> None:
                    ray_color = (*chem.lighten(_col, 0.4), int(_aq * 0.75))
                    pygame.draw.line(sp, ray_color, (_c - _ray, _c), (_c + _ray, _c), 1)
                    pygame.draw.line(sp, ray_color, (_c, _c - _ray), (_c, _c + _ray), 1)
                    diag = max(1, _ray // 3)
                    dim = (*_col, int(_aq * 0.45))
                    pygame.draw.line(
                        sp, dim, (_c - diag, _c - diag), (_c + diag, _c + diag), 1
                    )
                    pygame.draw.line(
                        sp, dim, (_c - diag, _c + diag), (_c + diag, _c - diag), 1
                    )
                    pygame.draw.circle(sp, (*_col, _aq), (_c, _c), _rint)
                    pygame.draw.circle(sp, (255, 255, 255, _aq), (_c, _c), 1)

                sp = self._lp_sprite(
                    ("ss", s.color, rint, ray, aq), (side, side), draw_sparkle
                )
                overlay.blit(sp, (x - c, y - c))
            else:
                rint = max(1, int(round(r)))
                dot = r >= 1.8
                side = 2 * rint + 3
                c = rint + 1

                def draw_star(
                    sp: pygame.Surface,
                    _c: int = c,
                    _rint: int = rint,
                    _col: tuple[int, int, int] = s.color,
                    _aq: int = aq,
                    _dot: bool = dot,
                ) -> None:
                    pygame.draw.circle(sp, (*_col, _aq), (_c, _c), _rint)
                    if _dot:
                        pygame.draw.circle(
                            sp, (255, 255, 255, int(_aq * 0.8)), (_c, _c), 1
                        )

                sp = self._lp_sprite(
                    ("sn", s.color, rint, aq, dot), (side, side), draw_star
                )
                overlay.blit(sp, (x - c, y - c))
        # 过饱和析出的晶核闪光
        if sat > 0.02:
            glints = self._glints[::LOW_POWER_GLINT_STRIDE]
            for gx_n, gy_n, size, phase, speed in glints:
                twinkle = 0.35 + 0.65 * (
                    0.5 + 0.5 * math.sin(self.time * speed * 2.0 + phase)
                )
                a = int(232 * sat * twinkle)
                if a <= 2:
                    continue
                gx = int(gx_n * self.width)
                gy = int(gy_n * self.height)
                ray = max(2, int(round(size * (0.7 + 0.6 * twinkle))))
                dot_r = max(1, int(round(size * 0.45)))
                aq = a & ~7
                side = 2 * ray + 3
                c = ray + 1

                def draw_glint(
                    sp: pygame.Surface,
                    _c: int = c,
                    _ray: int = ray,
                    _dot: int = dot_r,
                    _aq: int = aq,
                ) -> None:
                    ray_col = (236, 246, 255, _aq)
                    pygame.draw.line(sp, ray_col, (_c - _ray, _c), (_c + _ray, _c), 1)
                    pygame.draw.line(sp, ray_col, (_c, _c - _ray), (_c, _c + _ray), 1)
                    diag = max(1, _ray // 2)
                    dim = (206, 230, 252, int(_aq * 0.7))
                    pygame.draw.line(
                        sp, dim, (_c - diag, _c - diag), (_c + diag, _c + diag), 1
                    )
                    pygame.draw.line(
                        sp, dim, (_c - diag, _c + diag), (_c + diag, _c - diag), 1
                    )
                    pygame.draw.circle(sp, (255, 255, 255, _aq), (_c, _c), _dot)

                sp = self._lp_sprite(("gl", ray, dot_r, aq), (side, side), draw_glint)
                overlay.blit(sp, (gx - c, gy - c))
        # 珠光颗粒：外圈柔光 + 主球体 + 偏心高光点
        glow = chem.lighten(base, 0.58)
        for p in self.particles:
            twinkle = 0.62 + 0.38 * math.sin(self.time * 2.2 + p.phase)
            a_outer = int(max(0, min(255, 70 * p.alpha * twinkle)))
            a_main = int(max(0, min(255, 225 * p.alpha * twinkle)))
            px, py = int(p.x), int(p.y)
            radius = max(1, int(round(p.radius)))
            self._lp_blend_circle(overlay, px, py, radius + 4, glow, a_outer)
            self._lp_blend_circle(
                overlay, px, py, radius + 2, glow, min(255, int(a_outer * 1.3))
            )
            self._lp_blend_circle(overlay, px, py, radius, (232, 240, 255), a_main)
            hi = (int(p.x - radius * 0.35), int(p.y - radius * 0.38))
            self._lp_blend_circle(
                overlay,
                hi[0],
                hi[1],
                max(1, radius // 2),
                (255, 255, 255),
                min(255, a_main + 25),
            )

    def _render_low_power(self, surface: pygame.Surface, base: RGB, sat: float) -> None:
        """低功耗渲染：动态叠加层约 10 Hz 重绘，帧间复用上次合成的不透明帧。"""
        now = time.monotonic()
        sat_key = int(round(sat * LOW_POWER_SAT_STEPS))
        if sat_key <= 0:
            sat_key = 0
        key = (
            base,
            sat_key,
            len(self.vapors),
            len(self.stars),
            len(self.particles),
        )
        frame = self._lp_frame
        size = (self.width, self.height)
        if frame is None or frame.get_size() != size:
            frame = pygame.Surface(size)
            self._lp_frame = frame
            self._lp_overlay_key = None
        if (
            key != self._lp_overlay_key
            or now - self._lp_last_draw >= LOW_POWER_OVERLAY_INTERVAL
        ):
            frame.blit(self._lp_base_surface(base, sat_key), (0, 0))
            self._draw_lp_overlay(frame, base, sat_key / float(LOW_POWER_SAT_STEPS))
            self._lp_overlay_key = key
            self._lp_last_draw = now
        surface.blit(frame, (0, 0))

    def render(
        self,
        surface: pygame.Surface,
        temp: float | None = None,
        saturation: float = 0.0,
    ) -> None:
        """把背景画到 surface：三段渐变 + 晶体柔光层 + 闪烁星点 + 珠光颗粒。

        saturation>0 时叠加过饱和浑浊层（泛白薄雾 + 悬浮晶核闪光）。
        low_power（网页版）下温度按小步长量化并走降频重绘路径。
        """
        if self.low_power and temp is not None:
            temp = round(float(temp) / LOW_POWER_TEMP_STEP) * LOW_POWER_TEMP_STEP
        base = self.base_color(temp)
        sat = max(0.0, min(1.0, float(saturation or 0.0)))
        if self.low_power:
            # 底色按 4 级量化，减少温度游走时静态底图缓存的重建次数（色差不可察）
            base = (base[0] & ~3, base[1] & ~3, base[2] & ~3)
            self._render_low_power(surface, base, sat)
            return
        top = chem.lerp_color(chem.lighten(base, 0.22), (176, 150, 244), 0.20)
        mid = chem.lerp_color(base, (86, 66, 170), 0.12)
        bottom = chem.lerp_color(chem.darken(base, 0.54), (26, 18, 52), 0.38)
        grad = self._gradient(top, mid, bottom)
        surface.blit(grad, (0, 0))
        surface.blit(self._fx_layer(base), (0, 0))
        overlay = self._overlay
        if overlay is None or overlay.get_size() != (self.width, self.height):
            overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
            self._overlay = overlay
        self._draw_overlay(overlay, base, sat)
        surface.blit(overlay, (0, 0))

    def _draw_overlay(
        self,
        overlay: pygame.Surface,
        base: RGB,
        sat: float,
        compact: bool = False,
    ) -> None:
        """在透明叠加层上绘制浑浊薄雾、雾气气泡、星点、晶核闪光与珠光颗粒。"""
        overlay.fill((0, 0, 0, 0))
        if sat > 0.02:
            # 过饱和：溶液泛白浑浊（薄雾底 + 大团雾絮），后续雾气/星点/颗粒浮在其上
            haze = chem.lerp_color(base, (226, 238, 252), 0.6)
            haze_pale = chem.lighten(haze, 0.28)
            overlay.fill((*haze, int(70 * sat)))
            span = float(min(self.width, self.height))
            puffs = (
                self._haze_puffs[:LOW_POWER_HAZE_PUFFS] if compact else self._haze_puffs
            )
            for hx_n, hy_n, hr_n in puffs:
                r = int(hr_n * span)
                if r < 2:
                    continue
                drift = math.sin(self.time * 0.35 + hx_n * 9.0) * 14.0
                px = int(hx_n * self.width + drift)
                py = int(hy_n * self.height - drift * 0.4)
                pygame.draw.circle(overlay, (*haze, int(52 * sat)), (px, py), r)
                pygame.draw.circle(
                    overlay,
                    (*haze_pale, int(44 * sat)),
                    (px, py),
                    max(2, int(r * 0.62)),
                )
        # 雾气与气泡：缓慢升腾、淡入淡出（画在最底层，星点与颗粒浮在其上）
        for vapor in self.vapors:
            fade_in = min(1.0, vapor.age / 0.8)
            fade_out = min(
                1.0, max(0.0, (vapor.life - vapor.age) / max(0.5, vapor.life * 0.35))
            )
            k = max(0.0, min(1.0, fade_in * fade_out))
            if k <= 0.02:
                continue
            cx, cy = int(vapor.x), int(vapor.y)
            if vapor.kind == "mist":
                a = int(255 * vapor.alpha * k)
                if a <= 1:
                    continue
                r = int(vapor.radius)
                if compact:
                    layers = ((1.0, 0.22, 0.38), (0.44, 0.45, 1.0))
                else:
                    layers = (
                        (1.0, 0.22, 0.38),
                        (0.72, 0.32, 0.62),
                        (0.44, 0.45, 1.0),
                    )
                for factor, lighten, mul in layers:
                    rr = max(2, int(r * factor))
                    col = (*chem.lighten(vapor.color, lighten), min(255, int(a * mul)))
                    pygame.draw.circle(overlay, col, (cx, cy), rr)
            else:
                r = max(
                    2, int(vapor.radius * (0.78 + 0.22 * min(1.0, vapor.age / 1.2)))
                )
                a = int(235 * vapor.alpha * k)
                if a <= 2:
                    continue
                pygame.draw.circle(overlay, (*vapor.color, int(a * 0.22)), (cx, cy), r)
                pygame.draw.circle(
                    overlay,
                    (*chem.lighten(vapor.color, 0.4), int(a * 0.85)),
                    (cx, cy),
                    r,
                    1,
                )
                hx = max(1, cx - max(1, r // 3))
                hy = max(1, cy - max(1, r // 3))
                pygame.draw.circle(
                    overlay, (255, 255, 255, int(a * 0.85)), (hx, hy), max(1, r // 4)
                )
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

        # 过饱和析出的晶核闪光：四芒星点，越饱和越亮
        if sat > 0.02:
            glints = self._glints[::LOW_POWER_GLINT_STRIDE] if compact else self._glints
            for gx_n, gy_n, size, phase, speed in glints:
                twinkle = 0.35 + 0.65 * (
                    0.5 + 0.5 * math.sin(self.time * speed * 2.0 + phase)
                )
                a = int(232 * sat * twinkle)
                if a <= 2:
                    continue
                gx = int(gx_n * self.width)
                gy = int(gy_n * self.height)
                ray = max(2, int(round(size * (0.7 + 0.6 * twinkle))))
                ray_col = (236, 246, 255, a)
                pygame.draw.line(overlay, ray_col, (gx - ray, gy), (gx + ray, gy), 1)
                pygame.draw.line(overlay, ray_col, (gx, gy - ray), (gx, gy + ray), 1)
                diag = max(1, ray // 2)
                dim = (206, 230, 252, int(a * 0.7))
                pygame.draw.line(
                    overlay, dim, (gx - diag, gy - diag), (gx + diag, gy + diag), 1
                )
                pygame.draw.line(
                    overlay, dim, (gx - diag, gy + diag), (gx + diag, gy - diag), 1
                )
                pygame.draw.circle(
                    overlay,
                    (255, 255, 255, a),
                    (gx, gy),
                    max(1, int(round(size * 0.45))),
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
