"""溶液调配场景：选择对局环境、调配 12 种药剂用量与反光颗粒/星光密度，并搅拌。"""

from __future__ import annotations

import pygame

from .. import chemistry as chem
from .. import environments as envs
from .. import ui
from ..config_store import DEFAULT_PROFILE, DEFAULT_RECIPE
from .base import Scene

ENV_PANEL = pygame.Rect(900, 456, 340, 158)
ENV_BUTTON_SIZE = (56, 40)


class MixingScene(Scene):
    def __init__(self, app: object) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        settings = app.settings  # type: ignore[attr-defined]
        self.width = int(settings["display"]["width"])
        self.height = int(settings["display"]["height"])
        self.recipe: dict[str, int] = dict(DEFAULT_RECIPE)
        self.particles = int(DEFAULT_PROFILE["background"]["particles"])
        self.stars = int(DEFAULT_PROFILE["background"]["stars"])
        self.environment = str(
            DEFAULT_PROFILE.get("environment", envs.DEFAULT_ENVIRONMENT_ID)
        )

        self.dragging = False
        self.rod = [1140.0, 606.0]
        self._last_mouse = [1140.0, 606.0]
        self.stir_sound_cd = 0.0
        self.saved_timer = 0.0

        self.btn_back = ui.Button(
            (44, 22, 116, 44), text_key="mix.back", action=self._back, size=19
        )
        self.btn_save = ui.Button(
            (900, 622, 340, 58),
            text_key="mix.save",
            action=self._save,
            primary=True,
            size=22,
        )
        self.btn_reset = ui.Button(
            (900, 692, 340, 52), text_key="mix.reset", action=self._reset, size=20
        )
        self.btn_part_minus = ui.Button(
            (160, 716, 44, 42), action=self._dec_particles, text="−", size=22
        )
        self.btn_part_plus = ui.Button(
            (284, 716, 44, 42), action=self._inc_particles, text="+", size=22
        )
        self.btn_star_minus = ui.Button(
            (584, 716, 44, 42), action=self._dec_stars, text="−", size=22
        )
        self.btn_star_plus = ui.Button(
            (708, 716, 44, 42), action=self._inc_stars, text="+", size=22
        )

        self.reagent_buttons: list[dict[str, ui.Button]] = []
        for index, reagent in enumerate(chem.REAGENTS):
            rid = str(reagent["id"])
            rect = self._reagent_rect(index)
            minus = ui.Button(
                (rect.x + 226, rect.y + 17, 40, 40),
                action=lambda r=rid: self._change_reagent(r, -1),
                text="−",
                size=22,
            )
            plus = ui.Button(
                (rect.x + 304, rect.y + 17, 40, 40),
                action=lambda r=rid: self._change_reagent(r, 1),
                text="+",
                size=22,
            )
            self.reagent_buttons.append({"minus": minus, "plus": plus})

        self.env_buttons: dict[str, ui.Button] = {}
        for index, eid in enumerate(envs.ENVIRONMENT_IDS):
            x = ENV_PANEL.x + 14 + index * (ENV_BUTTON_SIZE[0] + 8)
            self.env_buttons[eid] = ui.Button(
                (x, ENV_PANEL.y + 36, *ENV_BUTTON_SIZE),
                text_key=f"env.{eid}.short",
                action=lambda e=eid: self._choose_environment(e),
                size=15,
                radius=10,
            )

    @staticmethod
    def _reagent_rect(index: int) -> pygame.Rect:
        col, row = divmod(index, 6)
        return pygame.Rect(56 + col * 408, 146 + row * 82, 396, 74)

    # ------------------------------------------------------------------ 按钮集合

    def _all_buttons(self) -> list[ui.Button]:
        buttons = [
            self.btn_back,
            self.btn_save,
            self.btn_reset,
            self.btn_part_minus,
            self.btn_part_plus,
            self.btn_star_minus,
            self.btn_star_plus,
        ]
        for pair in self.reagent_buttons:
            buttons.append(pair["minus"])
            buttons.append(pair["plus"])
        buttons.extend(self.env_buttons.values())
        return buttons

    # ------------------------------------------------------------------ 行为

    def on_enter(self, **kwargs: object) -> None:
        bg = self.app.profile["background"]  # type: ignore[attr-defined]
        self.recipe = {key: int(bg["recipe"].get(key, 0)) for key in DEFAULT_RECIPE}
        self.particles = int(
            bg.get("particles", DEFAULT_PROFILE["background"]["particles"])
        )
        try:
            self.stars = int(bg.get("stars", DEFAULT_PROFILE["background"]["stars"]))
        except (TypeError, ValueError):
            self.stars = int(DEFAULT_PROFILE["background"]["stars"])
        self.stars = max(0, min(80, self.stars))
        self.environment = envs.get_environment(
            self.app.profile.get("environment")  # type: ignore[attr-defined]
        ).id
        self.dragging = False
        self.saved_timer = 0.0
        self.stir_sound_cd = 0.0
        self.rod = [1140.0, 606.0]
        self._last_mouse = [1140.0, 606.0]
        for button in self._all_buttons():
            button.hovered = False
        self._apply()

    def _apply(self) -> None:
        self.app.background.set_recipe(self.recipe)  # type: ignore[attr-defined]
        self.app.background.set_particles(self.particles)  # type: ignore[attr-defined]
        self.app.background.set_stars(self.stars)  # type: ignore[attr-defined]

    def _change_reagent(self, rid: str, delta: int) -> None:
        self.recipe[rid] = max(0, min(5, int(self.recipe.get(rid, 0)) + delta))
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._apply()

    def _choose_environment(self, eid: str) -> None:
        """套用环境预设的药剂/颗粒/星光，玩家仍可在预设之上微调。"""
        env = envs.get_environment(eid)
        self.environment = env.id
        self.recipe = envs.recipe_overrides(env.id)
        self.particles = int(env.particles)
        self.stars = int(env.stars)
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._apply()

    def _dec_particles(self) -> None:
        self.particles = max(0, self.particles - 5)
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._apply()

    def _inc_particles(self) -> None:
        self.particles = min(80, self.particles + 5)
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._apply()

    def _dec_stars(self) -> None:
        self.stars = max(0, self.stars - 5)
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._apply()

    def _inc_stars(self) -> None:
        self.stars = min(80, self.stars + 5)
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._apply()

    def _reset(self) -> None:
        self.recipe = dict(DEFAULT_RECIPE)
        self.particles = int(DEFAULT_PROFILE["background"]["particles"])
        self.stars = int(DEFAULT_PROFILE["background"]["stars"])
        self.environment = envs.DEFAULT_ENVIRONMENT_ID
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._apply()

    def _save(self) -> None:
        profile = self.app.profile  # type: ignore[attr-defined]
        profile["background"] = {
            "recipe": {key: int(self.recipe[key]) for key in DEFAULT_RECIPE},
            "particles": int(self.particles),
            "stars": int(self.stars),
        }
        profile["environment"] = envs.get_environment(self.environment).id
        self.app.save_profile()  # type: ignore[attr-defined]
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.dragging = False
        self.saved_timer = 0.55

    def _back(self) -> None:
        # 未保存的修改回滚到 profile 中已保存的配方
        self.app.background.apply_profile(self.app.profile)  # type: ignore[attr-defined]
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self.dragging = False
        self.app.switch("menu")  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ 事件

    def handle_event(self, event: pygame.event.Event) -> None:
        if self.saved_timer > 0.0:
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self._back()
            return
        for button in self._all_buttons():
            if button.handle_event(event):
                return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.dragging = True
            self.rod = [float(event.pos[0]), float(event.pos[1])]
            self._last_mouse = [self.rod[0], self.rod[1]]
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            x, y = float(event.pos[0]), float(event.pos[1])
            dx = x - self._last_mouse[0]
            dy = y - self._last_mouse[1]
            self.rod = [x, y]
            self._last_mouse = [x, y]
            if abs(dx) + abs(dy) > 0.0:
                influence = self.app.background.stir(x, y, dx, dy)  # type: ignore[attr-defined]
                if influence > 0.05 and self.stir_sound_cd <= 0.0:
                    self.app.audio.play("stir")  # type: ignore[attr-defined]
                    self.stir_sound_cd = 0.28
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False

    def update(self, dt: float) -> None:
        self.stir_sound_cd = max(0.0, self.stir_sound_cd - dt)
        if self.saved_timer > 0.0:
            self.saved_timer -= dt
            if self.saved_timer <= 0.0:
                self.saved_timer = 0.0
                self.app.switch("menu")  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ 绘制

    def _draw_rod(self, surface: pygame.Surface) -> None:
        rx, ry = int(self.rod[0]), int(self.rod[1])
        start = (rx - 46, ry - 132)
        end = (rx, ry)
        pygame.draw.line(surface, (150, 186, 214), start, end, 12)
        pygame.draw.line(
            surface,
            (226, 242, 255),
            (start[0] + 1, start[1] + 1),
            (end[0] + 1, end[1] + 1),
            5,
        )
        pygame.draw.circle(surface, (236, 248, 255), end, 9)
        pygame.draw.circle(surface, (170, 205, 232), end, 9, 2)
        if self.dragging:
            glow = pygame.Surface((80, 80), pygame.SRCALPHA)
            pygame.draw.circle(glow, (210, 240, 255, 70), (40, 40), 38)
            surface.blit(glow, (rx - 40, ry - 40))

    def _formula_lines(self, max_width: int, size: int = 14) -> list[str]:
        parts = []
        for reagent in chem.REAGENTS:
            amount = int(self.recipe.get(str(reagent["id"]), 0))
            if amount > 0:
                parts.append(f"{reagent['formula']}×{amount}")
        if not parts:
            return ["H₂O"]
        lines = [parts[0]]
        for part in parts[1:]:
            candidate = f"{lines[-1]} + {part}"
            if ui.text_width(candidate, size) <= max_width:
                lines[-1] = candidate
            else:
                lines.append(part)
        return lines

    @staticmethod
    def _wrap_lines(
        text: str, size: int, max_width: int, max_lines: int = 2
    ) -> list[str]:
        lines: list[str] = []
        current = ""
        for ch in text:
            candidate = current + ch
            if current and ui.text_width(candidate, size) > max_width:
                lines.append(current)
                current = ch
                if len(lines) == max_lines:
                    break
            else:
                current = candidate
        if current and len(lines) < max_lines:
            lines.append(current)
        return lines

    def _draw_environment_panel(self, surface: pygame.Surface, tr: object) -> None:
        env = envs.get_environment(self.environment)
        ui.draw_panel(surface, ENV_PANEL, radius=16, alpha=212)
        ui.draw_text(
            surface,
            tr.t("mix.env_label"),  # type: ignore[attr-defined]
            16,
            ui.TEXT_LIGHT,
            (ENV_PANEL.x + 20, ENV_PANEL.y + 12),
            anchor="topleft",
            bold=True,
        )
        for eid, button in self.env_buttons.items():
            selected = eid == env.id
            button.draw(surface, tr, highlight=selected)  # type: ignore[arg-type]
            if selected:
                pygame.draw.rect(
                    surface,
                    env.accent,
                    button.rect.inflate(4, 4),
                    width=2,
                    border_radius=12,
                )
        ui.draw_text(
            surface,
            tr.t(env.name_key),  # type: ignore[attr-defined]
            14,
            env.accent,
            (ENV_PANEL.x + 20, ENV_PANEL.y + 88),
            anchor="topleft",
            bold=True,
            shadow=False,
        )
        ui.draw_text(
            surface,
            tr.t(env.episode_key),  # type: ignore[attr-defined]
            12,
            ui.TEXT_LIGHT,
            (ENV_PANEL.x + 20, ENV_PANEL.y + 108),
            anchor="topleft",
            shadow=False,
        )
        for index, line in enumerate(self._wrap_lines(tr.t(env.desc_key), 11, 300, 2)):  # type: ignore[attr-defined]
            ui.draw_text(
                surface,
                line,
                11,
                ui.TEXT_DIM,
                (ENV_PANEL.x + 20, ENV_PANEL.y + 126 + index * 14),
                anchor="topleft",
                shadow=False,
            )

    def _draw_reagent_card(
        self,
        surface: pygame.Surface,
        tr: object,
        index: int,
        reagent: dict[str, object],
    ) -> None:
        rid = str(reagent["id"])
        rect = self._reagent_rect(index)
        row = pygame.Rect(rect)
        ui.draw_panel(
            surface,
            row,
            fill=(18, 30, 48),
            border=(60, 92, 128),
            radius=12,
            alpha=186,
            border_width=1,
        )
        color = reagent["color"]
        pygame.draw.circle(surface, color, (rect.x + 24, rect.y + 37), 12)
        pygame.draw.circle(surface, (235, 244, 252), (rect.x + 24, rect.y + 37), 12, 2)
        ui.draw_text(
            surface,
            str(reagent["formula"]),
            18,
            (236, 244, 252),
            (rect.x + 46, rect.y + 8),
            anchor="topleft",
            bold=True,
            shadow=False,
        )
        ui.draw_text(
            surface,
            tr.t(f"reagent.{rid}.name"),  # type: ignore[attr-defined]
            12,
            ui.TEXT_DIM,
            (rect.x + 46, rect.y + 40),
            anchor="topleft",
            shadow=False,
        )
        pair = self.reagent_buttons[index]
        pair["minus"].draw(surface, tr)  # type: ignore[arg-type]
        pair["plus"].draw(surface, tr)  # type: ignore[arg-type]
        amount = int(self.recipe.get(rid, 0))
        ui.draw_text(
            surface,
            str(amount),
            25,
            ui.TEXT_ACCENT if amount > 0 else ui.TEXT_DIM,
            (rect.x + 284, rect.y + 37),
            anchor="center",
            bold=True,
            shadow=False,
        )

    def render(self, surface: pygame.Surface) -> None:
        tr = self.app.tr  # type: ignore[attr-defined]
        ui.draw_text(
            surface,
            tr.t("mix.title"),
            34,
            (244, 248, 252),
            (self.width // 2, 30),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("mix.subtitle"),
            15,
            (206, 222, 238),
            (self.width // 2, 66),
            anchor="center",
        )
        self.btn_back.draw(surface, tr)

        # 药剂面板（2 列 × 6 行）
        panel = pygame.Rect(40, 96, 836, 560)
        ui.draw_panel(surface, panel, radius=16, alpha=212)
        ui.draw_text(
            surface,
            tr.t("mix.reagents"),
            18,
            ui.TEXT_LIGHT,
            (62, 112),
            anchor="topleft",
            bold=True,
        )
        for index, reagent in enumerate(chem.REAGENTS):
            self._draw_reagent_card(surface, tr, index, reagent)

        # 反光颗粒面板
        part_panel = pygame.Rect(40, 668, 408, 112)
        ui.draw_panel(surface, part_panel, radius=16, alpha=212)
        ui.draw_text(
            surface,
            tr.t("mix.particles", value=f"{self.particles} / 80"),
            17,
            ui.TEXT_LIGHT,
            (62, 690),
            anchor="midleft",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("mix.particles_label"),
            13,
            ui.TEXT_DIM,
            (62, 714),
            anchor="midleft",
            shadow=False,
        )
        self.btn_part_minus.draw(surface, tr)
        self.btn_part_plus.draw(surface, tr)
        ui.draw_text(
            surface,
            f"{self.particles}",
            22,
            ui.TEXT_ACCENT,
            (244, 737),
            anchor="center",
            bold=True,
            shadow=False,
        )

        # 星光面板
        star_panel = pygame.Rect(460, 668, 416, 112)
        ui.draw_panel(surface, star_panel, radius=16, alpha=212)
        ui.draw_text(
            surface,
            tr.t("mix.stars", value=f"{self.stars} / 80"),
            17,
            ui.TEXT_LIGHT,
            (482, 690),
            anchor="midleft",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("mix.stars_label"),
            13,
            ui.TEXT_DIM,
            (482, 714),
            anchor="midleft",
            shadow=False,
        )
        self.btn_star_minus.draw(surface, tr)
        self.btn_star_plus.draw(surface, tr)
        ui.draw_text(
            surface,
            f"{self.stars}",
            22,
            (245, 222, 150),
            (668, 737),
            anchor="center",
            bold=True,
            shadow=False,
        )

        # 当前溶液色预览
        base = self.app.background.base_color(None)  # type: ignore[attr-defined]
        preview = pygame.Rect(900, 96, 340, 226)
        ui.draw_panel(surface, preview, radius=16, alpha=212)
        ui.draw_text(
            surface,
            tr.t("mix.color_now"),
            16,
            ui.TEXT_LIGHT,
            (920, 108),
            anchor="topleft",
            bold=True,
        )
        swatch = pygame.Rect(920, 138, 128, 62)
        pygame.draw.rect(surface, base, swatch, border_radius=10)
        pygame.draw.rect(
            surface, chem.lighten(base, 0.45), swatch, width=2, border_radius=10
        )
        hex_code = "#{:02X}{:02X}{:02X}".format(*base)
        ui.draw_text(
            surface,
            hex_code,
            17,
            (236, 244, 252),
            (1062, 154),
            anchor="midleft",
            bold=True,
            shadow=False,
        )
        ui.draw_text(
            surface,
            tr.t("mix.preview"),
            13,
            ui.TEXT_DIM,
            (1062, 182),
            anchor="midleft",
            shadow=False,
        )
        for index, line in enumerate(self._formula_lines(298)[:5]):
            ui.draw_text(
                surface,
                line,
                14,
                (206, 222, 238),
                (920, 214 + index * 20),
                anchor="topleft",
                shadow=False,
            )

        # 玻璃棒提示面板
        rod_panel = pygame.Rect(900, 336, 340, 116)
        ui.draw_panel(surface, rod_panel, radius=16, alpha=212)
        ui.draw_text(
            surface,
            tr.t("mix.rod"),
            17,
            (200, 232, 255),
            (920, 352),
            anchor="topleft",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("mix.rod_hint"),
            14,
            ui.TEXT_DIM,
            (920, 382),
            anchor="topleft",
            shadow=False,
        )
        # 面板内小玻璃棒装饰
        pygame.draw.line(surface, (150, 186, 214), (1170, 432), (1200, 372), 8)
        pygame.draw.line(surface, (226, 242, 255), (1171, 431), (1200, 373), 3)
        pygame.draw.circle(surface, (236, 248, 255), (1170, 432), 6)
        pygame.draw.circle(surface, (170, 205, 232), (1170, 432), 6, 2)

        # 对局环境选择
        self._draw_environment_panel(surface, tr)

        # 操作按钮
        self.btn_save.draw(surface, tr)
        self.btn_reset.draw(surface, tr)
        for index, line in enumerate(
            self._wrap_lines(tr.t("mix.env_hint"), 12, 340, 2)
        ):
            ui.draw_text(
                surface,
                line,
                12,
                ui.TEXT_DIM,
                (1070, 754 + index * 16),
                anchor="center",
                shadow=False,
            )
        if self.saved_timer > 0.0:
            toast = pygame.Rect(self.width // 2 - 110, 330, 220, 72)
            ui.draw_panel(
                surface,
                toast,
                fill=(20, 44, 36),
                border=(120, 230, 160),
                radius=16,
                alpha=235,
            )
            ui.draw_text(
                surface,
                tr.t("mix.saved"),
                28,
                (170, 245, 190),
                toast.center,
                anchor="center",
                bold=True,
            )

        self._draw_rod(surface)
