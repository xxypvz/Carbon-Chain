"""游戏进行场景：输入、渲染（HUD/场地/特效/暂停/达标浮层）与事件音效联动。"""

from __future__ import annotations

import math
import sys
from typing import Any

import pygame

from .. import achievements, badges, quiz, science, ui
from .. import chemistry as chem
from ..config_store import (
    CONTROL_MODES,
    DIFFICULTY_CHOICES,
    sanitize_custom,
)
from ..core.game_model import GameModel, GateWall
from ..environments import get_environment
from ..sprites import (
    draw_bond,
    draw_group_branch,
    draw_molecule_head,
    draw_sphere,
)
from .base import Scene

RGB = tuple[int, int, int]

KEY_PAUSE = (pygame.K_SPACE, pygame.K_p, pygame.K_ESCAPE)
KEY_DIRECTIONS_ARROWS: dict[int, tuple[int, int]] = {
    pygame.K_UP: (0, -1),
    pygame.K_DOWN: (0, 1),
    pygame.K_LEFT: (-1, 0),
    pygame.K_RIGHT: (1, 0),
}
KEY_DIRECTIONS_WASD: dict[int, tuple[int, int]] = {
    pygame.K_w: (0, -1),
    pygame.K_s: (0, 1),
    pygame.K_a: (-1, 0),
    pygame.K_d: (1, 0),
}
KEY_DIRECTION_SCHEMES: dict[str, dict[int, tuple[int, int]]] = {
    "arrows": KEY_DIRECTIONS_ARROWS,
    "wasd": KEY_DIRECTIONS_WASD,
}
MILESTONE_TOAST_TIME = 2.2
BADGE_SLIDE_IN = 0.35
BADGE_HOLD = 2.4
BADGE_SLIDE_OUT = 0.3
BADGE_CARD_SIZE = (380, 84)
CERT_SLIDE_IN = 0.35
CERT_HOLD = 3.0
CERT_SLIDE_OUT = 0.3
CERT_CARD_SIZE = (420, 96)
FOG_COLOR = (232, 238, 244)
FOG_VIGNETTE_COLOR = (8, 12, 20)
FOG_WISP_LIGHT = (246, 249, 252)
FOG_WISP_DARK = (206, 214, 222)
UPGRADE_ORDER = ("grow", "speed", "slow")
UPGRADE_COLORS: dict[str, RGB] = {
    "grow": (120, 226, 176),
    "speed": (255, 214, 96),
    "slow": (140, 190, 255),
}
GATE_COLORS: dict[str, RGB] = {
    "idle": (126, 190, 246),
    "active": (255, 214, 96),
}
OBSTACLE_VARIANTS = 3

# 第六轮：跟随镜头（死区半宽/半高按格数，平滑系数越大跟随越快）
CAM_DEAD_CELLS_X = 7
CAM_DEAD_CELLS_Y = 5
CAM_SMOOTH = 9.0
MINIMAP_SCALE = 2
MINIMAP_PAD = 8
EPISODE_TIP_SECONDS = 6.0

# 第六轮：联机对战（只有房主跑规则，加入者按快照平滑渲染）
ONLINE_ROLES = ("host", "guest")
ONLINE_RIVAL_SKIN = "fe_scn"
ONLINE_RIVAL_COLOR: RGB = (240, 128, 88)
ONLINE_DEAD_TINT: RGB = (128, 134, 144)
ONLINE_DEFAULT_HZ = 15.0
ONLINE_MAX_EVENTS = 48

# 第二阶段：网页/手机触屏（滑动转向 + 屏幕摇杆/暂停键，命中区外扩）
TOUCH_SWIPE_THRESHOLD = 26
TOUCH_BUTTON_SIZE = 58
TOUCH_BUTTON_GAP = 6
TOUCH_HIT_INFLATE = 16
# 手机摇杆：底座半径、摇柄半径、死区比例（相对底座半径）
# 底座半径取场地高度的固定比例（正常手游手感，约屏高 1/6 半径），并保留最小值
TOUCH_JOY_RADIUS = 112
TOUCH_JOY_KNOB = 46
TOUCH_JOY_RADIUS_RATIO = 0.19
TOUCH_JOY_KNOB_RATIO = 0.42
TOUCH_JOY_DEADZONE = 0.30
TOUCH_DIRECTIONS: dict[str, tuple[int, int]] = {
    "up": (0, -1),
    "down": (0, 1),
    "left": (-1, 0),
    "right": (1, 0),
}

EXPLODE_TEXT: dict[str, tuple[str, RGB]] = {
    "hf": ("ev.explode", (255, 150, 90)),
    "hcl": ("ev.explode_hcl", (238, 228, 150)),
    "hbr": ("ev.explode_hbr", (255, 160, 100)),
    "hi": ("ev.explode_hi", (222, 170, 250)),
    "alkali": ("ev.explode_alkali", (255, 176, 90)),
    "ng": ("ev.explode_ng", (255, 120, 80)),
    "mn2o7": ("ev.explode_mn2o7", (160, 235, 160)),
    "he": ("ev.explode_he", (255, 206, 110)),
    "volatile": ("ev.explode_volatile", (255, 168, 110)),
    "peroxide": ("ev.explode_peroxide", (255, 178, 96)),
    "azide": ("ev.explode_azide", (255, 120, 90)),
    "fuel": ("ev.explode_fuel", (255, 196, 110)),
}

EXPLOSION_COLORS: dict[str, RGB] = {
    "hf": (255, 205, 130),
    "hcl": (236, 240, 170),
    "hbr": (255, 170, 110),
    "hi": (220, 170, 255),
    "alkali": (255, 168, 84),
    "ng": (255, 132, 90),
    "mn2o7": (150, 240, 170),
    "he": (255, 196, 104),
    "volatile": (255, 146, 96),
    "peroxide": (255, 170, 92),
    "azide": (255, 118, 88),
    "fuel": (255, 188, 100),
    "micro": (255, 176, 92),
}

GAS_TEXT: dict[str, tuple[str, RGB]] = {
    "cl2": ("ev.gas_cl2", (190, 232, 110)),
    "smoke": ("ev.gas_smoke", (238, 242, 250)),
    "o2": ("ev.gas_o2", (130, 222, 255)),
    "co2": ("ev.gas_co2", (206, 238, 252)),
    "fuel": ("ev.gas_fuel", (255, 206, 132)),
    "br2": ("ev.gas_br2", (226, 112, 64)),
    "so2": ("ev.gas_so2", (238, 220, 120)),
    "h2s": ("ev.gas_h2s", (214, 228, 150)),
    "co": ("ev.gas_co", (200, 212, 224)),
}

# 气云配色：(外团, 内团, 描边, 外透明度, 内透明度, 描边透明度)
CLOUD_STYLES: dict[str, tuple[RGB, RGB, RGB, int, int, int]] = {
    "smoke": ((230, 236, 246), (255, 255, 255), (246, 250, 255), 70, 52, 150),
    "cl2": ((178, 218, 72), (224, 244, 124), (208, 242, 112), 74, 58, 180),
    "co2": ((186, 224, 248), (232, 246, 255), (206, 238, 255), 82, 62, 175),
    "fuel": ((236, 202, 136), (255, 236, 180), (255, 214, 130), 60, 44, 165),
    "br2": ((170, 66, 36), (226, 118, 66), (240, 140, 84), 82, 62, 190),
    "so2": ((214, 196, 84), (244, 230, 130), (238, 220, 120), 72, 54, 175),
    "h2s": ((196, 214, 120), (230, 240, 170), (214, 228, 150), 68, 52, 170),
    "co": ((176, 186, 198), (212, 220, 230), (200, 210, 220), 60, 44, 150),
    "inert": ((96, 132, 160), (156, 190, 214), (190, 220, 240), 70, 52, 165),
}

HAZARD_LABELS: dict[str, str] = {
    "Na": "Na",
    "K": "K",
    "Na2O": "Na₂O",
    "K2O": "K₂O",
    "P4": "P₄",
    "Mg": "Mg",
    "Na2O2": "Na₂O₂",
    "Mn2O7": "Mn₂O₇",
    "CrO3": "CrO₃",
    "NG": "NG",
    "HE": "HE",
    "CO2": "CO₂",
    "BR2": "Br₂",
    "FUEL": "燃气",
    "SO2": "SO₂",
    "H2S": "H₂S",
    "CO": "CO",
}

FORMULA_LABELS: dict[str, str] = {
    **HAZARD_LABELS,
    "MnO2": "MnO₂",
    "HCl": "HCl",
}

SPECIAL_EAT_GROUPS = {
    "C6H5",
    "CATALYST",
    "BUFFER",
    "HOT",
    "COOH",
    "SO3H",
    "NO2",
    "CN",
    "C2H3",
    "IPR",
    "TBU",
    "PO3H2",
    "PEROX",
    "AZIDO",
}

PRETTY_GROUP_LABELS: dict[str, str] = {
    "CH3": "CH₃",
    "C2H5": "C₂H₅",
    "C3H7": "C₃H₇",
    "NH2": "NH₂",
    "SO3H": "SO₃H",
    "NO2": "NO₂",
    "C2H3": "C₂H₃",
    "PO3H2": "PO₃H₂",
    "N2": "N₂",
}


def label_color(rgb: RGB) -> RGB:
    """按背景亮度选深色或浅色文字，保证标签可读。"""
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return (16, 22, 30) if lum >= 140 else (246, 250, 255)


def hex_points(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    return [
        (
            cx + radius * math.cos(math.pi / 6 + k * math.pi / 3),
            cy + radius * math.sin(math.pi / 6 + k * math.pi / 3),
        )
        for k in range(6)
    ]


def _fit_font_text(
    text: str, size: int, max_w: int, min_size: int = 11, bold: bool = False
) -> tuple[str, int]:
    """在 [min_size, size] 内选最大可容纳字号；仍超宽则截断加省略号。"""
    s = size
    while s > min_size and ui.text_width(text, s, bold) > max_w:
        s -= 1
    if ui.text_width(text, s, bold) <= max_w:
        return text, s
    trimmed = text
    while trimmed and ui.text_width(trimmed + "…", s, bold) > max_w:
        trimmed = trimmed[:-1]
    return trimmed + "…", s


def _wrap_lines(
    text: str, size: int, max_w: int, bold: bool = False, max_lines: int = 2
) -> list[str]:
    """按像素宽度折行：ASCII 文本优先按空格断词，超出 max_lines 时末行加省略号。"""
    word_wrap = text.isascii()
    lines: list[str] = []
    current = ""
    index = 0
    n = len(text)
    truncated = False
    while index < n:
        ch = text[index]
        candidate = current + ch
        if current and ui.text_width(candidate, size, bold) > max_w:
            if len(lines) >= max_lines - 1:
                truncated = True
                break
            cut = current.rfind(" ") if word_wrap else -1
            if cut > 0:
                lines.append(current[:cut].rstrip())
                current = current[cut + 1 :] + ch
            else:
                lines.append(current)
                current = ch
        else:
            current = candidate
        index += 1
    if not truncated:
        if current:
            lines.append(current)
        return lines
    remaining = current + text[index:]
    while remaining and ui.text_width(remaining + "…", size, bold) > max_w:
        remaining = remaining[:-1]
    lines.append(remaining + "…")
    return lines


class GameScene(Scene):
    def __init__(self, app: Any) -> None:
        super().__init__(app)
        display = app.settings["display"]
        self.settings = app.settings
        self.width = int(display["width"])
        self.height = int(display["height"])
        self.cell = int(display["cell"])
        self.cols = int(display["cols"])
        self.rows = int(display["rows"])
        # 第六轮：世界可以大于可视窗口，可视窗口外的内容由跟随镜头平移显示
        self.view_cols = min(self.cols, int(display.get("view_cols") or self.cols))
        self.view_rows = min(self.rows, int(display.get("view_rows") or self.rows))
        self.hud_h = int(display["hud_height"])
        self.field_x = int(display["field_x"])
        self.field_y = int(display["field_y"])
        self.field_w = self.cols * self.cell
        self.field_h = self.rows * self.cell
        self.view_w = self.view_cols * self.cell
        self.view_h = self.view_rows * self.cell
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.cam_dead_x = max(0.0, self.view_w / 2.0 - CAM_DEAD_CELLS_X * self.cell)
        self.cam_dead_y = max(0.0, self.view_h / 2.0 - CAM_DEAD_CELLS_Y * self.cell)
        self.is_web = sys.platform == "emscripten"
        self.pad = 12
        # 网页版（wasm）下 SRCALPHA 逐像素 alpha 贴图极慢：场地改用不透明画布，
        # 每帧先用屏幕上的背景像素填充裁剪区，再按不透明贴图贴回屏幕（快约 50 倍）
        self._opaque_field = self.is_web
        field_size = (self.field_w + 2 * self.pad, self.field_h + 2 * self.pad)
        if self._opaque_field:
            self.field_surface = pygame.Surface(field_size)
        else:
            self.field_surface = pygame.Surface(field_size, pygame.SRCALPHA)
        self._bg_surface: pygame.Surface | None = None
        self._field_bg_rect: pygame.Rect | None = None
        self._cull_rect = pygame.Rect(0, 0, 1, 1)
        self.touch_joy_rect, self.touch_pause_rect = self._build_touch_layout()
        self._joy_knob: tuple[int, int] | None = None
        self._joy_finger: int | None = None
        self._joy_mouse = False
        self._joy_dir: tuple[int, int] | None = None
        self._swipe_origin: tuple[int, int] | None = None
        self._swipe_finger: int | None = None
        self._swipe_mouse = False
        self._swipe_last_dir: tuple[int, int] | None = None

        self.model: GameModel | None = None
        self.paused = False
        self.floats: list[dict[str, Any]] = []
        self.shake = 0.0
        self.fx_time = 0.0
        self.flash = 0.0
        self.flash_total = 0.0
        self.result_delay = 0.65
        self.win_delay = 0.9
        self._finish_timer = 0.0
        self._mouse_active = 0.0
        self.mode = "goal"
        self.difficulty = "normal"
        self.control_mode = "arrows"
        self.custom = sanitize_custom(None)
        self._milestone_timer = 0.0
        self._milestone_text = ""
        self._badge_queue: list[str] = []
        self._badge_current: str | None = None
        self._badge_timer = 0.0
        self._cert_queue: list[int] = []
        self._cert_current: int | None = None
        self._cert_timer = 0.0
        self.quiz_option_rects: list[pygame.Rect] = []
        # 门墙光圈的静态层缓存：手机端每帧重建一整张 SRCALPHA 太贵
        self._halo_cache: dict[tuple[Any, ...], pygame.Surface] = {}
        self.quiz_skip_rect: pygame.Rect | None = None
        self._history_event: dict[str, Any] | None = None
        self._history_timer = 0.0
        self._history_total = 0.0
        self._toast_text = ""
        self._toast_timer = 0.0
        self._toast_queue: list[str] = []
        self._hazard_tip_kind: str | None = None
        self._hazard_tip_timer = 0.0
        self._episode_tip_env: str | None = None
        self._episode_tip_timer = 0.0
        self._episode_tip_total = EPISODE_TIP_SECONDS
        self.environment = "classic"
        self.online_role: str | None = None
        self.online_client: Any = None
        self.online_room = ""
        self._online_snap_acc = 0.0
        self._online_snap_interval = 1.0 / ONLINE_DEFAULT_HZ
        self._online_seq = 0
        self._online_pending_events: list[dict[str, Any]] = []
        self._online_prev_own: list[tuple[int, int]] = []
        self._online_prev_rival: list[tuple[int, int]] = []
        self._online_snap_age = 0.0
        self._online_over_sent = False
        self._online_settled = False

        cx = self.width // 2
        self.pause_buttons = [
            ui.Button(
                (cx - 170, 248, 340, 46),
                text_key="pause.resume",
                action=self._resume,
                primary=True,
                size=21,
            ),
            ui.Button(
                (cx - 170, 302, 340, 44),
                text_key="pause.restart",
                action=self._restart,
                size=20,
            ),
            ui.Button(
                (cx - 170, 352, 340, 44),
                text_key="pause.end",
                action=self._settle_now,
                size=20,
            ),
            ui.Button(
                (cx - 170, 402, 340, 42),
                text_key="pause.menu",
                action=self._back_to_menu,
                size=18,
            ),
        ]
        self.pause_toolbar_rect = pygame.Rect(cx - 192, 508, 384, 36)
        self.pause_toolbar: list[ui.Button] = []
        self.pause_volume_rect = pygame.Rect(0, 0, 60, 30)
        self._build_pause_toolbar()
        self.upgrade_buttons: list[ui.Button] = []
        self._build_upgrade_buttons()
        self.online_pause_buttons = [
            ui.Button(
                (cx - 170, 268, 340, 46),
                text_key="pause.resume",
                action=self._resume,
                primary=True,
                size=21,
            ),
            ui.Button(
                (cx - 170, 324, 340, 44),
                text_key="online.forfeit",
                action=self._online_forfeit,
                size=20,
            ),
            ui.Button(
                (cx - 170, 376, 340, 42),
                text_key="online.leave_lobby",
                action=self._online_leave,
                size=18,
            ),
        ]

    def _build_pause_toolbar(self) -> None:
        """暂停面板底部音频工具条：音效 / 音乐开关与音乐音量 − 百分比 ＋。"""
        bar = self.pause_toolbar_rect
        y = bar.y + (bar.h - 30) // 2
        x = bar.x + 10
        sound = ui.Button(
            (x, y, 88, 30),
            text_key="menu.sound_on",
            action=self._toggle_sound,
            size=14,
            radius=15,
        )
        x += 88 + 6
        music = ui.Button(
            (x, y, 88, 30),
            text_key="menu.music_on",
            action=self._toggle_music,
            size=14,
            radius=15,
        )
        x += 88 + 8
        minus = ui.Button(
            (x, y, 28, 30),
            text="−",
            action=self._volume_down,
            size=16,
            radius=15,
            fast_tile=False,
        )
        x += 28 + 29
        self.pause_volume_rect = pygame.Rect(x, y, 60, 30)
        x += 60 + 29
        plus = ui.Button(
            (x, y, 28, 30),
            text="＋",
            action=self._volume_up,
            size=16,
            radius=15,
            fast_tile=False,
        )
        self.pause_toolbar = [sound, music, minus, plus]

    def _build_upgrade_buttons(self) -> None:
        """升级三选一弹窗的三张卡片（固定位置，内容按模型状态动态绘制）。"""
        cx = self.width // 2
        card_w, card_h, gap = 296, 216, 18
        x0 = cx - (card_w * 3 + gap * 2) // 2
        y0 = 292
        self.upgrade_buttons = []
        for index, choice in enumerate(UPGRADE_ORDER):
            rect = pygame.Rect(x0 + index * (card_w + gap), y0, card_w, card_h)
            self.upgrade_buttons.append(
                ui.Button(
                    rect,
                    text_key=None,
                    action=lambda c=choice: self._pick_upgrade(c),
                    size=1,
                    radius=18,
                )
            )

    def _toggle_sound(self) -> None:
        self.app.toggle_mute()

    def _toggle_music(self) -> None:
        self.app.toggle_music()

    def _volume_down(self) -> None:
        self.app.change_music_volume(-0.1)

    def _volume_up(self) -> None:
        self.app.change_music_volume(0.1)

    # ------------------------------------------------------------------ 进入 / 动作

    def on_enter(self, **kwargs: Any) -> None:
        settings = self.app.settings
        profile = self.app.profile
        initial_length = kwargs.get("initial_length")
        injected_group = kwargs.get("injected_group")
        if initial_length is None:
            initial_length = profile.get(
                "initial_length", settings["gameplay"]["initial_length"]
            )
        if injected_group is None:
            injected_group = profile.get("injected_group", "none")
        if kwargs.get("result_delay") is not None:
            self.result_delay = float(kwargs["result_delay"])
        mode = kwargs.get("mode") or profile.get("mode", "goal")
        self.mode = mode if mode in GameModel.MODES else "goal"
        difficulty = kwargs.get("difficulty") or profile.get("difficulty", "normal")
        self.difficulty = difficulty if difficulty in DIFFICULTY_CHOICES else "normal"
        control_mode = kwargs.get("control_mode") or profile.get(
            "control_mode", "arrows"
        )
        self.control_mode = control_mode if control_mode in CONTROL_MODES else "arrows"
        if self.is_web and self.control_mode == "mouse":
            self.control_mode = "arrows"
        environment = kwargs.get("environment") or profile.get("environment")
        self.environment = get_environment(environment).id
        custom = kwargs.get("custom")
        if custom is None:
            custom = profile.get("custom")
        self.custom = sanitize_custom(custom)
        self._enter_online_state(kwargs)
        self.model = GameModel(
            settings,
            initial_length=int(initial_length),
            injected_group=str(injected_group),
            mode=self.mode,
            difficulty=self.difficulty,
            custom=self.custom if self.difficulty == "custom" else None,
            achievement_state=self.app.achievement_state,
            environment=self.environment,
            online_role=self.online_role,
        )
        self.paused = False
        self.floats = []
        self.cam_x = 0.0
        self.cam_y = 0.0
        self._center_camera(self.model)
        self.shake = 0.0
        self.flash = 0.0
        self.flash_total = 0.0
        self._finish_timer = 0.0
        self._mouse_active = 0.0
        self._reset_swipe()
        self._milestone_timer = 0.0
        self._milestone_text = ""
        self._badge_queue = []
        self._badge_current = None
        self._badge_timer = 0.0
        self._cert_queue = []
        self._cert_current = None
        self._cert_timer = 0.0
        self.quiz_option_rects = []
        self.quiz_skip_rect = None
        self._history_event = None
        self._history_timer = 0.0
        self._history_total = 0.0
        self._toast_text = ""
        self._toast_timer = 0.0
        self._toast_queue = []
        self._hazard_tip_kind = None
        self._hazard_tip_timer = 0.0
        self._episode_tip_env = None
        self._episode_tip_timer = 0.0
        self.app.bg_temp = self.model.temp
        self.app.bg_sat = 0.0
        for button in [
            *self.pause_buttons,
            *self.pause_toolbar,
            *self.upgrade_buttons,
            *self.online_pause_buttons,
        ]:
            button.hovered = False

    def _enter_online_state(self, kwargs: dict[str, Any]) -> None:
        """进入场景时解析联机参数；单机对局清空上一次联机残留。"""
        role = kwargs.get("online_role") if self.mode == "online" else None
        self.online_role = role if role in ONLINE_ROLES else None
        self.online_client = kwargs.get("online_session") if self.online_role else None
        self.online_room = str(kwargs.get("room", "") or "") if self.online_role else ""
        if self.online_role is not None:
            self.difficulty = "normal"
            self.control_mode = "arrows"
        online_cfg = self.settings.get("online")
        online_cfg = online_cfg if isinstance(online_cfg, dict) else {}
        try:
            hz = float(online_cfg.get("snapshot_hz", ONLINE_DEFAULT_HZ))
        except (TypeError, ValueError):
            hz = ONLINE_DEFAULT_HZ
        hz = max(1.0, min(60.0, hz if hz > 0.0 else ONLINE_DEFAULT_HZ))
        self._online_snap_interval = 1.0 / hz
        self._online_snap_acc = 0.0
        self._online_seq = 0
        self._online_pending_events = []
        self._online_prev_own = []
        self._online_prev_rival = []
        self._online_snap_age = 0.0
        self._online_over_sent = False
        self._online_settled = False

    def _resume(self) -> None:
        self.paused = False
        self.app.audio.play("pause")

    def _restart(self) -> None:
        self.app.audio.play("click")
        self.app.start_game(
            mode=self.mode,
            control_mode=self.control_mode,
            difficulty=self.difficulty,
            custom=dict(self.custom),
        )

    def _settle_now(self) -> None:
        self.app.audio.play("click")
        if self.model is not None:
            self.app.settle_game(self.model, save=True)

    def _back_to_menu(self) -> None:
        self.app.audio.play("click")
        self.app.switch("menu")

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self._mouse_active = 0.0
        self._reset_swipe()
        self.app.audio.play("pause")

    # ------------------------------------------------------------------ 触屏控制

    def _build_touch_layout(
        self,
    ) -> tuple[pygame.Rect, pygame.Rect]:
        """手机摇杆底座（场地左下）与暂停键（场地右上）的矩形。"""
        # 摇杆跟着场地高度走：小屏也是"正常手游"的大小，而不是一个小圆圈
        r = max(TOUCH_JOY_RADIUS, int(round(self.view_h * TOUCH_JOY_RADIUS_RATIO)))
        r = min(r, max(TOUCH_JOY_RADIUS, self.view_h // 3))
        self.joy_radius = r
        self.joy_knob = max(TOUCH_JOY_KNOB, int(round(r * TOUCH_JOY_KNOB_RATIO)))
        cx = self.field_x + 16 + r
        cy = self.field_y + self.view_h - 16 - r
        joy = pygame.Rect(cx - r, cy - r, r * 2, r * 2)
        pause = pygame.Rect(
            self.field_x + self.view_w - 16 - 50, self.field_y + 14, 50, 50
        )
        return joy, pause

    def _reset_swipe(self) -> None:
        self._swipe_origin = None
        self._swipe_finger = None
        self._swipe_mouse = False
        self._swipe_last_dir = None

    def _reset_joystick(self) -> None:
        self._joy_knob = None
        self._joy_finger = None
        self._joy_mouse = False
        self._joy_dir = None

    def _touch_playable(self, model: GameModel) -> bool:
        return (
            model.state == "running"
            and not self._quiz_pending()
            and not self._history_pending()
            and not self._upgrade_pending()
        )

    def _queue_direction(self, dx: int, dy: int) -> None:
        """触屏转向：单机本地入队，联机走房主/加入者同一套通道。"""
        if self.mode == "online":
            self._online_queue_direction(dx, dy)
        elif self.model is not None:
            self.model.queue_direction(dx, dy)

    def _update_swipe(self, px: int, py: int) -> None:
        """滑动转向：越过主轴阈值后发一次方向并重置原点，可继续滑出下一转向。"""
        origin = self._swipe_origin
        if origin is None:
            return
        dx = px - origin[0]
        dy = py - origin[1]
        if max(abs(dx), abs(dy)) < TOUCH_SWIPE_THRESHOLD:
            return
        if abs(dx) >= abs(dy):
            direction = (1 if dx > 0 else -1, 0)
        else:
            direction = (0, 1 if dy > 0 else -1)
        self._swipe_origin = (px, py)
        if direction == self._swipe_last_dir:
            return
        self._swipe_last_dir = direction
        self._queue_direction(*direction)

    def _update_joystick(self, px: int, py: int) -> None:
        """摇杆：摇柄离开死区就立刻转向；同一方向只在变化时入队一次。"""
        base = self.touch_joy_rect
        cx, cy = base.center
        dx = px - cx
        dy = py - cy
        limit = getattr(self, "joy_radius", TOUCH_JOY_RADIUS)
        dist = math.hypot(dx, dy)
        if dist > limit:
            scale = limit / dist
            dx, dy = int(dx * scale), int(dy * scale)
        self._joy_knob = (cx + dx, cy + dy)
        if dist < limit * TOUCH_JOY_DEADZONE:
            self._joy_dir = None
            return
        if abs(dx) >= abs(dy):
            direction = (1 if dx > 0 else -1, 0)
        else:
            direction = (0, 1 if dy > 0 else -1)
        if direction == self._joy_dir:
            return
        self._joy_dir = direction
        self._queue_direction(*direction)

    def _touch_down_at(
        self,
        px: int,
        py: int,
        finger_id: int | None,
        use_buttons: bool = True,
    ) -> bool:
        field_rect = pygame.Rect(self.field_x, self.field_y, self.view_w, self.view_h)
        if not field_rect.collidepoint(px, py):
            return False
        if use_buttons:
            if self.touch_joy_rect.inflate(
                TOUCH_HIT_INFLATE * 2, TOUCH_HIT_INFLATE * 2
            ).collidepoint(px, py):
                self._reset_swipe()
                self._joy_finger = finger_id
                self._joy_mouse = finger_id is None
                self._joy_dir = None
                self._update_joystick(px, py)
                return True
            if self.touch_pause_rect.inflate(
                TOUCH_HIT_INFLATE, TOUCH_HIT_INFLATE
            ).collidepoint(px, py):
                self._toggle_pause()
                return True
        self._swipe_origin = (px, py)
        self._swipe_finger = finger_id
        self._swipe_mouse = finger_id is None
        self._swipe_last_dir = None
        return True

    def _handle_touch_controls(
        self, event: pygame.event.Event, model: GameModel
    ) -> bool:
        """触屏与网页鼠标：摇杆转向（滑动亦可）、点按暂停键。"""
        etype = event.type
        if etype == pygame.FINGERDOWN:
            px = int(event.x * self.width)
            py = int(event.y * self.height)
            self._touch_down_at(
                px, py, getattr(event, "finger_id", 0), use_buttons=self.is_web
            )
            return True
        if etype == pygame.FINGERMOTION:
            if (
                self._joy_finger is not None
                and getattr(event, "finger_id", 0) == self._joy_finger
            ):
                self._update_joystick(
                    int(event.x * self.width), int(event.y * self.height)
                )
                return True
            if (
                self._swipe_finger is not None
                and getattr(event, "finger_id", 0) == self._swipe_finger
            ):
                self._update_swipe(
                    int(event.x * self.width), int(event.y * self.height)
                )
            return True
        if etype == pygame.FINGERUP:
            if (
                self._joy_finger is not None
                and getattr(event, "finger_id", 0) == self._joy_finger
            ):
                self._reset_joystick()
                return True
            if (
                self._swipe_finger is not None
                and getattr(event, "finger_id", 0) == self._swipe_finger
            ):
                self._swipe_origin = None
                self._swipe_finger = None
            return True
        if not self.is_web:
            return False
        if etype == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self._touch_down_at(int(event.pos[0]), int(event.pos[1]), None)
        if etype == pygame.MOUSEMOTION:
            if self._joy_mouse:
                self._update_joystick(int(event.pos[0]), int(event.pos[1]))
                return True
            if self._swipe_mouse:
                self._update_swipe(int(event.pos[0]), int(event.pos[1]))
                return True
            return False
        if etype == pygame.MOUSEBUTTONUP and event.button == 1:
            if self._joy_mouse:
                self._reset_joystick()
                return True
            if self._swipe_mouse:
                self._swipe_mouse = False
                self._swipe_origin = None
                return True
        return False

    def _render_touch_controls(self, surface: pygame.Surface) -> None:
        """网页/手机对局中的半透明摇杆与暂停键。"""
        base = self.touch_joy_rect
        cx, cy = base.center
        r = getattr(self, "joy_radius", TOUCH_JOY_RADIUS)
        knob_r = getattr(self, "joy_knob", TOUCH_JOY_KNOB)
        # 底座：外圈 + 内圈，摇杆未按下时摇柄居中
        ui.draw_panel(
            surface,
            base,
            fill=(10, 18, 34),
            border=(150, 200, 244),
            radius=r,
            alpha=104,
            border_width=2,
        )
        pygame.draw.circle(surface, (78, 120, 166), (cx, cy), int(r * 0.62), 1)
        knob = self._joy_knob or (cx, cy)
        # 摇柄画成半透明柔光，压在地面上也不挡视线
        pad = 4
        layer = pygame.Surface(
            (knob_r * 2 + pad * 2, knob_r * 2 + pad * 2), pygame.SRCALPHA
        )
        pygame.draw.circle(
            layer, (226, 240, 255, 168), (knob_r + pad, knob_r + pad), knob_r
        )
        pygame.draw.circle(
            layer, (150, 200, 240, 220), (knob_r + pad, knob_r + pad), knob_r, 2
        )
        surface.blit(layer, (knob[0] - knob_r - pad, knob[1] - knob_r - pad))
        rect = self.touch_pause_rect
        ui.draw_panel(
            surface,
            rect,
            fill=(10, 18, 34),
            border=(150, 200, 244),
            radius=25,
            alpha=118,
            border_width=2,
        )
        cx, cy = rect.center
        bar_w, bar_h, gap = 7, 20, 3
        for offset in (-gap - bar_w, gap):
            pygame.draw.rect(
                surface,
                (226, 240, 255),
                pygame.Rect(cx + offset, cy - bar_h // 2, bar_w, bar_h),
                border_radius=2,
            )

    # ------------------------------------------------------------------ 联机对战

    def _online_queue_direction(self, dx: int, dy: int) -> None:
        """联机转向：房主本地入队，加入者发给房主执行。"""
        if self.online_role == "host":
            if self.model is not None:
                self.model.queue_direction(dx, dy)
        elif self.online_role == "guest" and self.online_client is not None:
            self.online_client.send_to_peer(
                {"type": "input", "dir": [int(dx), int(dy)]}
            )

    def _handle_event_online(self, event: pygame.event.Event, model: GameModel) -> None:
        if not self.paused and self._quiz_pending():
            # 联机复活考核期间冻结推进：只响应选项与跳过。
            # 房主本地判定，加入者把答案发给房主，结果随快照回来。
            self._handle_quiz_event(event, model)
            return
        if not self.paused and self._handle_touch_controls(event, model):
            return
        if event.type == pygame.KEYDOWN:
            if self.paused:
                if event.key in KEY_PAUSE:
                    self._toggle_pause()
                return
            direction = KEY_DIRECTION_SCHEMES.get(
                self.control_mode, KEY_DIRECTIONS_ARROWS
            ).get(event.key) or KEY_DIRECTIONS_WASD.get(event.key)
            if direction is not None:
                self._online_queue_direction(*direction)
            elif event.key in KEY_PAUSE:
                self._toggle_pause()
            return
        if event.type == pygame.MOUSEMOTION:
            if self.paused:
                for button in self.online_pause_buttons:
                    button.handle_event(event)
            elif self.control_mode == "mouse" and event.rel != (0, 0):
                self._mouse_active = 1.0
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.paused:
            for button in self.online_pause_buttons:
                if button.handle_event(event):
                    return

    def _poll_online_continuous(self, model: GameModel) -> None:
        """联机时鼠标/手柄的连续转向输入（与单机同一套判定）。"""
        if self.control_mode == "mouse" and self._mouse_active > 0.0:
            mx, my = pygame.mouse.get_pos()
            head_px, head_py = self.screen_pos(model.head.x, model.head.y)
            dx = mx - head_px
            dy = my - head_py
            if abs(dx) > 16 or abs(dy) > 16:
                if abs(dx) >= abs(dy):
                    self._online_queue_direction(1 if dx > 0 else -1, 0)
                else:
                    self._online_queue_direction(0, 1 if dy > 0 else -1)
        try:
            if pygame.joystick.get_init() and pygame.joystick.get_count() > 0:
                joy = pygame.joystick.Joystick(0)
                ax, ay = joy.get_axis(0), joy.get_axis(1)
                if abs(ax) > 0.5 or abs(ay) > 0.5:
                    if abs(ax) >= abs(ay):
                        self._online_queue_direction(1 if ax > 0 else -1, 0)
                    else:
                        self._online_queue_direction(0, 1 if ay > 0 else -1)
        except pygame.error:
            pass

    def _online_forfeit(self) -> None:
        """暂停面板「认输并结算」：房主本地认输，加入者通知房主。"""
        model = self.model
        if model is None or self.online_role is None or model.state != "running":
            return
        self.app.audio.play("click")
        self.paused = False
        if self.online_role == "host":
            model.online_forfeit()
            return
        if self.online_client is not None:
            self.online_client.send_to_peer({"type": "forfeit"})
        model.state = "game_over"
        model.online_winner = "host"
        model.online_reason = "forfeit"
        model.game_over_reason = "forfeit"
        model.won = False
        model.online_dead = {"guest"}
        if model.rival is not None:
            model.rival.alive = True
        self.app.audio.play("lose")
        self.shake = max(self.shake, 0.4)
        self._finish_timer = self.result_delay

    def _online_leave(self) -> None:
        """暂停面板「认输并返回大厅」：先告知对方再离开房间，不进结算页。"""
        model = self.model
        if model is None:
            return
        self.app.audio.play("click")
        self.paused = False
        if self._online_settled:
            self.app.switch("online")
            return
        client = self.online_client
        if model.state == "running":
            if self.online_role == "host":
                model.online_forfeit()
                events = model.pop_events()
                self._online_pending_events = [
                    ev for ev in events if str(ev.get("kind", "")).startswith("online_")
                ]
                self._flush_online_snapshot(model)
            elif client is not None:
                client.send_to_peer({"type": "forfeit"})
        self._online_settled = True
        if client is not None:
            client.leave()
        self.app.switch("online")

    def _online_connection_lost(self) -> None:
        """对端离开或连接断开：直接判负/判胜并结算（不写单机记录）。"""
        model = self.model
        if model is None or self.online_role is None or self._online_settled:
            return
        if self.online_role == "host":
            if model.state == "running":
                model.online_forfeit_guest()
                model.pop_events()
                self._finish_online(model)
            elif model.state == "game_over":
                self._finish_online(model)
            return
        if model.state == "game_over":
            self._finish_online(model)
            return
        self._online_settled = True
        if self.online_client is not None:
            self.online_client.leave()
        self.app.settle_online_game(
            model, winner="host", reason="forfeit", room=self.online_room
        )

    def _finish_online(self, model: GameModel) -> None:
        """联机结算入口：只结算一次。"""
        if self._online_settled:
            return
        self._online_settled = True
        if self.online_client is not None:
            self.online_client.leave()
        self.app.settle_online_game(model, room=self.online_room)

    def _flush_online_snapshot(self, model: GameModel) -> None:
        """房主广播一帧快照（含自上次以来发生的联机事件）。"""
        self._online_snap_acc = 0.0
        events = self._online_pending_events[:ONLINE_MAX_EVENTS]
        self._online_pending_events = []
        if self.online_client is None:
            return
        self._online_seq += 1
        self.online_client.send_to_peer(
            {
                "type": "snap",
                "seq": self._online_seq,
                "s": model.snapshot(),
                "ev": events,
            }
        )

    def _dispatch_online_events(self, events: list[dict[str, Any]]) -> None:
        if not events:
            return
        self._handle_events(events)
        online_events = [
            ev
            for ev in events
            if str(ev.get("kind", "")).startswith(("online_", "revive_"))
        ]
        if online_events:
            self._online_pending_events.extend(online_events)
            if len(self._online_pending_events) > ONLINE_MAX_EVENTS:
                self._online_pending_events = self._online_pending_events[
                    -ONLINE_MAX_EVENTS:
                ]

    def _handle_online_net(self, event: dict[str, Any]) -> None:
        model = self.model
        if model is None or self.online_role is None or self._online_settled:
            return
        etype = event.get("type")
        if etype == "peer":
            data = event.get("data")
            if isinstance(data, dict):
                self._handle_online_peer(model, data)
        elif etype in ("peer_left", "disconnected"):
            self._online_connection_lost()

    def _handle_online_peer(self, model: GameModel, data: dict[str, Any]) -> None:
        mtype = data.get("type")
        if mtype == "snap":
            if self.online_role == "guest":
                self._online_apply_snap(model, data)
        elif mtype == "input":
            if self.online_role == "host":
                direction = data.get("dir")
                if isinstance(direction, (list, tuple)) and len(direction) >= 2:
                    try:
                        model.queue_rival_direction(
                            int(direction[0]), int(direction[1])
                        )
                    except (TypeError, ValueError):
                        pass
        elif mtype == "forfeit":
            if self.online_role == "host" and model.state == "running":
                model.online_forfeit_guest()
        elif mtype == "answer":
            if self.online_role == "host" and model.quiz_mode == "revive":
                raw = data.get("idx")
                if not isinstance(raw, bool):
                    try:
                        idx = int(raw)
                    except (TypeError, ValueError):
                        idx = -1
                    if 0 <= idx <= 2 and model.answer_quiz(idx):
                        self._dispatch_online_events(model.pop_events())
                        self._flush_online_snapshot(model)
        elif mtype == "skip":
            if self.online_role == "host" and model.quiz_mode == "revive":
                if model.skip_quiz("skip"):
                    self._dispatch_online_events(model.pop_events())
                    self._flush_online_snapshot(model)

    def _online_apply_snap(self, model: GameModel, data: dict[str, Any]) -> None:
        """加入者应用房主快照：先记录旧网格用于平滑插值，再套用快照。"""
        snap = data.get("s")
        if not isinstance(snap, dict):
            return
        seq = data.get("seq")
        if isinstance(seq, int):
            if seq <= self._online_seq and self._online_seq > 0:
                return
            self._online_seq = seq
        self._online_prev_own = [(s.x, s.y) for s in model.segments]
        self._online_prev_rival = (
            [(s.x, s.y) for s in model.rival.segments]
            if model.rival is not None
            else []
        )
        model.apply_snapshot(snap)
        self._online_snap_age = 0.0
        raw_events = data.get("ev")
        if isinstance(raw_events, list):
            host_events = [
                ev
                for ev in raw_events
                if isinstance(ev, dict)
                and str(ev.get("kind", "")).startswith(("online_", "revive_"))
            ]
            if host_events:
                self._handle_events(host_events)
        local_events = model.pop_events()
        if local_events:
            self._handle_events(local_events)

    def _upgrade_pending(self) -> bool:
        model = self.model
        return (
            model is not None
            and model.state == "running"
            and not self.paused
            and bool(model.pending_upgrades)
        )

    def _quiz_pending(self) -> bool:
        model = self.model
        return (
            model is not None
            and model.state == "running"
            and model.quiz_mode is not None
        )

    def _handle_quiz_event(self, event: pygame.event.Event, model: GameModel) -> None:
        """答题弹窗的事件处理（单机与联机共用：数字键或点击选项，S 跳过）。"""
        if event.type == pygame.KEYDOWN:
            pick = {
                pygame.K_1: 0,
                pygame.K_KP1: 0,
                pygame.K_2: 1,
                pygame.K_KP2: 1,
                pygame.K_3: 2,
                pygame.K_KP3: 2,
            }.get(event.key)
            if pick is not None:
                self._pick_quiz(pick)
            elif event.key == pygame.K_s:
                self._skip_quiz("skip")
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            skip_rect = self.quiz_skip_rect
            if skip_rect is not None and skip_rect.collidepoint(event.pos):
                self._skip_quiz("skip")
                return
            for index, rect in enumerate(self.quiz_option_rects):
                if rect.collidepoint(event.pos):
                    self._pick_quiz(index)
                    return

    def _pick_quiz(self, option_idx: int) -> None:
        model = self.model
        if model is None or not self._quiz_pending():
            return
        if self.mode == "online" and self.online_role == "guest":
            # 加入者不本地判定：把答案发给房主，结果随快照回来
            if self.online_client is not None:
                self.online_client.send_to_peer(
                    {"type": "answer", "idx": int(option_idx)}
                )
            return
        if model.answer_quiz(option_idx):
            events = model.pop_events()
            if self.mode == "online":
                self._dispatch_online_events(events)
                self._flush_online_snapshot(model)
            else:
                self._handle_events(events)

    def _skip_quiz(self, reason: str = "skip") -> None:
        model = self.model
        if model is None or not self._quiz_pending():
            return
        if self.mode == "online" and self.online_role == "guest":
            if self.online_client is not None:
                self.online_client.send_to_peer({"type": "skip"})
            return
        if model.skip_quiz(reason):
            events = model.pop_events()
            if self.mode == "online":
                self._dispatch_online_events(events)
                self._flush_online_snapshot(model)
            else:
                self._handle_events(events)

    def _history_pending(self) -> bool:
        return self._history_event is not None and self._history_timer > 0.0

    def _close_history_banner(self) -> None:
        self._history_event = None
        self._history_timer = 0.0
        self._history_total = 0.0

    def _show_toast(self, text: str, seconds: float = 3.6) -> None:
        if not text:
            return
        if self._toast_timer > 0.0 and self._toast_text:
            if text != self._toast_text and text not in self._toast_queue:
                self._toast_queue.append(text)
            return
        self._toast_text = text
        self._toast_timer = seconds

    def _update_toast(self, dt: float) -> None:
        if self._toast_timer > 0.0:
            self._toast_timer = max(0.0, self._toast_timer - dt)
            if self._toast_timer <= 0.0 and self._toast_queue:
                self._toast_text = self._toast_queue.pop(0)
                self._toast_timer = 3.6
        if self._hazard_tip_timer > 0.0:
            self._hazard_tip_timer = max(0.0, self._hazard_tip_timer - dt)
            if self._hazard_tip_timer <= 0.0:
                self._hazard_tip_kind = None

    def _sync_chemists_quietly(self) -> None:
        sync = getattr(self.app, "sync_chemists", None)
        if callable(sync):
            try:
                self._announce_chemists(sync() or [])
            except Exception:
                pass

    def _record_quiz_correct(self, qid: Any) -> None:
        if not qid:
            return
        record = getattr(self.app, "record_quiz_correct", None)
        if callable(record):
            try:
                self._announce_chemists(record(str(qid)) or [])
            except Exception:
                pass

    def _announce_chemists(self, ids: Any) -> None:
        if not ids:
            return
        lang = self.app.tr.lang
        for cid in ids:
            chemist = science.CHEMIST_BY_ID.get(str(cid))
            if chemist is None:
                continue
            name = chemist.zh if lang == "zh" else chemist.en
            self._show_toast(self.app.tr.t("ev.chemist_unlocked", name=name))
            self.app.audio.play("catalyst")

    def _pick_upgrade(self, choice: str) -> None:
        model = self.model
        if model is None or not self._upgrade_pending():
            return
        if model.apply_upgrade(choice):
            self._handle_events(model.pop_events())

    def _push_badge(self, achievement_id: str) -> None:
        if not achievement_id:
            return
        if achievement_id == self._badge_current or achievement_id in self._badge_queue:
            return
        if self._badge_current is None:
            self._badge_current = achievement_id
            self._badge_timer = 0.0
        else:
            self._badge_queue.append(achievement_id)

    def _update_badge_popup(self, dt: float) -> None:
        if self._badge_current is None:
            return
        self._badge_timer += dt
        total = BADGE_SLIDE_IN + BADGE_HOLD + BADGE_SLIDE_OUT
        if self._badge_timer >= total:
            if self._badge_queue:
                self._badge_current = self._badge_queue.pop(0)
                self._badge_timer = 0.0
            else:
                self._badge_current = None
                self._badge_timer = 0.0

    def _push_cert(self, rank_no: int) -> None:
        if rank_no <= 0:
            return
        if rank_no == self._cert_current or rank_no in self._cert_queue:
            return
        if self._cert_current is None:
            self._cert_current = rank_no
            self._cert_timer = 0.0
        else:
            self._cert_queue.append(rank_no)

    def _update_cert_popup(self, dt: float) -> None:
        if self._cert_current is None:
            return
        self._cert_timer += dt
        total = CERT_SLIDE_IN + CERT_HOLD + CERT_SLIDE_OUT
        if self._cert_timer >= total:
            if self._cert_queue:
                self._cert_current = self._cert_queue.pop(0)
                self._cert_timer = 0.0
            else:
                self._cert_current = None
                self._cert_timer = 0.0

    # ------------------------------------------------------------------ 事件

    def handle_event(self, event: pygame.event.Event) -> None:
        model = self.model
        if model is None:
            return
        if model.state == "game_over":
            return
        if self.mode == "online":
            self._handle_event_online(event, model)
            return

        if self._quiz_pending():
            # 答题弹窗期间冻结对局：只响应选项与跳过
            self._handle_quiz_event(event, model)
            return

        if self._history_pending():
            # 化学史大事件横幅：暂停全场景，Space / Enter / 点击可提前关闭
            if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_SPACE,
                pygame.K_RETURN,
                pygame.K_KP_ENTER,
            ):
                self.app.audio.play("click")
                self._close_history_banner()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.app.audio.play("click")
                self._close_history_banner()
            return

        if self._upgrade_pending():
            # 升级三选一弹窗期间冻结对局：只响应卡片选择
            if event.type == pygame.KEYDOWN:
                pick = {
                    pygame.K_1: "grow",
                    pygame.K_KP1: "grow",
                    pygame.K_2: "speed",
                    pygame.K_KP2: "speed",
                    pygame.K_3: "slow",
                    pygame.K_KP3: "slow",
                }.get(event.key)
                if pick is not None:
                    self._pick_upgrade(pick)
            elif event.type == pygame.MOUSEMOTION:
                for button in self.upgrade_buttons:
                    button.handle_event(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for button in self.upgrade_buttons:
                    if button.handle_event(event):
                        return
            return

        if not self.paused and self._handle_touch_controls(event, model):
            return

        if event.type == pygame.KEYDOWN:
            if self.paused:
                if event.key in KEY_PAUSE:
                    self._toggle_pause()
                elif event.key == pygame.K_r:
                    self._restart()
                elif event.key == pygame.K_e:
                    self._settle_now()
                return
            if model.state == "win_pending":
                # 达标横幅展示完毕后自动结算，期间不接受操控
                return
            direction = KEY_DIRECTION_SCHEMES.get(self.control_mode, {}).get(event.key)
            if direction is not None:
                model.queue_direction(*direction)
            elif event.key in KEY_PAUSE:
                self._toggle_pause()
            return

        if event.type == pygame.MOUSEMOTION:
            if self.paused:
                for button in [*self.pause_buttons, *self.pause_toolbar]:
                    button.handle_event(event)
            elif self.control_mode == "mouse" and event.rel != (0, 0):
                self._mouse_active = 1.0
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.paused:
            for button in [*self.pause_buttons, *self.pause_toolbar]:
                if button.handle_event(event):
                    return

    # ------------------------------------------------------------------ 每帧更新

    def update(self, dt: float) -> None:
        model = self.model
        if model is None:
            return
        if self.mode == "online":
            self._update_online(dt, model)
            return
        state = model.state
        if state == "game_over":
            self.fx_time += dt
            self.shake = max(0.0, self.shake - dt * 1.8)
            self.flash = max(0.0, self.flash - dt)
            self._update_floats(dt)
            self._update_toast(dt)
            self._update_episode_tip(dt)
            self._update_camera(dt, model)
            self._finish_timer -= dt
            if self._finish_timer <= 0.0:
                self.app.settle_game(model, save=True)
            return
        if self.paused:
            return
        if self._quiz_pending():
            # 答题暂停页：与 ESC 暂停一致，冻结全部场景动画，仅倒计时推进
            model.update(dt)
            self._handle_events(model.pop_events())
            return
        if self._history_pending():
            # 化学史横幅：冻结对局与全部动画，只走横幅倒计时
            self._history_timer = max(0.0, self._history_timer - dt)
            if self._history_timer <= 0.0:
                self._close_history_banner()
            return
        self.fx_time += dt
        self.shake = max(0.0, self.shake - dt * 1.8)
        self.flash = max(0.0, self.flash - dt)
        self._update_floats(dt)
        self._update_toast(dt)
        self._update_episode_tip(dt)
        if self._upgrade_pending():
            return
        if self._milestone_timer > 0.0:
            self._milestone_timer = max(0.0, self._milestone_timer - dt)
        self._update_badge_popup(dt)
        self._update_cert_popup(dt)
        if state == "win_pending":
            self._finish_timer -= dt
            if self._finish_timer <= 0.0:
                self.app.settle_game(model, save=True)
            return
        if state == "running":
            self._poll_continuous_input()
            model.update(dt)
            self._handle_events(model.pop_events())
            self._update_camera(dt, model)
            self.app.bg_temp = model.temp
            self.app.bg_sat = model.saturation_fraction

    def _update_online(self, dt: float, model: GameModel) -> None:
        """联机每帧更新：轮询网络事件；房主跑规则并广播快照，加入者由快照驱动。"""
        client = self.online_client
        if client is not None:
            for event in client.poll_events():
                self._handle_online_net(event)
                if self.model is not model:
                    return
        self.fx_time += dt
        self.shake = max(0.0, self.shake - dt * 1.8)
        self.flash = max(0.0, self.flash - dt)
        self._update_floats(dt)
        self._update_toast(dt)
        self._online_snap_age += dt
        if not self.paused and model.state == "running":
            self._poll_online_continuous(model)
        if self.online_role == "host":
            if model.state == "running":
                model.update(dt)
                self._update_camera(dt, model)
                self._dispatch_online_events(model.pop_events())
                if model.state == "running":
                    self._online_snap_acc += dt
                    if self._online_snap_acc >= self._online_snap_interval:
                        self._flush_online_snapshot(model)
                else:
                    self._flush_online_snapshot(model)
                    self._online_over_sent = True
            elif not self._online_over_sent:
                self._dispatch_online_events(model.pop_events())
                self._flush_online_snapshot(model)
                self._online_over_sent = True
            if model.state == "game_over":
                self._finish_timer -= dt
                if self._finish_timer <= 0.0:
                    self._finish_online(model)
            return
        self._update_camera(dt, model)
        if model.state == "game_over":
            self._finish_timer -= dt
            if self._finish_timer <= 0.0:
                self._finish_online(model)

    def _poll_continuous_input(self) -> None:
        model = self.model
        if model is None:
            return
        if self.control_mode == "mouse" and self._mouse_active > 0.0:
            mx, my = pygame.mouse.get_pos()
            head_px, head_py = self.screen_pos(model.head.x, model.head.y)
            dx = mx - head_px
            dy = my - head_py
            if abs(dx) > 16 or abs(dy) > 16:
                if abs(dx) >= abs(dy):
                    model.queue_direction(1 if dx > 0 else -1, 0)
                else:
                    model.queue_direction(0, 1 if dy > 0 else -1)
        try:
            if pygame.joystick.get_init() and pygame.joystick.get_count() > 0:
                joy = pygame.joystick.Joystick(0)
                ax, ay = joy.get_axis(0), joy.get_axis(1)
                if abs(ax) > 0.5 or abs(ay) > 0.5:
                    if abs(ax) >= abs(ay):
                        model.queue_direction(1 if ax > 0 else -1, 0)
                    else:
                        model.queue_direction(0, 1 if ay > 0 else -1)
        except pygame.error:
            pass

    # ------------------------------------------------------------------ 事件→音效/飘字

    def _add_float(
        self,
        text: str,
        gx: float,
        gy: float,
        color: RGB,
        size: int = 20,
        dy: float = -34.0,
    ) -> None:
        px = self.field_x + (float(gx) + 0.5) * self.cell
        py = self.field_y + (float(gy) + 0.5) * self.cell - 6.0
        # 同帧同位置的多条事件飘字（介质切换/微粒爆炸等）向上错开，避免叠成一团
        top = py
        for item in self.floats:
            if item["ttl"] <= 0.45:
                continue
            if abs(item["x"] - px) < 76.0 and abs(item["y"] - top) < 26.0:
                top = min(top, item["y"] - 26.0)
        py = max(self.field_y + 10.0, top)
        self.floats.append(
            {
                "text": text,
                "x": px,
                "y": py,
                "color": color,
                "size": size,
                "ttl": 1.2,
                "total": 1.2,
                "dy": dy,
            }
        )
        if len(self.floats) > 24:
            self.floats = self.floats[-24:]

    def _update_floats(self, dt: float) -> None:
        kept = []
        for item in self.floats:
            item["ttl"] -= dt
            item["y"] += item["dy"] * dt
            if item["ttl"] > 0.0:
                kept.append(item)
        self.floats = kept

    def _handle_events(self, events: list[dict[str, Any]]) -> None:
        model = self.model
        if model is None:
            return
        tr = self.app.tr
        audio = self.app.audio
        head = model.head
        groups = self.app.settings["groups"]
        for ev in events:
            kind = ev["kind"]
            if kind == "eat":
                group = ev["group"]
                gdef = groups.get(group, {})
                color = chem.lighten(tuple(gdef.get("color", (200, 220, 240))), 0.25)
                if int(ev.get("mult", 1)) > 1:
                    text = tr.t("ev.eat_mult", score=ev["score"], mult=ev["mult"])
                else:
                    text = tr.t("ev.eat", score=ev["score"])
                self._add_float(text, ev["x"], ev["y"], color, size=22)
                special = group in SPECIAL_EAT_GROUPS or int(gdef.get("score", 1)) >= 2
                audio.play("eat_special" if special else "eat")
            elif kind == "eat_drop":
                ion_id = str(ev.get("ion", "Na"))
                idef = chem.OPPONENT_IONS.get(ion_id, chem.OPPONENT_IONS["Na"])
                drop_col: RGB = tuple(idef["color"])  # type: ignore[assignment]
                if ev.get("volatile"):
                    drop_col = chem.lerp_color(drop_col, (255, 140, 100), 0.45)
                text = tr.t("ev.eat_drop", ion=str(idef["symbol"]), score=ev["score"])
                self._add_float(text, ev["x"], ev["y"], drop_col, size=21)
                special = bool(ev.get("volatile")) or int(ev.get("score", 1)) >= 2
                audio.play("eat_special" if special else "eat")
            elif kind == "speed_up":
                self._add_float(
                    tr.t("ev.speed_up"), head.x, head.y, (255, 230, 130), size=20
                )
                audio.play("click")
            elif kind == "truncate":
                tier = int(ev["tier"])
                key = "ev.truncate" if tier == 1 else "ev.truncate2"
                color = (255, 170, 90) if tier == 1 else (255, 110, 90)
                self._add_float(
                    tr.t(key, removed=ev["removed"]),
                    head.x,
                    head.y,
                    color,
                    size=24,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.18 if tier == 1 else 0.32)
            elif kind == "consume_start":
                if ev.get("source") == "cl2":
                    self._add_float(
                        tr.t("ev.consume_cl2"),
                        head.x,
                        head.y,
                        (200, 236, 120),
                        size=20,
                    )
                else:
                    self._add_float(
                        tr.t("ev.consume_start"),
                        head.x,
                        head.y,
                        (255, 130, 100),
                        size=20,
                    )
            elif kind == "consume_end":
                self._add_float(
                    tr.t("ev.consume_end"), head.x, head.y, (150, 235, 170), size=20
                )
            elif kind == "shield_block":
                self._add_float(
                    tr.t("ev.shield_block"), head.x, head.y, (150, 240, 180), size=22
                )
                audio.play("shield")
                self.shake = max(self.shake, 0.12)
            elif kind == "shield":
                self._add_float(
                    tr.t("ev.shield"), head.x, head.y, (150, 240, 180), size=20
                )
                audio.play("shield")
            elif kind == "catalyst":
                self._add_float(
                    tr.t("ev.catalyst"), head.x, head.y, (255, 222, 100), size=20
                )
                audio.play("catalyst")
            elif kind == "node":
                self._add_float(
                    tr.t("ev.node"), head.x, head.y, (140, 225, 255), size=22
                )
                audio.play("node")
            elif kind == "combo":
                rid = str(ev.get("id", "kcl"))
                self._add_float(
                    tr.t(f"combo.{rid}", score=ev.get("score", 0)),
                    ev["x"],
                    ev["y"],
                    (255, 226, 130),
                    size=23,
                )
                audio.play("eat_special")
                self.shake = max(self.shake, 0.10)
                self._sync_chemists_quietly()
                if rid == "nitrobenzene":
                    self._add_float(
                        tr.t("ev.bitter_almond"),
                        ev["x"],
                        float(ev["y"]) - 0.45,
                        (214, 188, 255),
                        size=18,
                        dy=-26.0,
                    )
            elif kind == "boil":
                self._add_float(
                    tr.t("ev.boil", amount=ev.get("amount", 0)),
                    ev["x"],
                    ev["y"],
                    (255, 150, 96),
                    size=22,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.22)
            elif kind == "redox":
                self._add_float(
                    tr.t("ev.redox"), ev["x"], ev["y"], (190, 236, 255), size=21
                )
                audio.play("catalyst")
            elif kind == "poison":
                level = int(ev.get("level", 1))
                key = "ev.poison_severe" if level >= 2 else "ev.poison_mild"
                color = (196, 132, 250) if level >= 2 else (170, 222, 128)
                self._add_float(
                    tr.t(key),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    color,
                    size=22,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.16 if level >= 2 else 0.08)
            elif kind == "poison_tick":
                self._add_float(
                    tr.t("ev.poison_tick", amount=ev.get("amount", 0)),
                    ev["x"],
                    ev["y"],
                    (196, 150, 250),
                    size=20,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.12)
            elif kind == "fuse_start":
                fuse = str(ev.get("fuse", "peroxide"))
                text = tr.t(
                    "ev.fuse_start",
                    name=tr.t(f"fuse.{fuse}"),
                    sec=f"{float(ev.get('seconds', 0.0)):.1f}",
                )
                self._add_float(text, ev["x"], ev["y"], (255, 156, 96), size=21)
                audio.play("eat_special")
                record_hazard = getattr(self.app, "record_hazard_seen", None)
                if callable(record_hazard) and bool(
                    self.app.settings.get("collection", {}).get("hazard_tips", False)
                ):
                    try:
                        first = bool(record_hazard(fuse))
                    except Exception:
                        first = False
                    if first:
                        self._hazard_tip_kind = fuse
                        self._hazard_tip_timer = 9.0
            elif kind == "fuse_disarm":
                if ev.get("reason") == "quiz":
                    continue
                self._add_float(
                    tr.t("ev.fuse_disarm"),
                    ev["x"],
                    ev["y"],
                    (150, 240, 180),
                    size=20,
                )
                audio.play("shield")
            elif kind == "fuse_quiz_result":
                if ev.get("correct"):
                    self._add_float(
                        tr.t("ev.fuse_quiz_correct", score=ev.get("score", 0)),
                        ev["x"],
                        ev["y"],
                        (150, 240, 180),
                        size=24,
                    )
                    audio.play("shield")
                    self.shake = max(self.shake, 0.10)
                    self._record_quiz_correct(ev.get("qid"))
                else:
                    reason = str(ev.get("reason", "answer"))
                    if reason == "timeout":
                        key = "ev.fuse_quiz_timeout"
                    elif reason == "skip":
                        key = "ev.fuse_quiz_skip"
                    else:
                        key = "ev.fuse_quiz_wrong"
                    self._add_float(
                        tr.t(key),
                        ev["x"],
                        ev["y"],
                        (255, 150, 110),
                        size=22,
                    )
                    audio.play("truncate")
                    self.shake = max(self.shake, 0.18)
            elif kind == "revive_prompt":
                audio.play("click")
            elif kind == "revive_answer":
                if ev.get("correct"):
                    self._add_float(
                        tr.t("ev.revive_correct"),
                        ev["x"],
                        ev["y"],
                        (150, 240, 180),
                        size=23,
                    )
                    audio.play("catalyst")
                    self._record_quiz_correct(ev.get("qid"))
                else:
                    if ev.get("reason") == "timeout":
                        key = "ev.fuse_quiz_timeout"
                    elif ev.get("reason") == "skip":
                        key = "ev.fuse_quiz_skip"
                    else:
                        key = "ev.revive_wrong"
                    self._add_float(
                        tr.t(key),
                        ev["x"],
                        ev["y"],
                        (255, 130, 120),
                        size=22,
                    )
                    audio.play("truncate")
                    self.shake = max(self.shake, 0.14)
            elif kind == "revive_success":
                self._add_float(
                    tr.t("ev.revive_success"),
                    ev["x"],
                    ev["y"],
                    (180, 255, 210),
                    size=26,
                )
                audio.play("win")
                self.flash = 0.45
                self.flash_total = 0.45
                self.shake = max(self.shake, 0.16)
            elif kind == "revive_failed":
                self._add_float(
                    tr.t("ev.revive_failed"),
                    ev["x"],
                    ev["y"],
                    (255, 120, 110),
                    size=24,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.28)
            elif kind == "element_collect":
                z = int(ev.get("z", 0))
                symbol = str(ev.get("symbol", ""))
                edef = science.element(z) if z else None
                name = (
                    science.element_display_name(z, tr.lang)
                    if edef is not None
                    else symbol
                )
                color: RGB = (
                    science.CATEGORY_COLORS.get(edef.category, (190, 230, 250))
                    if edef is not None
                    else (190, 230, 250)
                )
                if ev.get("new"):
                    text = tr.t("ev.element_new", name=name)
                    audio.play("catalyst")
                else:
                    text = tr.t(
                        "ev.element_collect",
                        score=ev.get("score", 0),
                        symbol=symbol,
                        name=name,
                    )
                    audio.play("node")
                self._add_float(text, ev["x"], ev["y"], color, size=21)
                record_element = getattr(self.app, "record_element", None)
                if callable(record_element):
                    try:
                        self._announce_chemists(record_element(z) or [])
                    except Exception:
                        pass
                state = getattr(self.app, "achievement_state", None)
                coll = state.get("collection") if isinstance(state, dict) else None
                if (
                    isinstance(coll, dict)
                    and len(coll.get("elements", {})) >= 118
                    and coll.get("elements_complete")
                ):
                    self._show_toast(tr.t("ev.element_complete"), 4.2)
            elif kind == "history_event":
                evt = science.EVENT_BY_ID.get(str(ev.get("event", "")))
                title = (
                    evt.title(tr.lang) if evt is not None else str(ev.get("event", ""))
                )
                self._add_float(
                    tr.t("history.triggered_float", title=title),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (255, 226, 150),
                    size=22,
                )
                audio.play("catalyst")
                record_event = getattr(self.app, "record_history_event", None)
                if callable(record_event):
                    try:
                        self._announce_chemists(
                            record_event(str(ev.get("event", "")), ev.get("reward"))
                            or []
                        )
                    except Exception:
                        pass
                pause = float(
                    self.app.settings.get("collection", {}).get(
                        "history_pause_seconds", 6.0
                    )
                )
                if pause > 0.0:
                    self._history_event = dict(ev)
                    self._history_timer = pause
                    self._history_total = pause
            elif kind == "chain":
                self._add_float(
                    tr.t("ev.chain", score=ev.get("score", 0)),
                    ev["x"],
                    ev["y"],
                    (255, 214, 120),
                    size=21,
                )
            elif kind == "ignite":
                self._add_float(
                    tr.t("ev.ignite"), ev["x"], ev["y"], (255, 130, 70), size=24
                )
                audio.play("explode")
                self.shake = max(self.shake, 0.24)
            elif kind == "extinguish":
                self._add_float(
                    tr.t("ev.extinguish"),
                    ev["x"],
                    ev["y"],
                    (160, 220, 255),
                    size=20,
                )
            elif kind == "sublimate":
                self._add_float(
                    tr.t("ev.sublimate"),
                    ev["x"],
                    ev["y"],
                    (206, 238, 252),
                    size=21,
                )
                audio.play("click")
            elif kind == "pool":
                self._add_float(
                    tr.t("ev.pool"), ev["x"], ev["y"], (240, 122, 74), size=22
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.16)
            elif kind == "corrode":
                self._add_float(
                    tr.t("ev.corrode", amount=ev.get("amount", 0)),
                    ev["x"],
                    ev["y"],
                    (255, 140, 100),
                    size=20,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.12)
            elif kind == "crystal":
                self._add_float(
                    tr.t("ev.crystal"), ev["x"], ev["y"], (232, 246, 255), size=20
                )
                audio.play("catalyst")
            elif kind == "dissolve":
                self._add_float(
                    tr.t("ev.dissolve", count=ev.get("count", 0)),
                    ev["x"],
                    ev["y"],
                    (190, 222, 244),
                    size=20,
                )
            elif kind == "eat_crystal":
                self._add_float(
                    tr.t("ev.eat_crystal", score=ev.get("score", 0)),
                    ev["x"],
                    ev["y"],
                    (232, 246, 255),
                    size=22,
                )
                audio.play("eat_special")
            elif kind == "explode":
                source = str(ev.get("source", "hf"))
                if source == "micro":
                    # 微粒爆炸由紧随其后的 micro_detonate 事件统一提示
                    continue
                key, color = EXPLODE_TEXT.get(source, EXPLODE_TEXT["hf"])
                self._add_float(tr.t(key), ev["x"], ev["y"], color, size=24)
                audio.play("explode")
                self.shake = max(self.shake, 0.45)
            elif kind == "gas":
                gas = str(ev.get("gas", "cl2"))
                key, color = GAS_TEXT.get(gas, GAS_TEXT["cl2"])
                self._add_float(tr.t(key), ev["x"], ev["y"], color, size=22)
                if gas == "o2":
                    audio.play("node")
                elif gas == "smoke":
                    audio.play("click")
                else:
                    audio.play("truncate")
                self.shake = max(self.shake, 0.10)
            elif kind == "fire":
                self._add_float(
                    tr.t("ev.fire"),
                    ev["x"],
                    ev["y"],
                    (255, 152, 74),
                    size=22,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.14)
            elif kind == "flash":
                ttl = max(0.05, float(ev.get("ttl", 0.9)))
                self.flash = ttl
                self.flash_total = ttl
                self._add_float(
                    tr.t("ev.flash"),
                    ev["x"],
                    ev["y"],
                    (240, 248, 255),
                    size=24,
                )
                audio.play("explode")
                self.shake = max(self.shake, 0.30)
            elif kind == "burn":
                self._add_float(
                    tr.t("ev.burn", amount=ev.get("amount", 1)),
                    ev["x"],
                    ev["y"],
                    (255, 160, 108),
                    size=20,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.14)
            elif kind == "cleave":
                text = f"{tr.t('ev.cleave', amount=ev['amount'])} +{ev['score']}"
                self._add_float(text, ev["x"], ev["y"], (130, 242, 222), size=24)
                audio.play("eat_special")
                self.shake = max(self.shake, 0.16)
            elif kind == "opponent_hit":
                self._add_float(
                    tr.t("ev.opponent_hit"),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (255, 160, 120),
                    size=20,
                )
            elif kind == "shatter":
                text = tr.t("ev.shatter", count=ev.get("count", 0))
                if int(ev.get("volatile", 0)) > 0:
                    text += " " + tr.t("ev.shatter_volatile", count=int(ev["volatile"]))
                self._add_float(
                    text,
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (190, 236, 255),
                    size=21,
                )
                audio.play("truncate")
            elif kind == "impurity":
                self._add_float(
                    tr.t("ev.impurity"),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (202, 164, 255),
                    size=22,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.20)
            elif kind == "impurity_slow":
                self._add_float(
                    tr.t("ev.impurity_slow"),
                    head.x,
                    head.y,
                    (202, 164, 255),
                    size=20,
                )
            elif kind == "catalyst_blocked":
                self._add_float(
                    tr.t("ev.catalyst_blocked"),
                    head.x,
                    head.y,
                    (255, 150, 160),
                    size=22,
                )
                audio.play("truncate")
            elif kind == "steric":
                self._add_float(
                    tr.t("ev.steric", amount=ev["amount"]),
                    head.x,
                    head.y,
                    (255, 190, 120),
                    size=20,
                )
                audio.play("truncate")
            elif kind == "opponent_spawn":
                self._add_float(
                    tr.t("ev.opponent_spawn"),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (200, 222, 255),
                    size=20,
                )
                audio.play("pause")
            elif kind == "swallow":
                self._add_float(
                    tr.t("ev.swallow", ion=ev.get("ion", ""), score=ev.get("score", 0)),
                    ev["x"],
                    ev["y"],
                    (150, 242, 206),
                    size=23,
                )
                audio.play("eat_special")
                self.shake = max(self.shake, 0.10)
            elif kind == "redox_shield_start":
                role = str(ev.get("role", "oxidizer"))
                color: RGB = (255, 176, 110) if role == "oxidizer" else (140, 210, 255)
                self._add_float(
                    tr.t("ev.redox_shield_start", label=ev.get("label", "")),
                    head.x,
                    head.y,
                    color,
                    size=21,
                )
                audio.play("shield")
            elif kind == "redox_shield_end":
                self._add_float(
                    tr.t("ev.redox_shield_end"),
                    head.x,
                    head.y,
                    (186, 204, 224),
                    size=18,
                )
            elif kind == "redox_backlash":
                self._add_float(
                    tr.t(
                        "ev.redox_backlash",
                        loss=ev.get("loss", 0),
                        toxicity=f"{float(ev.get('toxicity', 0.0)):.0f}",
                    ),
                    ev["x"],
                    ev["y"],
                    (255, 118, 106),
                    size=24,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.30)
            elif kind == "stage_up":
                self._add_float(
                    tr.t("ev.stage_up", stage=ev.get("stage", 1)),
                    ev["x"],
                    ev["y"],
                    (255, 210, 120),
                    size=24,
                )
                audio.play("catalyst")
                self.shake = max(self.shake, 0.14)
            elif kind == "level_up":
                level_no = int(ev.get("level", 2))
                title = tr.t(f"level.lv{level_no}")
                self._add_float(
                    tr.t("ev.level_up", level=level_no, title=title),
                    head.x,
                    head.y,
                    (255, 232, 140),
                    size=24,
                )
                audio.play("win")
                self.shake = max(self.shake, 0.12)
            elif kind == "assembly":
                self._add_float(
                    tr.t(
                        "ev.assembly",
                        text=ev.get("text", ""),
                        score=ev.get("score", 0),
                        credits=ev.get("credits", 0),
                    ),
                    ev["x"],
                    ev["y"],
                    (160, 255, 220),
                    size=22,
                )
                audio.play("eat_special")
                self._sync_chemists_quietly()
            elif kind == "assembly_chain":
                self._add_float(
                    tr.t(
                        "ev.assembly_chain",
                        carbons=ev.get("carbons", 0),
                        stability=int(round(float(ev.get("stability", 0.0)) * 100)),
                    ),
                    ev["x"],
                    ev["y"],
                    (170, 250, 210),
                    size=23,
                )
                audio.play("catalyst")
            elif kind == "inert":
                self._add_float(
                    tr.t("ev.inert", diluted=ev.get("diluted", 0)),
                    ev["x"],
                    ev["y"],
                    (170, 210, 235),
                    size=21,
                )
                audio.play("stir")
            elif kind == "achievement":
                aid = str(ev.get("id", ""))
                title = achievements.medal_name(tr, aid)
                # 徽章弹窗独立排队，不占用里程碑横幅
                self._push_badge(aid)
                self._add_float(
                    tr.t("ev.achievement", title=title),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (255, 226, 130),
                    size=22,
                )
                audio.play("win")
                self.app.note_achievement(aid)
                self.app.save_achievements()
                for cert in self.app.sync_certificates():
                    self._push_cert(int(cert.get("rank", 0)))
            elif kind == "medium_change":
                to_stage = str(ev.get("to", "liquid"))
                banner_key = f"ev.medium_to_{to_stage}"
                if tr.has(banner_key):
                    label = tr.t(banner_key)
                    self._milestone_text = label
                    self._milestone_timer = MILESTONE_TOAST_TIME
                    self._add_float(
                        label,
                        ev.get("x", head.x),
                        ev.get("y", head.y),
                        (190, 226, 255),
                        size=22,
                    )
                audio.play(
                    "node"
                    if to_stage == "liquid"
                    else ("truncate" if to_stage == "gas" else "click")
                )
                self.shake = max(self.shake, 0.12)
            elif kind == "obstacle_hit":
                self._add_float(
                    tr.t("ev.obstacle_hit"),
                    ev["x"],
                    ev["y"],
                    (210, 226, 242),
                    size=21,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.20)
            elif kind == "obstacle_dissolve":
                self._add_float(
                    tr.t("ev.obstacle_dissolve", count=ev.get("count", 0)),
                    head.x,
                    head.y,
                    (190, 222, 244),
                    size=22,
                )
                audio.play("node")
            elif kind == "eat_particle":
                self._add_float(
                    tr.t("ev.eat_particle", score=ev.get("score", 0)),
                    ev["x"],
                    ev["y"],
                    (255, 196, 120),
                    size=18,
                )
                audio.play("eat")
            elif kind == "opponent_eat_particle":
                self._add_float(
                    tr.t("ev.opponent_eat_particle"),
                    ev["x"],
                    ev["y"],
                    (255, 176, 92),
                    size=16,
                    dy=-24.0,
                )
            elif kind == "gate_prompt":
                audio.play("click")
            elif kind == "gate_correct":
                self._add_float(
                    tr.t(
                        "ev.gate_correct",
                        grow=ev.get("grow", 0),
                        score=ev.get("score", 0),
                    ),
                    ev["x"],
                    ev["y"],
                    (150, 240, 180),
                    size=24,
                )
                audio.play("catalyst")
                self.shake = max(self.shake, 0.14)
                self._record_quiz_correct(ev.get("qid"))
            elif kind == "gate_wrong":
                penalty = str(ev.get("penalty", "none"))
                if penalty not in ("hazard", "opponent"):
                    penalty = "none"
                self._add_float(
                    tr.t(
                        "ev.gate_wrong",
                        penalty=tr.t(f"ev.gate_penalty_{penalty}"),
                    ),
                    ev["x"],
                    ev["y"],
                    (255, 120, 110),
                    size=23,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.24)
            elif kind == "gate_skipped":
                timeout = ev.get("reason") == "timeout"
                self._add_float(
                    tr.t("ev.gate_timeout" if timeout else "ev.gate_skip"),
                    ev["x"],
                    ev["y"],
                    (255, 170, 120),
                    size=22,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.16)
            elif kind == "gate_destroyed":
                self._add_float(
                    tr.t("ev.gate_destroyed"),
                    ev["x"],
                    float(ev["y"]) - 0.55,
                    (190, 214, 240),
                    size=17,
                    dy=-22.0,
                )
            elif kind == "micro_detonate":
                self._add_float(
                    tr.t("ev.micro_detonate"),
                    ev["x"],
                    ev["y"],
                    (255, 166, 92),
                    size=23,
                )
                audio.play("explode")
                self.shake = max(self.shake, 0.34)
            elif kind == "opponent_split":
                self._add_float(
                    tr.t("ev.opponent_split", count=ev.get("count", 0)),
                    ev["x"],
                    ev["y"],
                    (255, 186, 110),
                    size=20,
                )
                audio.play("click")
                self.shake = max(self.shake, 0.14)
            elif kind == "opponent_regrow":
                self._add_float(
                    tr.t("ev.opponent_regrow", remaining=ev.get("remaining", 0)),
                    ev["x"],
                    ev["y"],
                    (170, 220, 200),
                    size=15,
                    dy=-20.0,
                )
            elif kind == "upgrade_chosen":
                choice = str(ev.get("choice", "grow"))
                upgrades = self.app.settings.get("upgrades", {})
                speed_pct = int(round(float(upgrades.get("speed_bonus", 0.10)) * 100))
                slow_pct = int(
                    round(float(upgrades.get("slow_interval_bonus", 0.15)) * 100)
                )
                if choice == "speed":
                    text = tr.t(
                        "ev.upgrade_speed",
                        percent=speed_pct,
                        stacks=ev.get("stacks", 1),
                    )
                elif choice == "slow":
                    text = tr.t(
                        "ev.upgrade_slow",
                        percent=slow_pct,
                        stacks=ev.get("stacks", 1),
                    )
                else:
                    text = tr.t("ev.upgrade_grow", grow=ev.get("grow", 0))
                self._add_float(
                    text,
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (255, 232, 140),
                    size=22,
                )
                audio.play("catalyst")
                self.shake = max(self.shake, 0.10)
            elif kind == "win":
                audio.play("win")
                self._finish_timer = self.win_delay
            elif kind == "milestone":
                audio.play("win")
                self._milestone_text = tr.t(
                    "toast.milestone", score=model.score, length=model.length
                )
                self._milestone_timer = MILESTONE_TOAST_TIME
                self._add_float(
                    tr.t("ev.milestone"),
                    head.x,
                    head.y,
                    (255, 226, 130),
                    size=24,
                )
            elif kind == "particle_episode":
                env = get_environment(model.environment)
                cfg = self.app.settings.get("episodes", {})
                try:
                    seconds = float(cfg.get("tip_seconds", EPISODE_TIP_SECONDS))
                except (TypeError, ValueError):
                    seconds = EPISODE_TIP_SECONDS
                self._episode_tip_env = env.id
                self._episode_tip_total = max(2.0, seconds)
                self._episode_tip_timer = self._episode_tip_total
                audio.play("catalyst")
                self._add_float(
                    tr.t("episode.float"),
                    float(ev.get("x", head.x)),
                    float(ev.get("y", head.y)) - 1.0,
                    env.accent,
                    size=18,
                )
            elif kind == "online_eat":
                self._online_eat_float(ev)
            elif kind == "online_strong":
                self._online_strong_float(ev)
            elif kind == "online_hazard":
                type_id = str(ev.get("type", ""))
                label = HAZARD_LABELS.get(type_id, type_id)
                self._add_float(
                    tr.t("ev.online_hazard", name=label),
                    ev.get("x", head.x),
                    ev.get("y", head.y),
                    (255, 150, 110),
                    size=22,
                )
                audio.play("truncate")
                self.shake = max(self.shake, 0.18)
            elif kind == "online_over":
                winner = ev.get("winner")
                if winner == "draw":
                    audio.play("catalyst")
                elif winner == self.online_role:
                    audio.play("win")
                else:
                    audio.play("lose")
                self.shake = max(self.shake, 0.32)
                self._finish_timer = self.result_delay
            elif kind == "game_over":
                audio.play("lose")
                self.shake = 0.5
                self._finish_timer = self.result_delay

    def _online_eat_float(self, ev: dict[str, Any]) -> None:
        tr = self.app.tr
        audio = self.app.audio
        score = ev.get("score", 0)
        if ev.get("who") == self.online_role:
            groups = self.app.settings["groups"]
            gdef = groups.get(str(ev.get("group", "")), {})
            color = chem.lighten(tuple(gdef.get("color", (200, 220, 240))), 0.25)
            self._add_float(
                tr.t("ev.eat", score=score), ev["x"], ev["y"], color, size=22
            )
            special = (
                ev.get("group") in SPECIAL_EAT_GROUPS or int(gdef.get("score", 1)) >= 2
            )
            audio.play("eat_special" if special else "eat")
        else:
            self._add_float(
                tr.t("ev.online_rival_eat", score=score),
                ev["x"],
                ev["y"],
                ONLINE_RIVAL_COLOR,
                size=20,
            )

    def _online_strong_float(self, ev: dict[str, Any]) -> None:
        tr = self.app.tr
        audio = self.app.audio
        score = ev.get("score", 0)
        if ev.get("who") == self.online_role:
            self._add_float(
                tr.t("ev.online_strong", score=score),
                ev["x"],
                ev["y"],
                (255, 226, 130),
                size=24,
            )
            audio.play("eat_special")
            self.shake = max(self.shake, 0.10)
        else:
            self._add_float(
                tr.t("ev.online_rival_strong", score=score),
                ev["x"],
                ev["y"],
                (255, 190, 110),
                size=21,
            )

    # ------------------------------------------------------------------ 场地绘制

    def _cc(self, gx: float, gy: float) -> tuple[float, float]:
        """网格坐标（整数为格位，可为浮点）→ 场地画布像素坐标（含 pad）。"""
        return (
            self.pad + (float(gx) + 0.5) * self.cell,
            self.pad + (float(gy) + 0.5) * self.cell,
        )

    def _world_pos(self, gx: float, gy: float) -> tuple[float, float]:
        """网格坐标 → 世界像素（不含 pad，与镜头 cam_x/cam_y 同一坐标空间）。"""
        return ((float(gx) + 0.5) * self.cell, (float(gy) + 0.5) * self.cell)

    def screen_pos(self, gx: float, gy: float) -> tuple[float, float]:
        """格坐标 → 窗口像素（含跟随镜头偏移），供鼠标转向与屏幕叠加换算。"""
        wx, wy = self._world_pos(gx, gy)
        return (self.field_x + wx - self.cam_x, self.field_y + wy - self.cam_y)

    def _env(self) -> Any:
        model = self.model
        return get_environment(getattr(model, "environment", None) if model else None)

    # ------------------------------------------------------------------ 跟随镜头

    @property
    def camera_active(self) -> bool:
        return self.field_w > self.view_w or self.field_h > self.view_h

    def _cam_bounds(self) -> tuple[float, float]:
        return (
            max(0.0, float(self.field_w - self.view_w)),
            max(0.0, float(self.field_h - self.view_h)),
        )

    def _center_camera(self, model: GameModel) -> None:
        """把蛇头置于可视窗口中心（进入对局时调用，无插值）。"""
        hx, hy = self._world_pos(model.head.x, model.head.y)
        max_x, max_y = self._cam_bounds()
        self.cam_x = float(min(max(0.0, hx - self.view_w / 2.0), max_x))
        self.cam_y = float(min(max(0.0, hy - self.view_h / 2.0), max_y))

    def _update_camera(self, dt: float, model: GameModel) -> None:
        """蛇头离开死区时平移镜头，其余时间保持不动（无画面时不抖动）。"""
        max_x, max_y = self._cam_bounds()
        hx, hy = self._world_pos(model.head.x, model.head.y)
        target_x, target_y = self.cam_x, self.cam_y
        left = self.cam_x + self.cam_dead_x
        right = self.cam_x + self.view_w - self.cam_dead_x
        if hx < left:
            target_x = self.cam_x - (left - hx)
        elif hx > right:
            target_x = self.cam_x + (hx - right)
        top = self.cam_y + self.cam_dead_y
        bottom = self.cam_y + self.view_h - self.cam_dead_y
        if hy < top:
            target_y = self.cam_y - (top - hy)
        elif hy > bottom:
            target_y = self.cam_y + (hy - bottom)
        target_x = float(min(max(0.0, target_x), max_x))
        target_y = float(min(max(0.0, target_y), max_y))
        k = max(0.0, min(1.0, dt * CAM_SMOOTH))
        self.cam_x += (target_x - self.cam_x) * k
        self.cam_y += (target_y - self.cam_y) * k
        if abs(self.cam_x - target_x) < 0.4:
            self.cam_x = target_x
        if abs(self.cam_y - target_y) < 0.4:
            self.cam_y = target_y

    def _visible_canvas_rect(self) -> tuple[int, int, int, int]:
        """当前可视窗口在世界画布上的取图区域（整数像素，含 pad 偏移）。"""
        max_x, max_y = self._cam_bounds()
        return (
            int(round(min(self.cam_x, max_x))) + self.pad,
            int(round(min(self.cam_y, max_y))) + self.pad,
            self.view_w,
            self.view_h,
        )

    # ------------------------------------------------------------ 微粒桥段表现

    def _episode_alpha(self, model: GameModel) -> float:
        total = max(0.5, float(model.episode_duration))
        remain = max(0.0, float(model.episode_remaining))
        progress = 1.0 - remain / total
        fade_in = max(0.0, min(1.0, progress / 0.18))
        fade_out = max(0.0, min(1.0, remain / (total * 0.25)))
        return max(0.0, min(1.0, min(fade_in, fade_out)))

    def _draw_episode(self, field: pygame.Surface, model: GameModel) -> None:
        """环境专属微粒桥段：纯表现层粒子动画，不影响任何玩法判定。"""
        kind = model.episode_kind
        pos = model.episode_pos
        if kind is None or pos is None:
            return
        alpha = self._episode_alpha(model)
        if alpha <= 0.02:
            return
        env = get_environment(model.environment)
        accent = env.accent
        cx, cy = self._cc(float(pos[0]), float(pos[1]))
        if not self._in_view_px(cx, cy, self.cell * 4):
            return
        cell = self.cell
        t = self.fx_time

        if kind == "brownian":
            for i in range(14):
                ang = i * math.tau / 14 + t * 0.9
                wob = 0.72 + 0.28 * math.sin(t * 1.7 + i * 1.3)
                dist = cell * (2.9 - 1.9 * (1.0 - alpha)) * wob
                x = cx + math.cos(ang) * dist
                y = cy + math.sin(ang * 1.13 + i) * dist
                self._fdraw(
                    field, "circle", (*accent, int(150 * alpha)), (int(x), int(y)), 3
                )
                self._fdraw(
                    field,
                    "circle",
                    (255, 255, 255, int(110 * alpha)),
                    (int(x), int(y)),
                    1,
                )
            ring = int(cell * 2.9)
            self._fdraw(
                field, "circle", (*accent, int(60 * alpha)), (int(cx), int(cy)), ring, 1
            )
        elif kind == "nucleation":
            grow = 0.35 + 1.15 * (1.0 - alpha)
            for i in range(7):
                ang = i * math.tau / 7 + 0.4
                dist = 0.0 if i == 0 else cell * 1.5
                ox = cx + math.cos(ang) * dist
                oy = cy + math.sin(ang) * dist
                r = cell * 0.34 * grow * (1.0 if i == 0 else 0.7)
                pts = [
                    (ox, oy - r),
                    (ox + r * 0.7, oy),
                    (ox, oy + r),
                    (ox - r * 0.7, oy),
                ]
                self._fdraw(field, "polygon", (226, 246, 255, int(90 * alpha)), pts)
                self._fdraw(field, "polygon", (*accent, int(200 * alpha)), pts, 1)
        elif kind == "updraft":
            for i in range(11):
                base_x = cx + (i - 5) * cell * 0.55
                phase = (t * 120.0 + i * 41.0) % (cell * 7.0)
                y = cy + cell * 3.2 - phase
                x = base_x + math.sin((y + i * 30.0) * 0.035) * cell * 0.35
                self._fdraw(
                    field,
                    "line",
                    (*accent, int(150 * alpha)),
                    (int(x), int(y)),
                    (int(x + 1), int(y + cell * 0.75)),
                    2,
                )
        elif kind == "bubbles":
            for i in range(12):
                phase = (t * 84.0 + i * 37.0) % (cell * 8.0)
                y = cy + cell * 3.4 - phase
                x = (
                    cx
                    + math.sin((phase + i * 25.0) * 0.05) * cell * 0.9
                    + (i - 6) * 4.0
                )
                r = 2 + (i % 4)
                self._fdraw(
                    field,
                    "circle",
                    (226, 244, 255, int(120 * alpha)),
                    (int(x), int(y)),
                    r,
                )
                self._fdraw(
                    field, "circle", (*accent, int(190 * alpha)), (int(x), int(y)), r, 1
                )
        elif kind == "stardust":
            span = cell * 7.0
            for i in range(16):
                u = ((t * 60.0 + i * 47.0) % span) / span
                x = cx - span / 2.0 + u * span
                y = cy + (x - cx) * 0.32 + math.sin(t * 1.4 + i) * 5.0
                r = 1.4 + (i % 3) * 0.9
                self._fdraw(
                    field,
                    "circle",
                    (255, 250, 236, int(190 * alpha)),
                    (int(x), int(y)),
                    int(round(r)),
                )
                self._fdraw(
                    field,
                    "line",
                    (*accent, int(120 * alpha)),
                    (int(x - r * 2), int(y)),
                    (int(x + r * 2), int(y)),
                    1,
                )
                self._fdraw(
                    field,
                    "line",
                    (*accent, int(120 * alpha)),
                    (int(x), int(y - r * 2)),
                    (int(x), int(y + r * 2)),
                    1,
                )

    def _update_episode_tip(self, dt: float) -> None:
        if self._episode_tip_timer > 0.0:
            self._episode_tip_timer = max(0.0, self._episode_tip_timer - dt)

    def _wrap_text(self, text: str, size: int, max_width: int) -> list[str]:
        """按像素宽度折行：英文按空格分词、中文按字，最多 3 行。"""
        spaced = " " in text
        tokens = text.split(" ") if spaced else list(text)
        lines: list[str] = []
        cur = ""
        for token in tokens:
            candidate = (f"{cur} {token}").strip() if spaced else cur + token
            if cur and ui.text_width(candidate, size) > max_width:
                lines.append(cur)
                cur = token
                if len(lines) >= 3:
                    break
            else:
                cur = candidate
        if len(lines) < 3 and cur:
            lines.append(cur)
        return lines[:3]

    def _skin(self) -> tuple[str, RGB]:
        skin_id = str(self.app.profile.get("skin", "graphite"))
        skin = chem.SKIN_BY_ID.get(skin_id) or chem.SKINS[0]
        return str(skin["id"]), tuple(skin["color"])  # type: ignore[return-value]

    def _skin_color(self) -> RGB:
        return self._skin()[1]

    @staticmethod
    def _draw_dashed_line(
        surface: pygame.Surface,
        start: tuple[int, int],
        end: tuple[int, int],
        color: tuple[int, int, int, int],
        dash: float = 9.0,
        gap: float = 7.0,
        width: int = 2,
    ) -> None:
        x1, y1 = start
        x2, y2 = end
        dist = math.hypot(x2 - x1, y2 - y1)
        if dist < 1.0:
            return
        ux, uy = (x2 - x1) / dist, (y2 - y1) / dist
        pos = 0.0
        while pos < dist:
            stop = min(dist, pos + dash)
            pygame.draw.line(
                surface,
                color,
                (int(x1 + ux * pos), int(y1 + uy * pos)),
                (int(x1 + ux * stop), int(y1 + uy * stop)),
                width,
            )
            pos += dash + gap

    def _field_cull_rect(self) -> pygame.Rect:
        """当前可视窗口在场地画布上的裁剪矩形（外扩 2 格覆盖镜头抖动/越界特效）。"""
        x, y, w, h = self._visible_canvas_rect()
        margin = self.cell * 2
        rect = pygame.Rect(x - margin, y - margin, w + 2 * margin, h + 2 * margin)
        return rect.clip(self.field_surface.get_rect())

    def _in_view_px(self, cx: float, cy: float, margin_px: int = 0) -> bool:
        """场地画布像素坐标是否落在裁剪区内（margin_px 给大半径特效留边）。"""
        r = self._cull_rect
        return (
            r.left - margin_px <= cx <= r.right + margin_px
            and r.top - margin_px <= cy <= r.bottom + margin_px
        )

    def _in_view(self, gx: float, gy: float, margin_px: int = 0) -> bool:
        cx, cy = self._cc(gx, gy)
        return self._in_view_px(cx, cy, margin_px)

    def _fill_field_bg(self, cull: pygame.Rect) -> None:
        """网页快速路径：用屏幕上已画好的背景像素填充场地裁剪区（代替清成透明）。"""
        field = self.field_surface
        bg = self._bg_surface
        if bg is None:
            field.fill((8, 14, 24), cull)
            return
        ax, ay, _aw, _ah = self._visible_canvas_rect()
        sx = self.field_x + cull.x - ax
        sy = self.field_y + cull.y - ay
        bounds = bg.get_rect()
        src = pygame.Rect(sx, sy, cull.w, cull.h)
        if bounds.contains(src):
            field.blit(bg, cull.topleft, area=src)
            return
        # 镜头抖动/贴边时可视区略超出屏幕：屏幕外先用边缘底色垫底，再贴交集部分
        ex = max(bounds.left, min(bounds.right - 1, sx))
        ey = max(bounds.top, min(bounds.bottom - 1, sy))
        field.fill(bg.get_at((ex, ey))[:3], cull)
        clip = src.clip(bounds)
        if clip.w > 0 and clip.h > 0:
            field.blit(bg, (cull.x + clip.x - sx, cull.y + clip.y - sy), area=clip)

    def _fdraw(
        self,
        target: pygame.Surface,
        shape: str,
        color: tuple[int, ...],
        *args: Any,
        sample: tuple[float, float] | None = None,
        **kwargs: Any,
    ) -> None:
        """场地绘制适配：不透明场地上把带 alpha 的颜色按取样底色预混成实色再画，
        维持半透明叠加的观感；SRCALPHA 场地（桌面路径）原样直通 pygame.draw。"""
        if (
            self._opaque_field
            and len(color) == 4
            and color[3] < 255
            and not (target.get_flags() & pygame.SRCALPHA)
        ):
            color = self._blend_field_color(
                target, shape, color[:3], color[3], args, sample
            )
        getattr(pygame.draw, shape)(target, color, *args, **kwargs)

    def _blend_field_color(
        self,
        target: pygame.Surface,
        shape: str,
        color: tuple[int, int, int],
        alpha: int,
        args: tuple[Any, ...],
        sample: tuple[float, float] | None,
    ) -> tuple[int, int, int]:
        """按形状代表点处已画好的底色，把 (color, alpha) 预混成实色。"""
        pt: tuple[float, float]
        if sample is not None:
            pt = sample
        elif shape == "line":
            p0, p1 = args[0], args[1]
            pt = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5)
        elif shape == "polygon":
            pts = args[0]
            n = max(1, len(pts))
            pt = (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n)
        elif shape == "circle":
            pt = (args[0][0], args[0][1])
        else:  # rect / ellipse / arc：第一个参数都是矩形（或矩形元组）
            r = args[0]
            if isinstance(r, pygame.Rect):
                pt = (r.centerx, r.centery)
            else:
                pt = (r[0] + r[2] * 0.5, r[1] + r[3] * 0.5)
        bounds = target.get_rect()
        area = self._field_bg_rect
        if area is not None and target is self.field_surface:
            clipped = bounds.clip(area)
            if clipped.w > 0 and clipped.h > 0:
                bounds = clipped
        x = max(bounds.left, min(bounds.right - 1, int(pt[0])))
        y = max(bounds.top, min(bounds.bottom - 1, int(pt[1])))
        bg = target.get_at((x, y))
        inv = 255 - alpha
        return (
            (color[0] * alpha + bg[0] * inv + 127) // 255,
            (color[1] * alpha + bg[1] * inv + 127) // 255,
            (color[2] * alpha + bg[2] * inv + 127) // 255,
        )

    def _render_field(self) -> None:
        field = self.field_surface
        model = self.model
        cull = self._field_cull_rect()
        self._cull_rect = cull
        self._field_bg_rect = cull if self._opaque_field else None
        if self._opaque_field:
            self._fill_field_bg(cull)
        if model is None:
            if not self._opaque_field:
                field.fill((0, 0, 0, 0))
            return
        pad, cell = self.pad, self.cell
        settings = self.app.settings
        env = get_environment(model.environment)

        # 只重绘当前镜头可见区域（外扩 2 格），远处实体由各 _draw_* 跳过
        field.set_clip(None)
        if not self._opaque_field:
            field.fill((0, 0, 0, 0), cull)
        field.set_clip(cull)

        # 网格与场地边框：只画落在裁剪区内的行列
        c0 = max(0, (cull.left - pad) // cell)
        c1 = min(self.cols, (cull.right - pad) // cell + 1)
        r0 = max(0, (cull.top - pad) // cell)
        r1 = min(self.rows, (cull.bottom - pad) // cell + 1)
        for c in range(c0, c1 + 1):
            x = pad + c * cell
            self._fdraw(
                field, "line", (210, 230, 250, 16), (x, cull.top), (x, cull.bottom)
            )
        for r in range(r0, r1 + 1):
            y = pad + r * cell
            self._fdraw(
                field, "line", (210, 230, 250, 16), (cull.left, y), (cull.right, y)
            )
        self._fdraw(
            field,
            "rect",
            (*env.border, 95),
            pygame.Rect(pad - 5, pad - 5, self.field_w + 10, self.field_h + 10),
            width=2,
            border_radius=18,
            sample=(cull.centerx, cull.centery),
        )

        self._draw_fires(field, model)
        self._draw_pools(field, model)
        self._draw_node(field, model)
        self._draw_strongs(field, model, settings)
        self._draw_foods(field, model, settings)
        self._draw_drops(field, model)
        self._draw_crystals(field, model)
        self._draw_element_chips(field, model)
        self._draw_particles(field, model)
        self._draw_episode(field, model)
        self._draw_fh_pairs(field, model, settings)
        self._draw_gate_halos(field, model)
        self._draw_obstacles(field, model)
        self._draw_gate_walls(field, model)
        self._draw_hazards(field, model)
        if model.rival is not None:
            self._draw_rival(field, model, settings)
        self._draw_opponents(field, model)
        self._draw_impurities(field, model)
        self._draw_snake(field, model, settings)
        self._draw_clouds(field, model)
        self._draw_explosions(field, model)
        field.set_clip(None)

    # ------------------------------------------------------------ 节点 / 食物 / 强基团

    def _draw_pools(self, field: pygame.Surface, model: GameModel) -> None:
        """液溴池：橙红色透明液洼，随时间扩散并在末段淡出。"""
        for pool in model.pools:
            if not self._in_view(pool.x, pool.y, int(pool.radius * self.cell) + 16):
                continue
            fade = max(0.0, min(1.0, pool.ttl / 0.8))
            cx, cy = self._cc(pool.x, pool.y)
            radius_px = max(8.0, pool.radius * self.cell)
            side = int(radius_px * 2) + 16
            layer = pygame.Surface((side, side), pygame.SRCALPHA)
            c = side // 2
            pygame.draw.circle(
                layer, (176, 52, 28, int(112 * fade)), (c, c), int(radius_px)
            )
            pygame.draw.circle(
                layer, (236, 104, 54, int(96 * fade)), (c, c), int(radius_px * 0.72)
            )
            pygame.draw.circle(
                layer, (255, 176, 96, int(150 * fade)), (c, c), int(radius_px * 0.34)
            )
            for j in range(5):
                ang = j * math.tau / 5 + pool.x * 1.3 + self.fx_time * 0.6
                dist = radius_px * (0.2 + 0.52 * (((j * 13) % 5) / 4.0))
                bx = c + math.cos(ang) * dist
                by = c + math.sin(ang) * dist
                br = max(2, int(radius_px * 0.10))
                pygame.draw.circle(
                    layer, (255, 214, 160, int(160 * fade)), (int(bx), int(by)), br, 1
                )
            pygame.draw.circle(
                layer, (255, 150, 96, int(190 * fade)), (c, c), int(radius_px), 2
            )
            field.blit(layer, (int(cx) - c, int(cy) - c))

    def _draw_crystals(self, field: pygame.Surface, model: GameModel) -> None:
        """过饱和析出的盐晶：浅蓝白色棱形晶体 + 脉冲光晕与高光。"""
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 6.0)
        label = self.app.tr.t("crystal.label")
        for crystal in model.crystals:
            if not self._in_view(crystal.x, crystal.y):
                continue
            cx, cy = self._cc(crystal.x, crystal.y)
            r = self.cell * 0.36
            pts = [
                (cx, cy - r),
                (cx + r * 0.78, cy),
                (cx, cy + r),
                (cx - r * 0.78, cy),
            ]
            halo_r = r + 5 + 2 * pulse
            halo = [
                (cx, cy - halo_r),
                (cx + halo_r * 0.78, cy),
                (cx, cy + halo_r),
                (cx - halo_r * 0.78, cy),
            ]
            self._fdraw(field, "polygon", (214, 240, 255, 48), halo)
            outer = [
                (cx, cy - r - 2),
                (cx + r * 0.78 + 2, cy),
                (cx, cy + r + 2),
                (cx - r * 0.78 - 2, cy),
            ]
            self._fdraw(field, "polygon", (58, 108, 150), outer)
            fill = chem.lerp_color((196, 232, 252), (255, 255, 255), pulse)
            self._fdraw(field, "polygon", fill, pts)
            self._fdraw(field, "polygon", (120, 178, 222), pts, 2)
            cx_i, cy_i = int(round(cx)), int(round(cy))
            self._fdraw(
                field,
                "line",
                (255, 255, 255),
                (cx_i, int(round(cy - r * 0.6))),
                (cx_i, int(round(cy + r * 0.6))),
                1,
            )
            self._fdraw(
                field,
                "line",
                (255, 255, 255),
                (int(round(cx - r * 0.5)), cy_i),
                (int(round(cx + r * 0.5)), cy_i),
                1,
            )
            ui.draw_text(
                field,
                label,
                10 if len(label) <= 2 else 8,
                (22, 50, 82),
                (cx_i, cy_i),
                anchor="center",
                bold=True,
                shadow=False,
            )

    def _draw_element_chips(self, field: pygame.Surface, model: GameModel) -> None:
        """元素晶片：六边形彩色芯片，显示元素符号与原子序数。"""
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 5.5)
        for chip in model.element_chips:
            if not self._in_view(chip.x, chip.y):
                continue
            try:
                z = int(chip.type_id)
            except (TypeError, ValueError):
                continue
            edef = science.element(z)
            if edef is None:
                continue
            color: RGB = science.CATEGORY_COLORS.get(edef.category, (172, 176, 196))
            cx, cy = self._cc(chip.x, chip.y)
            cx_i, cy_i = int(round(cx)), int(round(cy))
            r = self.cell * 0.34
            halo = hex_points(cx, cy, r + 4 + 2 * pulse)
            self._fdraw(field, "polygon", (*color, 50), halo)
            outer = hex_points(cx, cy, r + 2)
            self._fdraw(field, "polygon", chem.darken(color, 0.42), outer)
            pts = hex_points(cx, cy, r)
            fill = chem.lerp_color(chem.darken(color, 0.82), color, 0.45 + 0.35 * pulse)
            self._fdraw(field, "polygon", fill, pts)
            self._fdraw(field, "polygon", (255, 255, 255, 210), pts, 1)
            symbol = edef.symbol
            ui.draw_text(
                field,
                symbol,
                15 if len(symbol) <= 1 else 12,
                (250, 252, 255),
                (cx_i, cy_i),
                anchor="center",
                bold=True,
                shadow=False,
            )
            ui.draw_text(
                field,
                str(z),
                9,
                (232, 242, 252),
                (int(round(cx + r * 0.55)), int(round(cy - r * 0.62))),
                anchor="center",
                bold=True,
                shadow=False,
            )

    def _draw_node(self, field: pygame.Surface, model: GameModel) -> None:
        if model.node is None or not self._in_view(model.node.x, model.node.y):
            return
        cx, cy = self._cc(model.node.x, model.node.y)
        cx_i, cy_i = int(cx), int(cy)
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 4.0)
        radius = self.cell * 0.44
        pts = hex_points(cx, cy, radius)
        self._fdraw(field, "polygon", (22, 76, 104, 228), pts)
        self._fdraw(field, "polygon", (120, 228, 255, int(170 + 70 * pulse)), pts, 2)
        col = (212, 246, 255)
        self._fdraw(field, "line", col, (cx_i, cy_i - 9), (cx_i, cy_i + 8), 3)
        self._fdraw(field, "line", col, (cx_i - 6, cy_i + 1), (cx_i, cy_i + 8), 3)
        self._fdraw(field, "line", col, (cx_i + 6, cy_i + 1), (cx_i, cy_i + 8), 3)
        # 小雪花点装饰
        for dx, dy in ((-10, -9), (10, -9), (-11, 6), (11, 6)):
            self._fdraw(
                field, "circle", (170, 236, 255, 180), (cx_i + dx, cy_i + dy), 2
            )

    def _draw_strongs(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        for item in model.strongs:
            if not self._in_view(item.x, item.y):
                continue
            sdef = settings["strongs"][item.type_id]
            color: RGB = tuple(sdef["color"])  # type: ignore[assignment]
            cx, cy = self._cc(item.x, item.y)
            cx_i, cy_i = int(cx), int(cy)
            size = int(self.cell * 0.82)
            rect = pygame.Rect(0, 0, size, size)
            rect.center = (cx_i, cy_i)
            self._fdraw(
                field,
                "rect",
                chem.darken(color, 0.5),
                rect.inflate(6, 6),
                border_radius=10,
            )
            fill = chem.darken(color, 0.88)
            self._fdraw(field, "rect", fill, rect, border_radius=8)
            self._fdraw(field, "rect", color, rect, width=2, border_radius=8)
            if int(sdef.get("tier", 1)) >= 2:
                pulse = 0.5 + 0.5 * math.sin(self.fx_time * 7.0)
                self._fdraw(
                    field,
                    "rect",
                    (255, 86, 72, int(110 + 130 * pulse)),
                    rect.inflate(12, 12),
                    width=2,
                    border_radius=12,
                )
            label = str(sdef["label"])
            if len(label) <= 1:
                s_font = 16
            elif len(label) <= 2:
                s_font = 13
            elif len(label) <= 3:
                s_font = 11
            else:
                s_font = 9
            ui.draw_text(
                field,
                label,
                s_font,
                label_color(fill),
                (cx_i, cy_i),
                anchor="center",
                bold=True,
                shadow=False,
            )
            # 强基团角标：单机为危险 “!”，联机只加分加长所以标 “+”
            badge_kind = "plus" if self.mode == "online" else "alert"
            self._draw_badge(field, rect.right - 2, rect.top + 2, badge_kind, radius=6)

    def _draw_badge(
        self, field: pygame.Surface, cx: int, cy: int, kind: str, radius: int = 6
    ) -> None:
        """食物/掉落物类别角标：plus=直接增长，down=减压/降温，up=升温，alert=危险。"""
        if kind == "plus":
            self._fdraw(field, "circle", (8, 22, 16, 225), (cx, cy), radius + 2)
            self._fdraw(field, "circle", (52, 208, 122), (cx, cy), radius)
            self._fdraw(field, "line", (255, 255, 255), (cx - 4, cy), (cx + 4, cy), 2)
            self._fdraw(field, "line", (255, 255, 255), (cx, cy - 4), (cx, cy + 4), 2)
        elif kind == "down":
            self._fdraw(field, "circle", (8, 18, 30, 225), (cx, cy), radius + 2)
            self._fdraw(field, "circle", (72, 152, 255), (cx, cy), radius)
            self._fdraw(field, "line", (255, 255, 255), (cx, cy - 4), (cx, cy + 2), 2)
            self._fdraw(
                field,
                "polygon",
                (255, 255, 255),
                [(cx - 4, cy), (cx + 4, cy), (cx, cy + 5)],
            )
        elif kind == "up":
            self._fdraw(field, "circle", (30, 14, 6, 225), (cx, cy), radius + 2)
            self._fdraw(field, "circle", (255, 136, 62), (cx, cy), radius)
            self._fdraw(field, "line", (255, 255, 255), (cx, cy + 4), (cx, cy - 2), 2)
            self._fdraw(
                field,
                "polygon",
                (255, 255, 255),
                [(cx - 4, cy), (cx + 4, cy), (cx, cy - 5)],
            )
        else:  # alert
            self._fdraw(field, "circle", (30, 8, 8, 235), (cx, cy), radius + 2)
            self._fdraw(field, "circle", (236, 66, 54), (cx, cy), radius)
            self._fdraw(field, "line", (255, 250, 240), (cx, cy - 4), (cx, cy + 1), 2)
            self._fdraw(field, "circle", (255, 250, 240), (cx, cy + 4), 1)

    def _draw_foods(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        groups = settings["groups"]
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 5.0)
        for item in model.foods:
            if not self._in_view(item.x, item.y):
                continue
            gdef = groups[item.type_id]
            color: RGB = tuple(gdef["color"])  # type: ignore[assignment]
            cx, cy = self._cc(item.x, item.y)
            cx_i, cy_i = int(cx), int(cy)
            radius = self.cell * 0.38
            label = str(gdef["label"])
            if gdef.get("attach") == "effect":
                pts = [
                    (cx, cy - radius),
                    (cx + radius, cy),
                    (cx, cy + radius),
                    (cx - radius, cy),
                ]
                outer = [
                    (cx, cy - radius - 3),
                    (cx + radius + 3, cy),
                    (cx, cy + radius + 3),
                    (cx - radius - 3, cy),
                ]
                halo = chem.lighten(color, 0.35)
                halo_r = radius + 6 + 2 * pulse
                halo_pts = [
                    (cx, cy - halo_r),
                    (cx + halo_r, cy),
                    (cx, cy + halo_r),
                    (cx - halo_r, cy),
                ]
                self._fdraw(field, "polygon", (*halo, 55), halo_pts)
                self._fdraw(field, "polygon", chem.darken(color, 0.5), outer)
                self._fdraw(field, "polygon", color, pts)
                self._fdraw(field, "polygon", chem.lighten(color, 0.5), pts, 2)
                ui.draw_text(
                    field,
                    label,
                    11 if len(label) <= 3 else 10,
                    label_color(color),
                    (cx_i, cy_i),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )
            else:
                radius = self.cell * 0.45
                r = int(round(radius))
                pressure_delta = float(gdef.get("pressure", 0.0) or 0.0)
                temp_delta = float(gdef.get("temp", 0.0) or 0.0)
                if pressure_delta < 0:
                    badge_kind = "down"
                    ring_col = chem.lerp_color((84, 164, 255), (196, 228, 255), pulse)
                elif temp_delta > 0:
                    badge_kind = "up"
                    ring_col = chem.lerp_color((255, 132, 62), (255, 226, 178), pulse)
                elif temp_delta < 0:
                    badge_kind = "down"
                    ring_col = chem.lerp_color((96, 200, 250), (210, 244, 255), pulse)
                else:
                    badge_kind = "plus"
                    ring_col = None
                if ring_col is not None:
                    # 调节型基团：脉冲外环 + 上下箭头角标（与纯增长基团的 “+” 角标区分）
                    self._fdraw(
                        field, "circle", (*ring_col, 190), (cx_i, cy_i), r + 4, 2
                    )
                # 柔光垫底
                self._fdraw(
                    field,
                    "circle",
                    (*chem.lighten(color, 0.25), 42),
                    (cx_i, cy_i),
                    r + 4,
                )
                draw_sphere(field, (cx, cy), radius, color)
                self._fdraw(
                    field, "circle", chem.lighten(color, 0.55), (cx_i, cy_i), r + 1, 2
                )
                self._draw_badge(field, cx_i + r - 3, cy_i - r + 3, badge_kind)
                label = PRETTY_GROUP_LABELS.get(label, label)
                if len(label) <= 2:
                    font_size = 13
                elif len(label) == 3:
                    font_size = 11
                elif len(label) == 4:
                    font_size = 9
                else:
                    font_size = 7
                ui.draw_text(
                    field,
                    label,
                    font_size,
                    label_color(color),
                    (cx_i, cy_i + 1),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )

    def _draw_drops(self, field: pygame.Surface, model: GameModel) -> None:
        """对手蛇解体后的离子掉落：安全离子（绿虚线环 + “+”）与易爆强离子
        （倒计时弧 + “!”）。"""
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 9.0)
        drop_cfg = model.cfg["opponent"].get("drop", {})
        fuse_max = max(1e-6, float(drop_cfg.get("volatile_fuse", 1.8)))
        for drop in model.drops:
            if not self._in_view(drop.x, drop.y):
                continue
            idef = chem.OPPONENT_IONS.get(drop.ion, chem.OPPONENT_IONS["Na"])
            color: RGB = tuple(idef["color"])  # type: ignore[assignment]
            cx, cy = self._cc(drop.x, drop.y)
            cx_i, cy_i = int(round(cx)), int(round(cy))
            r = int(round(self.cell * 0.34))
            if drop.fuse >= 0.0:
                ratio = max(0.0, min(1.0, drop.fuse / fuse_max))
                glow = pygame.Surface((r * 2 + 28, r * 2 + 28), pygame.SRCALPHA)
                gc = glow.get_width() // 2
                pygame.draw.circle(
                    glow, (255, 96, 70, int(56 + 36 * pulse)), (gc, gc), r + 9
                )
                field.blit(glow, (cx_i - gc, cy_i - gc))
                ring_col = chem.lerp_color((255, 86, 66), (255, 232, 150), pulse)
                self._fdraw(field, "circle", ring_col, (cx_i, cy_i), r + 6, 3)
                arc_r = r + 10
                rect = pygame.Rect(cx_i - arc_r, cy_i - arc_r, 2 * arc_r, 2 * arc_r)
                start = -math.pi / 2
                self._fdraw(
                    field,
                    "arc",
                    (255, 240, 168),
                    rect,
                    start,
                    max(start + 0.02, start + math.tau * ratio),
                    3,
                )
                self._draw_badge(field, cx_i + r, cy_i - r, "alert")
            else:
                ring_r = r + 6
                for j in range(8):
                    a0 = j * math.tau / 8 + self.fx_time * 0.6
                    a1 = a0 + math.tau / 8 * 0.55
                    self._fdraw(
                        field,
                        "arc",
                        (150, 245, 185),
                        pygame.Rect(
                            cx_i - ring_r, cy_i - ring_r, ring_r * 2, ring_r * 2
                        ),
                        a0,
                        a1,
                        2,
                    )
                self._draw_badge(field, cx_i + r, cy_i - r, "plus")
            draw_sphere(field, (cx, cy), float(r), color)
            self._fdraw(
                field, "circle", chem.lighten(color, 0.5), (cx_i, cy_i), r + 1, 2
            )
            symbol = str(idef["symbol"])
            ui.draw_text(
                field,
                symbol,
                12 if len(symbol) <= 2 else 10,
                label_color(color),
                (cx_i, cy_i),
                anchor="center",
                bold=True,
                shadow=False,
            )

    def _draw_impurities(self, field: pygame.Surface, model: GameModel) -> None:
        """高能结合生成的杂质区：紫灰色冒泡污渍，随时间消散。"""
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 5.0)
        for impurity in model.impurities:
            if not self._in_view(
                impurity.x, impurity.y, int(impurity.radius * self.cell) + 14
            ):
                continue
            fade = max(0.0, min(1.0, impurity.ttl / max(0.4, impurity.total * 0.35)))
            if fade <= 0.02:
                continue
            cx, cy = self._cc(impurity.x, impurity.y)
            cx_i, cy_i = int(round(cx)), int(round(cy))
            radius_px = max(8.0, impurity.radius * self.cell)
            side = int(radius_px * 2) + 14
            layer = pygame.Surface((side, side), pygame.SRCALPHA)
            c = side // 2
            pygame.draw.circle(
                layer, (122, 84, 184, int(88 * fade)), (c, c), int(radius_px)
            )
            for j in range(5):
                ang = j * math.tau / 5 + impurity.x * 0.9 + self.fx_time * 0.5
                dist = radius_px * (0.25 + 0.34 * (((j * 3) % 4) / 3.0))
                bx = c + math.cos(ang) * dist
                by = c + math.sin(ang) * dist - 2.0 * math.sin(self.fx_time * 3.0 + j)
                br = max(2, int(radius_px * (0.20 + 0.05 * pulse)))
                pygame.draw.circle(
                    layer, (182, 138, 240, int(150 * fade)), (int(bx), int(by)), br
                )
                pygame.draw.circle(
                    layer, (234, 216, 255, int(196 * fade)), (int(bx), int(by)), br, 1
                )
            pygame.draw.circle(
                layer,
                (200, 162, 252, int(190 * fade)),
                (c, c),
                int(radius_px),
                2,
            )
            layer.set_alpha(int(255 * fade))
            field.blit(layer, (cx_i - c, cy_i - c))

    # ------------------------------------------------------------ 成对反应物

    def _draw_fh_pairs(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        kinds = settings["fh"]["kinds"]
        for pair in model.fh_pairs:
            if not (
                self._in_view(pair.fx, pair.fy, 40)
                or self._in_view(pair.hx, pair.hy, 40)
            ):
                continue
            kcfg = kinds.get(pair.kind, kinds.get("hf", {}))
            fuse_time = max(1e-6, float(kcfg.get("fuse_time", 0.5)))
            mode = str(kcfg.get("mode", "explosion"))
            a_raw = str(kcfg.get("a", "F"))
            b_raw = str(kcfg.get("b", "H"))
            fx, fy = self._cc(pair.fx, pair.fy)
            hx, hy = self._cc(pair.hx, pair.hy)
            mid_x, mid_y = (fx + hx) / 2.0, (fy + hy) / 2.0
            if pair.fuse < 0.0:
                tie_col = (
                    (206, 234, 132, 170) if mode == "gas" else (235, 244, 252, 150)
                )
                self._draw_dashed_line(
                    field, (int(fx), int(fy)), (int(hx), int(hy)), tie_col
                )
            else:
                progress = 1.0 - max(0.0, pair.fuse) / fuse_time
                flicker = 0.5 + 0.5 * math.sin(self.fx_time * 24.0)
                radius = int(12 + 24 * flicker + 16 * progress)
                if mode == "gas":
                    ring_col = (190, 236, 100, 190)
                    core_col = (224, 246, 140, 150)
                else:
                    ring_col = (255, 96, 72, 180)
                    core_col = (255, 190, 120, 150)
                self._fdraw(
                    field, "circle", ring_col, (int(mid_x), int(mid_y)), radius, 3
                )
                self._fdraw(
                    field,
                    "circle",
                    core_col,
                    (int(mid_x), int(mid_y)),
                    max(3, radius // 3),
                )
            for bx, by, raw in ((fx, fy, a_raw), (hx, hy, b_raw)):
                label = FORMULA_LABELS.get(raw, raw)
                if raw in settings["strongs"]:
                    fill: RGB = tuple(settings["strongs"][raw]["color"])  # type: ignore[assignment]
                else:
                    fill = chem.HAZARD_COLORS.get(raw, (214, 222, 232))
                bx_i, by_i = int(bx), int(by)
                br = 13 if len(label) <= 2 else 16
                self._fdraw(field, "circle", (10, 16, 26, 235), (bx_i, by_i), br + 2)
                self._fdraw(field, "circle", fill, (bx_i, by_i), br)
                self._fdraw(field, "circle", (255, 255, 255, 225), (bx_i, by_i), br, 2)
                font_size = 14 if len(label) <= 2 else (11 if len(label) <= 3 else 10)
                ui.draw_text(
                    field,
                    label,
                    font_size,
                    label_color(fill),
                    (bx_i, by_i),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )

    # ------------------------------------------------------------ 危险品

    def _hazard_cycle(self, kind: str, hz: dict[str, Any]) -> float:
        if kind == "alkali":
            return float(hz["alkali"]["warning"])
        if kind == "mg":
            return float(hz["mg"]["warning"])
        if kind == "p4":
            return float(hz["p4"]["fuse"])
        if kind == "na2o2":
            return float(hz["na2o2"]["warning"])
        if kind == "ng":
            return float(hz["ng"]["fuse"])
        if kind == "he":
            return float(hz["he"]["warning"])
        if kind == "dryice":
            return float(hz["dryice"]["life"])
        if kind in ("br2", "fuel", "toxic"):
            return float(hz[kind]["warning"])
        return 1.0

    def _draw_hazards(self, field: pygame.Surface, model: GameModel) -> None:
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 6.0)
        hz_cfg = model.cfg["hazards"]
        for hazard in model.hazards:
            if not self._in_view(hazard.x, hazard.y):
                continue
            color = chem.HAZARD_COLORS.get(hazard.type_id, (222, 228, 238))
            cx, cy = self._cc(hazard.x, hazard.y)
            cx_i, cy_i = int(cx), int(cy)
            label = HAZARD_LABELS.get(hazard.type_id, hazard.type_id)
            badge_r = 17 if len(label) <= 4 else 18
            if hazard.timer >= 0.0:
                cycle = max(1e-6, self._hazard_cycle(hazard.kind, hz_cfg))
                ratio = max(0.0, min(1.0, hazard.timer / cycle))
                self._fdraw(
                    field, "circle", (255, 120, 70), (cx_i, cy_i), badge_r + 6, 2
                )
                arc_r = badge_r + 9
                rect = pygame.Rect(cx_i - arc_r, cy_i - arc_r, 2 * arc_r, 2 * arc_r)
                end = -math.pi / 2 + math.tau * ratio
                self._fdraw(
                    field,
                    "arc",
                    (255, 222, 130),
                    rect,
                    -math.pi / 2,
                    max(-math.pi / 2 + 0.02, end),
                    3,
                )
            elif hazard.kind == "ng":
                # 已进入近炸引信范围前的警戒圈（接触/靠近触发）
                ring = chem.lerp_color((255, 104, 86), (255, 196, 150), pulse)
                radius = badge_r + 4 + int(3 * pulse)
                self._fdraw(field, "circle", ring, (cx_i, cy_i), radius, 2)
                self._fdraw(field, "circle", (255, 130, 96, 60), (cx_i, cy_i), radius)
            elif hazard.kind in ("p4", "mn2o7", "cro3"):
                ring = chem.lerp_color(chem.darken(color, 0.85), (255, 232, 176), pulse)
                self._fdraw(
                    field, "circle", ring, (cx_i, cy_i), badge_r + 4 + int(2 * pulse), 2
                )
            fill = chem.darken(color, 0.82)
            self._fdraw(field, "circle", (10, 16, 26), (cx_i, cy_i), badge_r + 2)
            self._fdraw(field, "circle", fill, (cx_i, cy_i), badge_r)
            self._fdraw(field, "circle", color, (cx_i, cy_i), badge_r, 2)
            font_size = (
                13
                if len(label) <= 2
                else (12 if len(label) == 3 else (11 if len(label) == 4 else 10))
            )
            ui.draw_text(
                field,
                label,
                font_size,
                label_color(fill),
                (cx_i, cy_i),
                anchor="center",
                bold=True,
                shadow=False,
            )

    # ------------------------------------------------------------ 固相/液相介质元素

    def _draw_particles(self, field: pygame.Surface, model: GameModel) -> None:
        """液相微粒：琥珀色发光小球，轻微上下浮动与脉冲光晕。"""
        for index, particle in enumerate(model.particles):
            if not self._in_view(particle.x, particle.y):
                continue
            cx, cy = self._cc(particle.x, particle.y)
            cy += math.sin(self.fx_time * 3.2 + index * 1.7) * 2.0
            cx_i, cy_i = int(round(cx)), int(round(cy))
            pulse = 0.5 + 0.5 * math.sin(self.fx_time * 5.0 + index * 0.9)
            glow_r = int(self.cell * 0.34 + 2 * pulse)
            glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (255, 176, 92, 48), (glow_r, glow_r), glow_r)
            field.blit(glow, (cx_i - glow_r, cy_i - glow_r))
            draw_sphere(field, (cx, cy), self.cell * 0.19, (255, 196, 120))
            ring_c = chem.lerp_color((255, 150, 70), (255, 240, 200), pulse)
            self._fdraw(
                field,
                "circle",
                ring_c,
                (cx_i, cy_i),
                int(round(self.cell * 0.23)) + 1,
                1,
            )

    @staticmethod
    def _obstacle_shape(
        cx: float, cy: float, r: float, variant: int
    ) -> tuple[list[tuple[float, float]], list[tuple[float, float]], RGB, RGB]:
        """返回障碍晶体轮廓（体/顶面/基色/亮色）。"""
        if variant == 0:
            body = [
                (cx - r * 0.86, cy - r * 0.68),
                (cx + r * 0.68, cy - r * 0.86),
                (cx + r * 0.86, cy + r * 0.68),
                (cx - r * 0.68, cy + r * 0.86),
            ]
            top = [
                body[0],
                body[1],
                (cx + r * 0.24, cy - r * 0.32),
                (cx - r * 0.52, cy - r * 0.20),
            ]
            return body, top, (122, 148, 176), (178, 204, 230)
        if variant == 1:
            body = hex_points(cx, cy, r)
            top = [body[3], body[4], body[5], (cx, cy)]
            return body, top, (110, 140, 176), (164, 196, 228)
        body = [
            (cx, cy - r),
            (cx + r * 0.82, cy - r * 0.08),
            (cx + r * 0.52, cy + r * 0.86),
            (cx - r * 0.52, cy + r * 0.86),
            (cx - r * 0.82, cy - r * 0.08),
        ]
        top = [body[4], body[0], body[1], (cx, cy + r * 0.12)]
        return body, top, (134, 146, 172), (192, 202, 226)

    def _draw_obstacles(self, field: pygame.Surface, model: GameModel) -> None:
        """固相析出障碍：三种冷色矿物晶块（顶面高光 + 暗边 + 脉冲描边）。"""
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 2.4)
        for obstacle in model.obstacles:
            if not self._in_view(obstacle.x, obstacle.y):
                continue
            cx, cy = self._cc(obstacle.x, obstacle.y)
            body, top, base_col, hi_col = self._obstacle_shape(
                cx, cy, self.cell * 0.42, int(obstacle.variant) % OBSTACLE_VARIANTS
            )
            shadow = [(px + 2.5, py + 3.0) for px, py in body]
            self._fdraw(field, "polygon", (16, 26, 42, 120), shadow)
            self._fdraw(field, "polygon", base_col, body)
            fill = chem.lerp_color(base_col, hi_col, 0.35 + 0.30 * pulse)
            self._fdraw(field, "polygon", fill, top)
            edge = chem.lerp_color((58, 78, 104), (156, 194, 228), pulse)
            self._fdraw(field, "polygon", edge, body, 2)
            hx0, hy0 = body[0]
            self._fdraw(
                field,
                "line",
                (238, 247, 255),
                (int(hx0 + 4), int(hy0 + 6)),
                (int(hx0 + 4), int(hy0 + 14)),
                2,
            )

    def _draw_gate_halos(self, field: pygame.Surface, model: GameModel) -> None:
        """答题墙触发判定圈：围绕三扇门格的胶囊形暗色光圈，仅待触发时显示。"""
        radius = max(
            8.0,
            float(model.cfg.get("medium", {}).get("gate_trigger_radius", 3.0))
            * self.cell,
        )
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 4.0)
        base = GATE_COLORS["idle"]
        for wall in model.gate_walls:
            if wall.state != "idle" or model.active_gate is wall or not wall.gates:
                continue
            if not any(
                self._in_view(gx, gy, int(radius) + 30) for gx, gy in wall.gates
            ):
                continue
            self._draw_gate_halo(field, wall, radius, pulse, base)

    def _halo_base_layer(
        self,
        width: int,
        height: int,
        lx0: int,
        ly0: int,
        lx1: int,
        ly1: int,
        radius: float,
        base: RGB,
    ) -> pygame.Surface:
        """光圈底层的静态部分：尺寸与半径不变时复用同一张表面（手机端明显省 CPU）。"""
        key = (width, height, lx0, ly0, lx1, ly1, int(radius), base)
        cached = self._halo_cache.get(key)
        if cached is not None:
            return cached
        layer = pygame.Surface((width, height), pygame.SRCALPHA)

        def capsule(rad: float) -> pygame.Rect:
            rr = int(round(rad))
            return pygame.Rect(
                int(round(min(lx0, lx1))) - rr,
                int(round(min(ly0, ly1))) - rr,
                int(round(abs(lx1 - lx0))) + 2 * rr,
                int(round(abs(ly1 - ly0))) + 2 * rr,
            )

        for extra, alpha in ((12.0, 10), (7.0, 16), (3.0, 24), (0.0, 32)):
            rad = radius + extra
            pygame.draw.rect(
                layer,
                (*base, alpha),
                capsule(rad),
                border_radius=int(round(rad)),
            )
        if len(self._halo_cache) >= 8:
            self._halo_cache.clear()
        self._halo_cache[key] = layer
        return layer

    def _draw_gate_halo(
        self,
        field: pygame.Surface,
        wall: GateWall,
        radius: float,
        pulse: float,
        base: RGB,
    ) -> None:
        x0, y0 = self._cc(wall.gates[0][0], wall.gates[0][1])
        x1, y1 = self._cc(wall.gates[-1][0], wall.gates[-1][1])
        margin = 16
        left = int(math.floor(min(x0, x1) - radius - margin))
        top = int(math.floor(min(y0, y1) - radius - margin))
        width = int(math.ceil(max(x0, x1) + radius + margin)) - left
        height = int(math.ceil(max(y0, y1) + radius + margin)) - top
        lx0, ly0 = x0 - left, y0 - top
        lx1, ly1 = x1 - left, y1 - top
        layer = self._halo_base_layer(width, height, lx0, ly0, lx1, ly1, radius, base)
        field.blit(layer, (left, top))

        def capsule(rad: float) -> pygame.Rect:
            rr = int(round(rad))
            return pygame.Rect(
                int(round(min(lx0, lx1))) - rr,
                int(round(min(ly0, ly1))) - rr,
                int(round(abs(lx1 - lx0))) + 2 * rr,
                int(round(abs(ly1 - ly0))) + 2 * rr,
            )

        # 只有脉冲描边逐帧变化，直接画在场地表面（按底色预混，省一张全层表面）
        self._fdraw(
            field,
            "rect",
            (*base, int(round(96 + 44 * pulse))),
            capsule(radius).move(left, top),
            width=2,
            border_radius=int(round(radius)),
            sample=(left + width * 0.5, top + height * 0.5),
        )
        self._fdraw(
            field,
            "rect",
            (*base, int(round(34 + 16 * pulse))),
            capsule(radius - 6.0).move(left, top),
            width=1,
            border_radius=max(4, int(round(radius - 6.0))),
            sample=(left + width * 0.5, top + height * 0.5),
        )

    def _draw_gate_walls(self, field: pygame.Surface, model: GameModel) -> None:
        """三扉门答题墙：两端晶块间的连轨 + 三扇门格（A/B/C），近身时金色脉冲。"""
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 6.0)
        for wall in model.gate_walls:
            cells = [*wall.ends[:1], *wall.gates, *wall.ends[1:]]
            if not cells:
                continue
            if not any(self._in_view(gx, gy, self.cell * 2) for gx, gy in cells):
                continue
            centers = [self._cc(gx, gy) for gx, gy in cells]
            for i in range(len(centers) - 1):
                draw_bond(field, centers[i], centers[i + 1], (88, 118, 154), width=6)
            active = model.active_gate is wall
            if active:
                base_col = chem.lerp_color(
                    GATE_COLORS["active"], (255, 252, 232), 0.45 * pulse
                )
                fill_col = (86, 74, 36)
            else:
                base_col = GATE_COLORS["idle"]
                fill_col = (36, 62, 96)
            for index, gate in enumerate(wall.gates):
                gx, gy = self._cc(gate[0], gate[1])
                half = int(self.cell * 0.42)
                rect = pygame.Rect(int(gx) - half, int(gy) - half, half * 2, half * 2)
                ui.draw_panel(
                    field,
                    rect,
                    fill=fill_col,
                    border=base_col,
                    radius=8,
                    alpha=214 if active else 186,
                    border_width=2,
                )
                letter = (
                    quiz.OPTION_LETTERS[index]
                    if index < len(quiz.OPTION_LETTERS)
                    else "?"
                )
                ui.draw_text(
                    field,
                    letter,
                    16,
                    base_col,
                    rect.center,
                    anchor="center",
                    bold=True,
                    shadow=False,
                )

    # ------------------------------------------------------------ 离子对手蛇

    def _draw_opponents(self, field: pygame.Surface, model: GameModel) -> None:
        interval = max(1e-6, float(model.opponent_interval))
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 8.0)
        mcfg = model.cfg.get("medium", {})
        stage = model.medium_stage
        for opponent in model.opponents:
            cells = opponent.cells
            n = len(cells)
            if n == 0:
                continue
            if not any(self._in_view(sx, sy) for sx, sy in cells):
                continue
            t = max(0.0, min(1.0, float(opponent.move_acc) / interval))
            dx, dy = opponent.direction
            hx0, hy0 = cells[0]
            tx, ty = hx0 + dx, hy0 + dy
            if not (0 <= tx < self.cols and 0 <= ty < self.rows):
                tx, ty = hx0, hy0
                t = 0.0
            pts = [self._cc(hx0 + (tx - hx0) * t, hy0 + (ty - hy0) * t)]
            for i in range(1, n):
                sx, sy = cells[i]
                px, py = cells[i - 1]
                pts.append(self._cc(sx + (px - sx) * t, sy + (py - sy) * t))
            ions = opponent.ions

            # 球棍骨架
            for i in range(n - 2, -1, -1):
                draw_bond(field, pts[i], pts[i + 1], (140, 154, 180), width=7)

            # 弱键高亮：强氧化性离子之前的键（玩家蛇头穿过此处即可剪断夺取尾段）
            for idx in range(1, n):
                ion_id = ions[idx] if idx < len(ions) else ""
                idef = chem.OPPONENT_IONS.get(ion_id, {})
                if not idef.get("strong"):
                    continue
                a = pts[idx - 1]
                b = pts[idx]
                if idef.get("volatile"):
                    outer_c: RGB = (255, 100, 52)
                    bright = chem.lerp_color((255, 138, 76), (255, 244, 204), pulse)
                else:
                    outer_c = (255, 150, 60)
                    bright = chem.lerp_color((255, 198, 84), (255, 250, 214), pulse)
                self._fdraw(
                    field,
                    "line",
                    outer_c,
                    (int(a[0]), int(a[1])),
                    (int(b[0]), int(b[1])),
                    11,
                )
                self._fdraw(
                    field,
                    "line",
                    bright,
                    (int(a[0]), int(a[1])),
                    (int(b[0]), int(b[1])),
                    5,
                )
                mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
                self._fdraw(
                    field, "circle", bright, (int(mx), int(my)), int(7 + 2 * pulse), 2
                )

            # 离子球（尾→头，头部覆盖在最上层）
            for i in range(n - 1, -1, -1):
                ion_id = ions[i] if i < len(ions) else "Na"
                idef = chem.OPPONENT_IONS.get(ion_id, chem.OPPONENT_IONS["Na"])
                color: RGB = tuple(idef["color"])  # type: ignore[assignment]
                strong = bool(idef.get("strong"))
                volatile = bool(idef.get("volatile"))
                if i == 0:
                    r = self.cell * 0.38
                elif strong:
                    r = self.cell * 0.37
                else:
                    r = self.cell * 0.34
                px_i, py_i = int(round(pts[i][0])), int(round(pts[i][1]))
                if volatile:
                    # 微粒段：橙红脉冲光晕
                    glow_r = int(round(r)) + 8
                    glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
                    pygame.draw.circle(
                        glow,
                        (255, 122, 58, int(56 + 54 * pulse)),
                        (glow_r, glow_r),
                        glow_r,
                    )
                    field.blit(glow, (px_i - glow_r, py_i - glow_r))
                draw_sphere(field, pts[i], r, color)
                if volatile:
                    ring_c = chem.lerp_color((255, 96, 48), (255, 240, 180), pulse)
                    self._fdraw(
                        field,
                        "circle",
                        ring_c,
                        (px_i, py_i),
                        int(round(r)) + 2,
                        2,
                    )
                    # 引信弧：按剩余时间占比倒计时
                    timer = (
                        float(opponent.vol_timers[i])
                        if i < len(opponent.vol_timers)
                        else 0.0
                    )
                    if timer > 0.0 and stage in ("liquid", "gas"):
                        fuse_max = float(
                            mcfg.get(
                                (
                                    "micro_fuse_gas"
                                    if stage == "gas"
                                    else "micro_fuse_liquid"
                                ),
                                3.0 if stage == "gas" else 6.0,
                            )
                        )
                        ratio = max(0.0, min(1.0, timer / max(0.1, fuse_max)))
                        arc_r = int(round(r)) + 5
                        arc_rect = pygame.Rect(
                            px_i - arc_r, py_i - arc_r, arc_r * 2, arc_r * 2
                        )
                        arc_col = chem.lerp_color((255, 92, 60), (255, 226, 140), ratio)
                        if ratio >= 0.995:
                            self._fdraw(
                                field, "circle", arc_col, (px_i, py_i), arc_r, 2
                            )
                        elif ratio > 0.02:
                            self._fdraw(
                                field,
                                "arc",
                                arc_col,
                                arc_rect,
                                math.pi / 2.0,
                                math.pi / 2.0 + math.tau * ratio,
                                3,
                            )
                elif strong:
                    self._fdraw(
                        field,
                        "circle",
                        chem.lighten(color, 0.55),
                        (px_i, py_i),
                        int(round(r)) + 2,
                        2,
                    )
                elif i > 0 and idef.get("active"):
                    # 活性离子：氧化剂橙红、还原剂冰蓝的脉冲警戒环
                    role = chem.redox_role(ion_id)
                    if role == "oxidizer":
                        ring_c = chem.lerp_color((255, 132, 78), (255, 236, 190), pulse)
                    elif role == "reducer":
                        ring_c = chem.lerp_color((98, 176, 255), (222, 242, 255), pulse)
                    else:
                        ring_c = chem.lerp_color(
                            (220, 200, 130), (255, 248, 220), pulse
                        )
                    rr = int(round(r)) + 4 + int(2 * pulse)
                    self._fdraw(field, "circle", ring_c, (px_i, py_i), rr, 2)
                symbol = str(idef["symbol"])
                ui.draw_text(
                    field,
                    symbol,
                    12 if len(symbol) <= 2 else 10,
                    label_color(color),
                    (px_i, py_i),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )

            # 头部双眼
            hx, hy = pts[0]
            px, py = -dy, dx
            for side_sign in (-1, 1):
                ex = int(hx + dx * 6.5 + px * 6.5 * side_sign)
                ey = int(hy + dy * 6.5 + py * 6.5 * side_sign)
                self._fdraw(field, "circle", (16, 22, 32), (ex, ey), 3)
                self._fdraw(field, "circle", (255, 255, 255), (ex - 1, ey - 1), 1)

    # ------------------------------------------------------------ 玩家碳链

    def _online_alpha(self) -> float:
        """加入者端快照间插值系数（0→1 随时间逼近下一帧）。"""
        if self._online_snap_interval <= 0.0:
            return 1.0
        return max(0.0, min(1.0, self._online_snap_age / self._online_snap_interval))

    def _blend_points(
        self,
        prev: list[tuple[int, int]],
        pts: list[tuple[float, float]],
        alpha: float,
    ) -> list[tuple[float, float]]:
        """加入者端平滑：从上一帧快照网格位置向当前快照位置插值，跨格过大则直接落位。"""
        if len(prev) != len(pts):
            return pts
        a = max(0.0, min(1.0, alpha))
        if a <= 0.0:
            return pts
        out: list[tuple[float, float]] = []
        for (gx, gy), (cx, cy) in zip(prev, pts, strict=True):
            ox, oy = self._cc(gx, gy)
            if abs(ox - cx) + abs(oy - cy) > 2.2 * self.cell:
                return pts
            out.append((ox + (cx - ox) * a, oy + (cy - oy) * a))
        return out

    def _rival_points(self, model: GameModel) -> list[tuple[float, float]]:
        """对手蛇的绘制锚点：房主端按 move_acc 插值，加入者端按快照混合。"""
        rival = model.rival
        if rival is None or not rival.segments:
            return []
        segments = rival.segments
        n = len(segments)
        if self.online_role == "guest":
            raw = [self._cc(s.x, s.y) for s in segments]
            if self._online_prev_rival:
                return self._blend_points(
                    self._online_prev_rival, raw, self._online_alpha()
                )
            return raw
        t = max(0.0, min(1.0, float(rival.move_acc)))
        dx, dy = rival.direction
        if model.state == "running" and rival.pending_dirs:
            dx, dy = rival.pending_dirs[0]
        hx, hy = segments[0].x, segments[0].y
        tx, ty = hx + dx, hy + dy
        if model.state == "game_over" or not (
            0 <= tx < self.cols and 0 <= ty < self.rows
        ):
            tx, ty, t_head = hx, hy, 0.0
        else:
            t_head = t
        pts = [self._cc(hx + (tx - hx) * t_head, hy + (ty - hy) * t_head)]
        for i in range(1, n):
            sx, sy = segments[i].x, segments[i].y
            px, py = segments[i - 1].x, segments[i - 1].y
            pts.append(self._cc(sx + (px - sx) * t, sy + (py - sy) * t))
        return pts

    def _rival_dead(self, model: GameModel) -> bool:
        if self.mode != "online":
            return False
        dead_role = "guest" if self.online_role == "host" else "host"
        return dead_role in model.online_dead

    def _draw_rival(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        """对手碳链：橙红色分子蛇，出局后去饱和。"""
        rival = model.rival
        if rival is None or not rival.segments:
            return
        groups = settings["groups"]
        threshold = float(settings["steric"]["crowd_threshold"])
        segments = rival.segments
        n = len(segments)
        pts = self._rival_points(model)
        if not pts:
            return
        if not any(self._in_view_px(px, py) for px, py in pts):
            return
        color = ONLINE_RIVAL_COLOR
        if self._rival_dead(model):
            color = chem.lerp_color(color, ONLINE_DEAD_TINT, 0.62)
        head_size = int(round(self.cell * 1.50))

        for i in range(n - 1, 0, -1):
            if not self._in_view_px(pts[i][0], pts[i][1]):
                continue
            r = self._atom_radius(i, n)
            sx, sy = pts[i][0], pts[i][1] + self.cell * 0.13
            for wf, hf, alpha in ((1.02, 1.16, 26), (0.80, 0.90, 44)):
                w = r * 2.0 * wf
                h = r * hf
                self._fdraw(
                    field,
                    "ellipse",
                    (6, 10, 24, alpha),
                    pygame.Rect(
                        int(round(sx - w / 2)),
                        int(round(sy - h / 2)),
                        int(round(w)),
                        int(round(h)),
                    ),
                )

        for i in range(n - 2, -1, -1):
            if not (
                self._in_view_px(pts[i][0], pts[i][1], 16)
                or self._in_view_px(pts[i + 1][0], pts[i + 1][1], 16)
            ):
                continue
            ratio = i / max(1, n - 1)
            bond_color = chem.lerp_color(color, (232, 240, 252), 0.45)
            bond_color = chem.lerp_color(
                bond_color, chem.darken(bond_color, 0.52), 0.38 * ratio
            )
            width = max(6, int(round(self.cell * (0.34 - 0.10 * ratio))))
            draw_bond(field, pts[i], pts[i + 1], bond_color, width=width)

        for i in range(n - 1, 0, -1):
            if not self._in_view_px(pts[i][0], pts[i][1]):
                continue
            ratio = i / max(1, n - 1)
            atom_col = chem.lerp_color(color, (232, 240, 252), 0.06 + 0.20 * ratio)
            draw_sphere(field, pts[i], self._atom_radius(i, n), atom_col)
            group = segments[i].group
            if group and group in groups:
                gdef = groups[group]
                if gdef.get("attach") == "main":
                    gcolor: RGB = tuple(gdef["color"])  # type: ignore[assignment]
                    raw_label = str(gdef["label"])
                    glabel = PRETTY_GROUP_LABELS.get(raw_label, raw_label)
                    cxi, cyi = int(round(pts[i][0])), int(round(pts[i][1]))
                    r_atom = int(round(self._atom_radius(i, n)))
                    self._fdraw(field, "circle", gcolor, (cxi, cyi), r_atom + 1, 2)
                    if len(glabel) <= 2:
                        gfont = 10
                    elif len(glabel) == 3:
                        gfont = 9
                    else:
                        gfont = 8
                    ui.draw_text(
                        field,
                        glabel,
                        gfont,
                        label_color(atom_col),
                        (cxi, cyi),
                        anchor="center",
                        bold=True,
                    )

        group_r = max(5.5, self.cell * 0.21)
        for i in range(1, n):
            seg = segments[i]
            group = seg.group
            if not group or group not in groups:
                continue
            gdef = groups[group]
            if gdef.get("attach") != "side":
                continue
            if not self._in_view_px(pts[i][0], pts[i][1]):
                continue
            gcolor = tuple(gdef["color"])  # type: ignore[assignment]
            ahead = pts[i - 1]
            behind = pts[i + 1] if i + 1 < n else pts[i]
            tx = ahead[0] - behind[0]
            ty = ahead[1] - behind[1]
            tlen = math.hypot(tx, ty)
            if tlen < 1e-3:
                tx, ty = float(rival.direction[0]), float(rival.direction[1])
            else:
                tx /= tlen
                ty /= tlen
            perp_x, perp_y = -ty, tx
            side_sign = 1 if i % 2 else -1
            base_r = self._atom_radius(i, n)
            offset = base_r + group_r * 0.72
            ax = pts[i][0] + perp_x * side_sign * offset
            ay = pts[i][1] + perp_y * side_sign * offset
            crowded_here = self._segment_crowded(segments, i, groups, threshold)
            draw_bond(field, pts[i], (ax, ay), chem.darken(gcolor, 0.52), width=4)
            draw_group_branch(
                field,
                (ax, ay),
                (perp_x * side_sign, perp_y * side_sign),
                group_r,
                group,
                gcolor,
                crowded=crowded_here,
                pulse=0.5 + 0.5 * math.sin(self.fx_time * 10.0),
            )

        head_x, head_y = pts[0]
        draw_molecule_head(
            field,
            (head_x, head_y),
            head_size,
            ONLINE_RIVAL_SKIN,
            color,
            direction=rival.direction,
            time=self.fx_time,
        )

    def _snake_points(self, model: GameModel) -> list[tuple[float, float]]:
        segments = model.segments
        n = len(segments)
        if (
            self.mode == "online"
            and self.online_role == "guest"
            and self._online_prev_own
        ):
            raw = [self._cc(s.x, s.y) for s in segments]
            return self._blend_points(self._online_prev_own, raw, self._online_alpha())
        t = max(0.0, min(1.0, float(model.move_acc)))
        dx, dy = model.direction
        # 下一次移动要执行的转向提前反映到蛇头插值上，避免转向瞬间“跳头”
        if model.state == "running" and model.pending_dirs:
            dx, dy = model.pending_dirs[0]
        hx, hy = segments[0].x, segments[0].y
        tx, ty = hx + dx, hy + dy
        if model.state == "game_over" or not (
            0 <= tx < self.cols and 0 <= ty < self.rows
        ):
            tx, ty, t_head = hx, hy, 0.0
        else:
            t_head = t
        pts = [self._cc(hx + (tx - hx) * t_head, hy + (ty - hy) * t_head)]
        for i in range(1, n):
            sx, sy = segments[i].x, segments[i].y
            px, py = segments[i - 1].x, segments[i - 1].y
            pts.append(self._cc(sx + (px - sx) * t, sy + (py - sy) * t))
        return pts

    def _atom_radius(self, i: int, n: int) -> float:
        ratio = i / max(1, n - 1)
        return self.cell * 0.43 * (1.0 - 0.24 * ratio)

    @staticmethod
    def _segment_crowded(
        segments: list[Any],
        i: int,
        groups: dict[str, Any],
        threshold: float,
    ) -> bool:
        seg = segments[i]
        if not seg.group:
            return False
        gdef = groups.get(seg.group, {})
        if gdef.get("attach") != "side":
            return False
        steric = float(gdef.get("steric", 0))
        for j in (i - 1, i + 1):
            if not (0 <= j < len(segments)):
                continue
            other = segments[j].group
            if not other or other not in groups:
                continue
            odef = groups[other]
            if odef.get("attach") != "side":
                continue
            if steric + float(odef.get("steric", 0)) >= threshold:
                return True
        return False

    def _draw_snake(
        self, field: pygame.Surface, model: GameModel, settings: dict[str, Any]
    ) -> None:
        groups = settings["groups"]
        threshold = float(settings["steric"]["crowd_threshold"])
        skin_id, skin_color = self._skin()
        if self.mode == "online" and self.online_role in model.online_dead:
            skin_color = chem.lerp_color(skin_color, ONLINE_DEAD_TINT, 0.62)
        segments = model.segments
        n = len(segments)
        pts = self._snake_points(model)
        if not any(self._in_view_px(px, py) for px, py in pts):
            return
        consuming = model.consuming_timer > 0.0
        consume_pulse = 0.5 + 0.5 * math.sin(self.fx_time * 10.0)
        burning = model.burning_timer > 0.0
        flammable = model.flammable_timer > 0.0
        burn_pulse = 0.5 + 0.5 * math.sin(self.fx_time * 14.0)
        toxic_level = model.toxicity_level

        def tint(col: RGB, amount: float) -> RGB:
            if burning:
                k = min(0.85, amount + 0.35 * burn_pulse)
                return chem.lerp_color(col, (255, 120, 52), k)
            if consuming:
                return chem.lerp_color(col, (255, 100, 74), amount)
            if flammable:
                return chem.lerp_color(col, (255, 168, 96), amount * 0.45)
            if toxic_level >= 2:
                return chem.lerp_color(col, (150, 92, 214), amount * 0.55)
            if toxic_level == 1:
                return chem.lerp_color(col, (128, 196, 118), amount * 0.30)
            return col

        head_size = int(round(self.cell * 1.50))

        # 0) 柔和投影：椭圆分层，给球体与蛇头一点落地感
        for i in range(n - 1, 0, -1):
            if not self._in_view_px(pts[i][0], pts[i][1]):
                continue
            r = self._atom_radius(i, n)
            sx, sy = pts[i][0], pts[i][1] + self.cell * 0.13
            for wf, hf, alpha in ((1.02, 1.16, 26), (0.80, 0.90, 44)):
                w = r * 2.0 * wf
                h = r * hf
                self._fdraw(
                    field,
                    "ellipse",
                    (6, 10, 24, alpha),
                    pygame.Rect(
                        int(round(sx - w / 2)),
                        int(round(sy - h / 2)),
                        int(round(w)),
                        int(round(h)),
                    ),
                )
        hx0, hy0 = pts[0][0], pts[0][1] + self.cell * 0.18
        for scale, alpha in ((1.08, 24), (0.80, 44)):
            w = head_size * 1.08 * scale
            h = head_size * 0.56 * scale
            self._fdraw(
                field,
                "ellipse",
                (6, 10, 24, alpha),
                pygame.Rect(
                    int(round(hx0 - w / 2)),
                    int(round(hy0 - h / 2)),
                    int(round(w)),
                    int(round(h)),
                ),
            )

        # 1) 球棍键（连接每一对相邻节段，含头-颈）
        for i in range(n - 2, -1, -1):
            if not (
                self._in_view_px(pts[i][0], pts[i][1], 16)
                or self._in_view_px(pts[i + 1][0], pts[i + 1][1], 16)
            ):
                continue
            ratio = i / max(1, n - 1)
            bond_color = chem.lerp_color(skin_color, (232, 240, 252), 0.45)
            bond_color = chem.lerp_color(
                bond_color, chem.darken(bond_color, 0.52), 0.38 * ratio
            )
            bond_color = tint(bond_color, 0.40)
            width = max(6, int(round(self.cell * (0.34 - 0.10 * ratio))))
            draw_bond(field, pts[i], pts[i + 1], bond_color, width=width)

        # 2) 身体原子球（由尾至颈绘制，尾端渐细）
        for i in range(n - 1, 0, -1):
            if not self._in_view_px(pts[i][0], pts[i][1]):
                continue
            ratio = i / max(1, n - 1)
            atom_col = chem.lerp_color(skin_color, (232, 240, 252), 0.06 + 0.20 * ratio)
            atom_col = tint(atom_col, 0.30 + 0.24 * consume_pulse)
            draw_sphere(field, pts[i], self._atom_radius(i, n), atom_col)
            seg = segments[i]
            group = seg.group
            if group and group in groups:
                gdef = groups[group]
                if gdef.get("attach") == "main":
                    gcolor: RGB = tuple(gdef["color"])  # type: ignore[assignment]
                    raw_label = str(gdef["label"])
                    glabel = PRETTY_GROUP_LABELS.get(raw_label, raw_label)
                    cxi, cyi = int(round(pts[i][0])), int(round(pts[i][1]))
                    r_atom = int(round(self._atom_radius(i, n)))
                    self._fdraw(field, "circle", gcolor, (cxi, cyi), r_atom + 1, 2)
                    if len(glabel) <= 2:
                        gfont = 10
                    elif len(glabel) == 3:
                        gfont = 9
                    else:
                        gfont = 8
                    ui.draw_text(
                        field,
                        glabel,
                        gfont,
                        label_color(atom_col),
                        (cxi, cyi),
                        anchor="center",
                        bold=True,
                    )

        # 3) 侧链基团：垂直于链方向向两侧空间外伸的三维球簇（贴靠主链原子）
        group_r = max(5.5, self.cell * 0.21)
        for i in range(1, n):
            seg = segments[i]
            group = seg.group
            if not group or group not in groups:
                continue
            gdef = groups[group]
            if gdef.get("attach") != "side":
                continue
            if not self._in_view_px(pts[i][0], pts[i][1]):
                continue
            gcolor = tuple(gdef["color"])  # type: ignore[assignment]
            ahead = pts[i - 1]
            behind = pts[i + 1] if i + 1 < n else pts[i]
            tx = ahead[0] - behind[0]
            ty = ahead[1] - behind[1]
            tlen = math.hypot(tx, ty)
            if tlen < 1e-3:
                tx, ty = float(model.direction[0]), float(model.direction[1])
            else:
                tx /= tlen
                ty /= tlen
            perp_x, perp_y = -ty, tx
            side_sign = 1 if i % 2 else -1
            base_r = self._atom_radius(i, n)
            offset = base_r + group_r * 0.72
            ax = pts[i][0] + perp_x * side_sign * offset
            ay = pts[i][1] + perp_y * side_sign * offset
            crowded_here = self._segment_crowded(segments, i, groups, threshold)
            draw_bond(field, pts[i], (ax, ay), chem.darken(gcolor, 0.52), width=4)
            draw_group_branch(
                field,
                (ax, ay),
                (perp_x * side_sign, perp_y * side_sign),
                group_r,
                group,
                gcolor,
                crowded=crowded_here,
                pulse=0.5 + 0.5 * math.sin(self.fx_time * 10.0),
            )

        # 4) 蛇头：分子空间填充模型，随朝向旋转
        head_x, head_y = pts[0]
        hx_i, hy_i = int(round(head_x)), int(round(head_y))
        if model.shield:
            ring_size = self.cell * 3
            c = ring_size // 2
            ring = pygame.Surface((ring_size, ring_size), pygame.SRCALPHA)
            pygame.draw.circle(ring, (140, 240, 175, 55), (c, c), int(self.cell * 0.95))
            pygame.draw.circle(
                ring, (150, 245, 185, 225), (c, c), int(self.cell * 0.95), 3
            )
            field.blit(ring, (hx_i - c, hy_i - c))
        shield_state = model.redox_shield
        if shield_state is not None and model.redox_shield_active:
            is_ox = shield_state.get("role") == "oxidizer"
            role_col: RGB = (255, 170, 110) if is_ox else (140, 206, 255)
            r_ring = int(self.cell * 1.2)
            ring_size = r_ring * 2 + 8
            c = ring_size // 2
            r_surf = pygame.Surface((ring_size, ring_size), pygame.SRCALPHA)
            pygame.draw.circle(r_surf, (*role_col, 40), (c, c), r_ring)
            pygame.draw.circle(r_surf, (*role_col, 220), (c, c), r_ring, 3)
            ratio = max(
                0.0,
                min(
                    1.0,
                    float(shield_state.get("timer", 0.0))
                    / max(1e-6, float(shield_state.get("duration", 8.0))),
                ),
            )
            pygame.draw.arc(
                r_surf,
                (255, 250, 230, 235),
                pygame.Rect(c - r_ring, c - r_ring, r_ring * 2, r_ring * 2),
                -math.pi / 2,
                -math.pi / 2 + max(0.04, math.tau * ratio),
                3,
            )
            field.blit(r_surf, (hx_i - c, hy_i - c))
        if toxic_level >= 1:
            aura_col = (170, 96, 232) if toxic_level >= 2 else (126, 210, 120)
            aura_r = int(self.cell * 1.05)
            aura = pygame.Surface((aura_r * 2 + 4, aura_r * 2 + 4), pygame.SRCALPHA)
            ac = aura_r + 2
            pygame.draw.circle(aura, (*aura_col, 84), (ac, ac), aura_r)
            pygame.draw.circle(aura, (*aura_col, 176), (ac, ac), aura_r, 2)
            field.blit(aura, (hx_i - ac, hy_i - ac))
        outline: RGB | None = None
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 8.0)
        if burning:
            outline = chem.lerp_color((255, 96, 40), (255, 224, 136), burn_pulse)
        elif flammable:
            outline = chem.lerp_color((255, 160, 70), (255, 222, 152), pulse)
        elif model.catalyst_timer > 0.0:
            outline = chem.lerp_color((255, 214, 90), (255, 250, 210), pulse)
        elif consuming:
            outline = (255, 110, 80)
        draw_molecule_head(
            field,
            (head_x, head_y),
            head_size,
            skin_id,
            skin_color,
            direction=model.direction,
            outline=outline,
            time=self.fx_time,
        )
        if model.fuse_kind:
            ratio = max(0.0, min(1.0, model.fuse_timer / max(1e-6, model.fuse_total)))
            arc_r = int(self.cell * 1.2)
            rect = pygame.Rect(hx_i - arc_r, hy_i - arc_r, 2 * arc_r, 2 * arc_r)
            base_col = (255, 92, 64) if model.fuse_kind == "azide" else (255, 156, 72)
            blink_rate = 18.0 if model.fuse_kind == "azide" else 12.0
            blink = 0.5 + 0.5 * math.sin(self.fx_time * blink_rate)
            start = -math.pi / 2
            self._fdraw(field, "arc", (54, 20, 14), rect, 0.0, math.tau, 4)
            self._fdraw(
                field,
                "arc",
                chem.lerp_color(base_col, (255, 240, 180), blink),
                rect,
                start,
                max(start + 0.03, start + math.tau * ratio),
                4,
            )
            self._draw_badge(
                field, hx_i + arc_r - 2, hy_i - arc_r + 2, "alert", radius=7
            )

    # ------------------------------------------------------------ 火焰 / 气云 / 爆炸

    def _draw_fires(self, field: pygame.Surface, model: GameModel) -> None:
        for fire in model.fires:
            if not self._in_view(
                fire.x, fire.y, int(max(8.0, fire.radius * self.cell)) + 12
            ):
                continue
            strength = max(0.0, min(1.0, fire.ttl / 0.55))
            if strength <= 0.02:
                continue
            cx, cy = self._cc(fire.x, fire.y)
            radius_px = max(6.0, fire.radius * self.cell)
            side = int(radius_px * 2) + 10
            glow = pygame.Surface((side, side), pygame.SRCALPHA)
            gc = side // 2
            flick = self.fx_time * 11.0
            layers = (
                (1.00, (255, 92, 40), 74, 0.0),
                (0.74, (255, 148, 52), 104, 1.7),
                (0.46, (255, 218, 114), 150, 3.1),
                (0.24, (255, 246, 196), 176, 4.4),
            )
            for k, col, alpha, phase in layers:
                rx = int(radius_px * k * (0.94 + 0.07 * math.sin(flick + phase)))
                ry = int(radius_px * k * (0.90 + 0.09 * math.cos(flick * 0.9 + phase)))
                if rx > 1 and ry > 1:
                    pygame.draw.ellipse(
                        glow,
                        (*col, int(alpha * strength)),
                        pygame.Rect(gc - rx, gc - ry, rx * 2, ry * 2),
                    )
            pygame.draw.circle(
                glow,
                (255, 176, 86, int(180 * strength)),
                (gc, gc),
                int(radius_px * 0.98),
                2,
            )
            field.blit(glow, (int(cx) - gc, int(cy) - gc))

    def _draw_clouds(self, field: pygame.Surface, model: GameModel) -> None:
        for cloud in model.clouds:
            if not self._in_view(
                cloud.x, cloud.y, int(max(8.0, cloud.radius * self.cell)) + 20
            ):
                continue
            elapsed = cloud.total - cloud.ttl
            fade_in = min(1.0, elapsed / 0.25 + 0.35)
            fade_out = min(1.0, cloud.ttl / 0.5)
            strength = max(0.0, min(1.0, fade_in * fade_out))
            if strength <= 0.02:
                continue
            cx, cy = self._cc(cloud.x, cloud.y)
            radius_px = max(8.0, cloud.radius * self.cell)
            side = int(radius_px * 2) + 16
            layer = pygame.Surface((side, side), pygame.SRCALPHA)
            cc = side // 2
            if cloud.kind == "o2":
                pygame.draw.circle(
                    layer,
                    (92, 190, 252, int(44 * strength)),
                    (cc, cc),
                    int(radius_px * 0.92),
                )
                for j in range(11):
                    ang = j * math.tau / 11 + cloud.x * 0.9
                    dist = radius_px * (0.12 + 0.66 * (((j * 37) % 9) / 8.0))
                    bx = cc + math.cos(ang) * dist
                    by = (
                        cc
                        + math.sin(ang) * dist
                        + 4.0 * math.sin(self.fx_time * 2.4 + j)
                    )
                    br = 3 + (j * 5) % 5
                    pygame.draw.circle(
                        layer,
                        (150, 224, 255, int(52 * strength)),
                        (int(bx), int(by)),
                        br + 2,
                    )
                    pygame.draw.circle(
                        layer,
                        (204, 242, 255, int(190 * strength)),
                        (int(bx), int(by)),
                        br,
                        2,
                    )
                    pygame.draw.circle(
                        layer,
                        (255, 255, 255, int(200 * strength)),
                        (int(bx - br * 0.35), int(by - br * 0.35)),
                        1,
                    )
                pygame.draw.circle(
                    layer,
                    (150, 226, 255, int(150 * strength)),
                    (cc, cc),
                    int(radius_px * 0.92),
                    2,
                )
            else:
                (
                    outer_col,
                    inner_col,
                    ring_col,
                    a_outer,
                    a_inner,
                    a_ring,
                ) = CLOUD_STYLES.get(cloud.kind, CLOUD_STYLES["smoke"])
                for j in range(7):
                    ang = j * math.tau / 7 + cloud.x * 0.7
                    dist = radius_px * (0.16 + 0.24 * (((j * 37) % 5) / 4.0))
                    bx = cc + math.cos(ang) * dist
                    by = (
                        cc
                        + math.sin(ang) * dist
                        + 3.0 * math.sin(self.fx_time * 1.6 + j * 1.3)
                    )
                    blob = radius_px * (0.42 + 0.10 * ((j * 17) % 3) / 2.0)
                    pygame.draw.circle(
                        layer,
                        (*outer_col, int(a_outer * strength)),
                        (int(bx), int(by)),
                        int(blob),
                    )
                    pygame.draw.circle(
                        layer,
                        (*inner_col, int(a_inner * strength)),
                        (int(bx), int(by)),
                        int(blob * 0.62),
                    )
                pygame.draw.circle(
                    layer,
                    (*ring_col, int(a_ring * strength)),
                    (cc, cc),
                    int(radius_px * 0.92),
                    2,
                )
            field.blit(layer, (int(cx) - cc, int(cy) - cc))

    def _draw_explosions(self, field: pygame.Surface, model: GameModel) -> None:
        for ex in model.explosions:
            if not self._in_view(ex.x, ex.y, int(ex.radius * self.cell) + 10):
                continue
            total = max(1e-6, ex.total)
            progress = 1.0 - max(0.0, ex.ttl) / total
            cx, cy = self._cc(ex.x, ex.y)
            base = EXPLOSION_COLORS.get(ex.source, EXPLOSION_COLORS["hf"])
            radius_px = ex.radius * self.cell * (0.2 + 0.8 * progress)
            fade = max(0.0, 1.0 - progress)
            side = int(radius_px * 2) + 6
            glow = pygame.Surface((side, side), pygame.SRCALPHA)
            gc = (side // 2, side // 2)
            pygame.draw.circle(glow, (*base, int(95 * fade)), gc, int(radius_px))
            pygame.draw.circle(
                glow,
                (*chem.lighten(base, 0.35), int(235 * fade)),
                gc,
                int(radius_px),
                4,
            )
            inner = int(radius_px * 0.55)
            if inner > 2:
                pygame.draw.circle(glow, (255, 250, 240, int(170 * fade)), gc, inner, 2)
            field.blit(glow, (int(cx) - gc[0], int(cy) - gc[1]))

    # ------------------------------------------------------------------ 主画面绘制

    def _render_floats(self, surface: pygame.Surface) -> None:
        left = self.field_x - 40
        right = self.field_x + self.view_w + 40
        top = self.field_y - 20
        bottom = self.field_y + self.view_h + 20
        for item in self.floats:
            x = float(item["x"]) - self.cam_x
            y = float(item["y"]) - self.cam_y
            if x < left or x > right or y < top or y > bottom:
                continue
            alpha = int(255 * max(0.0, min(1.0, item["ttl"] / 0.45)))
            font = ui.get_font(int(item["size"]), True)
            shadow = font.render(item["text"], True, (0, 0, 0))
            shadow.set_alpha(alpha // 2)
            image = font.render(item["text"], True, item["color"])
            image.set_alpha(alpha)
            rect = image.get_rect(center=(int(x), int(y)))
            surface.blit(shadow, rect.move(2, 2))
            surface.blit(image, rect)

    def _minimap_rect(self) -> pygame.Rect:
        w = self.cols * MINIMAP_SCALE + 2 * MINIMAP_PAD
        h = self.rows * MINIMAP_SCALE + 2 * MINIMAP_PAD
        return pygame.Rect(
            self.field_x + self.view_w - w - 8,
            self.field_y + self.view_h - h - 8,
            w,
            h,
        )

    def _render_minimap(self, surface: pygame.Surface, model: GameModel) -> None:
        """右下角小地图：整张世界棋盘的目标点分布与当前视野框。"""
        panel = self._minimap_rect()
        env = get_environment(model.environment)
        ui.draw_panel(
            surface,
            panel,
            fill=(8, 14, 24),
            border=env.border,
            radius=10,
            alpha=216,
            border_width=1,
        )
        ox, oy = panel.x + MINIMAP_PAD, panel.y + MINIMAP_PAD
        s = MINIMAP_SCALE

        def dot(gx: float, gy: float, color: RGB, size: int = s) -> None:
            if not (0 <= gx < self.cols and 0 <= gy < self.rows):
                return
            pygame.draw.rect(
                surface,
                color,
                (ox + int(gx) * s, oy + int(gy) * s, size, size),
            )

        pygame.draw.rect(
            surface,
            (26, 38, 56),
            (ox - 1, oy - 1, self.cols * s + 2, self.rows * s + 2),
            border_radius=3,
        )
        for item in model.foods:
            dot(item.x, item.y, (146, 214, 158))
        for item in model.strongs:
            dot(item.x, item.y, (255, 214, 96))
        for chip in model.element_chips:
            dot(chip.x, chip.y, (240, 196, 130))
        for drop in model.drops:
            dot(drop.x, drop.y, (198, 176, 240))
        for pool in model.pools:
            dot(pool.x, pool.y, (214, 108, 60), size=max(s, int(pool.radius) * s))
        for hazard in model.hazards:
            dot(hazard.x, hazard.y, (255, 120, 90), size=s + 1)
        for opp in model.opponents:
            for cx, cy in opp.cells:
                dot(cx, cy, (148, 186, 246))
        if model.node is not None:
            dot(model.node.x, model.node.y, (126, 226, 214), size=s + 1)
        if model.rival is not None:
            for seg in model.rival.segments:
                dot(seg.x, seg.y, ONLINE_RIVAL_COLOR, size=s + 1)
        skin = self._skin_color()
        for seg in model.segments:
            dot(seg.x, seg.y, skin, size=s + 1)
        head = model.head
        dot(head.x, head.y, (255, 255, 255), size=s + 2)
        view = pygame.Rect(
            ox + int(round(self.cam_x / self.cell)) * s,
            oy + int(round(self.cam_y / self.cell)) * s,
            max(s, int(round(self.view_w / self.cell)) * s),
            max(s, int(round(self.view_h / self.cell)) * s),
        )
        view.clamp_ip(pygame.Rect(ox, oy, self.cols * s, self.rows * s))
        pygame.draw.rect(surface, (236, 243, 250), view, 1, border_radius=3)

    def _render_episode_tip(self, surface: pygame.Surface) -> None:
        """微粒桥段科普条：底部居中，随倒计时淡出，不遮挡答题与横幅。"""
        env_id = self._episode_tip_env
        if env_id is None or self._episode_tip_timer <= 0.0:
            return
        env = get_environment(env_id)
        tr = self.app.tr
        title = tr.t(env.episode_key)
        tip = tr.t(f"env.{env.id}.tip")
        card_w = min(660, self.width - 120)
        lines = self._wrap_text(tip, 15, card_w - 44)
        card_h = 26 + 20 * len(lines) + 26
        cx = self.field_x + self.view_w // 2
        top = self.field_y + self.view_h - card_h - 104
        fade = max(0.0, min(1.0, self._episode_tip_timer / 0.5))
        ui.draw_panel(
            surface,
            pygame.Rect(cx - card_w // 2, top, card_w, card_h),
            fill=(10, 18, 30),
            border=env.accent,
            radius=14,
            alpha=int(236 * fade),
            border_width=2,
        )
        ui.draw_text(
            surface,
            title,
            17,
            env.accent,
            (cx - card_w // 2 + 22, top + 22),
            anchor="midleft",
            bold=True,
            shadow=False,
        )
        for index, line in enumerate(lines):
            ui.draw_text(
                surface,
                line,
                15,
                ui.TEXT_LIGHT,
                (cx - card_w // 2 + 22, top + 44 + index * 20),
                anchor="midleft",
                shadow=False,
            )

    def _render_hud(self, surface: pygame.Surface) -> None:
        model = self.model
        if model is None:
            return
        tr = self.app.tr
        settings = self.app.settings
        ui.tint_rect(surface, (0, 0, self.width, self.hud_h), (8, 14, 24), 198)
        self._fdraw(
            surface,
            "line",
            (96, 146, 200, 150),
            (0, self.hud_h - 1),
            (self.width, self.hud_h - 1),
            1,
        )
        cy = self.hud_h // 2

        if self.mode == "online":
            self._render_hud_online(surface, model, cy)
            return

        x = 24
        rect = ui.draw_text(
            surface,
            tr.t("hud.score", score=model.score),
            24,
            ui.TEXT_ACCENT,
            (x, cy),
            anchor="midleft",
            bold=True,
        )
        x = rect.right + 22
        rect = ui.draw_text(
            surface,
            tr.t("hud.length", length=model.length),
            20,
            ui.TEXT_LIGHT,
            (x, cy),
            anchor="midleft",
            bold=True,
        )
        x = rect.right + 20
        best = max(self.app.highscores.get(self.mode, 0), model.score)
        best_key = "hud.best_endless" if self.mode == "endless" else "hud.best_goal"
        rect = ui.draw_text(
            surface,
            tr.t(best_key, score=best),
            18,
            ui.TEXT_DIM,
            (x, cy),
            anchor="midleft",
        )

        # 状态胶囊
        chip_x = rect.right + 16
        chips: list[tuple[str, RGB] | tuple[str, RGB, float]] = []
        if self.mode == "endless":
            chips.append(
                (tr.t("hud.stage", stage=model.endless_stage), (150, 205, 255))
            )
        mcfg = settings.get("medium", {})
        if bool(mcfg.get("enabled", True)):
            stage = model.medium_stage
            stage_col: RGB
            if stage == "solid":
                stage_col = (190, 214, 240)
                chips.append(
                    (
                        tr.t("hud.medium_solid", count=len(model.obstacles)),
                        stage_col,
                    )
                )
            elif stage == "liquid":
                stage_col = (120, 214, 250)
                chips.append((tr.t("hud.medium_liquid"), stage_col))
            else:
                stage_col = (214, 220, 230)
                chips.append((tr.t("hud.medium_gas"), stage_col))
            cap = float(model.medium_progress_cap)
            if cap > 0.0:
                ratio = max(0.0, min(1.0, float(model.medium_progress) / cap))
                chips.append(
                    (
                        tr.t(
                            "hud.medium_progress",
                            percent=int(round(ratio * 100)),
                        ),
                        stage_col,
                        ratio,
                    )
                )
        level_title = tr.t(f"level.lv{model.level}")
        chips.append(
            (tr.t("hud.level", level=model.level, title=level_title), (255, 226, 140))
        )
        shield_state = model.redox_shield
        if model.redox_shield_active and shield_state is not None:
            is_ox = shield_state.get("role") == "oxidizer"
            s_key = "hud.redox_shield" if is_ox else "hud.redox_shield_red"
            s_col: RGB = (255, 176, 110) if is_ox else (140, 210, 255)
            chips.append(
                (
                    tr.t(
                        s_key,
                        label=shield_state.get("label", ""),
                        sec=f"{shield_state['timer']:.1f}",
                    ),
                    s_col,
                )
            )
        if int(model.stats.get("max_carbon_chain", 0)) >= 4:
            chips.append(
                (
                    tr.t("hud.carbon_chain", carbons=model.stats["max_carbon_chain"]),
                    (150, 250, 190),
                )
            )
        if model.inert_pressure > 0.5:
            chips.append((tr.t("hud.inert"), (170, 210, 235)))
        if model.catalyst_timer > 0.0:
            chips.append(
                (
                    tr.t("hud.catalyst", sec=f"{model.catalyst_timer:.1f}"),
                    (255, 220, 100),
                )
            )
        if model.shield:
            chips.append((tr.t("hud.shield"), (150, 240, 180)))
        if model.consuming_timer > 0.0:
            chips.append(
                (
                    tr.t("hud.consume", sec=f"{model.consuming_timer:.1f}"),
                    (255, 120, 95),
                )
            )
        if model.crowded and (model.tension > 0 or model.forced_straight > 0):
            chips.append(
                (
                    tr.t(
                        "hud.steric",
                        tension=model.tension,
                        max=int(settings["steric"]["tension_max"]),
                    ),
                    (255, 185, 110),
                )
            )
        if model.protect_timer > 0.0:
            chips.append(
                (tr.t("hud.protect", sec=f"{model.protect_timer:.1f}"), (140, 225, 255))
            )
        if model.revive_grace_timer > 0.0:
            chips.append(
                (
                    tr.t(
                        "hud.revive_grace",
                        seconds=f"{model.revive_grace_timer:.1f}",
                    ),
                    (150, 240, 180),
                )
            )
        if model.in_impurity:
            chips.append((tr.t("hud.impurity"), (200, 162, 252)))
        if model.fuse_kind:
            chips.append(
                (tr.t("hud.fuse", sec=f"{model.fuse_timer:.1f}"), (255, 150, 96))
            )
        if model.burning_timer > 0.0:
            chips.append(
                (tr.t("hud.burning", sec=f"{model.burning_timer:.1f}"), (255, 120, 70))
            )
        elif model.flammable_timer > 0.0:
            chips.append(
                (
                    tr.t("hud.flammable", sec=f"{model.flammable_timer:.1f}"),
                    (255, 186, 110),
                )
            )
        if model.toxicity_level == 1:
            chips.append((tr.t("hud.poison_mild"), (170, 222, 128)))
        elif model.toxicity_level >= 2:
            chips.append((tr.t("hud.poison_severe"), (196, 132, 250)))
        if model.supersaturated:
            chips.append((tr.t("hud.crystallizing"), (190, 232, 255)))
        for entry in chips:
            text, color = entry[0], entry[1]
            ratio = float(entry[2]) if len(entry) > 2 else None
            font = ui.get_font(13, True)
            w = font.size(text)[0] + 12
            if chip_x + w > 824:
                break
            chip_rect = pygame.Rect(chip_x, cy - 13, w, 26)
            ui.draw_panel(
                surface,
                chip_rect,
                fill=(20, 32, 50),
                border=color,
                radius=13,
                alpha=232,
                border_width=1,
            )
            text_y = chip_rect.centery - 1 if ratio is not None else chip_rect.centery
            ui.draw_text(
                surface,
                text,
                13,
                color,
                (chip_rect.centerx, text_y),
                anchor="center",
                bold=True,
                shadow=False,
            )
            if ratio is not None:
                bar = pygame.Rect(
                    chip_rect.x + 8, chip_rect.bottom - 6, chip_rect.w - 16, 3
                )
                pygame.draw.rect(surface, (10, 16, 28), bar, border_radius=2)
                fill_w = int(round(bar.w * max(0.0, min(1.0, ratio))))
                if fill_w > 0:
                    pygame.draw.rect(
                        surface,
                        color,
                        pygame.Rect(bar.x, bar.y, fill_w, bar.h),
                        border_radius=2,
                    )
            chip_x += w + 6

        # 场地左上：当前对局环境名（第六轮场景预设）
        env_def = get_environment(model.environment)
        ui.draw_text(
            surface,
            tr.t("env.label", name=tr.t(env_def.name_key)),
            13,
            env_def.accent,
            (self.field_x, self.field_y - 10),
            anchor="midleft",
            bold=True,
            shadow=False,
            fast_tile=False,  # 压在场地上沿描边上，预混块会擦掉描边
        )

        # 温度 / 热应力 / 毒性仪表（右侧三行）：贴着画布右沿排，宽屏也不会挤在中间
        tcfg = settings["temperature"]
        pcfg = settings["pressure"]
        tox_cfg = settings["toxicity"]
        bar_w = 236
        bar_x = max(560, int(self.width) - 78 - bar_w)
        label_x = bar_x - 76
        row_t, row_p, row_x = 12, 32, 52
        bar_h = 12
        label_font = 14
        value_font = 15

        ui.draw_text(
            surface,
            tr.t("hud.temp"),
            label_font,
            ui.TEXT_LIGHT,
            (label_x, row_t),
            anchor="midleft",
            bold=True,
        )
        temp = model.temp
        t_span = max(1e-6, float(tcfg["max"]) - float(tcfg["min"]))
        t_ratio = max(0.0, min(1.0, (temp - float(tcfg["min"])) / t_span))
        pygame.draw.rect(
            surface,
            (26, 38, 56),
            (bar_x, row_t - bar_h // 2, bar_w, bar_h),
            border_radius=6,
        )
        c0 = bar_x + int(
            bar_w * (float(tcfg["comfort_min"]) - float(tcfg["min"])) / t_span
        )
        c1 = bar_x + int(
            bar_w * (float(tcfg["comfort_max"]) - float(tcfg["min"])) / t_span
        )
        pygame.draw.rect(
            surface,
            (38, 96, 70),
            (c0, row_t - bar_h // 2, c1 - c0, bar_h),
            border_radius=4,
        )
        if temp < float(tcfg["comfort_min"]):
            t_color: RGB = (110, 185, 255)
        elif temp > float(tcfg["comfort_max"]):
            t_color = (255, 130, 80)
        else:
            t_color = (95, 210, 155)
        fill_w = int(bar_w * t_ratio)
        if fill_w > 0:
            pygame.draw.rect(
                surface,
                t_color,
                (bar_x, row_t - bar_h // 2, fill_w, bar_h),
                border_radius=6,
            )
        mx = bar_x + fill_w
        pygame.draw.line(surface, (255, 255, 255), (mx, row_t - 9), (mx, row_t + 9), 2)
        ui.draw_text(
            surface,
            f"{temp:.0f}°C",
            value_font,
            t_color,
            (bar_x + bar_w + 12, row_t),
            anchor="midleft",
            bold=True,
        )

        ui.draw_text(
            surface,
            tr.t("hud.pressure"),
            label_font,
            ui.TEXT_LIGHT,
            (label_x, row_p),
            anchor="midleft",
            bold=True,
        )
        pressure = model.pressure
        if pressure < float(pcfg["slow_threshold"]):
            p_color: RGB = (95, 210, 155)
        elif pressure < float(pcfg["max"]) - 0.01:
            p_color = (255, 175, 80)
        else:
            p_color = (255, 95, 85)
        ui.draw_bar(
            surface,
            (bar_x, row_p - bar_h // 2, bar_w, bar_h),
            pressure - float(pcfg["min"]),
            float(pcfg["max"]) - float(pcfg["min"]),
            p_color,
            radius=5,
        )
        ui.draw_text(
            surface,
            f"{pressure:.0f}",
            value_font,
            p_color,
            (bar_x + bar_w + 12, row_p),
            anchor="midleft",
            bold=True,
        )

        ui.draw_text(
            surface,
            tr.t("hud.toxicity"),
            label_font,
            ui.TEXT_LIGHT,
            (label_x, row_x),
            anchor="midleft",
            bold=True,
        )
        toxicity = model.toxicity
        tox_max = max(1e-6, float(tox_cfg["max"]))
        if model.toxicity_level >= 2:
            x_color: RGB = (186, 110, 246)
        elif model.toxicity_level == 1:
            x_color = (150, 212, 108)
        else:
            x_color = (95, 210, 155)
        ui.draw_bar(
            surface,
            (bar_x, row_x - bar_h // 2, bar_w, bar_h),
            toxicity,
            tox_max,
            x_color,
            radius=5,
        )
        ui.draw_text(
            surface,
            f"{toxicity:.0f}",
            value_font,
            x_color,
            (bar_x + bar_w + 12, row_x),
            anchor="midleft",
            bold=True,
        )

    def _render_hud_online(
        self, surface: pygame.Surface, model: GameModel, cy: int
    ) -> None:
        """联机 HUD：角色 / 房间 / 我方分数长度 / 对手分数长度 / 环境名。"""
        tr = self.app.tr
        role_host = self.online_role == "host"
        role_text = tr.t("hud.online_host" if role_host else "hud.online_guest")
        role_col: RGB = (140, 232, 170) if role_host else (255, 196, 120)
        role_w = ui.get_font(15, True).size(role_text)[0] + 26
        role_rect = pygame.Rect(24, cy - 15, role_w, 30)
        ui.draw_panel(
            surface,
            role_rect,
            fill=(20, 32, 50),
            border=role_col,
            radius=15,
            alpha=232,
            border_width=1,
        )
        ui.draw_text(
            surface,
            role_text,
            15,
            role_col,
            role_rect.center,
            anchor="center",
            bold=True,
            shadow=False,
        )
        x = role_rect.right + 18
        rect = ui.draw_text(
            surface,
            tr.t("hud.score", score=model.score),
            24,
            ui.TEXT_ACCENT,
            (x, cy),
            anchor="midleft",
            bold=True,
        )
        x = rect.right + 18
        rect = ui.draw_text(
            surface,
            tr.t("hud.length", length=model.length),
            20,
            ui.TEXT_LIGHT,
            (x, cy),
            anchor="midleft",
            bold=True,
        )
        rival = model.rival
        if rival is not None:
            x = rect.right + 26
            rect = ui.draw_text(
                surface,
                tr.t(
                    "hud.online_rival",
                    score=int(rival.score),
                    length=int(rival.length),
                ),
                18,
                ONLINE_RIVAL_COLOR,
                (x, cy),
                anchor="midleft",
                bold=True,
            )
        if self.online_room:
            ui.draw_text(
                surface,
                tr.t("hud.online_room", room=self.online_room),
                15,
                ui.TEXT_DIM,
                (self.width - 24, cy),
                anchor="midright",
                shadow=False,
            )
        env_def = get_environment(model.environment)
        ui.draw_text(
            surface,
            tr.t("env.label", name=tr.t(env_def.name_key)),
            13,
            env_def.accent,
            (self.field_x, self.field_y - 10),
            anchor="midleft",
            bold=True,
            shadow=False,
            fast_tile=False,  # 压在场地上沿描边上，预混块会擦掉描边
        )

    def _audio_toolbar_label(self, button: ui.Button) -> str | None:
        tr = self.app.tr
        if button.text_key == "menu.sound_on":
            key = "menu.sound_off" if self.app.audio.muted else "menu.sound_on"
            return tr.t(key)
        if button.text_key == "menu.music_on":
            key = "menu.music_on" if self.app.audio.music_on else "menu.music_off"
            return tr.t(key)
        return None

    def _render_pause(self, surface: pygame.Surface) -> None:
        tr = self.app.tr
        ui.tint_rect(surface, (0, 0, self.width, self.height), (4, 8, 14), 150)
        cx = self.width // 2
        panel = pygame.Rect(cx - 240, 172, 480, 408)
        ui.draw_panel(
            surface,
            panel,
            fill=(12, 20, 34),
            border=(110, 170, 225),
            radius=18,
            alpha=242,
            border_width=2,
        )
        online = self.mode == "online"
        ui.draw_text(
            surface,
            tr.t("pause.title_online" if online else "pause.title"),
            34,
            (244, 248, 252),
            (cx, 210),
            anchor="center",
            bold=True,
        )
        if online:
            for button in self.online_pause_buttons:
                button.draw(surface, tr)
            ui.draw_text(
                surface,
                tr.t("online.pause_note"),
                15,
                ui.TEXT_DIM,
                (cx, 452),
                anchor="center",
                shadow=False,
            )
        else:
            for button in self.pause_buttons:
                button.draw(surface, tr)
            mode_key = (
                "pause.mode_endless" if self.mode == "endless" else "pause.mode_goal"
            )
            diff_key = f"pause.diff_{self.difficulty}"
            control_key = f"pause.control_{self.control_mode}"
            ui.draw_text(
                surface,
                f"{tr.t(mode_key)} · {tr.t(diff_key)}",
                15,
                ui.TEXT_DIM,
                (cx, 466),
                anchor="center",
                shadow=False,
            )
            ui.draw_text(
                surface,
                tr.t(control_key),
                15,
                ui.TEXT_DIM,
                (cx, 486),
                anchor="center",
                shadow=False,
            )
        ui.draw_panel(
            surface,
            self.pause_toolbar_rect,
            fill=(16, 26, 44),
            border=(84, 116, 160),
            radius=18,
            alpha=220,
            border_width=1,
        )
        for button in self.pause_toolbar:
            button.draw(surface, tr, label=self._audio_toolbar_label(button))
        percent = int(round(float(self.app.audio.music_volume) * 100))
        volume_text = tr.t("menu.music_volume", percent=percent)
        minus, plus = self.pause_toolbar[2], self.pause_toolbar[3]
        avail = plus.rect.left - minus.rect.right - 16
        ui.draw_text(
            surface,
            volume_text,
            ui.fit_font_size(volume_text, avail, 14, bold=True),
            (214, 228, 246),
            self.pause_volume_rect.center,
            anchor="center",
            bold=True,
            shadow=False,
        )

    def _render_win(self, surface: pygame.Surface) -> None:
        model = self.model
        if model is None:
            return
        tr = self.app.tr
        ui.tint_rect(surface, (0, 0, self.width, self.height), (4, 8, 14), 115)
        cx, cy = self.width // 2, self.height // 2
        panel = pygame.Rect(cx - 290, cy - 108, 580, 206)
        ui.draw_panel(
            surface,
            panel,
            fill=(14, 24, 38),
            border=(255, 214, 96),
            radius=20,
            alpha=242,
            border_width=3,
        )
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 4.0)
        title_color = chem.lerp_color((255, 214, 96), (255, 248, 214), pulse)
        ui.draw_text(
            surface,
            tr.t("win.title"),
            44,
            title_color,
            (cx, cy - 46),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("win.text", score=model.score, length=model.length),
            24,
            ui.TEXT_LIGHT,
            (cx, cy + 10),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("win.sub"),
            18,
            (214, 226, 240),
            (cx, cy + 54),
            anchor="center",
        )

    def _render_fog(self, surface: pygame.Surface, model: GameModel) -> None:
        """气相迷雾：以蛇头为中心透明视野，向外渐隐为近不透明灰白雾并带漂移雾丝。"""
        radius_cells = model.visibility_radius
        if radius_cells is None:
            return
        scale = 4
        fw, fh = self.view_w, self.view_h
        lw, lh = max(1, fw // scale), max(1, fh // scale)
        mcfg = self.settings.get("medium", {})
        fade = max(0.05, float(mcfg.get("fog_fade", 1.5)))
        pts = self._snake_points(model)
        hx = (pts[0][0] - self.pad - self.cam_x) / scale
        hy = (pts[0][1] - self.pad - self.cam_y) / scale

        layer = pygame.Surface((lw, lh), pygame.SRCALPHA)
        layer.fill((*FOG_COLOR, 242))
        for i in range(7):
            wx = int(
                (0.5 + 0.42 * math.sin(self.fx_time * 0.23 + i * 1.9)) * lw
                + math.cos(self.fx_time * 0.11 + i * 0.7) * 26
            )
            wy = int(
                (0.10 + 0.13 * i) * lh + math.sin(self.fx_time * 0.29 + i * 2.1) * 12
            )
            ww, wh = 44 + (i % 3) * 16, 20 + (i % 2) * 9
            light = pygame.Surface((ww, wh), pygame.SRCALPHA)
            pygame.draw.ellipse(light, (*FOG_WISP_LIGHT, 44), light.get_rect())
            layer.blit(light, (wx - ww // 2, wy - wh // 2))
            dark = pygame.Surface((ww, wh), pygame.SRCALPHA)
            pygame.draw.ellipse(dark, (*FOG_WISP_DARK, 38), dark.get_rect())
            layer.blit(dark, (wx - ww // 2 + 16, wy - wh // 2 + 9))

        mask = pygame.Surface((lw, lh), pygame.SRCALPHA)
        mask.fill((255, 255, 255, 255))
        cell_l = self.cell / scale
        # 0.2 格步长 + smoothstep 渐隐，消除旧版 0.5 格离散步进带来的同心环
        step_cells = 0.2
        outer = radius_cells + fade
        steps = int(math.ceil(outer / step_cells))
        mcx = int(round(hx))
        mcy = int(round(hy))
        for k in range(steps, -1, -1):
            dist_cells = min(k * step_cells, outer)
            ratio = max(0.0, min(1.0, (dist_cells - radius_cells) / fade))
            shaped = ratio * ratio * (3.0 - 2.0 * ratio)
            rr = int(round(dist_cells * cell_l))
            if rr <= 0:
                continue
            pygame.draw.circle(
                mask,
                (255, 255, 255, int(round(255 * shaped))),
                (mcx, mcy),
                rr,
            )
        inner_rr = max(1, int(round(radius_cells * cell_l)))
        pygame.draw.circle(mask, (255, 255, 255, 0), (mcx, mcy), inner_rr)
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        # 轻微暗角：沿场地四边线性加深，强化圆形视野的聚焦感
        vignette_alpha = max(0, min(160, int(mcfg.get("fog_vignette", 64))))
        if vignette_alpha > 0:
            vg = pygame.Surface((lw, lh), pygame.SRCALPHA)
            bands = 12
            band_w = max(1, int(min(lw, lh) * 0.22) // bands)
            for i in range(bands):
                t = 1.0 - i / bands
                a = int(round(vignette_alpha * t * t))
                if a <= 0:
                    continue
                inset = i * band_w
                rect = pygame.Rect(inset, inset, lw - 2 * inset, lh - 2 * inset)
                if rect.w <= 0 or rect.h <= 0:
                    break
                pygame.draw.rect(vg, (*FOG_VIGNETTE_COLOR, a), rect, width=band_w)
            layer.blit(vg, (0, 0))
        fog = pygame.transform.smoothscale(layer, (fw, fh))
        prev_clip = surface.get_clip()
        surface.set_clip(pygame.Rect(self.field_x, self.field_y, fw, fh))
        surface.blit(fog, (self.field_x, self.field_y))
        surface.set_clip(prev_clip)

    def _render_quiz_modal(self, surface: pygame.Surface, model: GameModel) -> None:
        """统一答题暂停页（三扉门 / 拆弹 / 复活）：沿用 ESC 暂停页视觉。"""
        mode = model.quiz_mode
        question = model.current_quiz_question()
        if mode is None or question is None:
            return
        tr = self.app.tr
        prompt_full, options = quiz.question_view(question, tr)
        ui.tint_rect(surface, (0, 0, self.width, self.height), (4, 8, 14), 150)
        card_w = min(720, self.width - 96)
        cx = self.width // 2
        left = cx - card_w // 2
        border_col: RGB = (110, 170, 225)
        title_col: RGB = (244, 248, 252)
        skip_label = tr.t("quiz.skip")
        progress_line: str | None = None
        if mode == "fuse":
            score = int(
                round(
                    float(self.app.settings.get("quiz", {}).get("fuse_reward_score", 2))
                )
            )
            title_text = tr.t("quiz.fuse_title")
            hint_full = tr.t("quiz.fuse_hint", score=score)
            skip_label = tr.t("quiz.fuse_skip")
            border_col = (236, 152, 104)
            title_col = (255, 216, 170)
        elif mode == "revive":
            rq = model.revive_quiz or {}
            total = int(rq.get("total", 0))
            index = int(rq.get("index", 0))
            correct = int(rq.get("correct", 0))
            needed = int(rq.get("needed", 1))
            seconds = int(round(float(rq.get("time_seconds", 12.0))))
            title_text = tr.t("quiz.revive_title")
            hint_full = tr.t("quiz.revive_hint", seconds=seconds)
            progress_line = tr.t(
                "quiz.revive_progress",
                index=index + 1,
                total=total,
                correct=correct,
                need=max(0, needed - correct),
            )
            skip_label = tr.t("quiz.revive_skip")
            border_col = (118, 208, 160)
            title_col = (190, 250, 214)
        else:
            title_text = tr.t("quiz.paused_title")
            hint_full = tr.t("quiz.hint")
        prompt_text, prompt_size = _fit_font_text(
            prompt_full, 20, card_w - 40, 13, True
        )
        hint_text, hint_size = _fit_font_text(hint_full, 12, card_w - 36, 10)
        title_size = 26
        title_dy = 16
        prompt_dy = title_dy + title_size + 14
        progress_dy = prompt_dy
        if progress_line:
            prompt_dy += 28
        opt_h = 46
        gap = 8
        col_w = (card_w - 32 - gap * 2) // 3
        opt_dy = prompt_dy + prompt_size + 12
        time_dy = opt_dy + opt_h + 12
        bar_dy = time_dy + 24
        skip_dy = bar_dy + 8 + 14
        hint_dy = skip_dy + 36 + 9
        card_h = hint_dy + hint_size + 12
        top = self.field_y + max(16, (self.view_h - card_h) // 2)
        opt_y = top + opt_dy
        time_y = top + time_dy
        bar_rect = pygame.Rect(left + 32, top + bar_dy, card_w - 64, 8)
        skip_w = min(card_w - 64, max(220, ui.text_width(skip_label, 15, True) + 48))
        skip_h = 36
        skip_rect = pygame.Rect(cx - skip_w // 2, top + skip_dy, skip_w, skip_h)
        hint_y = top + hint_dy
        ui.draw_panel(
            surface,
            pygame.Rect(left, top, card_w, card_h),
            fill=(12, 20, 34),
            border=border_col,
            radius=18,
            alpha=242,
            border_width=2,
        )
        ui.draw_text(
            surface,
            title_text,
            title_size,
            title_col,
            (cx, top + title_dy + title_size // 2),
            anchor="center",
            bold=True,
        )
        if progress_line:
            ui.draw_text(
                surface,
                progress_line,
                15,
                (176, 208, 236),
                (cx, top + progress_dy),
                anchor="midtop",
                bold=True,
                shadow=False,
            )
        ui.draw_text(
            surface,
            prompt_text,
            prompt_size,
            (255, 244, 214),
            (cx, top + prompt_dy),
            anchor="midtop",
            bold=True,
        )
        mouse = pygame.mouse.get_pos()
        option_rects: list[pygame.Rect] = []
        for index, option in enumerate(options[:3]):
            col_x = left + 16 + index * (col_w + gap)
            box = pygame.Rect(col_x, opt_y, col_w, opt_h)
            option_rects.append(box)
            hovered = box.collidepoint(mouse)
            ui.draw_panel(
                surface,
                box,
                fill=(34, 56, 88) if hovered else (20, 34, 56),
                border=(255, 224, 130) if hovered else (120, 162, 214),
                radius=10,
                alpha=240 if hovered else 236,
                border_width=2 if hovered else 1,
            )
            ui.draw_text(
                surface,
                quiz.OPTION_LETTERS[index],
                17,
                (255, 214, 96),
                (box.x + 18, box.centery),
                anchor="center",
                bold=True,
                shadow=False,
            )
            max_w = col_w - 48
            lines = _wrap_lines(option, 14, max_w, True, 2)
            opt_size = 14
            if lines and lines[-1].endswith("…"):
                alt = _wrap_lines(option, 12, max_w, True, 2)
                if (
                    not alt
                    or not alt[-1].endswith("…")
                    or len(alt[-1]) > len(lines[-1])
                ):
                    lines, opt_size = alt, 12
            line_h = opt_size + 4
            ty = box.centery - (line_h * len(lines)) // 2
            text_cx = box.x + 36 + max_w // 2
            for line in lines:
                ui.draw_text(
                    surface,
                    line,
                    opt_size,
                    (238, 246, 255),
                    (text_cx, ty + line_h // 2),
                    anchor="center",
                    bold=True,
                    shadow=False,
                )
                ty += line_h
        remaining = max(0.0, float(model.quiz_timer))
        ratio = 0.0
        if model.quiz_time_limit > 0.0:
            ratio = max(0.0, min(1.0, remaining / model.quiz_time_limit))
        low = ratio <= 0.3
        bar_col = chem.lerp_color((255, 110, 96), (255, 232, 170), ratio)
        ui.draw_text(
            surface,
            tr.t("quiz.time_left", seconds=f"{remaining:.1f}"),
            15,
            (255, 150, 128) if low else (255, 226, 150),
            (cx, time_y),
            anchor="midtop",
            bold=True,
        )
        ui.draw_panel(
            surface,
            bar_rect,
            fill=(26, 40, 62),
            border=(70, 96, 128),
            radius=4,
            alpha=236,
            border_width=1,
        )
        fill_w = int(round((bar_rect.w - 4) * ratio))
        if fill_w > 0:
            pygame.draw.rect(
                surface,
                bar_col,
                pygame.Rect(bar_rect.x + 2, bar_rect.y + 2, fill_w, bar_rect.h - 4),
                border_radius=3,
            )
        skip_hover = skip_rect.collidepoint(mouse)
        ui.draw_panel(
            surface,
            skip_rect,
            fill=(64, 34, 36) if skip_hover else (40, 24, 30),
            border=(255, 168, 140) if skip_hover else (196, 120, 110),
            radius=18,
            alpha=240,
            border_width=2 if skip_hover else 1,
        )
        ui.draw_text(
            surface,
            skip_label,
            15,
            (255, 224, 204),
            skip_rect.center,
            anchor="center",
            bold=True,
            shadow=False,
        )
        ui.draw_text(
            surface,
            hint_text,
            hint_size,
            (150, 172, 196),
            (cx, hint_y),
            anchor="midtop",
            shadow=False,
        )
        self.quiz_option_rects = option_rects
        self.quiz_skip_rect = skip_rect

    def _render_hazard_tip(self, surface: pygame.Surface) -> None:
        """首次遇到危险品时的非阻塞科普条，显示在场地底部。"""
        kind = self._hazard_tip_kind
        if not kind or self._hazard_tip_timer <= 0.0:
            return
        tip = science.HAZARD_TIPS.get(kind)
        if not isinstance(tip, dict):
            return
        tr = self.app.tr
        body = str(tip.get(tr.lang) or tip.get("zh") or "").strip()
        if not body:
            return
        title = tr.t("tip.title", name=tr.t(f"fuse.{kind}"))
        close = tr.t("tip.close")
        card_w = min(860, self.width - 120)
        cx = self.width // 2
        left = cx - card_w // 2
        lines = _wrap_lines(body, 15, card_w - 44, False, 3)
        line_h = 21
        title_h = 22
        close_h = 16
        card_h = 14 + title_h + 6 + line_h * len(lines) + 8 + close_h + 10
        top = self.field_y + self.view_h - card_h - 14
        fade = min(1.0, self._hazard_tip_timer / 0.5)
        ui.draw_panel(
            surface,
            pygame.Rect(left, top, card_w, card_h),
            fill=(34, 22, 12),
            border=(255, 168, 104),
            radius=14,
            alpha=int(236 * (0.55 + 0.45 * fade)),
            border_width=2,
        )
        ui.draw_text(
            surface,
            title,
            16,
            (255, 208, 150),
            (left + 22, top + 14),
            anchor="topleft",
            bold=True,
        )
        y = top + 14 + title_h + 6
        for line in lines:
            ui.draw_text(
                surface,
                line,
                15,
                (246, 236, 220),
                (left + 22, y),
                anchor="topleft",
                shadow=False,
            )
            y += line_h
        ui.draw_text(
            surface,
            close,
            12,
            (190, 164, 140),
            (left + card_w - 22, top + card_h - 10),
            anchor="bottomright",
            shadow=False,
        )

    def _render_history_banner(self, surface: pygame.Surface) -> None:
        """化学史大事件横幅：暂停全场景，展示年份、标题、简介、关联元素与奖励。"""
        ev = self._history_event
        if ev is None:
            return
        evt = science.EVENT_BY_ID.get(str(ev.get("event", "")))
        if evt is None:
            return
        tr = self.app.tr
        lang = tr.lang
        state = getattr(self.app, "achievement_state", None)
        ui.tint_rect(surface, (0, 0, self.width, self.height), (4, 8, 14), 172)
        card_w = min(820, self.width - 140)
        cx = self.width // 2
        left = cx - card_w // 2
        inner_w = card_w - 56
        tag = tr.t("history.banner_tag", year=evt.year)
        title_text, title_size = _fit_font_text(evt.title(lang), 28, inner_w, 18, True)
        blurb_lines = _wrap_lines(evt.blurb(lang), 16, inner_w, False, 3)
        blurb_lh = 23
        reward = ev.get("reward")
        reward_col: RGB = (160, 244, 190)
        reward_line = ""
        try:
            reward_z = int(reward) if reward not in (None, "") else 0
        except (TypeError, ValueError):
            reward_z = 0
        if reward_z > 0:
            rdef = science.element(reward_z)
            rname = (
                science.element_display_name(reward_z, lang)
                if rdef is not None
                else str(reward_z)
            )
            rsym = rdef.symbol if rdef is not None else str(reward_z)
            if ev.get("reward_new"):
                reward_line = tr.t("history.reward_new", symbol=rsym, name=rname)
            else:
                reward_line = tr.t("history.reward_seen")
                reward_col = (170, 190, 210)
        else:
            reward_line = tr.t("history.reward_seen")
            reward_col = (170, 190, 210)
        elements = list(evt.elements)
        n = max(1, len(elements))
        badge_gap = 8
        badge_h = 46
        badge_w = min(76, (inner_w - badge_gap * (n - 1)) // n)
        pad_top = 20
        tag_y = pad_top
        title_y = tag_y + 26
        blurb_y = title_y + title_size + 12
        reward_y = blurb_y + blurb_lh * len(blurb_lines) + 10
        related_y = reward_y + 26
        badges_y = related_y + 26
        bar_y = badges_y + badge_h + 18
        hint_y = bar_y + 6 + 12
        card_h = hint_y + 20 + 14
        top = self.field_y + max(12, (self.view_h - card_h) // 2)
        ui.draw_panel(
            surface,
            pygame.Rect(left, top, card_w, card_h),
            fill=(12, 20, 34),
            border=(246, 206, 120),
            radius=20,
            alpha=248,
            border_width=2,
        )
        ui.draw_text(
            surface,
            tag,
            15,
            (255, 214, 120),
            (cx, top + tag_y),
            anchor="midtop",
            bold=True,
        )
        if ev.get("new"):
            nb_text = tr.t("history.new_badge")
            nb_w = ui.text_width(nb_text, 13, True) + 20
            nb_rect = pygame.Rect(left + card_w - 24 - nb_w, top + tag_y - 1, nb_w, 24)
            ui.draw_panel(
                surface,
                nb_rect,
                fill=(24, 58, 42),
                border=(130, 226, 164),
                radius=12,
                alpha=240,
                border_width=1,
            )
            ui.draw_text(
                surface,
                nb_text,
                13,
                (180, 246, 200),
                nb_rect.center,
                anchor="center",
                bold=True,
                shadow=False,
            )
        ui.draw_text(
            surface,
            title_text,
            title_size,
            (255, 246, 218),
            (cx, top + title_y),
            anchor="midtop",
            bold=True,
        )
        for i, line in enumerate(blurb_lines):
            ui.draw_text(
                surface,
                line,
                16,
                (226, 236, 248),
                (cx, top + blurb_y + i * blurb_lh),
                anchor="midtop",
                shadow=False,
            )
        ui.draw_text(
            surface,
            reward_line,
            16,
            reward_col,
            (cx, top + reward_y),
            anchor="midtop",
            bold=True,
            shadow=False,
        )
        ui.draw_text(
            surface,
            tr.t("history.related"),
            14,
            (150, 172, 198),
            (left + 28, top + related_y),
            anchor="topleft",
            bold=True,
            shadow=False,
        )
        row_w = badge_w * n + badge_gap * (n - 1)
        x0 = left + 28 + max(0, (inner_w - row_w) // 2)
        for i, z in enumerate(elements):
            edef = science.element(z)
            if edef is None:
                continue
            color: RGB = science.CATEGORY_COLORS.get(edef.category, (172, 176, 196))
            rect = pygame.Rect(
                x0 + i * (badge_w + badge_gap), top + badges_y, badge_w, badge_h
            )
            lit = False
            if isinstance(state, dict):
                try:
                    lit = achievements.element_lit(state, z)
                except Exception:
                    lit = False
            if lit:
                ui.draw_panel(
                    surface,
                    rect,
                    fill=chem.darken(color, 0.45),
                    border=color,
                    radius=9,
                    alpha=242,
                    border_width=2,
                )
                sym_col: RGB = (255, 255, 255)
                name_col: RGB = (236, 246, 254)
            else:
                ui.draw_panel(
                    surface,
                    rect,
                    fill=(22, 32, 48),
                    border=chem.darken(color, 0.75),
                    radius=9,
                    alpha=236,
                    border_width=1,
                )
                sym_col = (176, 190, 208)
                name_col = (138, 154, 174)
            ui.draw_text(
                surface,
                edef.symbol,
                16 if len(edef.symbol) <= 1 else 13,
                sym_col,
                (rect.centerx, rect.top + 15),
                anchor="center",
                bold=True,
                shadow=False,
            )
            name_text, name_size = _fit_font_text(
                science.element_display_name(z, lang), 10, badge_w - 6, 8
            )
            ui.draw_text(
                surface,
                name_text,
                name_size,
                name_col,
                (rect.centerx, rect.bottom - 11),
                anchor="center",
                shadow=False,
            )
        bar_rect = pygame.Rect(left + 28, top + bar_y, inner_w, 6)
        ratio = 0.0
        if self._history_total > 0.0:
            ratio = max(0.0, min(1.0, self._history_timer / self._history_total))
        pygame.draw.rect(surface, (26, 40, 62), bar_rect, border_radius=3)
        fill_w = int(round(bar_rect.w * ratio))
        if fill_w > 0:
            pygame.draw.rect(
                surface,
                (255, 214, 120),
                pygame.Rect(bar_rect.x, bar_rect.y, fill_w, bar_rect.h),
                border_radius=3,
            )
        ui.draw_text(
            surface,
            tr.t(
                "history.continue",
                seconds=max(1, int(math.ceil(self._history_timer))),
            ),
            13,
            (158, 178, 200),
            (cx, top + hint_y),
            anchor="midtop",
            shadow=False,
        )

    def _render_collection_toast(self, surface: pygame.Surface) -> None:
        """收藏类提示：元素全亮、化学家解锁等，位于里程碑提示下方。"""
        if self._toast_timer <= 0.0 or not self._toast_text:
            return
        text, size = _fit_font_text(self._toast_text, 19, self.width - 180, 13, True)
        w = min(self.width - 120, ui.text_width(text, size, True) + 64)
        h = 42
        cx = self.width // 2
        cy = self.field_y + 90
        fade = max(0.0, min(1.0, self._toast_timer / 0.4))
        ui.draw_panel(
            surface,
            pygame.Rect(cx - w // 2, cy - h // 2, w, h),
            fill=(12, 28, 40),
            border=(132, 216, 246),
            radius=21,
            alpha=int(232 * (0.5 + 0.5 * fade)),
            border_width=2,
        )
        ui.draw_text(
            surface,
            text,
            size,
            (206, 240, 255),
            (cx, cy),
            anchor="center",
            bold=True,
            shadow=False,
        )

    def _render_badge_popup(self, surface: pygame.Surface) -> None:
        """成就徽章弹窗：左侧滑入 0.35s → 停留 2.4s → 滑出 0.3s。"""
        achievement_id = self._badge_current
        if not achievement_id:
            return
        tr = self.app.tr
        w, h = BADGE_CARD_SIZE
        t = self._badge_timer
        if t < BADGE_SLIDE_IN:
            k = t / BADGE_SLIDE_IN
            k = k * k * (3.0 - 2.0 * k)
            dx = -(w + 24) * (1.0 - k)
        elif t > BADGE_SLIDE_IN + BADGE_HOLD:
            k = (t - BADGE_SLIDE_IN - BADGE_HOLD) / BADGE_SLIDE_OUT
            k = max(0.0, min(1.0, k))
            k = k * k * (3.0 - 2.0 * k)
            dx = -(w + 24) * k
        else:
            dx = 0.0
        x = int(round(self.width // 2 - w / 2 + dx))
        y = self.field_y + 66
        card = pygame.Surface((w, h), pygame.SRCALPHA)
        rect = card.get_rect()
        pygame.draw.rect(card, (18, 28, 46, 238), rect, border_radius=16)
        pygame.draw.rect(card, (255, 214, 96, 252), rect, width=2, border_radius=16)
        badges.draw_badge(card, (48, h // 2), 28, achievement_id, unlocked=True)
        medal_title = achievements.medal_name(tr, achievement_id)
        ui.draw_text(
            card,
            _fit_font_text(medal_title, 18, w - 100, 13, True)[0],
            18,
            achievements.tier_color(achievements.tier_of(achievement_id)),
            (88, 12),
            anchor="topleft",
            bold=True,
            shadow=False,
        )
        lines = _wrap_lines(tr.t(f"ach.{achievement_id}.desc"), 13, w - 100, False, 2)
        for index, line in enumerate(lines):
            ui.draw_text(
                card,
                line,
                13,
                (206, 218, 236),
                (88, 40 + index * 17),
                anchor="topleft",
                shadow=False,
            )
        surface.blit(card, (x, y))

    def _render_cert_popup(self, surface: pygame.Surface) -> None:
        """职阶证书弹窗：左侧滑入，停留在徽章弹窗下方（若同时激活则自动下移）。"""
        rank_no = self._cert_current
        if not rank_no:
            return
        tr = self.app.tr
        w, h = CERT_CARD_SIZE
        t = self._cert_timer
        if t < CERT_SLIDE_IN:
            k = t / CERT_SLIDE_IN
            k = k * k * (3.0 - 2.0 * k)
            dx = -(w + 24) * (1.0 - k)
        elif t > CERT_SLIDE_IN + CERT_HOLD:
            k = (t - CERT_SLIDE_IN - CERT_HOLD) / CERT_SLIDE_OUT
            k = max(0.0, min(1.0, k))
            k = k * k * (3.0 - 2.0 * k)
            dx = -(w + 24) * k
        else:
            dx = 0.0
        x = int(round(self.width // 2 - w / 2 + dx))
        y = self.field_y + 66
        if self._badge_current:
            y += BADGE_CARD_SIZE[1] + 10
        rank_def = achievements.RANK_BY_INDEX.get(rank_no, achievements.RANKS[0])
        col = rank_def.color
        card = pygame.Surface((w, h), pygame.SRCALPHA)
        rect = card.get_rect()
        pygame.draw.rect(card, (18, 28, 46, 240), rect, border_radius=16)
        pygame.draw.rect(card, (*col, 252), rect, width=2, border_radius=16)
        badges.draw_cert_seal(card, (50, h // 2), 30, rank_no, earned=True)
        title = tr.t("cert.popup_title", rank=tr.t(f"rank.{rank_no}"))
        ui.draw_text(
            card,
            _fit_font_text(title, 18, w - 108, 13, True)[0],
            18,
            col,
            (94, 16),
            anchor="topleft",
            bold=True,
            shadow=False,
        )
        cert = achievements.cert_of(
            self.app.achievement_state,
            rank_def,
        )
        number = str(cert.get("no", "")) if isinstance(cert, dict) else ""
        body = tr.t("cert.popup_body", no=number)
        ui.draw_text(
            card,
            _fit_font_text(body, 14, w - 108, 11, False)[0],
            14,
            (210, 222, 240),
            (94, 48),
            anchor="topleft",
            shadow=False,
        )
        surface.blit(card, (x, y))

    def _render_upgrade_modal(self, surface: pygame.Surface, model: GameModel) -> None:
        """升级三选一弹窗：三张卡片（增殖链节 / 轻快移速 / 阻滞对手），满层置灰。"""
        tr = self.app.tr
        ucfg = self.settings.get("upgrades", {})
        ui.tint_rect(surface, (0, 0, self.width, self.height), (4, 8, 14), 168)
        cx = self.width // 2
        panel = pygame.Rect(cx - 500, 218, 1000, 348)
        ui.draw_panel(
            surface,
            panel,
            fill=(12, 20, 34),
            border=(255, 214, 96),
            radius=20,
            alpha=244,
            border_width=2,
        )
        ui.draw_text(
            surface,
            tr.t("upgrade.title"),
            34,
            (255, 226, 140),
            (cx, 256),
            anchor="center",
            bold=True,
        )
        grow_segments = int(ucfg.get("grow_segments", 2))
        speed_pct = int(round(float(ucfg.get("speed_bonus", 0.10)) * 100))
        slow_pct = int(round(float(ucfg.get("slow_interval_bonus", 0.15)) * 100))
        speed_max = int(ucfg.get("speed_max_stacks", 3))
        slow_max = int(ucfg.get("slow_max_stacks", 2))
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * 5.0)
        for index, choice in enumerate(UPGRADE_ORDER):
            button = self.upgrade_buttons[index]
            rect = button.rect
            color = UPGRADE_COLORS.get(choice, (140, 210, 250))
            available = model.upgrade_option_available(choice)
            hovered = button.hovered and available
            if not available:
                fill = (20, 24, 32)
                border: RGB = (68, 80, 96)
                title_col: RGB = (128, 140, 158)
                desc_col: RGB = (104, 116, 134)
            else:
                fill = (24, 40, 64) if hovered else (16, 28, 48)
                if hovered:
                    border = chem.lerp_color(color, (255, 255, 255), 0.3 + 0.25 * pulse)
                else:
                    border = color
                title_col = (246, 250, 255)
                desc_col = (200, 216, 236)
            ui.draw_panel(
                surface,
                rect,
                fill=fill,
                border=border,
                radius=18,
                alpha=244 if hovered else 232,
                border_width=3 if hovered else 2,
            )
            key_rect = pygame.Rect(rect.x + 14, rect.y + 14, 36, 28)
            ui.draw_panel(
                surface,
                key_rect,
                fill=(36, 30, 12) if available else (26, 30, 38),
                border=color if available else (74, 84, 100),
                radius=14,
                alpha=236,
                border_width=1,
            )
            ui.draw_text(
                surface,
                str(index + 1),
                16,
                (255, 232, 150) if available else (122, 134, 152),
                key_rect.center,
                anchor="center",
                bold=True,
                shadow=False,
            )
            ui.draw_text(
                surface,
                tr.t(f"upgrade.{choice}.title"),
                22,
                title_col,
                (rect.centerx, rect.y + 78),
                anchor="center",
                bold=True,
                shadow=available,
            )
            if not available:
                desc_lines = [tr.t("upgrade.maxed")]
            elif choice == "grow":
                desc_lines = _wrap_lines(
                    tr.t("upgrade.grow.desc", segments=grow_segments),
                    15,
                    rect.w - 40,
                    False,
                    3,
                )
            elif choice == "speed":
                next_stacks = min(speed_max, model.upgrade_speed_stacks + 1)
                desc_lines = _wrap_lines(
                    tr.t(
                        "upgrade.speed.desc",
                        percent=speed_pct,
                        stacks=next_stacks,
                        max=speed_max,
                    ),
                    15,
                    rect.w - 40,
                    False,
                    3,
                )
            else:
                next_stacks = min(slow_max, model.upgrade_slow_stacks + 1)
                desc_lines = _wrap_lines(
                    tr.t(
                        "upgrade.slow.desc",
                        percent=slow_pct,
                        stacks=next_stacks,
                        max=slow_max,
                    ),
                    15,
                    rect.w - 40,
                    False,
                    3,
                )
            ty = rect.y + 120
            for line in desc_lines:
                ui.draw_text(
                    surface,
                    line,
                    15,
                    desc_col,
                    (rect.centerx, ty),
                    anchor="center",
                    shadow=False,
                )
                ty += 22
        ui.draw_text(
            surface,
            tr.t("upgrade.hint"),
            14,
            (160, 180, 204),
            (cx, 534),
            anchor="center",
            shadow=False,
        )

    def _render_milestone_toast(self, surface: pygame.Surface) -> None:
        if self._milestone_timer <= 0.0 or not self._milestone_text:
            return
        text = self._milestone_text
        font = ui.get_font(20, True)
        w = min(self.width - 120, font.size(text)[0] + 68)
        h = 46
        cx = self.width // 2
        cy = self.field_y + 34
        toast = pygame.Surface((w, h), pygame.SRCALPHA)
        rect = toast.get_rect()
        pygame.draw.rect(toast, (36, 30, 12, 228), rect, border_radius=23)
        pygame.draw.rect(toast, (255, 214, 96, 250), rect, width=2, border_radius=23)
        surface.blit(toast, (cx - w // 2, cy - h // 2))
        ui.draw_text(
            surface,
            text,
            20,
            (255, 232, 150),
            (cx, cy),
            anchor="center",
            bold=True,
        )

    def render(self, surface: pygame.Surface) -> None:
        model = self.model
        if model is None:
            return
        self._bg_surface = surface
        self._render_field()
        ox = oy = 0
        if self.shake > 0.0:
            amp = 7.0 * self.shake
            ox = int(math.sin(self.fx_time * 63.0) * amp)
            oy = int(math.cos(self.fx_time * 51.0) * amp * 0.7)
        if model.episode_kind == "updraft":
            heat = self._episode_alpha(model)
            ox += int(round(math.sin(self.fx_time * 2.2) * 2.4 * heat))
            oy += int(round(math.cos(self.fx_time * 1.7) * 2.0 * heat))
        area = self._visible_canvas_rect()
        surface.blit(
            self.field_surface,
            (self.field_x + ox, self.field_y + oy),
            area=area,
        )
        env = get_environment(model.environment)
        pygame.draw.rect(
            surface,
            (*env.border, 120),
            pygame.Rect(
                self.field_x - 5 + ox,
                self.field_y - 5 + oy,
                self.view_w + 10,
                self.view_h + 10,
            ),
            width=2,
            border_radius=18,
        )
        self._render_fog(surface, model)
        if self.camera_active:
            self._render_minimap(surface, model)
        if self.flash > 0.0 and self.flash_total > 0.0:
            k = max(0.0, min(1.0, self.flash / self.flash_total))
            alpha = int(228 * (k**1.25))
            if alpha > 0:
                ui.tint_rect(
                    surface, (0, 0, self.width, self.height), (255, 255, 246), alpha
                )
        if model.toxicity_level > 0:
            self._render_toxicity_overlay(surface, model.toxicity_level)
        self._render_floats(surface)
        if (
            self.is_web
            and model.state == "running"
            and not self.paused
            and self._touch_playable(model)
        ):
            self._render_touch_controls(surface)
        self._render_hud(surface)
        if model.state == "running":
            self._render_milestone_toast(surface)
            self._render_collection_toast(surface)
            self._render_episode_tip(surface)
        if model.state != "game_over":
            self._render_badge_popup(surface)
            self._render_cert_popup(surface)
        if not self._quiz_pending():
            self._render_hazard_tip(surface)
        if self._quiz_pending():
            self._render_quiz_modal(surface, model)
        elif self._history_pending():
            self._render_history_banner(surface)
        elif self._upgrade_pending():
            self._render_upgrade_modal(surface, model)
        elif self.paused:
            self._render_pause(surface)
        elif model.state == "win_pending":
            self._render_win(surface)
        if model.start_grace_remaining > 0.0 and not self._quiz_pending():
            self._render_start_grace(surface, model)

    def _render_start_grace(self, surface: pygame.Surface, model: GameModel) -> None:
        """开赛准备提示：蛇先站定，让玩家看清场地再起跑。"""
        left = max(0.0, float(model.start_grace_remaining))
        label = "准备出发" if self.app.tr.lang == "zh" else "Ready"
        cx = surface.get_width() // 2
        cy = surface.get_height() // 2 - 40
        ui.draw_text(
            surface,
            f"{label}  {left:.1f}s",
            34,
            (236, 246, 255),
            (cx, cy),
            anchor="center",
            bold=True,
        )

    def _render_toxicity_overlay(self, surface: pygame.Surface, level: int) -> None:
        """中毒边缘暗角：轻度泛绿、重度泛紫并随脉动加深。"""
        if level >= 2:
            col = (150, 74, 214)
            base_a = 42
            pulse_a = 22
            rate = 3.2
        else:
            col = (84, 190, 92)
            base_a = 28
            pulse_a = 12
            rate = 2.0
        pulse = 0.5 + 0.5 * math.sin(self.fx_time * rate)
        alpha = int(base_a + pulse_a * pulse)
        bands = 8
        thick = max(8, int(min(self.width, self.height) * 0.022))
        w, h = self.width, self.height
        for i in range(bands):
            a = int(alpha * ((bands - i) / bands) ** 1.5)
            if a <= 0:
                continue
            a = min(180, a)
            d = i * thick
            # 第 i 圈为向内缩进 d、厚 thick 的矩形环：上/下/左/右四条带
            ui.tint_rect(surface, (d, d, w - 2 * d, thick), col, a)
            ui.tint_rect(surface, (d, h - d - thick, w - 2 * d, thick), col, a)
            side_h = h - 2 * d - 2 * thick
            if side_h > 0:
                ui.tint_rect(surface, (d, d + thick, thick, side_h), col, a)
                ui.tint_rect(surface, (w - d - thick, d + thick, thick, side_h), col, a)
