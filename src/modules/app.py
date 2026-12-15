"""应用入口与场景管理：初始化 pygame、加载配置、主循环与全局快捷键。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pygame

from . import achievements, config_store, sprites, ui
from .audio import AudioManager
from .background import Background
from .core.game_model import GameModel
from .i18n import Translator
from .scenes.game_scene import GameScene
from .scenes.lab_manual import LabManualScene
from .scenes.menu import MenuScene
from .scenes.mixing import MixingScene
from .scenes.result import ResultScene
from .scenes.skin_select import SkinSelectScene

OSD_DURATION = 1.2
MUSIC_VOLUME_STEP = 0.1


class App:
    """持有全局资源（配置、偏好、翻译器、音效、成就、背景）并调度 6 个场景。"""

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
        self.achievement_state = config_store.load_achievements(self.data_dir)
        self.run_achievements: list[str] = []
        self.tr = Translator(str(self.profile.get("language", "zh")))
        self.running = False
        self.bg_temp: float | None = None
        self.bg_sat: float = 0.0
        self.osd_text: str = ""
        self.osd_timer: float = 0.0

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
            music_volume=float(self.settings["audio"].get("music_volume", 0.35)),
            music_on=bool(self.profile.get("music_on", True)),
        )
        self.background = Background(
            self.settings, self.profile, width=self.width, height=self.height
        )
        self.scenes: dict[str, Any] = {
            "menu": MenuScene(self),
            "skins": SkinSelectScene(self),
            "mixing": MixingScene(self),
            "lab": LabManualScene(self),
            "game": GameScene(self),
            "result": ResultScene(self),
        }
        self.scene_name = "menu"
        self.scene: Any = self.scenes["menu"]
        self.scene.on_enter()
        self._sync_music()

    # ------------------------------------------------------------------ 基础

    def _refresh_caption(self) -> None:
        try:
            pygame.display.set_caption(f"{self.tr.t('app.title')} · Carbon Chain")
        except pygame.error:
            pass

    def save_profile(self) -> None:
        config_store.save_profile(self.profile, self.data_dir)

    def save_achievements(self) -> None:
        config_store.save_achievements(self.achievement_state, self.data_dir)

    def note_achievement(self, aid: str) -> None:
        if aid and aid not in self.run_achievements:
            self.run_achievements.append(aid)

    def switch(self, name: str, **kwargs: Any) -> None:
        """切换场景；非游戏场景重置背景温度偏移与过饱和浑浊。"""
        self.scene_name = name
        if name in ("menu", "skins", "mixing", "lab"):
            self.bg_temp = None
            self.bg_sat = 0.0
        self.scene = self.scenes[name]
        self.scene.on_enter(**kwargs)
        self._sync_music()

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
        self.run_achievements = []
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
            "level": int(model.level),
            "credits": int(model.credits),
        }
        run_stats = model.run_stats()
        if isinstance(self.achievement_state, dict):
            achievements.record_run(self.achievement_state, run_stats)
            new_ids = achievements.unlock(
                self.achievement_state,
                achievements.evaluate(self.achievement_state, run_stats),
            )
            for aid in new_ids:
                self.note_achievement(aid)
            self.save_achievements()
        summary["achievements"] = list(self.run_achievements)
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
        self._show_osd(self.tr.t("osd.sound_off" if muted else "osd.sound_on"))
        if not muted:
            self.audio.play("click")

    def toggle_music(self) -> None:
        on = not bool(self.audio.music_on)
        self.audio.set_music_on(on)
        self.profile["music_on"] = on
        self.save_profile()
        self._show_osd(self.tr.t("osd.music_on" if on else "osd.music_off"))
        if on:
            self.audio.play("click")

    def change_music_volume(self, delta: float) -> None:
        """调节背景音乐音量（±10%），写回 settings 并显示底部 OSD 提示。"""
        volume = round(
            max(0.0, min(1.0, float(self.audio.music_volume) + float(delta))), 2
        )
        self.audio.set_music_volume(volume)
        self.settings["audio"]["music_volume"] = volume
        config_store.save_settings(self.settings, self.data_dir)
        self._show_osd(self.tr.t("osd.music_volume", percent=int(round(volume * 100))))
        self.audio.play("click")

    def _show_osd(self, text: str) -> None:
        self.osd_text = text
        self.osd_timer = OSD_DURATION

    def _sync_music(self) -> None:
        """按当前场景与游戏状态选择 BGM 曲目、切换高能曲并设置压低系数。"""
        audio = self.audio
        name = self.scene_name
        desired = "menu"
        if name == "game":
            desired = "calm"
            model = self.scenes["game"].model
            if model is not None and model.mode == "endless":
                comfort_max = float(self.settings["temperature"]["comfort_max"])
                intense = (
                    int(model.endless_stage) >= 3
                    or float(model.burning_timer) > 0.0
                    or float(model.flammable_timer) > 0.0
                    or model.fuse_kind is not None
                    or float(model.temp) >= comfort_max
                    or int(model.toxicity_level) >= 1
                )
                if intense:
                    desired = "intense"
        audio.set_music_duck(0.55 if name == "result" else 1.0)
        audio.play_music(desired)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_b:
                self.toggle_music()
                return
            if event.key == pygame.K_l:
                self.toggle_language()
                return
            if event.key == pygame.K_m:
                self.toggle_mute()
                return
            if event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                self.change_music_volume(-MUSIC_VOLUME_STEP)
                return
            if event.key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                self.change_music_volume(MUSIC_VOLUME_STEP)
                return
        self.scene.handle_event(event)

    # ------------------------------------------------------------------ 帧循环

    def update(self, dt: float) -> None:
        self.background.update(dt)
        self.scene.update(dt)
        self._sync_music()
        if self.osd_timer > 0.0:
            self.osd_timer = max(0.0, self.osd_timer - dt)

    def render(self) -> None:
        self.background.render(self.screen, temp=self.bg_temp, saturation=self.bg_sat)
        self.scene.render(self.screen)
        if self.osd_timer > 0.0 and self.osd_text:
            self._render_osd(self.screen)

    def _render_osd(self, surface: pygame.Surface) -> None:
        """底部居中的全局 OSD 胶囊（音乐开关/音量、音效开关），约 1.2 秒淡出。"""
        text = self.osd_text
        w = max(180, ui.text_width(text, 20, True) + 72)
        h = 42
        cx = self.width // 2
        cy = self.height - 34
        fade = max(0.0, min(1.0, self.osd_timer / 0.3))
        ui.draw_panel(
            surface,
            pygame.Rect(cx - w // 2, cy - h // 2, w, h),
            fill=(12, 20, 34),
            border=(140, 196, 246),
            radius=21,
            alpha=int(228 * (0.45 + 0.55 * fade)),
            border_width=2,
        )
        ui.draw_text(
            surface,
            text,
            20,
            (232, 242, 254),
            (cx, cy),
            anchor="center",
            bold=True,
        )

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
        self.audio.stop_music()
        ui.clear_font_cache()
        sprites.clear_caches()
        pygame.quit()
