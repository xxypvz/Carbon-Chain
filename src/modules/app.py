"""应用入口与场景管理：初始化 pygame、加载配置、主循环与全局快捷键。"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

import pygame

from . import achievements, config_store, environments, sprites, ui, web_bridge
from .audio import AudioManager
from .background import Background
from .core.game_model import GameModel
from .i18n import Translator
from .net import RelayClient
from .scenes.game_scene import GameScene
from .scenes.lab_manual import LabManualScene
from .scenes.menu import MenuScene
from .scenes.mixing import MixingScene
from .scenes.online_lobby import OnlineLobbyScene
from .scenes.result import ResultScene
from .scenes.skin_select import SkinSelectScene

OSD_DURATION = 1.2
MUSIC_VOLUME_STEP = 0.1
# 网页版（pygbag）在手机上按此帧率与装饰密度运行，保证流畅
WEB_FPS_CAP = 30
WEB_PARTICLES = 18
WEB_STARS = 20
# 网页版逻辑画布宽度范围：太窄会挤压场地，太宽会浪费渲染
WEB_CANVAS_MIN_W = 1024
WEB_CANVAS_MAX_W = 1680


def fit_web_canvas(base_w: int, base_h: int, view: tuple[int, int]) -> tuple[int, int]:
    """按浏览器可视区比例算出网页版逻辑画布尺寸。

    只在窗口比游戏更宽（横屏）时加宽画布，宽度取 8 的倍数；窗口更窄/竖屏时
    保持原尺寸，由页面等比缩放并显示横屏提示。
    """
    vw, vh = int(view[0]), int(view[1])
    if vw <= 0 or vh <= 0 or base_w <= 0 or base_h <= 0:
        return base_w, base_h
    aspect = vw / vh
    if aspect <= base_w / base_h:
        return base_w, base_h
    width = int(round(base_h * aspect))
    width = max(WEB_CANVAS_MIN_W, min(WEB_CANVAS_MAX_W, width))
    width = (width // 8) * 8
    return width, base_h


def fit_web_view(display: dict[str, Any], width: int) -> None:
    """网页版：让场地视野横向铺满画布，而不是加宽后两侧留白。

    view_cols 随画布宽度增长（不超过世界列数），field_x 重新居中取整。这样
    窄屏仍是原本的 36 列视野，宽屏看到更宽的世界，画布不会变成"中间一个方框、
    右边一大片空背景"。
    """
    cell = max(1, int(display.get("cell") or 32))
    base_x = max(0, int(display.get("field_x") or 0))
    world_cols = int(display.get("cols") or 0)
    view_cols = max(1, int(display.get("view_cols") or 0))
    avail = int(width) - base_x * 2
    if avail <= 0:
        return
    fitted = max(view_cols, avail // cell)
    if world_cols > 0:
        fitted = min(fitted, world_cols)
    display["view_cols"] = max(1, fitted)
    display["field_x"] = max(0, (int(width) - display["view_cols"] * cell) // 2)


class App:
    """持有全局资源（配置、偏好、翻译器、音效、成就、背景）并调度各场景。"""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        settings: dict[str, Any] | None = None,
        profile: dict[str, Any] | None = None,
    ) -> None:
        self.is_web = sys.platform == "emscripten"
        ui.set_fast_alpha(self.is_web)
        self.data_dir = (
            Path(data_dir)
            if data_dir is not None
            else config_store.prepare_user_data_dir()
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
        # 旧存档按当前勋章等级静默补发已达档位的职阶证书，并同步化学家收藏
        dirty = bool(achievements.sync_ranks(self.achievement_state))
        if isinstance(self.achievement_state, dict) and achievements.sync_chemists(
            self.achievement_state
        ):
            dirty = True
        if dirty:
            config_store.save_achievements(self.achievement_state, self.data_dir)
        self.run_achievements: list[str] = []
        self.run_certificates: list[int] = []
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
        if self.is_web:
            # 网页版逻辑画布直接取浏览器视口像素尺寸，保持同比例。
            # 关键：pygame 的鼠标/触摸坐标是按逻辑画布给的，若逻辑尺寸与 canvas
            # 实际像素不一致（例如逻辑 640x400、canvas 1280x800），点击会整体
            # 偏移一倍——桌面上出现"点左边按钮亮右边"，手机上表现为"点了没反应"。
            view = web_bridge.viewport_size()
            if view is not None and int(view[0]) > 0 and int(view[1]) > 0:
                vw, vh = int(view[0]), int(view[1])
                width = max(640, min(WEB_CANVAS_MAX_W, vw))
                width = (width // 8) * 8
                height = max(360, int(round(width * vh / vw)))
                height = (height // 8) * 8
                self.width, self.height = width, height
                display["width"] = self.width
                display["height"] = self.height
                # 场地跟着画布横向铺开（而不是居中留白成"方框"）
                fit_web_view(display, self.width)
            print(f"[cc] viewport={view} canvas={self.width}x{self.height}")
        self.fps = int(display["fps"])
        self.screen = self._open_screen()
        # pygame 2 默认开启文本输入，系统输入法会把字母/数字键转成 TextEditing 组合，
        # 导致大厅输入、WASD 与 B/L/M 热键都收不到 KEYDOWN；桌面直接停用。
        # 网页/手机保留文本输入，由大厅在聚焦房间码/地址时显式开启以弹出虚拟键盘。
        if not self.is_web:
            try:
                pygame.key.stop_text_input()
            except pygame.error:
                pass
        if self.is_web:
            self.fps = min(self.fps, WEB_FPS_CAP)
        self.clock = pygame.time.Clock()
        self._refresh_caption()

        self.audio = AudioManager(
            volume=float(self.settings["audio"]["volume"]),
            muted=bool(self.profile.get("muted", False)),
            music_volume=float(self.settings["audio"].get("music_volume", 0.35)),
            music_on=bool(self.profile.get("music_on", True)),
            # 网页版首帧后再分帧解码音效/启动 BGM，避免启动页长时间卡住
            defer_load=self.is_web,
        )
        self.background = Background(
            self.settings,
            self.profile,
            width=self.width,
            height=self.height,
            low_power=self.is_web,
        )
        if self.is_web:
            # 浏览器/手机上减少装饰密度，把算力留给对局本身
            self.background.set_particles(
                min(len(self.background.particles), WEB_PARTICLES)
            )
            self.background.set_stars(min(len(self.background.stars), WEB_STARS))
        self.scenes: dict[str, Any] = {
            "menu": MenuScene(self),
            "online": OnlineLobbyScene(self),
            "skins": SkinSelectScene(self),
            "mixing": MixingScene(self),
            "lab": LabManualScene(self),
            "game": GameScene(self),
            "result": ResultScene(self),
        }
        self.online_client = RelayClient(timeout=12.0)
        self.scene_name = "menu"
        self.scene: Any = self.scenes["menu"]
        self._apply_scene_background("menu")
        self.scene.on_enter()
        self._audio_ready = not self.is_web
        if self._audio_ready:
            self._sync_music()

    # ------------------------------------------------------------------ 基础

    def _open_screen(self) -> pygame.Surface:
        """创建主表面；网页版按窗口尺寸等比缩放铺满，桌面版保持原尺寸。"""
        size = (self.width, self.height)
        if not self.is_web:
            return pygame.display.set_mode(size)
        for flags in (
            pygame.SCALED | pygame.RESIZABLE,
            pygame.SCALED,
            pygame.FULLSCREEN,
            0,
        ):
            try:
                return pygame.display.set_mode(size, flags)
            except pygame.error:
                continue
        return pygame.display.set_mode(size)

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

    def sync_certificates(self) -> list[dict[str, Any]]:
        """为当前勋章等级新达档位的职阶颁发证书，记入本局结算并落盘。"""
        issued = achievements.sync_ranks(self.achievement_state)
        if issued:
            self.save_achievements()
            for cert in issued:
                rank_no = int(cert.get("rank", 0))
                if rank_no > 0 and rank_no not in self.run_certificates:
                    self.run_certificates.append(rank_no)
        return issued

    def sync_chemists(self, stamp: str | None = None) -> list[str]:
        """检查并解锁已达条件的化学家，返回本次新解锁的 id 列表。"""
        if not isinstance(self.achievement_state, dict):
            return []
        added = achievements.sync_chemists(self.achievement_state, stamp)
        if added:
            self.save_achievements()
        return added

    def record_element(self, z: int, stamp: str | None = None) -> list[str]:
        """记录点亮的元素并同步化学家；返回新解锁化学家 id 列表。"""
        if not isinstance(self.achievement_state, dict):
            return []
        achievements.record_element(self.achievement_state, int(z), stamp)
        added = achievements.sync_chemists(self.achievement_state, stamp)
        self.save_achievements()
        return added

    def record_history_event(
        self,
        event_id: str,
        reward: int | None = None,
        stamp: str | None = None,
    ) -> list[str]:
        """记录已收录的化学史事件与奖励元素并同步化学家。"""
        if not isinstance(self.achievement_state, dict):
            return []
        achievements.record_event(self.achievement_state, event_id, stamp)
        if reward is not None:
            achievements.record_element(self.achievement_state, int(reward), stamp)
        added = achievements.sync_chemists(self.achievement_state, stamp)
        self.save_achievements()
        return added

    def record_hazard_seen(self, hazard: str, stamp: str | None = None) -> bool:
        """记录首次见到的危险品科普；返回是否为首次。"""
        if not isinstance(self.achievement_state, dict):
            return False
        first = achievements.record_hazard(self.achievement_state, hazard, stamp)
        if first:
            self.save_achievements()
        return first

    def record_quiz_correct(self, qid: str, stamp: str | None = None) -> list[str]:
        """记录答对的题目（三扉门 / 拆弹 / 复活）并同步化学家。"""
        if not isinstance(self.achievement_state, dict):
            return []
        first = achievements.record_quiz_correct(self.achievement_state, qid, stamp)
        added = achievements.sync_chemists(self.achievement_state, stamp)
        if first or added:
            self.save_achievements()
        return added

    def switch(self, name: str, **kwargs: Any) -> None:
        """切换场景；非游戏场景重置背景温度偏移与过饱和浑浊。"""
        previous = getattr(self, "scene", None)
        if previous is not None and previous is not self.scenes[name]:
            on_exit = getattr(previous, "on_exit", None)
            if callable(on_exit):
                on_exit()
        self.scene_name = name
        if name in ("menu", "online", "skins", "mixing", "lab"):
            self.bg_temp = None
            self.bg_sat = 0.0
        self._apply_scene_background(name)
        self.scene = self.scenes[name]
        self.scene.on_enter(**kwargs)
        self._sync_music()

    def _apply_scene_background(self, name: str) -> None:
        """界面配套环境：菜单/对局/结算/调配用玩家保存的环境，
        蛇头选择页星空器皿、手册页冰晶（写入背景但不改动存档）。
        """
        fixed = environments.SCENE_BACKGROUNDS.get(name)
        if fixed is None or fixed == self.profile.get("environment"):
            self.background.apply_profile(self.profile)
            return
        self.background.set_recipe(environments.recipe_overrides(fixed))
        self.background.set_particles(environments.get_environment(fixed).particles)
        self.background.set_stars(environments.get_environment(fixed).stars)

    def set_environment(self, env_id: str, apply_background: bool = True) -> str:
        """选择对局环境并把预设写入偏好，返回落定后的环境 id。"""
        env = environments.get_environment(env_id)
        self.profile["environment"] = env.id
        if apply_background:
            bg = self.profile.setdefault("background", {})
            bg["recipe"] = environments.recipe_overrides(env.id)
            bg["particles"] = env.particles
            bg["stars"] = env.stars
            self.background.apply_profile(self.profile)
        self.save_profile()
        return env.id

    def start_game(
        self,
        initial_length: int | None = None,
        injected_group: str | None = None,
        mode: str | None = None,
        control_mode: str | None = None,
        difficulty: str | None = None,
        custom: dict[str, Any] | None = None,
        environment: str | None = None,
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
        if environment is not None:
            kwargs["environment"] = environment
        self.run_achievements = []
        self.run_certificates = []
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
                # 本局得分已由 record_run 计入 total_score，结算判定不再叠加
                achievements.evaluate(
                    self.achievement_state, run_stats, live_total=False
                ),
            )
            for aid in new_ids:
                self.note_achievement(aid)
            self.save_achievements()
            self.sync_certificates()
            self.sync_chemists()
        summary["achievements"] = list(self.run_achievements)
        summary["certs"] = list(self.run_certificates)
        self.switch("result", summary=summary)

    def start_online_game(
        self,
        role: str = "host",
        environment: str | None = None,
        difficulty: str = "normal",
        connection: Any = None,
        room: str = "",
    ) -> None:
        """进入联机对局：环境沿用房主所选（未指定时用本机当前环境）。"""
        env_id = environments.get_environment(
            environment if environment is not None else self.profile.get("environment")
        ).id
        if difficulty not in config_store.DIFFICULTIES:
            difficulty = "normal"
        self.run_achievements = []
        self.run_certificates = []
        self.switch(
            "game",
            mode="online",
            online_role=role if role in ("host", "guest") else "host",
            online_session=connection or self.online_client,
            room=str(room or ""),
            environment=env_id,
            difficulty=difficulty,
        )

    def settle_online_game(
        self,
        model: GameModel,
        winner: str | None = None,
        reason: str | None = None,
        room: str = "",
    ) -> None:
        """联机结算：不写最高分、成就与证书，只生成双方比分摘要并切到结算页。"""
        role = model.online_role or "host"
        rival = model.rival
        rival_score = int(rival.score) if rival is not None else 0
        rival_length = int(rival.length) if rival is not None else 0
        score = int(model.score)
        if winner is None:
            winner = model.online_winner
        if reason is None:
            reason = model.online_reason
        if winner == "draw":
            outcome = "draw"
        elif winner == role:
            outcome = "win"
        elif winner in ("host", "guest"):
            outcome = "lose"
        elif score > rival_score:
            outcome = "win"
        elif score < rival_score:
            outcome = "lose"
        else:
            outcome = "draw"
        summary = {
            "mode": "online",
            "online": True,
            "role": role,
            "outcome": outcome,
            "winner": winner,
            "won": outcome == "win",
            "score": score,
            "rival_score": rival_score,
            "length": int(model.length),
            "rival_length": rival_length,
            "reason": reason,
            "room": str(room or ""),
            "new_record": False,
            "best": 0,
            "level": 0,
            "credits": 0,
            "achievements": [],
            "certs": [],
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
        if event.type == pygame.KEYDOWN and not self.scene.text_input_active:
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
        if self._audio_ready:
            self._sync_music()
        elif self.is_web and self.audio.pump_preload(2):
            self._audio_ready = True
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

    async def run_async(self, max_frames: int | None = None) -> None:
        """主循环（协程）：桌面与网页版（pygbag）共用，每帧让出事件循环。"""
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
            if frames == 1 and self.is_web:
                # 启动页等主菜单首帧真正画出来后再淡出
                web_bridge.mark_ready()
            if max_frames is not None and frames >= max_frames:
                break
            await asyncio.sleep(0)

    def run(self, max_frames: int | None = None) -> None:
        """桌面同步入口；网页版由根目录 main.py 直接 await run_async。"""
        asyncio.run(self.run_async(max_frames))

    def close(self) -> None:
        try:
            self.online_client.close()
        except Exception:
            pass
        self.audio.stop_music()
        ui.set_fast_alpha(False)
        ui.clear_font_cache()
        sprites.clear_caches()
        pygame.quit()
