"""联机大厅场景：配置中继地址、创建/加入 6 位房间码、等待对端并开始对局。"""

from __future__ import annotations

from typing import Any

import pygame

from .. import config_store, environments, ui, web_bridge
from ..net import parse_ws_url
from .base import Scene

CODE_LEN = 6
DEFAULT_SERVER_URL = "ws://127.0.0.1:8765"
SERVER_MAX_LEN = 64
COPIED_SECONDS = 1.6
# 公共中继（broker.emqx.io）偶发抖动时自动补连：次数与间隔
RETRY_LIMIT = 2
RETRY_DELAY = 2.5
PANEL_SIZE = (880, 520)
COLUMN_SIZE = (384, 320)
COLUMN_TOP = 306
OK_COLOR = (140, 232, 170)
ERROR_COLOR = (255, 128, 124)
INPUT_FILL = (10, 18, 30)
INPUT_BORDER = (80, 120, 160)
INPUT_BORDER_FOCUS = (255, 214, 96)

ERROR_KEYS: dict[str, str] = {
    "room_not_found": "online.err_room_not_found",
    "room_full": "online.err_room_full",
    "bad_request": "online.err_bad_request",
    "no_peer": "online.err_no_peer",
    "already_in_room": "online.err_already_in_room",
    "server_full": "online.err_server_full",
}

WEB_KEY_CODES: dict[str, int] = {
    "enter": pygame.K_RETURN,
    "backspace": pygame.K_BACKSPACE,
    "escape": pygame.K_ESCAPE,
}


def web_default_relay_url() -> str:
    """网页版由页面注入的默认 wss:// 中继地址（未注入或非法时返回空串）。"""
    try:
        import platform as em_platform

        window = getattr(em_platform, "window", None)
        net = getattr(window, "ccNet", None)
        getter = getattr(net, "defaultRelay", None)
        url = str(getter() if getter is not None else "").strip()
        if not url:
            url = str(getattr(window, "CC_DEFAULT_RELAY", "") or "").strip()
        parse_ws_url(url)
        return url
    except Exception:
        return ""


class OnlineLobbyScene(Scene):
    def __init__(self, app: object) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.width = int(app.settings["display"]["width"])  # type: ignore[attr-defined]
        self.height = int(app.settings["display"]["height"])  # type: ignore[attr-defined]
        cx = self.width // 2
        self.time = 0.0
        self.client: Any = None
        self.panel_rect = pygame.Rect(cx - PANEL_SIZE[0] // 2, 150, *PANEL_SIZE)
        self.server_rect = pygame.Rect(cx - 242, 183, 448, 40)
        left_x = self.panel_rect.x + 36
        self.left_rect = pygame.Rect(left_x, COLUMN_TOP, *COLUMN_SIZE)
        self.right_rect = pygame.Rect(
            self.panel_rect.right - 36 - COLUMN_SIZE[0], COLUMN_TOP, *COLUMN_SIZE
        )
        self.code_rect = pygame.Rect(0, 0, 300, 52)
        self.code_rect.midtop = (self.right_rect.centerx, 354)
        self.create_btn = ui.Button(
            (self.left_rect.centerx - 150, 352, 300, 44),
            text_key="online.create",
            action=self._create,
            primary=True,
            size=20,
        )
        self.copy_btn = ui.Button(
            (self.left_rect.centerx - 105, 454, 210, 38),
            text_key="online.copy",
            action=self._copy_code,
            size=16,
            radius=12,
        )
        self.start_btn = ui.Button(
            (self.left_rect.centerx - 150, 538, 300, 48),
            text_key="online.start",
            action=self._start_match,
            primary=True,
            size=20,
        )
        self.join_btn = ui.Button(
            (self.right_rect.centerx - 110, 426, 220, 44),
            text_key="online.join",
            action=self._join,
            primary=False,
            size=20,
        )
        self.back_btn = ui.Button(
            (cx - 120, 700, 240, 40),
            text_key="online.back",
            action=self._back,
            size=16,
            radius=14,
        )
        self._reset_state()

    @property
    def text_input_active(self) -> bool:
        return self.focus in ("server", "code")

    def _reset_state(self) -> None:
        self.server_text = DEFAULT_SERVER_URL
        self.code_text = ""
        self.focus: str | None = None
        self.connected = False
        self.conn_state = "idle"
        self.role: str | None = None
        self.room_code = ""
        self.peer_joined = False
        self.error_code: str | None = None
        self.error_detail = ""
        self.copied_timer = 0.0
        self.starting = False
        self._joining = False
        self._pending: tuple[str, str] | None = None
        self._retry_at = 0.0
        self.retries_left = RETRY_LIMIT
        self._web_zones_key: tuple[tuple[Any, ...], ...] = ()

    # ------------------------------------------------------------------ 生命周期

    def on_enter(self, **kwargs: object) -> None:
        self.time = 0.0
        self.retries_left = RETRY_LIMIT
        self._retry_at = 0.0
        self._reset_state()
        for button in self._all_buttons():
            button.hovered = False
        self.client = self.app.online_client  # type: ignore[attr-defined]
        online_cfg = self.app.settings.setdefault("online", {})  # type: ignore[attr-defined]
        saved = str(online_cfg.get("server_url") or "").strip()
        if self._is_web() and (not saved or saved == DEFAULT_SERVER_URL):
            saved = web_default_relay_url() or saved
        self.server_text = saved or DEFAULT_SERVER_URL
        if self._is_web():
            web_bridge.clear()
        self._sync_web_hotzones()
        self._connect()

    def on_exit(self) -> None:
        """离开大厅（返回菜单或进入对局）：关闭网页输入桥并释放焦点。"""
        self.focus = None
        self._sync_text_input()
        if self._is_web():
            web_bridge.clear()
        self._web_zones_key = ()

    def _is_web(self) -> bool:
        return bool(getattr(self.app, "is_web", False))

    def _target_environment(self) -> str:
        env_id = self.app.profile.get("environment")  # type: ignore[attr-defined]
        return environments.get_environment(env_id).id

    # ------------------------------------------------------------------ 连接与房间

    def _connect(self) -> None:
        url = self.server_text.strip()
        try:
            parse_ws_url(url)
        except ValueError:
            self.connected = False
            self.conn_state = "failed"
            self._pending = None
            self._set_error("online.err_bad_url")
            return
        self.connected = False
        self.conn_state = "connecting"
        self._retry_at = 0.0
        self.role = None
        self.room_code = ""
        self.peer_joined = False
        self._joining = False
        self.starting = False
        self.client.connect(url, None, purpose="lobby")

    def _create(self) -> None:
        if self.role is not None or self.starting:
            return
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._clear_error()
        if self.connected and self.client.send_raw({"t": "create"}):
            return
        # 连接标志与实际连接不一致（公共中继偶发）时不要静默失败：
        # 登记待办并真正发起/重建连接，连上后由 connected 事件补发。
        self._pending = ("create", "")
        if self.conn_state != "connecting":
            self._connect()

    def _join(self) -> None:
        if self.role is not None or self.starting:
            return
        self.app.audio.play("click")  # type: ignore[attr-defined]
        code = self.code_text.strip().upper()
        if len(code) != CODE_LEN or not code.isascii() or not code.isalnum():
            self._set_error("online.err_bad_request")
            self._set_focus("code")
            return
        self._clear_error()
        if self.connected and self.client.send_raw({"t": "join", "room": code}):
            self._joining = True
            return
        self._pending = ("join", code)
        if self.conn_state != "connecting":
            self._connect()

    def _start_match(self) -> None:
        if self.role != "host" or not self.peer_joined or self.starting:
            return
        self.app.audio.play("click")  # type: ignore[attr-defined]
        env_id = self._target_environment()
        self.starting = True
        self._clear_error()
        self.client.send_to_peer(
            {"type": "start", "environment": env_id, "difficulty": "normal"}
        )
        self.app.start_online_game(  # type: ignore[attr-defined]
            role="host",
            environment=env_id,
            difficulty="normal",
            connection=self.client,
            room=self.room_code,
        )
        # 房主本地开赛：给对方 1.5 秒准备，避免蛇一进场就撞死
        model = getattr(getattr(self.app, "scene", None), "model", None)
        if model is not None:
            grace = float(model.cfg.get("online", {}).get("start_grace_seconds", 1.5))
            model.start_grace_remaining = grace

    def _copy_code(self) -> None:
        if not self.room_code:
            return
        self.app.audio.play("click")  # type: ignore[attr-defined]
        if self._is_web() and web_bridge.copy_text(self.room_code):
            self.copied_timer = COPIED_SECONDS
            return
        try:
            import pygame.scrap as scrap

            scrap.put_text(self.room_code)
            self.copied_timer = COPIED_SECONDS
        except Exception:
            self.copied_timer = 0.0

    def _back(self) -> None:
        self.app.audio.play("click")  # type: ignore[attr-defined]
        self._leave()
        self.app.switch("menu")  # type: ignore[attr-defined]

    def _leave(self) -> None:
        self._pending = None
        self.focus = None
        self._sync_text_input()
        self.connected = False
        self.role = None
        self.peer_joined = False
        self.starting = False
        client = self.client
        if client is not None:
            try:
                client.leave()
            except Exception:
                pass

    # ------------------------------------------------------------------ 网络事件

    def update(self, dt: float) -> None:
        self.time += dt
        if self.copied_timer > 0.0:
            self.copied_timer = max(0.0, self.copied_timer - dt)
        if self._retry_at and self.time >= self._retry_at:
            self._retry_at = 0.0
            self._connect()
        self._sync_web_hotzones()
        if self._is_web() and web_bridge.input_available():
            self._poll_web_input()
        client = self.client
        if client is None:
            return
        for event in client.poll_events():
            self._handle_net(event)

    def _handle_net(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "connected":
            self.connected = True
            self.conn_state = "connected"
            if self.error_code in (
                "online.err_connect_failed",
                "online.err_bad_url",
                "online.err_disconnected",
            ):
                self._clear_error()
            pending = self._pending
            self._pending = None
            if pending is not None:
                action, code = pending
                if action == "create" and self.role is None:
                    self.client.send_raw({"t": "create"})
                elif action == "join" and self.role is None:
                    self._joining = True
                    self.client.send_raw({"t": "join", "room": code})
        elif kind == "connect_failed":
            self.connected = False
            self.conn_state = "failed"
            was_pending = self._pending is not None
            self._pending = None
            self._joining = False
            self._set_error("online.err_connect_failed")
            # 公共中继偶发抖动（同一出口短时间反复建连会被限流）：
            # 进大厅或点按钮发起的这次连接失败后自动补两次，避免"点了没反应"。
            if (was_pending or self.role is None) and self.retries_left > 0:
                self.retries_left -= 1
                self._retry_at = self.time + RETRY_DELAY
        elif kind == "disconnected":
            was_started = self.starting
            self.connected = False
            self.conn_state = "failed"
            self.role = None
            self.room_code = ""
            self.peer_joined = False
            self._joining = False
            if not was_started:
                self._set_error("online.err_disconnected")
        elif kind == "created":
            room = event.get("room")
            self.role = "host"
            self.room_code = str(room) if room else ""
            self.peer_joined = False
            self._clear_error()
        elif kind == "joined":
            room = event.get("room")
            self.role = "guest"
            self.room_code = str(room) if room else self.code_text.strip().upper()
            self.peer_joined = True
            self._joining = False
            self._clear_error()
        elif kind == "peer_joined":
            if self.role == "host":
                self.peer_joined = True
                self._clear_error()
        elif kind == "peer":
            data = event.get("data")
            if (
                self.role == "guest"
                and isinstance(data, dict)
                and data.get("type") == "start"
            ):
                env_id = environments.get_environment(data.get("environment")).id
                difficulty = str(data.get("difficulty", "normal"))
                if difficulty not in ("easy", "normal", "hard"):
                    difficulty = "normal"
                self.starting = True
                self.app.start_online_game(  # type: ignore[attr-defined]
                    role="guest",
                    environment=env_id,
                    difficulty=difficulty,
                    connection=self.client,
                    room=self.room_code,
                )
        elif kind == "peer_left":
            if self.role == "host":
                self.peer_joined = False
                self._set_error("online.err_peer_left")
            else:
                self.role = None
                self.room_code = ""
                self.peer_joined = False
                self._set_error("online.err_peer_left")
        elif kind == "error":
            self._joining = False
            code = str(event.get("code") or "")
            key = ERROR_KEYS.get(code)
            if key is not None:
                self._set_error(key)
            else:
                self._set_error("online.err_unknown", code)

    # ------------------------------------------------------------------ 文本输入

    def _set_error(self, key: str, detail: str = "") -> None:
        self.error_code = key
        self.error_detail = detail

    def _clear_error(self) -> None:
        self.error_code = None
        self.error_detail = ""

    def _status_line(self) -> tuple[str, tuple[int, int, int]]:
        tr = self.app.tr  # type: ignore[attr-defined]
        if self.error_code is not None:
            if self.error_code == "online.err_unknown":
                text = tr.t("online.err_unknown", code=self.error_detail)
            else:
                text = tr.t(self.error_code)
            return text, ERROR_COLOR
        if self.conn_state == "connecting":
            return tr.t("online.connecting"), ui.TEXT_ACCENT
        if self.connected:
            return tr.t("online.connected"), OK_COLOR
        return "", ui.TEXT_DIM

    def _set_focus(self, focus: str | None) -> None:
        if self.focus == focus:
            return
        if self.focus == "server":
            self._commit_server()
        self.focus = focus
        self._sync_text_input()

    def _sync_web_hotzones(self) -> None:
        """网页版：把两个输入框的归一化矩形告知浏览器输入桥（变化时才下发）。"""
        if not self._is_web() or not web_bridge.input_available():
            return
        w = max(1, self.width)
        h = max(1, self.height)
        rects: list[tuple[str, pygame.Rect]] = [("server", self.server_rect)]
        if self.role is None and not self.starting:
            rects.append(("code", self.code_rect))
        zones: list[dict[str, Any]] = []
        for kind, rect in rects:
            zones.append(
                {
                    "kind": kind,
                    "x": round(rect.x / w, 5),
                    "y": round(rect.y / h, 5),
                    "w": round(rect.w / w, 5),
                    "h": round(rect.h / h, 5),
                }
            )
        if self.role == "host" and self.room_code:
            copy_rect = self.copy_btn.rect
            zones.append(
                {
                    "kind": "copy",
                    "copy": self.room_code,
                    "x": round(copy_rect.x / w, 5),
                    "y": round(copy_rect.y / h, 5),
                    "w": round(copy_rect.w / w, 5),
                    "h": round(copy_rect.h / h, 5),
                }
            )
        key = tuple(
            (z["kind"], z["x"], z["y"], z["w"], z["h"], z.get("copy", ""))
            for z in zones
        )
        if key == self._web_zones_key:
            return
        self._web_zones_key = key
        web_bridge.set_hotzones(zones)

    def _poll_web_input(self) -> None:
        """处理浏览器输入桥（隐藏 input + 软键盘）转发的事件。"""
        for item in web_bridge.poll_input():
            kind = item.get("t")
            if kind == "focus":
                target = str(item.get("k") or "")
                if target not in ("server", "code"):
                    continue
                if target == "code" and (self.role is not None or self.starting):
                    web_bridge.blur()
                    continue
                self._set_focus(target)
            elif kind == "text":
                self._append_text(str(item.get("s") or ""))
            elif kind == "set":
                self._set_focused_text(str(item.get("s") or ""))
            elif kind == "copied":
                self.copied_timer = COPIED_SECONDS
            elif kind == "key":
                code = WEB_KEY_CODES.get(str(item.get("k") or ""))
                if code is not None:
                    synthetic = pygame.event.Event(
                        pygame.KEYDOWN, key=code, mod=0, unicode=""
                    )
                    self._handle_key(synthetic)
            elif kind == "blur":
                if self.focus in ("server", "code"):
                    self._set_focus(None)

    def _sync_text_input(self) -> None:
        """网页/手机聚焦输入框时启用浏览器输入桥（隐藏 input 弹出软键盘）；
        没有桥接脚本的旧构建退回 SDL 文本输入。"""
        if not self._is_web():
            return
        if web_bridge.input_available():
            try:
                pygame.key.stop_text_input()
            except pygame.error:
                pass
            if self.focus in ("code", "server"):
                limit = CODE_LEN if self.focus == "code" else SERVER_MAX_LEN
                text = self.code_text if self.focus == "code" else self.server_text
                web_bridge.focus(self.focus, text, limit)
            else:
                web_bridge.blur()
            return
        try:
            if self.focus == "code":
                pygame.key.start_text_input()
                pygame.key.set_text_input_rect(self.code_rect)
            elif self.focus == "server":
                pygame.key.start_text_input()
                pygame.key.set_text_input_rect(self.server_rect)
            else:
                pygame.key.stop_text_input()
        except pygame.error:
            pass

    def _commit_server(self) -> None:
        text = self.server_text.strip()
        online_cfg = self.app.settings.setdefault("online", {})  # type: ignore[attr-defined]
        saved = str(online_cfg.get("server_url") or DEFAULT_SERVER_URL).strip()
        try:
            parse_ws_url(text)
        except ValueError:
            self.server_text = saved
            if self.error_code == "online.err_bad_url":
                self._clear_error()
            return
        self.server_text = text
        changed = text != saved
        online_cfg["server_url"] = text
        try:
            config_store.save_settings(
                self.app.settings, self.app.data_dir  # type: ignore[attr-defined]
            )
        except Exception:
            pass
        if changed:
            self._clear_error()
            self._pending = None
            self._connect()

    def _clipboard_text(self) -> str:
        try:
            import pygame.scrap as scrap

            text = scrap.get_text()
            if text:
                return str(text).replace("\x00", "").strip()
        except Exception:
            pass
        return ""

    def _set_focused_text(self, text: str) -> None:
        """网页输入条整体回写（浏览器侧已是最终值，这里只做一次过滤）。"""
        if self.focus == "code":
            clean = "".join(ch for ch in text if ch.isascii() and ch.isalnum())[
                :CODE_LEN
            ]
            self.code_text = clean.upper()
            if clean:
                self._clear_error()
        elif self.focus == "server":
            clean = "".join(ch for ch in text if ch and ch.isprintable())
            self.server_text = clean[:SERVER_MAX_LEN]
            if clean:
                self._clear_error()

    def _append_text(self, text: str) -> None:
        """把键入/输入法提交的文本写入当前聚焦输入框（房间码只留字母数字）。"""
        if self.focus == "code":
            for ch in text:
                if ch.isascii() and ch.isalnum() and len(self.code_text) < CODE_LEN:
                    self.code_text += ch.upper()
                    self._clear_error()
        elif self.focus == "server":
            for ch in text:
                if ch and ch.isprintable() and len(self.server_text) < SERVER_MAX_LEN:
                    self.server_text += ch

    def _handle_key(self, event: pygame.event.Event) -> None:
        key = event.key
        if key == pygame.K_ESCAPE:
            self._back()
            return
        # 网页/手机的字符统一由 TEXTINPUT 提交，避免与 KEYDOWN 重复写入
        typed_on_keydown = not self._is_web()
        ctrl = bool(getattr(event, "mod", 0) & pygame.KMOD_CTRL)
        if self.focus == "server":
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._commit_server()
                if self.error_code != "online.err_bad_url":
                    self.focus = None
                    self._sync_text_input()
            elif key == pygame.K_BACKSPACE:
                self.server_text = self.server_text[:-1]
            elif key == pygame.K_v and ctrl:
                text = self._clipboard_text()
                if text:
                    self.server_text = (self.server_text + text)[:SERVER_MAX_LEN]
            elif typed_on_keydown:
                ch = getattr(event, "unicode", "")
                if ch and ch.isprintable() and len(self.server_text) < SERVER_MAX_LEN:
                    self.server_text += ch
            return
        if self.focus == "code":
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._join()
            elif key == pygame.K_BACKSPACE:
                self.code_text = self.code_text[:-1]
            elif key == pygame.K_v and ctrl:
                for ch in self._clipboard_text():
                    if ch.isascii() and ch.isalnum() and len(self.code_text) < CODE_LEN:
                        self.code_text += ch.upper()
                if self.code_text:
                    self._clear_error()
            elif typed_on_keydown:
                ch = getattr(event, "unicode", "")
                if (
                    ch
                    and ch.isascii()
                    and ch.isalnum()
                    and len(self.code_text) < CODE_LEN
                ):
                    self.code_text += ch.upper()
                    self._clear_error()
            return

    # ------------------------------------------------------------------ 事件

    def _all_buttons(self) -> list[ui.Button]:
        return [
            self.create_btn,
            self.copy_btn,
            self.start_btn,
            self.join_btn,
            self.back_btn,
        ]

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            self._handle_key(event)
            return
        if event.type == getattr(pygame, "TEXTINPUT", -1):
            if (
                self._is_web()
                and not web_bridge.input_available()
                and self.focus in ("server", "code")
            ):
                self._append_text(str(getattr(event, "text", "") or ""))
            return
        if event.type == pygame.MOUSEMOTION:
            for button in self._all_buttons():
                button.handle_event(event)
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self.server_rect.collidepoint(pos):
                self._set_focus("server")
                return
            if (
                self.code_rect.collidepoint(pos)
                and self.role is None
                and not self.starting
            ):
                self._set_focus("code")
                return
            self._set_focus(None)
            for button in self._all_buttons():
                if button.handle_event(event):
                    return

    # ------------------------------------------------------------------ 渲染

    def _draw_input(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        text: str,
        placeholder: str,
        focused: bool,
        size: int,
    ) -> None:
        border = INPUT_BORDER_FOCUS if focused else INPUT_BORDER
        ui.draw_panel(
            surface,
            rect,
            fill=INPUT_FILL,
            border=border,
            radius=10,
            alpha=245,
            border_width=2,
        )
        cursor = ""
        if focused and int(self.time * 2.0) % 2 == 0:
            cursor = "|"
        if text:
            ui.draw_text(
                surface,
                text + cursor,
                size,
                ui.TEXT_LIGHT,
                rect.center,
                anchor="center",
                shadow=False,
            )
        else:
            ui.draw_text(
                surface,
                placeholder + cursor,
                size - 1,
                ui.TEXT_DIM,
                rect.center,
                anchor="center",
                shadow=False,
            )

    def _draw_room_code(self, surface: pygame.Surface) -> None:
        tr = self.app.tr  # type: ignore[attr-defined]
        cx = self.left_rect.centerx
        ui.draw_text(
            surface,
            self.room_code or "------",
            54,
            ui.TEXT_ACCENT,
            (cx, 418),
            anchor="center",
            bold=True,
        )
        if self.role == "host":
            if self.peer_joined:
                ui.draw_text(
                    surface,
                    tr.t("online.peer_joined"),
                    17,
                    OK_COLOR,
                    (cx, 514),
                    anchor="center",
                    bold=True,
                )
            else:
                ui.draw_text(
                    surface,
                    tr.t("online.waiting_peer"),
                    17,
                    ui.TEXT_DIM,
                    (cx, 514),
                    anchor="center",
                )
        elif self.role == "guest":
            ui.draw_text(
                surface,
                tr.t("online.guest_note"),
                18,
                OK_COLOR,
                (cx, 492),
                anchor="center",
                bold=True,
            )
            ui.draw_text(
                surface,
                tr.t("online.start_hint"),
                15,
                ui.TEXT_DIM,
                (cx, 524),
                anchor="center",
            )

    def render(self, surface: pygame.Surface) -> None:
        tr = self.app.tr  # type: ignore[attr-defined]
        cx = self.width // 2
        ui.draw_text(
            surface,
            tr.t("online.title"),
            54,
            ui.TEXT_LIGHT,
            (cx, 72),
            anchor="center",
            bold=True,
        )
        ui.draw_text(
            surface,
            tr.t("online.subtitle"),
            18,
            ui.TEXT_DIM,
            (cx, 120),
            anchor="center",
        )
        panel = self.panel_rect
        ui.draw_panel(
            surface,
            panel,
            fill=(14, 22, 36),
            border=(86, 140, 200),
            radius=22,
            alpha=215,
            border_width=2,
        )

        # 服务器地址
        ui.draw_text(
            surface,
            tr.t("online.server_label"),
            18,
            ui.TEXT_LIGHT,
            (panel.x + 38, self.server_rect.centery),
            anchor="midleft",
            bold=True,
        )
        self._draw_input(
            surface,
            self.server_rect,
            self.server_text,
            DEFAULT_SERVER_URL,
            self.focus == "server",
            18,
        )
        ui.draw_text(
            surface,
            tr.t("online.server_hint"),
            14,
            ui.TEXT_DIM,
            (self.server_rect.x + 4, self.server_rect.bottom + 8),
            anchor="topleft",
            shadow=False,
        )
        status_text, status_color = self._status_line()
        if status_text:
            ui.draw_text(
                surface,
                status_text,
                17,
                status_color,
                (panel.x + 38, 268),
                anchor="midleft",
                bold=self.error_code is not None,
            )
        pygame.draw.line(
            surface,
            (62, 96, 136),
            (panel.x + 36, 292),
            (panel.right - 36, 292),
            1,
        )

        # 左列：创建房间 / 房间码
        for rect in (self.left_rect, self.right_rect):
            ui.draw_panel(
                surface,
                rect,
                fill=(11, 19, 32),
                border=(64, 98, 136),
                radius=16,
                alpha=170,
                border_width=1,
            )
        lx = self.left_rect.centerx
        ui.draw_text(
            surface,
            tr.t("online.create"),
            22,
            ui.TEXT_LIGHT,
            (lx, 330),
            anchor="center",
            bold=True,
        )
        if self.role is None:
            self.create_btn.draw(surface, tr)
            if self.starting:
                ui.draw_text(
                    surface,
                    tr.t("online.starting"),
                    17,
                    ui.TEXT_ACCENT,
                    (lx, 470),
                    anchor="center",
                )
        else:
            self._draw_room_code(surface)
            if self.role == "host":
                copied = self.copied_timer > 0.0
                self.copy_btn.draw(
                    surface,
                    tr,
                    label=tr.t("online.copied") if copied else tr.t("online.copy"),
                    highlight=copied,
                )
                if self.peer_joined:
                    self.start_btn.draw(
                        surface,
                        tr,
                        label=(
                            tr.t("online.starting")
                            if self.starting
                            else tr.t("online.start")
                        ),
                    )

        # 右列：加入房间
        rx = self.right_rect.centerx
        ui.draw_text(
            surface,
            tr.t("online.join"),
            22,
            ui.TEXT_LIGHT,
            (rx, 330),
            anchor="center",
            bold=True,
        )
        if self.role is None and not self.starting:
            self._draw_input(
                surface,
                self.code_rect,
                self.code_text,
                tr.t("online.code_hint"),
                self.focus == "code",
                26,
            )
            self.join_btn.draw(surface, tr)
        elif self.role == "host":
            ui.draw_text(
                surface,
                tr.t("online.host_note"),
                14,
                ui.TEXT_DIM,
                (rx, 512),
                anchor="center",
            )

        env_id = self._target_environment()
        env_name = tr.t(environments.get_environment(env_id).name_key)
        ui.draw_text(
            surface,
            tr.t("online.env_line", env=env_name),
            17,
            ui.TEXT_ACCENT,
            (cx, panel.bottom - 24),
            anchor="center",
        )
        self.back_btn.draw(surface, tr)
