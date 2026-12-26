"""第二阶段网页/手机发布测试：asyncio 入口、网页文本输入与默认中继、触屏控制、
按可视区裁剪绘制，以及 tools/build_web.py 打包脚本的纯函数与暂存逻辑。"""

from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pygame
import pytest
import tomllib
from src.modules import config_store, quiz
from src.modules.app import App
from src.modules.core.game_model import FieldItem, Segment
from src.modules.scenes.online_lobby import (
    CODE_LEN,
    DEFAULT_SERVER_URL,
    web_default_relay_url,
)

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------ 通用辅助


def quiet_settings() -> dict[str, Any]:
    settings = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    settings["quiz"]["revive_enabled"] = False
    settings["quiz"]["fuse_quiz_enabled"] = False
    settings["collection"]["element_crystals"] = False
    settings["collection"]["history_enabled"] = False
    settings["collection"]["hazard_tips"] = False
    return settings


@pytest.fixture()
def app(tmp_path: Path):
    application = App(data_dir=tmp_path / "data", settings=quiet_settings())
    yield application
    application.close()


def click(application: App, pos: tuple[int, int]) -> None:
    application.handle_event(
        pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))
    )
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1)
    )
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1)
    )


def key(
    application: App,
    key_code: int,
    unicode_text: str = "",
    mod: int = 0,
) -> None:
    application.handle_event(
        pygame.event.Event(
            pygame.KEYDOWN,
            key=key_code,
            mod=mod,
            unicode=unicode_text,
            scancode=0,
        )
    )


def text_input(application: App, text: str) -> None:
    application.handle_event(pygame.event.Event(pygame.TEXTINPUT, text=text))


def finger(
    scene: Any,
    kind: int,
    px: float,
    py: float,
    *,
    finger_id: int = 1,
) -> pygame.event.Event:
    return pygame.event.Event(
        kind,
        x=(px + 0.5) / scene.width,
        y=(py + 0.5) / scene.height,
        dx=0.0,
        dy=0.0,
        finger_id=finger_id,
        touch_id=finger_id,
        pressure=1.0,
        timestamp=0,
    )


def field_center(gs: Any) -> tuple[int, int]:
    return (gs.field_x + gs.view_w // 2, gs.field_y + gs.view_h // 2)


def place_snake(
    gs: Any,
    coords: list[tuple[int, int]],
    direction: tuple[int, int],
) -> None:
    model = gs.model
    model.segments = [Segment(x, y) for x, y in coords]
    model.direction = direction
    model.pending_dirs.clear()


def clear_entities(model: Any) -> None:
    for name in (
        "foods",
        "strongs",
        "fh_pairs",
        "explosions",
        "clouds",
        "fires",
        "hazards",
        "opponents",
        "drops",
        "impurities",
        "pools",
        "crystals",
        "obstacles",
        "gate_walls",
        "particles",
        "element_chips",
    ):
        getattr(model, name).clear()
    model.node = None


class FakeConn:
    """联机对局测试用的假连接：记录 send_to_peer / send_raw 调用。"""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.raw: list[dict[str, Any]] = []

    def send_to_peer(self, data: dict[str, Any]) -> None:
        self.sent.append(data)

    def send_raw(self, data: dict[str, Any]) -> None:
        self.raw.append(data)

    def poll_events(self) -> list[dict[str, Any]]:
        return []

    def leave(self) -> None:
        pass


def enter_lobby_offline(application: App) -> list[str]:
    calls: list[str] = []
    application.online_client.connect = lambda url, sink, purpose=None: calls.append(
        url
    )
    application.switch("online")
    return calls


def patch_key_input(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    calls: list[tuple[Any, ...]] = []
    monkeypatch.setattr(
        pygame.key, "start_text_input", lambda: calls.append(("start",))
    )
    monkeypatch.setattr(pygame.key, "stop_text_input", lambda: calls.append(("stop",)))
    monkeypatch.setattr(
        pygame.key,
        "set_text_input_rect",
        lambda rect: calls.append(("rect", tuple(rect))),
    )
    return calls


def load_build_web() -> Any:
    path = ROOT / "tools" / "build_web.py"
    spec = importlib.util.spec_from_file_location("cc_build_web", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------------ 入口与主循环


def test_main_py_is_ascii_async_entry_for_desktop_and_pygbag() -> None:
    raw = (ROOT / "main.py").read_bytes()
    # pygbag 在 Windows 用系统区域编码（GBK）读取入口文件，入口必须保持纯 ASCII
    text = raw.decode("ascii")
    compile(text, "main.py", "exec")
    assert "async def main()" in text
    assert "await app.run_async()" in text
    assert "asyncio.run(main())" in text
    # pygbag 运行时只扫描入口文件的 PEP 723 依赖，缺了它浏览器里 import pygame 是空包
    lines = text.splitlines()
    start = lines.index("# /// script")
    end = lines.index("# ///", start + 1)
    block = tomllib.loads("\n".join(line[2:] for line in lines[start + 1 : end]))
    assert any(dep.startswith("pygame-ce") for dep in block["dependencies"])


def test_run_async_renders_limited_frames_and_stops_on_quit(tmp_path: Path) -> None:
    application = App(data_dir=tmp_path, settings=quiet_settings())
    try:
        calls: list[int] = []
        original = application.render

        def counting_render() -> None:
            calls.append(1)
            original()

        application.render = counting_render  # type: ignore[method-assign]
        asyncio.run(application.run_async(max_frames=3))
        assert len(calls) == 3

        calls.clear()
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        asyncio.run(application.run_async(max_frames=10))
        assert calls == []
    finally:
        application.close()


def test_desktop_init_stops_text_input(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(pygame.key, "stop_text_input", lambda: calls.append("stop"))
    application = App(data_dir=tmp_path, settings=quiet_settings())
    try:
        assert calls == ["stop"]
    finally:
        application.close()


# ------------------------------------------------------------------ 网页文本输入


def test_web_lobby_textinput_drives_code_and_server_fields(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    application = App(data_dir=tmp_path / "lobby", settings=quiet_settings())
    try:
        connect_calls = enter_lobby_offline(application)
        lobby = application.scene
        application.is_web = True
        calls = patch_key_input(monkeypatch)

        # 点击房间码输入框：开启文本输入并把输入法候选窗锚定到输入框
        click(application, lobby.code_rect.center)
        assert lobby.focus == "code" and lobby.text_input_active
        assert calls == [("start",), ("rect", tuple(lobby.code_rect))]

        # 网页/手机字符由 TEXTINPUT 提交（一次可含 IME 整串）；非法字符过滤并转大写
        text_input(application, "ab12!c")
        assert lobby.code_text == "AB12C"
        text_input(application, "d")
        assert lobby.code_text == "AB12CD"[:CODE_LEN]
        text_input(application, "z")
        assert len(lobby.code_text) == CODE_LEN
        # 网页上 KEYDOWN 的 unicode 不再重复写入（防双写）
        key(application, pygame.K_z, "z")
        assert len(lobby.code_text) == CODE_LEN
        key(application, pygame.K_BACKSPACE)
        assert len(lobby.code_text) == CODE_LEN - 1

        # 切到中继地址输入框：重新锚定候选窗；TEXTINPUT 写入可打印字符
        click(application, lobby.server_rect.center)
        assert lobby.focus == "server"
        assert calls[-2:] == [("start",), ("rect", tuple(lobby.server_rect))]
        lobby.server_text = ""
        relay = "wss://relay.example.com/ws"
        text_input(application, relay)
        assert lobby.server_text == relay

        # 回车提交：保存到设置、重连、结束输入并停用文本输入
        connect_calls.clear()
        key(application, pygame.K_RETURN)
        assert lobby.focus is None
        assert calls[-1] == ("stop",)
        assert application.settings["online"]["server_url"] == relay
        saved = config_store.load_settings(application.data_dir)
        assert saved["online"]["server_url"] == relay
        assert connect_calls == [relay]

        # 非法房间码提交会把焦点切回房间码框并重新开启文本输入（即使此前已聚焦）
        lobby._set_focus(None)
        lobby.code_text = "AB"
        calls.clear()
        lobby._join()
        assert lobby.error_code == "online.err_bad_request"
        assert lobby.focus == "code"
        assert calls == [("start",), ("rect", tuple(lobby.code_rect))]
    finally:
        application.close()


def test_desktop_lobby_keeps_keydown_unicode_input(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    application = App(data_dir=tmp_path / "lobby", settings=quiet_settings())
    try:
        enter_lobby_offline(application)
        lobby = application.scene
        assert application.is_web is False
        calls = patch_key_input(monkeypatch)

        click(application, lobby.code_rect.center)
        assert lobby.focus == "code"
        # 桌面不启用文本输入/虚拟键盘
        assert calls == []
        key(application, pygame.K_a, "a")
        key(application, pygame.K_7, "7")
        assert lobby.code_text == "A7"
        # 桌面字符来自 KEYDOWN，TEXTINPUT 不再叠加
        text_input(application, "xy")
        assert lobby.code_text == "A7"

        click(application, lobby.server_rect.center)
        assert lobby.focus == "server"
        lobby.server_text = "ws://"
        key(application, pygame.K_h, "h")
        assert lobby.server_text == "ws://h"
        assert calls == []
    finally:
        application.close()


# ------------------------------------------------------------------ 网页默认中继


def test_web_default_relay_url_reads_ccnet_and_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import platform as platform_mod

    def set_window(**attrs: Any) -> None:
        monkeypatch.setattr(
            platform_mod, "window", SimpleNamespace(**attrs), raising=False
        )

    relay = "wss://relay.example.com/ws"
    set_window(ccNet=SimpleNamespace(defaultRelay=lambda: relay))
    assert web_default_relay_url() == relay

    # ccNet 未注入时读 window.CC_DEFAULT_RELAY
    set_window(CC_DEFAULT_RELAY="  wss://fallback.example/ws  ")
    assert web_default_relay_url() == "wss://fallback.example/ws"

    # 非 ws/wss 或空地址视为无效
    set_window(ccNet=SimpleNamespace(defaultRelay=lambda: "https://not-ws.example"))
    assert web_default_relay_url() == ""
    set_window(CC_DEFAULT_RELAY="")
    assert web_default_relay_url() == ""

    # JS 调用异常时兜底为空串
    def boom() -> str:
        raise RuntimeError("js error")

    set_window(ccNet=SimpleNamespace(defaultRelay=boom))
    assert web_default_relay_url() == ""

    # 非网页环境（没有 platform.window）返回空串
    monkeypatch.delattr(platform_mod, "window", raising=False)
    assert web_default_relay_url() == ""


def test_lobby_uses_injected_relay_on_web_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import platform as platform_mod

    relay = "wss://relay.example.com/ws"
    monkeypatch.setattr(
        platform_mod,
        "window",
        SimpleNamespace(ccNet=SimpleNamespace(defaultRelay=lambda: relay)),
        raising=False,
    )

    # 网页 + 未保存自定义地址（默认值）：采用页面注入的 wss 中继
    settings = quiet_settings()
    settings["online"]["server_url"] = DEFAULT_SERVER_URL
    web_app = App(data_dir=tmp_path / "web", settings=settings)
    try:
        web_app.is_web = True
        connect_calls = enter_lobby_offline(web_app)
        lobby = web_app.scene
        assert lobby.server_text == relay
        assert connect_calls == [relay]
        lobby._commit_server()
        assert web_app.settings["online"]["server_url"] == relay
        assert (
            config_store.load_settings(web_app.data_dir)["online"]["server_url"]
            == relay
        )
    finally:
        web_app.close()

    # 网页但玩家保存过自定义地址：保留玩家地址，不覆盖为注入值
    settings = quiet_settings()
    settings["online"]["server_url"] = "ws://192.168.1.8:8765"
    custom_app = App(data_dir=tmp_path / "custom", settings=settings)
    try:
        custom_app.is_web = True
        calls = enter_lobby_offline(custom_app)
        assert custom_app.scene.server_text == "ws://192.168.1.8:8765"
        assert calls == ["ws://192.168.1.8:8765"]
    finally:
        custom_app.close()

    # 桌面端即使页面存在注入值也不采用
    settings = quiet_settings()
    settings["online"]["server_url"] = ""
    desktop_app = App(data_dir=tmp_path / "desktop", settings=settings)
    try:
        assert desktop_app.is_web is False
        calls = enter_lobby_offline(desktop_app)
        assert desktop_app.scene.server_text == DEFAULT_SERVER_URL
        assert calls == [DEFAULT_SERVER_URL]
    finally:
        desktop_app.close()


# ------------------------------------------------------------------ 触屏控制


def test_touch_swipe_queues_turns_with_threshold_and_dedupe(app: App) -> None:
    application = app
    application.start_game(
        initial_length=6, injected_group="none", environment="classic"
    )
    gs = application.scene
    assert gs.is_web is False
    place_snake(gs, [(24, 15), (23, 15), (22, 15), (21, 15)], (1, 0))
    model = gs.model
    cx, cy = field_center(gs)

    application.handle_event(finger(gs, pygame.FINGERDOWN, cx, cy, finger_id=2))
    assert gs._swipe_origin == (cx, cy) and gs._swipe_finger == 2

    # 未越过阈值：不转向
    application.handle_event(finger(gs, pygame.FINGERMOTION, cx, cy - 20, finger_id=2))
    assert list(model.pending_dirs) == []

    # 越阈值向上滑动：入队向上并重置原点
    application.handle_event(finger(gs, pygame.FINGERMOTION, cx, cy - 30, finger_id=2))
    assert list(model.pending_dirs) == [(0, -1)]
    assert gs._swipe_origin == (cx, cy - 30)

    # 手势继续朝同方向滑动：同一手势内同向去重
    application.handle_event(finger(gs, pygame.FINGERMOTION, cx, cy - 70, finger_id=2))
    assert list(model.pending_dirs) == [(0, -1)]

    # 不回抬起继续横向滑动：可连续滑出第二个转向
    application.handle_event(
        finger(gs, pygame.FINGERMOTION, cx - 40, cy - 70, finger_id=2)
    )
    assert list(model.pending_dirs) == [(0, -1), (-1, 0)]

    # 其他手指的移动不影响当前滑动
    application.handle_event(finger(gs, pygame.FINGERMOTION, cx, cy + 100, finger_id=9))
    assert list(model.pending_dirs) == [(0, -1), (-1, 0)]

    application.handle_event(finger(gs, pygame.FINGERUP, cx - 40, cy - 70, finger_id=2))
    assert gs._swipe_origin is None and gs._swipe_finger is None


def test_touch_joystick_and_pause_respect_web_flag_and_hit_inflate(app: App) -> None:
    application = app
    application.start_game(
        initial_length=6, injected_group="none", environment="classic"
    )
    gs = application.scene
    place_snake(gs, [(24, 15), (23, 15), (22, 15), (21, 15)], (1, 0))
    model = gs.model

    joy = gs.touch_joy_rect
    # 桌面端：FINGER 不命中摇杆（摇杆只在网页绘制），而是记为滑动手势起点
    application.handle_event(finger(gs, pygame.FINGERDOWN, *joy.center))
    assert list(model.pending_dirs) == []
    assert gs._swipe_origin == joy.center
    application.handle_event(finger(gs, pygame.FINGERUP, *joy.center))
    assert gs._swipe_origin is None

    # 桌面端：鼠标按下摇杆区域也不触发（网页鼠标才启用）
    click(application, joy.center)
    assert list(model.pending_dirs) == []
    assert gs._swipe_origin is None

    # 网页端：按住摇杆中心是死区，不转向；向上拖出死区立刻上转
    gs.is_web = True
    cx, cy = joy.center
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(cx, cy), button=1)
    )
    assert gs._joy_mouse is True
    assert list(model.pending_dirs) == []
    application.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=(cx, cy - 60), rel=(0, -60), buttons=(1, 0, 0)
        )
    )
    assert list(model.pending_dirs) == [(0, -1)]
    model.pending_dirs.clear()
    # 同一方向不重复入队，换方向才入队
    application.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=(cx, cy - 70), rel=(0, -10), buttons=(1, 0, 0)
        )
    )
    assert list(model.pending_dirs) == []
    application.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=(cx, cy + 70), rel=(0, 140), buttons=(1, 0, 0)
        )
    )
    assert list(model.pending_dirs) == [(0, 1)]
    model.pending_dirs.clear()
    # 摇柄不会跑出底座
    application.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=(cx, cy + 400), rel=(0, 400), buttons=(1, 0, 0)
        )
    )
    _, knob_y = gs._joy_knob
    assert knob_y - cy <= gs.joy_radius
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(cx, cy), button=1)
    )
    assert gs._joy_mouse is False and gs._joy_knob is None

    # 摇杆外仍是滑动转向：按住场地中央往上滑
    model.pending_dirs.clear()
    sx, sy = field_center(gs)
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(sx, sy), button=1)
    )
    assert gs._swipe_mouse is True
    application.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=(sx, sy - 40), rel=(0, -40), buttons=(1, 0, 0)
        )
    )
    assert list(model.pending_dirs) == [(0, -1)]
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(sx, sy - 40), button=1)
    )
    assert gs._swipe_mouse is False
    model.pending_dirs.clear()

    # 点击屏幕暂停键（同样带外扩热区）：切换暂停并重置滑动
    pause_rect = gs.touch_pause_rect
    gs._swipe_origin = (cx, cy)
    application.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pause_rect.center, button=1)
    )
    assert gs.paused is True
    assert gs._swipe_origin is None
    gs.paused = False

    # 网页端：FINGER 同样驱动摇杆（按下 -> 拖出死区 -> 抬起归位）
    model.pending_dirs.clear()
    jx, jy = gs.touch_joy_rect.center
    application.handle_event(finger(gs, pygame.FINGERDOWN, jx, jy))
    assert gs._joy_finger == 1
    application.handle_event(finger(gs, pygame.FINGERMOTION, jx, jy - 60))
    assert list(model.pending_dirs) == [(0, -1)]
    application.handle_event(finger(gs, pygame.FINGERUP, jx, jy - 60))
    assert gs._joy_finger is None and gs._joy_knob is None
    model.pending_dirs.clear()


def test_touch_controls_render_only_on_web_and_draw_buttons(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    application = app
    application.start_game(
        initial_length=6, injected_group="none", environment="classic"
    )
    gs = application.scene
    place_snake(gs, [(24, 15), (23, 15), (22, 15), (21, 15)], (1, 0))
    model = gs.model
    assert gs._touch_playable(model) is True

    surface = pygame.Surface((gs.width, gs.height), pygame.SRCALPHA)
    surface.fill((0, 0, 0, 0))
    gs._render_touch_controls(surface)
    joy_center = gs.touch_joy_rect.center
    knob_px = surface.get_at(joy_center)
    # 摇柄是半透明柔光：够亮、够实，但不完全遮住地面
    assert knob_px.a >= 140
    assert min(knob_px[:3]) >= 140
    pause_rect = gs.touch_pause_rect
    bar_px = (pause_rect.centerx - 6, pause_rect.centery)
    assert tuple(surface.get_at(bar_px))[:3] == (226, 240, 255)
    # 摇杆底座半透明面板已落到画面上（非纯透明）
    corner_px = (gs.touch_joy_rect.left + 3, gs.touch_joy_rect.centery)
    assert surface.get_at(corner_px).a > 0

    calls: list[int] = []
    original = gs._render_touch_controls
    gs._render_touch_controls = lambda surface: (  # type: ignore[method-assign]
        calls.append(1),
        original(surface),
    )
    gs.is_web = False
    application.render()
    assert calls == []
    gs.is_web = True
    application.render()
    assert len(calls) == 1
    gs.paused = True
    application.render()
    assert len(calls) == 1
    gs.paused = False
    model.state = "game_over"
    application.render()
    assert len(calls) == 1


def test_touch_swipe_online_guest_sends_input_and_host_queues(tmp_path: Path) -> None:
    guest_conn = FakeConn()
    guest = App(data_dir=tmp_path / "guest", settings=quiet_settings())
    try:
        guest.start_online_game(
            role="guest",
            environment="classic",
            difficulty="normal",
            connection=guest_conn,
            room="ABC234",
        )
        gs = guest.scene
        gs.is_web = True
        cx, cy = field_center(gs)
        guest.handle_event(finger(gs, pygame.FINGERDOWN, cx, cy))
        guest.handle_event(finger(gs, pygame.FINGERMOTION, cx, cy - 40))
        guest.handle_event(finger(gs, pygame.FINGERUP, cx, cy - 40))
        assert guest_conn.sent == [{"type": "input", "dir": [0, -1]}]

        # 摇杆同样走联机通道：按住摇杆向右拖
        jx, jy = gs.touch_joy_rect.center
        guest.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(jx, jy), button=1)
        )
        guest.handle_event(
            pygame.event.Event(
                pygame.MOUSEMOTION, pos=(jx + 60, jy), rel=(60, 0), buttons=(1, 0, 0)
            )
        )
        guest.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(jx + 60, jy), button=1)
        )
        assert guest_conn.sent[-1] == {"type": "input", "dir": [1, 0]}
    finally:
        guest.close()

    host_conn = FakeConn()
    host = App(data_dir=tmp_path / "host", settings=quiet_settings())
    try:
        host.start_online_game(
            role="host",
            environment="classic",
            difficulty="normal",
            connection=host_conn,
            room="ABC234",
        )
        gs = host.scene
        gs.is_web = False
        gs.model.pending_dirs.clear()
        cx, cy = field_center(gs)
        host.handle_event(finger(gs, pygame.FINGERDOWN, cx, cy))
        host.handle_event(finger(gs, pygame.FINGERMOTION, cx, cy - 40))
        host.handle_event(finger(gs, pygame.FINGERUP, cx, cy - 40))
        assert list(gs.model.pending_dirs) == [(0, -1)]
        assert host_conn.sent == []
    finally:
        host.close()


def _fake_revive_quiz(answer: int = 1) -> dict[str, Any]:
    """构造一份联机复活考核状态（题目走 apply_online_quiz 同一套结构）。"""
    return {
        "who": "host",
        "index": 0,
        "correct": 0,
        "wrong": 0,
        "needed": 1,
        "total": 1,
        "time_seconds": 12.0,
        "reason": "opponent",
        "timer": 9.5,
        "questions": [
            ["q1", False, "乙烯的分子式是？", ["C2H6", "C2H4", "C2H2"], answer]
        ],
    }


def test_online_revive_quiz_accepts_keyboard_on_host(tmp_path: Path) -> None:
    """联机房主端：复活考核期间数字键必须能作答（此前联机分支吞掉了答题事件）。"""
    conn = FakeConn()
    host = App(data_dir=tmp_path / "quiz_host", settings=quiet_settings())
    try:
        host.start_online_game(
            role="host",
            environment="classic",
            difficulty="normal",
            connection=conn,
            room="ABC234",
        )
        gs = host.scene
        model = gs.model
        # 房主端由本地规则直接写入 revive_quiz（加入者才走 apply_online_quiz）
        model.revive_quiz = {
            "questions": [
                quiz.Question(
                    id="q1",
                    is_equation=False,
                    text="乙烯的分子式是？",
                    options=("C2H6", "C2H4", "C2H2"),
                    answer=1,
                )
            ],
            "index": 0,
            "correct": 0,
            "wrong": 0,
            "needed": 1,
            "total": 1,
            "time_seconds": 12.0,
            "reason": "opponent",
            "who": "host",
            "online": True,
        }
        assert gs._quiz_pending() is True
        host.render()
        assert len(gs.quiz_option_rects) == 3
        host.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2))
        assert model.revive_quiz is None
    finally:
        host.close()


def test_online_revive_quiz_click_sends_answer_from_guest(tmp_path: Path) -> None:
    """联机加入者端：点击选项要把答案发给房主，而不是本地判定。"""
    conn = FakeConn()
    guest = App(data_dir=tmp_path / "quiz_guest", settings=quiet_settings())
    try:
        guest.start_online_game(
            role="guest",
            environment="classic",
            difficulty="normal",
            connection=conn,
            room="ABC234",
        )
        gs = guest.scene
        model = gs.model
        model._apply_online_quiz(_fake_revive_quiz(answer=1))
        assert gs._quiz_pending() is True
        guest.render()
        assert len(gs.quiz_option_rects) == 3
        guest.handle_event(
            pygame.event.Event(
                pygame.MOUSEBUTTONDOWN,
                pos=gs.quiz_option_rects[1].center,
                button=1,
            )
        )
        assert conn.sent[-1] == {"type": "answer", "idx": 1}
        assert model.revive_quiz is not None
    finally:
        guest.close()


# ------------------------------------------------------------------ 按可视区裁剪绘制


def test_field_cull_rect_and_skip_far_entities(app: App) -> None:
    application = app
    application.start_game(
        initial_length=6, injected_group="none", environment="classic"
    )
    gs = application.scene
    model = gs.model
    assert gs.cols > gs.view_cols and gs.rows > gs.view_rows
    clear_entities(model)
    place_snake(
        gs,
        [(70, 44), (69, 44), (68, 44), (67, 44), (66, 44), (65, 44)],
        (1, 0),
    )

    # 镜头推到右下角
    max_x, max_y = gs._cam_bounds()
    gs.cam_x, gs.cam_y = max_x, max_y
    vx, vy, vw, vh = gs._visible_canvas_rect()
    margin = gs.cell * 2
    expected = pygame.Rect(vx - margin, vy - margin, vw + 2 * margin, vh + 2 * margin)
    expected = expected.clip(gs.field_surface.get_rect())
    assert gs._field_cull_rect() == expected
    assert expected.width < gs.field_surface.get_width()
    assert expected.height <= gs.field_surface.get_height()

    group_id = next(iter(application.settings["groups"]))
    near = (60, 36)
    far = (3, 3)
    model.foods.append(FieldItem("food", group_id, near[0], near[1]))
    model.foods.append(FieldItem("food", group_id, far[0], far[1]))

    gs.field_surface.fill((0, 0, 0, 0))
    gs._render_field()
    assert gs._cull_rect == expected
    assert gs._in_view(*near) is True
    assert gs._in_view(*far) is False
    assert gs._in_view_px(0, 0) is False
    assert gs._in_view_px(expected.left + 1, expected.top + 1) is True
    # margin 参数给大半径特效留边
    assert gs._in_view_px(expected.left - 20, expected.top) is False
    assert gs._in_view_px(expected.left - 20, expected.top, 24) is True

    def max_alpha_around(gx: int, gy: int) -> int:
        cx, cy = gs._cc(gx, gy)
        best = 0
        for dx in range(-gs.cell // 2, gs.cell // 2 + 1, 2):
            for dy in range(-gs.cell // 2, gs.cell // 2 + 1, 2):
                px = int(cx) + dx
                py = int(cy) + dy
                if (
                    0 <= px < gs.field_surface.get_width()
                    and 0 <= py < gs.field_surface.get_height()
                ):
                    best = max(best, gs.field_surface.get_at((px, py)).a)
        return best

    assert max_alpha_around(*near) > 40
    # 裁剪区外全部保持透明：远处食物没有被绘制
    far_x, far_y = gs._cc(*far)
    assert gs.field_surface.get_at((int(far_x), int(far_y))).a == 0
    assert max_alpha_around(*far) == 0

    # 镜头拉回左上角后，原右下角区域不再进入裁剪区；左上角食物正常出现
    gs.cam_x, gs.cam_y = 0.0, 0.0
    gs.field_surface.fill((0, 0, 0, 0))
    gs._render_field()
    assert gs._in_view(*far) is True
    assert gs._in_view(*near) is False
    assert max_alpha_around(*far) > 40
    assert max_alpha_around(*near) == 0

    # 整帧渲染仍正常完成且剪辑状态被复原
    application.render()
    assert gs.field_surface.get_clip() == gs.field_surface.get_rect()


# ------------------------------------------------------------ 打包脚本 / 页面后处理


SAMPLE_PYGBAG_HTML = (
    '<!DOCTYPE html><html lang="en-us"><head><meta charset="utf-8">'
    "<title>pygame</title>"
    '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
    '<meta name="viewport" content="height=device-height, initial-scale=1.0">'
    '</head><body><canvas id="canvas"></canvas>'
    '<div id="infobox"></div></body></html>'
)


def test_build_web_postprocess_injects_mobile_shell_and_relay() -> None:
    build_web = load_build_web()
    relay = "wss://relay.example.com/ws"
    out = build_web.postprocess_index(SAMPLE_PYGBAG_HTML, relay)

    assert '<html lang="zh-CN">' in out
    assert "<title>《碳链》Carbon Chain</title>" in out
    assert out.count('name="viewport"') == 1
    assert "viewport-fit=cover" in out and "user-scalable=no" in out
    assert 'id="cc-web-style"' in out
    assert f'window.CC_DEFAULT_RELAY = "{relay}";' in out
    assert 'src="cc_net.js?' in out
    # Service Worker 必须用带内容指纹的文件名：GitHub Pages 给静态文件 10 分钟
    # 强缓存，固定名字会让手机一直跑旧 SW（旧版把 main.js 的 MIME 写坏，卡 0%）
    assert re.search(r'serviceWorker\.register\("sw-[0-9a-f]{8}\.js"\)', out)
    assert 'id="cc-splash"' in out
    assert 'id="cc-rotate"' in out and "建议横屏游玩" in out
    assert 'id="cc-fullscreen"' in out and "全屏" in out
    assert 'id="cc-web-boot"' in out
    assert "点击或触摸屏幕开始游戏" in out
    assert "正在加载游戏资源" in out and "正在准备运行环境" in out
    assert "requestFullscreen" in out and "webkitRequestFullscreen" in out
    # 注入顺序：中继变量 -> cc_net.js -> 模板脚本都在 head 内
    head_end = out.index("</head>")
    assert out.index("CC_DEFAULT_RELAY") < out.index('src="cc_net.js?') < head_end
    # 加载页元素在 body 内
    assert out.index("<body>") < out.index('id="cc-splash"') < out.index("</body>")

    # 未注入中继时写入空串
    out_empty = build_web.postprocess_index(SAMPLE_PYGBAG_HTML, "")
    assert 'window.CC_DEFAULT_RELAY = "";' in out_empty

    # 非 ws/wss 或带引号的地址必须被拒绝，避免脚本注入
    for bad in ("http://example.com", 'wss://x"; alert(1)//', "ws://exa mple.com"):
        with pytest.raises(ValueError):
            build_web.normalize_relay_url(bad)
        with pytest.raises(ValueError):
            build_web.postprocess_index(SAMPLE_PYGBAG_HTML, bad)
    assert build_web.normalize_relay_url("  wss://relay.example.com/ws ") == relay

    # 缺少 </head> 或 <body> 的模板直接报错
    with pytest.raises(ValueError):
        build_web.postprocess_index("<html><head></head></html>", "")

    # CLI 在校验失败时不启动打包，返回非零退出码
    assert build_web.main(["--relay-url", "ftp://bad"]) == 1


def test_build_web_collect_chars_and_favicon(tmp_path: Path) -> None:
    build_web = load_build_web()
    chars = build_web.collect_chars([ROOT / "main.py", ROOT / "src"])
    for ch in ("碳", "链", "A", "z", "0", "，", "。", "《", "》"):
        assert ch in chars
    assert all(chr(code) in chars for code in range(0x20, 0x7F))

    icon_path = tmp_path / "favicon.png"
    build_web.render_favicon(icon_path)
    raw = icon_path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert pygame.image.load(str(icon_path)).get_size() == (64, 64)


def test_build_web_stage_subsets_fonts_and_drops_caches(tmp_path: Path) -> None:
    build_web = load_build_web()
    stage = tmp_path / "stage"
    # 模拟上次构建遗留的旧文件与缓存
    (stage / "build" / "web-cache").mkdir(parents=True)
    (stage / "build" / "web-cache" / "keep.txt").write_text("cache", encoding="utf-8")
    (stage / "src").mkdir(parents=True)
    (stage / "src" / "stale.py").write_text("stale", encoding="utf-8")

    chars = build_web.stage_project(stage)
    assert "碳" in chars and "A" in chars
    assert (stage / "main.py").read_bytes() == (ROOT / "main.py").read_bytes()
    assert (stage / "main.py").read_bytes().decode("ascii")
    assert (stage / "src" / "modules" / "app.py").is_file()
    assert not (stage / "src" / "stale.py").exists()
    # 复用 build 缓存（pygbag 模板/上一次打包产物目录）
    assert (stage / "build" / "web-cache" / "keep.txt").read_text(
        encoding="utf-8"
    ) == "cache"
    # 不携带桌面开发目录与字节码缓存
    assert not (stage / "tests").exists() and not (stage / "data").exists()
    assert not any(p.name == "__pycache__" for p in stage.rglob("__pycache__"))
    assert not any(p.suffix == ".pyc" for p in stage.rglob("*.pyc"))
    # 资源随包；背景音乐在有 ffmpeg 时会被压成 ogg，否则保留 wav
    music_dir = stage / "assets" / "music"
    assert (music_dir / "menu_theme.wav").exists() or (
        music_dir / "menu_theme.ogg"
    ).exists()
    assert (stage / "assets" / "sounds").is_dir()
    assert (stage / "assets" / "portraits").is_dir()
    assert (stage / "assets" / "fonts" / "OFL.txt").is_file()
    for name in build_web.FONT_NAMES:
        original = ROOT / "assets" / "fonts" / name
        staged = stage / "assets" / "fonts" / name
        assert staged.is_file()
        assert staged.stat().st_size < original.stat().st_size // 4
        assert staged.stat().st_size > 40 * 1024
    tt = pytest.importorskip("fontTools.ttLib")
    font = tt.TTFont(str(stage / "assets" / "fonts" / "NotoSansSC-Regular.otf"))
    try:
        cmap = font.getBestCmap()
        assert ord("碳") in cmap and ord("链") in cmap and ord("A") in cmap
    finally:
        font.close()


def test_build_web_repo_metadata_files() -> None:
    ini = (ROOT / "pygbag.ini").read_text(encoding="utf-8")
    assert "[DEPENDENCIES]" in ini and "ignoreDirs" in ini and "build" in ini

    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(
        encoding="utf-8"
    )
    for marker in (
        "tools/build_web.py",
        "CC_RELAY_URL",
        "build/web",
        "actions/configure-pages",
        "actions/upload-pages-artifact",
        "actions/deploy-pages",
        "pages: write",
    ):
        assert marker in workflow

    cc_net = (ROOT / "web" / "cc_net.js").read_text(encoding="utf-8")
    assert "CC_DEFAULT_RELAY" in cc_net and "defaultRelay" in cc_net
    assert "lastError" in cc_net and "ccNet" in cc_net
    # 免服务器联机：见到 /mqtt 地址就切内置 MQTT 客户端，主题按房间码隔离
    assert "carbonchain/v1/r/" in cc_net
    assert '"MQTT"' in cc_net and "peer_joined" in cc_net

    build_script = (ROOT / "tools" / "build_web.py").read_text(encoding="utf-8")
    assert "--no_opt" in build_script and "--disable-sound-format-error" in build_script
    # 没配 CC_RELAY_URL 时默认用公共 MQTT 中继，网页版开箱即可联机
    assert "DEFAULT_MQTT_RELAY" in build_script and "/mqtt" in build_script
    assert (ROOT / "main.py").is_file()


# ------------------------------------------------------------ 网页输入桥 / 启动握手


class FakeStoreShim:
    """模拟 window.ccStore（localStorage 存档桥）。"""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, name: str) -> str:
        return self.data.get(name, "")

    def set(self, name: str, text: str) -> bool:
        self.data[name] = text
        return True


class FakeInputShim:
    """模拟 window.ccInput（web/cc_input.js）的 Python 桩。"""

    def __init__(self) -> None:
        self.zones: list[str] = []
        self.focus_calls: list[str] = []
        self.focus_extra: list[tuple[str, int]] = []
        self.copied: list[str] = []
        self.blur_calls = 0
        self.clear_calls = 0
        self.lines: list[str] = []

    def setHotzones(self, json_text: str) -> None:
        self.zones.append(json_text)

    def focus(self, kind: str, text: str = "", limit: int = 0) -> None:
        self.focus_calls.append(kind)
        self.focus_extra.append((text, limit))

    def copyText(self, text: str) -> bool:
        self.copied.append(text)
        return True

    def blur(self) -> None:
        self.blur_calls += 1

    def clear(self) -> None:
        self.clear_calls += 1

    def poll(self) -> str:
        out = "\n".join(self.lines)
        self.lines = []
        return out


def test_web_bridge_wraps_input_shim_and_ready_hook(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import platform as platform_mod

    from src.modules import web_bridge

    shim = FakeInputShim()
    ready_calls: list[int] = []
    monkeypatch.setattr(
        platform_mod,
        "window",
        SimpleNamespace(ccInput=shim, ccMarkReady=lambda: ready_calls.append(1)),
        raising=False,
    )
    assert web_bridge.input_available() is True
    zones = [{"kind": "code", "x": 0.1, "y": 0.2, "w": 0.3, "h": 0.05}]
    assert web_bridge.set_hotzones(zones) is True
    assert json.loads(shim.zones[0]) == zones
    assert '"kind":"code"' in shim.zones[0]
    web_bridge.focus("server")
    web_bridge.focus("code", "AB12", 6)
    assert web_bridge.copy_text("AB12C9") is True
    assert shim.copied == ["AB12C9"]
    web_bridge.blur()
    web_bridge.clear()
    assert shim.focus_calls == ["server", "code"]
    assert shim.focus_extra == [("", 0), ("AB12", 6)]
    assert shim.blur_calls == 1
    assert shim.clear_calls == 1

    shim.lines += [
        json.dumps({"t": "focus", "k": "code"}),
        "garbage",
        json.dumps(["not", "a", "dict"]),
        json.dumps({"t": "text", "s": "AB12"}),
        json.dumps({"t": "key", "k": "enter"}),
    ]
    assert web_bridge.poll_input() == [
        {"t": "focus", "k": "code"},
        {"t": "text", "s": "AB12"},
        {"t": "key", "k": "enter"},
    ]
    assert web_bridge.poll_input() == []
    assert web_bridge.mark_ready() is True and ready_calls == [1]

    # 非网页环境 / 缺桥接脚本：全部安全降级为空
    monkeypatch.delattr(platform_mod, "window", raising=False)
    assert web_bridge.input_available() is False
    assert web_bridge.set_hotzones(zones) is False
    web_bridge.focus("code")
    web_bridge.blur()
    web_bridge.clear()
    assert web_bridge.poll_input() == []
    assert web_bridge.mark_ready() is False

    monkeypatch.setattr(platform_mod, "window", SimpleNamespace(), raising=False)
    assert web_bridge.input_available() is False
    assert web_bridge.mark_ready() is False

    # JS 侧方法抛异常时也不影响游戏主循环
    class BrokenShim:
        def setHotzones(self, text: str) -> None:
            raise RuntimeError("js")

        def focus(self, kind: str) -> None:
            raise RuntimeError("js")

        def blur(self) -> None:
            raise RuntimeError("js")

        def clear(self) -> None:
            raise RuntimeError("js")

        def poll(self) -> str:
            raise RuntimeError("js")

    def broken_ready() -> None:
        raise RuntimeError("js")

    monkeypatch.setattr(
        platform_mod,
        "window",
        SimpleNamespace(ccInput=BrokenShim(), ccMarkReady=broken_ready),
        raising=False,
    )
    assert web_bridge.input_available() is True
    assert web_bridge.set_hotzones(zones) is False
    web_bridge.focus("code")
    web_bridge.blur()
    web_bridge.clear()
    assert web_bridge.poll_input() == []
    assert web_bridge.mark_ready() is False


def test_web_storage_bridge_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    """网页版存档：ccStore 读写 + localStorage 缺失时安全降级。"""
    import platform as platform_mod

    from src.modules import web_bridge

    store = FakeStoreShim()
    monkeypatch.setattr(
        platform_mod, "window", SimpleNamespace(ccStore=store), raising=False
    )
    assert web_bridge.storage_set("profile.json", '{"xp": 3}') is True
    assert store.data["profile.json"] == '{"xp": 3}'
    assert web_bridge.storage_get("profile.json") == '{"xp": 3}'
    assert web_bridge.storage_get("missing.json") == ""

    monkeypatch.delattr(platform_mod, "window", raising=False)
    assert web_bridge.storage_set("profile.json", "x") is False
    assert web_bridge.storage_get("profile.json") == ""


def test_web_lobby_input_bridge_drives_focus_text_and_keys(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import platform as platform_mod

    shim = FakeInputShim()
    monkeypatch.setattr(
        platform_mod, "window", SimpleNamespace(ccInput=shim), raising=False
    )
    application = App(data_dir=tmp_path / "lobby", settings=quiet_settings())
    try:
        application.is_web = True
        connect_calls = enter_lobby_offline(application)
        lobby = application.scene
        dt = 0.016
        # 进入大厅：清空旧输入状态并下发归一化热区（服务器地址 + 房间码）
        assert shim.clear_calls >= 1
        assert len(shim.zones) == 1
        zones = json.loads(shim.zones[0])
        assert [z["kind"] for z in zones] == ["server", "code"]
        code_zone = zones[1]
        assert (
            abs(
                code_zone["x"]
                + code_zone["w"] / 2
                - lobby.code_rect.centerx / lobby.width
            )
            < 1e-4
        )
        assert (
            abs(
                code_zone["y"]
                + code_zone["h"] / 2
                - lobby.code_rect.centery / lobby.height
            )
            < 1e-4
        )
        # 热区不变时不重复下发
        lobby.update(dt)
        assert len(shim.zones) == 1

        def feed(*items: dict[str, Any]) -> None:
            shim.lines.extend(json.dumps(item) for item in items)
            lobby.update(dt)

        # 点按房间码：JS 焦点事件 → 聚焦并回写 focus（保持隐藏输入框焦点）
        feed({"t": "focus", "k": "code"})
        assert lobby.focus == "code"
        assert shim.focus_calls[-1] == "code"

        # 文本事件：过滤非 ASCII 字母数字并转大写，最多 CODE_LEN 位
        feed({"t": "text", "s": "ab12!c"})
        assert lobby.code_text == "AB12C"
        feed({"t": "text", "s": "34xy"})
        assert lobby.code_text == "AB12C3"
        feed({"t": "text", "s": "d"})
        assert lobby.code_text == "AB12C3"
        # 桥可用时 SDL TEXTINPUT 不再叠加（防双写）
        text_input(application, "zz")
        assert lobby.code_text == "AB12C3"
        feed({"t": "key", "k": "backspace"})
        assert lobby.code_text == "AB12C"
        # 输入条整体回写（手机端粘贴/一次输入整串）：过滤 + 截断到 CODE_LEN
        feed({"t": "set", "s": "ab-12c9xyz"})
        assert lobby.code_text == "AB12C9"
        feed({"t": "text", "s": "9"})
        assert lobby.code_text == "AB12C9"
        # 回车：把完整房间码记为待发 intent（当前未连接，连上后发送）
        feed({"t": "key", "k": "enter"})
        assert lobby._pending == ("join", "AB12C9")

        # 切到服务器地址：文本过滤不可打印字符，退格删尾字符
        feed({"t": "focus", "k": "server"})
        assert lobby.focus == "server"
        assert shim.focus_calls[-1] == "server"
        lobby.server_text = ""
        feed({"t": "text", "s": "ws://10.0\t.0.8:8765x"})
        assert lobby.server_text == "ws://10.0.0.8:8765x"
        feed({"t": "key", "k": "backspace"})
        assert lobby.server_text == "ws://10.0.0.8:8765"
        # 回车：保存地址、重连、清空焦点并通知 JS 失焦
        connect_calls.clear()
        blurs_before = shim.blur_calls
        feed({"t": "key", "k": "enter"})
        assert lobby.focus is None
        assert shim.blur_calls == blurs_before + 1
        assert application.settings["online"]["server_url"] == "ws://10.0.0.8:8765"
        assert connect_calls == ["ws://10.0.0.8:8765"]

        # 再聚焦房间码后收到 blur 事件：清空焦点
        feed({"t": "focus", "k": "code"})
        assert lobby.focus == "code"
        feed({"t": "blur"})
        assert lobby.focus is None
        # 房主点“复制”热区：JS 已在手势里写入剪贴板，Python 只负责点亮提示
        lobby.role = "host"
        lobby.room_code = "AB12C9"
        lobby.copied_timer = 0.0
        feed({"t": "copied"})
        assert lobby.copied_timer > 0.0
        kinds = [z["kind"] for z in json.loads(shim.zones[-1])]
        assert kinds == ["server", "copy"]
        assert json.loads(shim.zones[-1])[1]["copy"] == "AB12C9"
        lobby.role = None
        lobby.room_code = ""
        # 非法事件被忽略：未知焦点目标、未知按键、缺字段文本、无焦点退格
        feed(
            {"t": "focus", "k": "bogus"},
            {"t": "key", "k": "space"},
            {"t": "text"},
            {"t": "key", "k": "backspace"},
        )
        assert lobby.focus is None and lobby.code_text == "AB12C9"

        # Esc 键事件：走原有返回逻辑切回主菜单，App.switch 触发 on_exit 清理
        clear_before = shim.clear_calls
        feed({"t": "key", "k": "escape"})
        assert application.scene_name == "menu"
        assert lobby.focus is None
        assert shim.clear_calls == clear_before + 1
        assert lobby._web_zones_key == ()

        # 重新进入大厅并成为房主：房间码热区撤下，JS 再来 focus code 会被拒绝
        application.switch("online")
        assert application.scene is lobby
        lobby.role = "host"
        lobby.update(dt)
        kinds = [z["kind"] for z in json.loads(shim.zones[-1])]
        assert kinds == ["server"]
        blurs_before = shim.blur_calls
        feed({"t": "focus", "k": "code"})
        assert lobby.focus is None
        assert shim.blur_calls == blurs_before + 1
    finally:
        application.close()


def test_web_app_defers_audio_preload_and_marks_ready_after_first_frame(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import platform as platform_mod

    from src.modules.audio import SOUND_FILES

    ready_calls: list[int] = []
    monkeypatch.setattr(
        platform_mod,
        "window",
        SimpleNamespace(ccMarkReady=lambda: ready_calls.append(1)),
        raising=False,
    )
    monkeypatch.setattr(sys, "platform", "emscripten")
    application = App(data_dir=tmp_path / "webapp", settings=quiet_settings())
    try:
        assert application.is_web is True
        # 网页版背景走低功耗路径（降频重绘叠加层 + 单次不透明贴图）
        assert application.background.low_power is True
        assert application.fps <= 30
        # 首帧前不解码音效，避免启动卡顿
        assert application.audio.preload_done is False
        assert application.audio.sounds == {}
        assert application._audio_ready is False
        application.update(0.016)
        assert len(application.audio.sounds) == 2
        assert application._audio_ready is False
        for _ in range(10):
            application.update(0.016)
        assert application.audio.preload_done is True
        assert len(application.audio.sounds) == len(SOUND_FILES)
        assert application._audio_ready is True
        # 第一帧渲染完成后才通知启动页淡出（且只通知一次）
        asyncio.run(application.run_async(max_frames=3))
        assert ready_calls == [1]
        # 桌面端即使存在 ccMarkReady 也不触发
        ready_calls.clear()
        application.is_web = False
        asyncio.run(application.run_async(max_frames=2))
        assert ready_calls == []
    finally:
        application.close()


# ------------------------------------------------------------ 自托管 CDN / 本地服务器


SAMPLE_PYGBAG_CDN_HTML = (
    '<!DOCTYPE html><html lang="en-us"><head><meta charset="utf-8">'
    '<script src="https://pygame-web.github.io/cdn/0.9.3/pythons.js" type=module '
    'id="site" data-python="python3.12" data-os="vtx,snd,gui" async defer>#<!--\n'
    "import asyncio\n"
    "async def custom_site():\n"
    "    await shell.source(main, callback=ui_callback)\n"
    "-->#</script>"
    "<title>pygame</title>"
    '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
    '</head><body><canvas id="canvas"></canvas>'
    '<script>var config = { cdn : "https://pygame-web.github.io/cdn/0.9.3/" };</script>'
    '<script src="https://pygame-web.github.io/cdn/0.9.3//browserfs.min.js"></script>'
    '<iframe src="https://pygame-web.github.io/cdn/0.9.3/empty.html"></iframe>'
    "</body></html>"
)


def load_serve_web() -> Any:
    path = ROOT / "tools" / "serve_web.py"
    spec = importlib.util.spec_from_file_location("cc_serve_web", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def free_port(low: int = 20000, high: int = 30000) -> int:
    for port in range(low, high):
        sock = socket.socket()
        try:
            sock.bind(("127.0.0.1", port))
            return port
        except OSError:
            continue
        finally:
            sock.close()
    raise RuntimeError("没有可用端口")


def http_get(url: str) -> tuple[int, dict[str, str], bytes]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=3.0) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return int(resp.status), headers, resp.read()
    except urllib.error.HTTPError as exc:
        headers = {k.lower(): v for k, v in exc.headers.items()}
        return int(exc.code), headers, exc.read()


def test_fit_web_canvas_widens_only_for_wide_viewports() -> None:
    from src.modules.app import fit_web_canvas

    # 横屏加宽：逻辑画布贴近窗口比例，交给页面等比缩放铺满
    assert fit_web_canvas(1280, 800, (1920, 1080)) == (1416, 800)
    assert fit_web_canvas(1280, 800, (1600, 900)) == (1416, 800)
    # 超宽屏封顶，避免渲染浪费
    assert fit_web_canvas(1280, 800, (3440, 1440)) == (1680, 800)
    # 竖屏/接近 16:10 的窗口保持原尺寸
    assert fit_web_canvas(1280, 800, (390, 844)) == (1280, 800)
    assert fit_web_canvas(1280, 800, (1024, 768)) == (1280, 800)
    # 视口异常时安全回退
    assert fit_web_canvas(1280, 800, (0, 900)) == (1280, 800)


def test_fit_web_view_expands_field_to_fill_canvas() -> None:
    from src.modules.app import fit_web_view

    # 加宽后的画布：视野扩到接近满宽，field_x 重新居中，不再两侧留白
    display = {
        "cell": 32,
        "cols": 72,
        "view_cols": 36,
        "field_x": 64,
    }
    fit_web_view(display, 1680)
    assert display["view_cols"] == 48
    assert display["field_x"] == (1680 - 48 * 32) // 2
    assert display["field_x"] * 2 + display["view_cols"] * 32 == 1680

    # 原尺寸画布：视野保持 36 列，位置不动
    display = {"cell": 32, "cols": 72, "view_cols": 36, "field_x": 64}
    fit_web_view(display, 1280)
    assert display["view_cols"] == 36
    assert display["field_x"] == 64

    # 不超出世界列数
    display = {"cell": 32, "cols": 40, "view_cols": 36, "field_x": 64}
    fit_web_view(display, 1680)
    assert display["view_cols"] == 40


def test_touch_joystick_scales_with_field_height(tmp_path: Path) -> None:
    from src.modules.scenes.game_scene import TOUCH_JOY_RADIUS

    application = App(data_dir=tmp_path / "data", settings=quiet_settings())
    gs = application.scenes["game"]
    gs.is_web = True
    joy, _pause = gs._build_touch_layout()
    # 底座直径不小于旧版 224，摇柄随之变大
    assert joy.width == joy.height == gs.joy_radius * 2
    assert gs.joy_radius >= TOUCH_JOY_RADIUS
    assert joy.width >= 240
    assert gs.joy_knob > TOUCH_JOY_RADIUS // 3
    # 底座仍在场地内
    assert gs.field_x <= joy.left and joy.right <= gs.field_x + gs.view_w
    assert gs.field_y <= joy.top and joy.bottom <= gs.field_y + gs.view_h
    application.close()


def test_build_web_postprocess_self_host_cdn_rewrites_runtime() -> None:
    build_web = load_build_web()
    out = build_web.postprocess_index(SAMPLE_PYGBAG_CDN_HTML, "", self_host=True)

    assert 'src="cdn/0.9.3/pythons.js"' in out
    assert "https://pygame-web.github.io/cdn/" not in out
    assert 'cdn : "cdn/0.9.3/"' in out
    assert 'data-os="snd,gui"' in out and "vtx" not in out
    assert "browserfs.min.js" not in out
    assert 'src="cdn/0.9.3/empty.html"' in out
    assert "CC_CDN_BASE" in out and 'new URL("cdn/0.9.3/", ' in out
    assert "cc_self_host_cdn" in out
    # PYGPI 注入在 pygbag 内嵌 Python 的 shell.source 之前（仍在 Python 注释块内）
    assert (
        out.index("#<!--")
        < out.index("cc_self_host_cdn")
        < out.index("await shell.source(main, callback=ui_callback)")
        < out.index("-->#")
    )
    assert "PYGPI" in out and 'os.environ["PYGPI"]' in out
    # 注入顺序与脚本标签
    head_end = out.index("</head>")
    assert out.index('src="cc_net.js?') < head_end
    assert out.index('src="cc_input_v2.js?') < head_end

    # 默认（不自托管）不改写远端 CDN，也不注入 PYGPI / CC_CDN_BASE
    plain = build_web.postprocess_index(SAMPLE_PYGBAG_CDN_HTML, "")
    assert "https://pygame-web.github.io/cdn/0.9.3/pythons.js" in plain
    assert 'data-os="vtx,snd,gui"' in plain
    assert "cc_self_host_cdn" not in plain
    assert "window.CC_CDN_BASE = new URL(" not in plain


def test_build_web_mirror_has_switchable_lines() -> None:
    """跨域镜像时：cdn 变量化 + pythons.js 静态标签带内联代码 + 失败跳同源。"""
    build_web = load_build_web()
    base = build_web.CDN_MIRROR_BASE
    assert base.endswith("/") and "/gh/" in base
    # 国内可达性实测：默认域名 cdn.jsdelivr.net 会被 SSL 阻断，主域名不能是它
    assert "//cdn.jsdelivr.net/" not in base
    out = build_web.postprocess_index(
        SAMPLE_PYGBAG_CDN_HTML, "", self_host=True, cdn_base=base
    )
    # pygbag 的 cdn 改成读变量，切线路后 wasm/data 才跟着换域名
    assert "cdn : window.CC_CDN_BASE" in out
    assert f'cdn : "{base}0.9.3/"' not in out
    # pythons.js 必须是静态标签：document.write 动态插入会打断 pygbag 启动链，
    # 页面打 "code : 0 as site.py" 后掉进交互提示符，永远停在 0%
    assert f'src="{base}0.9.3/pythons.js"' in out
    assert "document.write" not in out
    # 标签里必须留着 pygbag 的内联启动代码（custom_site 那段）
    assert "#<!--" in out
    assert "async def custom_site():" in out
    # 镜像域名下载失败 → 整页跳同源备用页，而不是停在 0%
    assert "window.__ccFallback" in out
    assert "index-fallback.html" in out

    # 备用页：运行时与游戏包都改回同源，且不再自己往外跳
    fallback = build_web.make_fallback_html(out, base)
    assert fallback
    assert 'src="cdn/0.9.3/pythons.js"' in fallback
    assert f'src="{base}0.9.3/pythons.js"' not in fallback
    assert "location.replace('index-fallback.html')" not in fallback

    # 缺少 shell.source 注入点：自托管后处理直接报错
    with pytest.raises(ValueError):
        build_web.postprocess_index(SAMPLE_PYGBAG_HTML, "", self_host=True)


def test_service_worker_caches_runtime_and_game_assets() -> None:
    """SW 复访缓存：运行时（.wasm/.data/.js 走 .gz，其余原样缓存）与游戏包都命中本地。

    重建响应时必须按扩展名给对 MIME——main.js 是 ES module，之前统一给
    application/octet-stream 会被浏览器拒绝加载，游戏卡在 Downloading 0%。
    """
    sw_path = Path(__file__).resolve().parents[1] / "web" / "sw.js"
    sw = sw_path.read_text(encoding="utf-8")
    assert "carbon-chain-runtime-v4" in sw
    # 引擎脚本也走构建期 .gz（GitHub Pages 不压缩 JS）
    assert r"/\.(wasm|data|js)$/" in sw
    # 重建响应时按扩展名给对 MIME，不能再统一给 octet-stream
    assert 'return "application/wasm";' in sw
    assert 'return "text/javascript";' in sw
    # 与页面预热握手：未命中时等预热写完再读，避免两边各下一份 4.5 MB 的 .gz
    assert '"cc-prime-start"' in sw and '"cc-prime-done"' in sw
    # 游戏包按带指纹的完整 URL 缓存，换包后缓存键失效并清掉旧条目
    assert r"/\/carbon_chain\.tar\.gz$/" in sw
    assert "pruneOld(cache, full, url.pathname)" in sw
    # 页面预热自己拉的 .gz 必须直通，不能被 SW 套娃缓存
    assert "if (/\\.gz$/.test(p)) {" in sw
    # 桥接脚本带 ?v= 指纹：缓存键要含查询串，换版本才拿得到新脚本
    assert 'url.origin + url.pathname + (bridge ? url.search : "")' in sw
    assert "pruneOld(cache, key, url.pathname)" in sw


def test_build_web_boot_tap_waits_for_audio_unlock() -> None:
    """线上「点击屏幕要很多次」：点过一次后到音频解锁期间必须一直显示正在启动。"""
    build_script = (ROOT / "tools" / "build_web.py").read_text(encoding="utf-8")
    assert "var ume = !!(window.MM && window.MM.UME);" in build_script
    assert "var pendingClick = userClickAt && (Date.now() - userClickAt) < 3000;" in (
        build_script
    )
    assert "userClickAt = Date.now();" in build_script
    assert "booting = ume || pendingClick" in build_script
    assert 'tapEl.textContent = booting ? "正在启动引擎…" : "点击屏幕进入游戏";' in (
        build_script
    )


def test_build_web_postprocess_versions_game_package_url() -> None:
    build_web = load_build_web()
    html = SAMPLE_PYGBAG_CDN_HTML.replace(
        "import asyncio\n",
        "import asyncio\n"
        "async def _load():\n"
        '    async with platform.fopen("carbon_chain.tar.gz", "rb") as archive:\n'
        "        pass\n",
    )
    out = build_web.postprocess_index(html, "", self_host=True, build_id="abc12345")
    assert 'platform.fopen("carbon_chain.tar.gz?v=abc12345", "rb")' in out
    # 没给构建指纹时退回网页脚本版本号
    out2 = build_web.postprocess_index(html, "", self_host=True)
    assert f"carbon_chain.tar.gz?v={build_web.web_version()}" in out2
    assert '"carbon_chain.tar.gz"' not in out2


def test_build_web_build_version_tracks_game_package(tmp_path: Path) -> None:
    build_web = load_build_web()
    out = tmp_path / "pyg_out"
    out.mkdir()
    (out / "carbon_chain.apk").write_bytes(b"apk-v1")
    (out / "carbon_chain.tar.gz").write_bytes(b"tar-v1")
    v1 = build_web.build_version(out)
    assert len(v1) == 8
    # 游戏包内容变了（脚本没变）版本号也要变，SW 才会换缓存键
    (out / "carbon_chain.tar.gz").write_bytes(b"tar-v2")
    assert build_web.build_version(out) != v1


def test_gz_runtime_compresses_wasm_data_and_js(tmp_path: Path) -> None:
    import gzip as _gzip

    build_web = load_build_web()
    cdn = tmp_path / "cdn" / "0.9.3"
    cpython = cdn / "cpython312"
    cpython.mkdir(parents=True)
    js_payload = b"console.log('cc');\n" * 4000  # ~76 KB，超过 .js 门槛
    small_js = b"export {};\n"  # 低于门槛的零碎脚本不压
    wasm_payload = b"\0asm" + b"\0" * (600 * 1024)
    (cpython / "main.js").write_bytes(js_payload)
    (cpython / "tiny.js").write_bytes(small_js)
    (cpython / "main.wasm").write_bytes(wasm_payload)
    (cdn / "pythons.js").write_bytes(js_payload)

    made = build_web.gz_runtime(tmp_path)
    assert "cdn/0.9.3/cpython312/main.js.gz" in made
    assert "cdn/0.9.3/pythons.js.gz" in made
    assert "cdn/0.9.3/cpython312/main.wasm.gz" in made
    assert "cdn/0.9.3/cpython312/tiny.js.gz" not in made
    assert _gzip.decompress((cpython / "main.js.gz").read_bytes()) == js_payload
    assert _gzip.decompress((cpython / "main.wasm.gz").read_bytes()) == wasm_payload


def test_build_web_mirror_and_copy_cdn_files(tmp_path: Path) -> None:
    build_web = load_build_web()
    serve = load_serve_web()
    wheel_rel = (
        f"{build_web.PY_ABI}/pygame_ce-2.5.7-cp312-cp312-"
        f"{build_web.PY_ABI}-{build_web.PY_API}.whl"
    )
    source = tmp_path / "cdn_src"
    for rel in build_web.CDN_MIRROR_FILES:
        path = source / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if rel.startswith("index-"):
            payload = json.dumps(
                {
                    "pygame": f"{build_web.PY_ABI}/pygame_ce-2.5.7-"
                    "cp312-cp312-<abi>-<api>.whl"
                }
            )
        elif rel == build_web.CPYTHONRC_REL:
            payload = (
                "import os\n" + build_web.CPYTHONRC_ANCHOR + "    import builtins\n"
            )
        else:
            payload = f"content:{rel}"
        path.write_text(payload, encoding="utf-8")
    wheel_path = source / wheel_rel
    wheel_path.parent.mkdir(parents=True, exist_ok=True)
    wheel_path.write_text(f"content:{wheel_rel}", encoding="utf-8")

    port = free_port()
    server = serve.make_server(source, port=port)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
    )
    thread.start()
    cache = tmp_path / "cache"
    try:
        files = build_web.mirror_cdn(cache, base_url=f"http://127.0.0.1:{port}/")
        assert len(files) == len(build_web.CDN_MIRROR_FILES) + 1
        assert wheel_rel in files
        for rel in files:
            cached_text = (cache / rel).read_text(encoding="utf-8")
            if rel.startswith("index-"):
                assert json.loads(cached_text)["pygame"].startswith("cp312/")
            elif rel == build_web.CPYTHONRC_REL:
                # 缓存保持上游原样，注入只在复制到 build/web/cdn/ 时发生
                assert cached_text.startswith("import os\n")
                assert "cc_self_host_cdn" not in cached_text
            else:
                assert cached_text == f"content:{rel}"
        assert (cache / wheel_rel).read_text(encoding="utf-8") == f"content:{wheel_rel}"
        # 缺文件：下载失败且不留下 .part 残留
        with pytest.raises(urllib.error.HTTPError):
            build_web._fetch_cached(cache, f"http://127.0.0.1:{port}/", "missing.bin")
        assert not list(cache.rglob("*.part"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)

    # 中继服务已停：仍能凭缓存重新生成镜像清单（不联网）
    files_again = build_web.mirror_cdn(cache, base_url=f"http://127.0.0.1:{port}/")
    assert files_again == files

    # 复制到 build/web/cdn/，旧 cdn 目录整体替换
    out_dir = tmp_path / "out"
    stale = out_dir / "cdn" / "stale.txt"
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_text("old", encoding="utf-8")
    build_web.copy_cdn(cache, out_dir, files)
    assert not stale.exists()
    for rel in files:
        # pygbag 以 cdn/<版本>/ 为基址拼索引与轮子，所以不带版本目录的文件要补上
        target_rel = (
            rel
            if rel.startswith(f"{build_web.PYGBAG_VERSION}/")
            else f"{build_web.PYGBAG_VERSION}/{rel}"
        )
        copied = (out_dir / "cdn" / target_rel).read_bytes()
        if rel == build_web.CPYTHONRC_REL:
            copied_text = copied.decode("utf-8")
            assert copied_text.startswith("import os\n")
            assert "cc_self_host_cdn" in copied_text
            assert copied_text.index(build_web.CPYTHONRC_ANCHOR) < copied_text.index(
                "cc_self_host_cdn"
            )
            assert copied_text.index("cc_self_host_cdn") < copied_text.index(
                "    import builtins\n"
            )
            assert copied_text != (cache / rel).read_bytes().decode("utf-8")
        else:
            assert copied == (cache / rel).read_bytes()

    # 回归保护：包索引必须落在 cdn/<版本>/ 下，否则 pygbag 会 404 然后
    # 报 "PyMain: BrowserFS not found"，整个游戏起不来。
    index_name = f"index-{build_web.PYGBAG_VERSION}-{build_web.PY_ABI}.json"
    assert (out_dir / "cdn" / build_web.PYGBAG_VERSION / index_name).is_file()
    assert not (out_dir / "cdn" / index_name).exists()

    # 索引缺少 pygame 条目：报错（允许上层回退远程 CDN）
    bad_cache = tmp_path / "bad_cache"
    bad_cache.mkdir()
    (
        bad_cache / f"index-{build_web.PYGBAG_VERSION}-{build_web.PY_ABI}.json"
    ).write_text('{"other": "x"}', encoding="utf-8")
    with pytest.raises(RuntimeError):
        build_web.mirror_cdn(bad_cache, base_url="http://127.0.0.1:1/")


def test_patch_cpythonrc_sets_pygpi_at_import_site_entry() -> None:
    build_web = load_build_web()
    source = (
        "import os\n"
        + build_web.CPYTHONRC_ANCHOR
        + "    import builtins\n\n"
        + "    if builtins.LOCK:\n"
        + "        return\n"
    )
    patched = build_web.patch_cpythonrc(source)
    anchor_at = patched.index(build_web.CPYTHONRC_ANCHOR)
    patch_at = patched.index("cc_self_host_cdn")
    body_at = patched.index("    import builtins\n")
    assert anchor_at < patch_at < body_at
    assert 'os.environ["PYGPI"]' in patched
    assert "platform.window.CC_CDN_BASE" in patched
    # 幂等：重复注入不会叠加
    assert build_web.patch_cpythonrc(patched) == patched
    # 上游文件结构变化时显式报错，避免静默回退远程 CDN
    with pytest.raises(ValueError):
        build_web.patch_cpythonrc("async def import_site(other):\n    pass\n")


def test_build_web_copies_input_bridge_and_self_hosted_cdn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    build_web = load_build_web()
    pyg_out = tmp_path / "pyg_out"
    pyg_out.mkdir()
    (pyg_out / "index.html").write_text(SAMPLE_PYGBAG_CDN_HTML, encoding="utf-8")
    (pyg_out / "carbon_chain.apk").write_bytes(b"apk")
    cache = tmp_path / "cache"
    rel = "0.9.3/pythons.js"

    def fake_mirror(cache_dir: Path, base_url: str = build_web.CDN_BASE) -> list[str]:
        assert Path(cache_dir) == cache
        target = cache / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"runtime")
        return [rel]

    out_dir = tmp_path / "out"
    monkeypatch.setattr(build_web, "OUT_DIR", out_dir)
    monkeypatch.setattr(build_web, "ICON_PATH", tmp_path / "favicon.png")
    monkeypatch.setattr(build_web, "collect_chars", lambda roots: "碳链")
    monkeypatch.setattr(build_web, "stage_project", lambda stage, chars=None: "碳链")
    monkeypatch.setattr(
        build_web,
        "render_favicon",
        lambda path: Path(path).write_bytes(b"\x89PNG\r\n\x1a\n"),
    )
    monkeypatch.setattr(
        build_web,
        "run_pygbag",
        lambda stage, icon, title=build_web.APP_TITLE: pyg_out,
    )
    monkeypatch.setattr(build_web, "mirror_cdn", fake_mirror)

    relay = "wss://relay.example.com/ws"
    result = build_web.build_web(relay, cdn_cache=cache)
    assert result == out_dir
    index_text = (out_dir / "index.html").read_text(encoding="utf-8")
    assert index_text == build_web.postprocess_index(
        SAMPLE_PYGBAG_CDN_HTML, relay, self_host=True
    )
    assert (out_dir / "cc_net.js").read_bytes() == (
        ROOT / "web" / "cc_net.js"
    ).read_bytes()
    assert (out_dir / "cc_input_v2.js").read_bytes() == (
        ROOT / "web" / "cc_input_v2.js"
    ).read_bytes()
    assert (out_dir / "carbon_chain.apk").read_bytes() == b"apk"
    assert (out_dir / "cdn" / rel).read_bytes() == b"runtime"
    assert (out_dir / ".nojekyll").is_file()

    # CDN 镜像失败：自动回退远程 CDN，仍完成构建
    def broken_mirror(cache_dir: Path, base_url: str = build_web.CDN_BASE) -> list[str]:
        raise OSError("offline")

    monkeypatch.setattr(build_web, "mirror_cdn", broken_mirror)
    out_dir2 = tmp_path / "out2"
    monkeypatch.setattr(build_web, "OUT_DIR", out_dir2)
    build_web.build_web(relay, cdn_cache=cache)
    fallback_text = (out_dir2 / "index.html").read_text(encoding="utf-8")
    assert fallback_text == build_web.postprocess_index(
        SAMPLE_PYGBAG_CDN_HTML, relay, self_host=False
    )
    assert not (out_dir2 / "cdn").exists()
    assert (out_dir2 / "cc_input_v2.js").is_file()


def test_serve_web_serves_build_with_correct_mime_and_no_cache(
    tmp_path: Path,
) -> None:
    serve = load_serve_web()
    root = tmp_path / "web"
    (root / "cdn" / "0.9.3" / "cpython312").mkdir(parents=True)
    (root / "index.html").write_text(
        '<html><body><div id="cc-splash"></div>carbon_chain</body></html>',
        encoding="utf-8",
    )
    (root / "app.js").write_text("console.log(1);", encoding="utf-8")
    (root / "main.wasm").write_bytes(b"\0asm")
    (root / "pkg.whl").write_bytes(b"PK")
    (root / "data.json").write_text("{}", encoding="utf-8")
    (root / "cdn" / "0.9.3" / "cpython312" / "main.data").write_bytes(b"DATA")

    port = free_port()
    server = serve.make_server(root, port=port)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
    )
    thread.start()
    try:
        assert serve.port_open(port) is True
        assert serve.serves_our_page(port) is True
        status, headers, body = http_get(f"http://127.0.0.1:{port}/app.js")
        assert status == 200 and headers["content-type"].startswith("text/javascript")
        assert headers["cache-control"] == "no-cache"
        assert body == b"console.log(1);"
        status, headers, _ = http_get(f"http://127.0.0.1:{port}/main.wasm")
        assert status == 200 and headers["content-type"] == "application/wasm"
        status, headers, _ = http_get(f"http://127.0.0.1:{port}/pkg.whl")
        assert headers["content-type"] == "application/octet-stream"
        status, headers, _ = http_get(f"http://127.0.0.1:{port}/index.html")
        assert headers["content-type"].startswith("text/html")
        status, headers, _ = http_get(f"http://127.0.0.1:{port}/data.json")
        assert headers["content-type"].startswith("application/json")
        status, headers, body = http_get(
            f"http://127.0.0.1:{port}/cdn/0.9.3/cpython312/main.data"
        )
        assert status == 200 and body == b"DATA"
        status, _, _ = http_get(f"http://127.0.0.1:{port}/missing.txt")
        assert status == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
    assert serve.port_open(port) is False
    assert serve.serves_our_page(port) is False


def test_serve_web_choose_port_reuses_ours_and_skips_foreign(
    tmp_path: Path,
) -> None:
    serve = load_serve_web()
    ours_root = tmp_path / "ours"
    other_root = tmp_path / "other"
    ours_root.mkdir()
    other_root.mkdir()
    (ours_root / "index.html").write_text(
        '<div id="cc-splash"></div>carbon_chain', encoding="utf-8"
    )
    (other_root / "index.html").write_text("<html>another app</html>", encoding="utf-8")

    p_other = free_port()
    other = serve.make_server(other_root, port=p_other)
    p_ours = free_port(low=25000)
    ours = serve.make_server(ours_root, port=p_ours)
    threads = [
        threading.Thread(
            target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        for srv in (other, ours)
    ]
    for thread in threads:
        thread.start()
    try:
        # 其他程序的端口：不复用、顺延到空闲端口
        assert serve.serves_our_page(p_other) is False
        port, reuse = serve.choose_port(p_other)
        assert reuse is False and port not in (p_other, p_ours)
        # 本游戏已有静态服务：直接复用端口
        assert serve.serves_our_page(p_ours) is True
        assert serve.choose_port(p_ours) == (p_ours, True)
        # 中继端口选择：被其他程序占用则顺延空闲端口
        rport, state = serve.choose_relay_port(p_other)
        assert state == "free" and rport != p_other
        assert not serve.relay_ready(p_other)
    finally:
        for srv in (other, ours):
            srv.shutdown()
            srv.server_close()
        for thread in threads:
            thread.join(timeout=2.0)


def test_serve_web_start_relay_and_reuse_detection() -> None:
    serve = load_serve_web()
    port = free_port()
    assert serve.relay_ready(port) is False
    assert serve.choose_relay_port(port) == (port, "free")
    proc = serve.start_relay(port)
    try:
        assert proc.poll() is None
        assert serve.relay_ready(port) is True
        assert serve.choose_relay_port(port) == (port, "ready")
        status, _, body = http_get(f"http://127.0.0.1:{port}/health")
        assert status == 200 and body == b"ok"
    finally:
        serve.stop_process(proc)
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and serve.port_open(port):
        time.sleep(0.02)
    assert serve.port_open(port) is False
    assert serve.relay_ready(port) is False
    # 再次清理已退出进程是安全的空操作
    serve.stop_process(proc)
    serve.stop_process(None)


def test_serve_web_ensure_build_runs_builder_only_when_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    serve = load_serve_web()
    out = tmp_path / "out"
    fake_build = tmp_path / "fake_build.py"
    fake_build.write_text(
        "from pathlib import Path\n"
        "def build_web():\n"
        "    out = Path(__file__).resolve().parent / 'out'\n"
        "    out.mkdir(parents=True, exist_ok=True)\n"
        "    (out / 'index.html').write_text("
        "'<div id=\"cc-splash\"></div>carbon_chain', encoding='utf-8')\n"
        "    marker = out / 'builds.txt'\n"
        "    prev = marker.read_text() if marker.exists() else ''\n"
        "    marker.write_text(prev + 'x')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(serve, "WEB_OUT_DIR", out)
    monkeypatch.setattr(serve, "BUILD_SCRIPT", fake_build)
    assert serve.ensure_build() == out
    assert (out / "builds.txt").read_text() == "x"
    # 已存在 index.html：直接复用，不重新构建
    assert serve.ensure_build() == out
    assert (out / "builds.txt").read_text() == "x"
    # --rebuild：强制重新构建
    assert serve.ensure_build(force=True) == out
    assert (out / "builds.txt").read_text() == "xx"
    # 构建脚本没有产出 index.html 时报错
    bad_build = tmp_path / "bad_build.py"
    bad_build.write_text("def build_web():\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(serve, "BUILD_SCRIPT", bad_build)
    monkeypatch.setattr(serve, "WEB_OUT_DIR", tmp_path / "empty_out")
    with pytest.raises(RuntimeError):
        serve.ensure_build()


def test_serve_web_main_reuses_running_services_and_opens_browser(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    serve = load_serve_web()
    monkeypatch.setattr(serve, "ensure_build", lambda force=False: tmp_path)
    monkeypatch.setattr(
        serve, "choose_port", lambda start, host="127.0.0.1": (8777, True)
    )
    monkeypatch.setattr(
        serve,
        "choose_relay_port",
        lambda preferred, bind_host="127.0.0.1", probe_host="127.0.0.1": (
            8765,
            "ready",
        ),
    )
    opened: list[str] = []
    monkeypatch.setattr(serve.webbrowser, "open", lambda url: opened.append(url))
    # 静态服务与中继都已存在：打开浏览器后立即正常退出
    assert serve.main([]) == 0
    assert opened == ["http://127.0.0.1:8777/"]
    assert serve.main(["--no-open"]) == 0
    assert opened == ["http://127.0.0.1:8777/"]


class DummyRelayProc:
    def __init__(self) -> None:
        self.returncode: int | None = None
        self.terminated = 0
        self.killed = 0

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.terminated += 1
        self.returncode = 0

    def kill(self) -> None:
        self.killed += 1
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        return int(self.returncode or 0)


def test_serve_web_main_starts_services_and_cleans_up_on_exit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    serve = load_serve_web()
    (tmp_path / "index.html").write_text(
        '<div id="cc-splash"></div>carbon_chain', encoding="utf-8"
    )
    monkeypatch.setattr(serve, "ensure_build", lambda force=False: tmp_path)
    port = free_port()
    monkeypatch.setattr(
        serve, "choose_port", lambda start, host="127.0.0.1": (port, False)
    )
    monkeypatch.setattr(
        serve,
        "choose_relay_port",
        lambda preferred, bind_host="127.0.0.1", probe_host="127.0.0.1": (
            preferred,
            "free",
        ),
    )
    proc = DummyRelayProc()
    started: list[tuple[int, str]] = []

    def fake_start_relay(relay_port: int, host: str = "127.0.0.1") -> DummyRelayProc:
        started.append((relay_port, host))
        return proc

    monkeypatch.setattr(serve, "start_relay", fake_start_relay)
    servers: list[Any] = []
    real_make = serve.make_server

    def recording_make(
        root: Path, host: str = "127.0.0.1", port: int = serve.DEFAULT_PORT
    ) -> Any:
        srv = real_make(root, host=host, port=port)
        servers.append(srv)
        return srv

    monkeypatch.setattr(serve, "make_server", recording_make)
    opened: list[str] = []
    monkeypatch.setattr(serve.webbrowser, "open", lambda url: opened.append(url))
    results: list[int] = []
    worker = threading.Thread(
        target=lambda: results.append(serve.main([])), daemon=True
    )
    worker.start()
    try:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and not (opened and servers):
            time.sleep(0.02)
        assert opened == [f"http://127.0.0.1:{port}/"]
        assert started == [(8765, "127.0.0.1")]
        assert serve.serves_our_page(port) is True
        # 模拟关闭窗口：静态服务停掉 → 主循环退出并终止本次启动的中继
        servers[0].shutdown()
        worker.join(timeout=5.0)
        assert not worker.is_alive()
        assert results == [0]
        assert proc.terminated == 1 and proc.killed == 0
        assert serve.port_open(port) is False
    finally:
        for srv in servers:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
        if worker.is_alive():
            worker.join(timeout=1.0)


def test_start_web_bat_and_bridge_script_markers() -> None:
    bat = (ROOT / "start_web.bat").read_text(encoding="ascii")
    for marker in (
        "@echo off",
        'cd /d "%~dp0"',
        ".venv\\Scripts\\python.exe",
        "tools\\serve_web.py",
        'start "Carbon Chain Web" /min',
        "py -3 tools\\serve_web.py",
        "python tools\\serve_web.py",
    ):
        assert marker in bat
    assert "pythonw" not in bat

    serve_script = (ROOT / "tools" / "serve_web.py").read_text(encoding="utf-8")
    assert "build/web" in serve_script and "server/relay.py" in serve_script
    assert "--rebuild" in serve_script and "--no-open" in serve_script

    cc_input = (ROOT / "web" / "cc_input_v2.js").read_text(encoding="utf-8")
    for marker in (
        "ccInput",
        "pointerdown",
        "setHotzones",
        "compositionend",
        "cc-inputbar",
        "stopPropagation",
        "navigator.clipboard",
        "copyText",
        "粘贴",
        "poll",
        "focus",
        "blur",
        "clear",
        "ccStore",
        "localStorage",
    ):
        assert marker in cc_input
    build_script = (ROOT / "tools" / "build_web.py").read_text(encoding="utf-8")
    assert "cc_input_v2.js" in build_script and "CC_CDN_BASE" in build_script
