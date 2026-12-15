"""应用入口与场景管理：初始化 pygame、加载配置、主循环与全局快捷键。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pygame

from . import config_store, sprites, ui
from .audio import AudioManager
from .background import Background
from .core.game_model import GameModel
from .i18n import Translator
from .scenes.game_scene import GameScene
from .scenes.menu import MenuScene
from .scenes.mixing import MixingScene
from .scenes.result import ResultScene
from .scenes.skin_select import SkinSelectScene


class App:
    """持有全局资源（配置、偏好、翻译器、音效、背景）并调度 5 个场景。"""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        settings: dict[str, Any] | None = None,
        profile: dict[str, Any] | None = None,
    ) -> None:
        self.data_dir = (
            Path(data_dir) if data_dir is not None else config_store.DEFAULT_DATA_DIR
        )
        self.settings = (
            settings
            if settings is not None
            else config_store.load_settings(self.data_dir)
        )
        self.profile = (
            profile if profile is not None else config_store.load_profile(self.data_dir)
        )
        self.highscores = config_store.load_highscores(self.data_dir)
        self.tr = Translator(str(self.profile.get("language", "zh")))
        self.running = False
        self.bg_temp: float | None = None
        self.bg_sat: float = 0.0

        pygame.init()
        ui.clear_font_cache()
        sprites.clear_caches()
        try:
            pygame.joystick.init()
        except pygame.error:
            pass
        display = self.settings["display"]
        self.width = int(display["width"])
        self.height = int(display["height"])
        self.fps = int(display["fps"])
        self.screen = pygame.display.set_mode((self.width, self.height))
        self.clock = pygame.time.Clock()
        self._refresh_caption()

        self.audio = AudioManager(
            volume=float(self.settings["audio"]["volume"]),
            muted=bool(self.profile.get("muted", False)),
        )
        self.background = Background(
            self.settings, self.profile, width=self.width, height=self.height
        )
        self.scenes: dict[str, Any] = {
            "menu": MenuScene(self),
            "skins": SkinSelectScene(self),
            "mixing": MixingScene(self),
            "game": GameScene(self),
            "result": ResultScene(self),
        }
        self.scene_name = "menu"
        self.scene: Any = self.scenes["menu"]
        self.scene.on_enter()

    # ------------------------------------------------------------------ 基础

    def _refresh_caption(self) -> None:
        try:
            pygame.display.set_caption(f"{self.tr.t('app.title')} · Carbon Chain")
        except pygame.error:
            pass

    def save_profile(self) -> None:
        config_store.save_profile(self.profile, self.data_dir)

    def switch(self, name: str, **kwargs: Any) -> None:
        """切换场景；非游戏场景重置背景温度偏移与过饱和浑浊。"""
        self.scene_name = name
        if name in ("menu", "skins", "mixing"):
            self.bg_temp = None
            self.bg_sat = 0.0
        self.scene = self.scenes[name]
        self.scene.on_enter(**kwargs)

    def start_game(
        self,
        initial_length: int | None = None,
        injected_group: str | None = None,
        mode: str | None = None,
        control_mode: str | None = None,
        difficulty: str | None = None,
        custom: dict[str, Any] | None = None,
    ) -> None:
        kwargs: dict[str, Any] = {
            "initial_length": initial_length,
            "injected_group": injected_group,
        }
        if mode is not None:
            kwargs["mode"] = mode
        if control_mode is not None:
            kwargs["control_mode"] = control_mode
        if difficulty is not None:
            kwargs["difficulty"] = difficulty
        if custom is not None:
            kwargs["custom"] = custom
        self.switch("game", **kwargs)

    def settle_game(self, model: GameModel, save: bool = True) -> None:
        """结算：按模式写入最高分并切到结算场景。"""
        score = int(model.score)
        mode = model.mode if model.mode in config_store.MODES else "goal"
        best_before = self.highscores.get(mode, 0)
        new_record = False
        if save:
            self.highscores = config_store.save_highscore(
                score, self.data_dir, mode=mode
            )
            new_record = score > best_before and score > 0
        summary = {
            "score": score,
            "length": int(model.length),
            "won": bool(model.won),
            "mode": mode,
            "reason": model.game_over_reason,
            "new_record": new_record,
            "best": self.highscores.get(mode, 0),
        }
        self.switch("result", summary=summary)

    # ------------------------------------------------------------------ 全局快捷键

    def toggle_language(self) -> None:
        lang = self.tr.toggle()
        self.profile["language"] = lang
        self.save_profile()
        self._refresh_caption()
        self.audio.play("click")

    def toggle_mute(self) -> None:
        muted = self.audio.toggle_muted()
        self.profile["muted"] = muted
        self.save_profile()
        if not muted:
            self.audio.play("click")

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_l:
                self.toggle_language()
                return
            if event.key == pygame.K_m:
                self.toggle_mute()
                return
        self.scene.handle_event(event)

    # ------------------------------------------------------------------ 帧循环

    def update(self, dt: float) -> None:
        self.background.update(dt)
        self.scene.update(dt)

    def render(self) -> None:
        self.background.render(self.screen, temp=self.bg_temp, saturation=self.bg_sat)
        self.scene.render(self.screen)

    def step(self, dt: float) -> None:
        """无事件推进一帧（供无头验证/录屏脚本使用）。"""
        self.update(dt)
        self.render()
        pygame.display.flip()

    def run(self, max_frames: int | None = None) -> None:
        """主循环：处理事件、按真实帧间隔更新并渲染。"""
        self.running = True
        frames = 0
        while self.running:
            dt = min(self.clock.tick(self.fps) / 1000.0, 0.05)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                    break
                self.handle_event(event)
            if not self.running:
                break
            self.update(dt)
            self.render()
            pygame.display.flip()
            frames += 1
            if max_frames is not None and frames >= max_frames:
                break

    def close(self) -> None:
        ui.clear_font_cache()
        sprites.clear_caches()
        pygame.quit()
