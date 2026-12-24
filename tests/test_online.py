"""第六轮联机测试：WebSocket 帧与地址、中继转发协议、联机规则模型、
联机大厅/对局/结算的无头应用流程。"""

from __future__ import annotations

import copy
import random
import socket
import sys
import time
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pygame
import pytest
from server.relay import ROOM_ALPHABET, RelayServer, normalize_room_code
from src.modules import config_store
from src.modules.app import App
from src.modules.core.game_model import (
    HAZARD_TYPES,
    ONLINE_CONTACT_HAZARDS,
    ONLINE_MIN_HAZARD_DIST,
    FieldItem,
    GameModel,
    HazardItem,
    Obstacle,
    Segment,
)
from src.modules.net import (
    JsWsConnection,
    RelayClient,
    WsConnection,
    decode_msg,
    encode_client_frame,
    encode_msg,
    mask_payload,
    parse_ws_url,
    websocket_accept,
)
from src.modules.scenes.online_lobby import DEFAULT_SERVER_URL, ERROR_KEYS

DT = 1.0 / 60.0


# ------------------------------------------------------------------ 通用辅助


def wait_for(
    predicate: Callable[[], Any], timeout: float = 5.0, interval: float = 0.01
) -> Any:
    deadline = time.monotonic() + timeout
    while True:
        result = predicate()
        if result:
            return result
        if time.monotonic() >= deadline:
            raise AssertionError("condition not met before timeout")
        time.sleep(interval)


class ClientProbe:
    """收集 RelayClient 事件的小助手（后台线程收包，这里主线程轮询）。"""

    def __init__(self, client: RelayClient) -> None:
        self.client = client
        self.events: list[dict[str, Any]] = []

    def pump(self) -> list[dict[str, Any]]:
        got = self.client.poll_events()
        self.events.extend(got)
        return got

    def wait(self, kind: str, timeout: float = 5.0) -> dict[str, Any]:
        def check() -> dict[str, Any] | None:
            self.pump()
            for index, event in enumerate(self.events):
                if event.get("type") == kind:
                    return self.events.pop(index)
            return None

        return wait_for(check, timeout)


@pytest.fixture()
def relay() -> Any:
    server = RelayServer()
    server.start_in_background()
    yield server
    server.stop()


def closed_port_url() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return f"ws://127.0.0.1:{port}"


# ------------------------------------------------------------------ 地址 / 帧 / 中继


def test_ws_url_parsing_rules() -> None:
    assert parse_ws_url("ws://127.0.0.1:8765") == (False, "127.0.0.1", 8765, "/")
    assert parse_ws_url("wss://relay.example.com/chain") == (
        True,
        "relay.example.com",
        443,
        "/chain",
    )
    assert parse_ws_url("ws://localhost") == (False, "localhost", 80, "/")
    assert parse_ws_url("ws://[::1]:9000/room?x=1") == (
        False,
        "::1",
        9000,
        "/room?x=1",
    )
    assert parse_ws_url("wss://[2001:db8::1]") == (True, "2001:db8::1", 443, "/")
    assert parse_ws_url(" WS://Host:8080/a ") == (False, "Host", 8080, "/a")
    for bad in (
        "",
        "127.0.0.1:8765",
        "http://host",
        "ws://",
        "ws://:80",
        "ws://host:abc",
        "ws://host:70000",
        "ws://[::1",
    ):
        with pytest.raises(ValueError):
            parse_ws_url(bad)


def test_websocket_accept_matches_rfc_example() -> None:
    # RFC 6455 §1.3 给出的示例向量
    assert (
        websocket_accept("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="
    )


def test_client_frames_are_masked_and_payload_roundtrips() -> None:
    mask = b"\x37\xfa\x21\x3d"
    assert mask_payload(b"", mask) == b""
    assert mask_payload(mask_payload(b"Hello", mask), mask) == b"Hello"

    frame = encode_client_frame(0x1, "你好".encode(), mask)
    assert frame[0] == 0x81
    assert frame[1] == 0x80 | 6
    assert frame[2:6] == mask
    assert mask_payload(frame[6:], mask).decode("utf-8") == "你好"

    medium = encode_client_frame(0x2, b"x" * 200, mask)
    assert medium[0] == 0x82 and medium[1] == 0x80 | 126
    assert int.from_bytes(medium[2:4], "big") == 200

    large = encode_client_frame(0x1, b"y" * 70000, mask)
    assert large[0] == 0x81 and large[1] == 0x80 | 127
    assert int.from_bytes(large[2:10], "big") == 70000

    text = encode_msg({"type": "snap", "s": {"x": 1}, "中文": True})
    assert " " not in text
    assert decode_msg(text) == {"type": "snap", "s": {"x": 1}, "中文": True}
    assert decode_msg("not json") is None
    assert decode_msg("[1, 2]") is None


def test_normalize_room_code() -> None:
    assert normalize_room_code(" ab2c3d ") == "AB2C3D"
    assert normalize_room_code("ABC234") == "ABC234"
    for bad in ("", "ABC23", "ABC2345", "ABC-23", "ABC 23", None, 123456, "中文AB23"):
        assert normalize_room_code(bad) is None


def _raw_http(port: int, request: bytes) -> str:
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.sendall(request)
        data = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
    return data.decode("utf-8", "replace")


def test_relay_http_health_and_upgrade_required(relay: RelayServer) -> None:
    health = _raw_http(
        relay.port, b"GET /health HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"
    )
    assert health.startswith("HTTP/1.1 200 OK")
    assert health.endswith("\r\n\r\nok")

    plain = _raw_http(
        relay.port, b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"
    )
    assert plain.startswith("HTTP/1.1 426")

    post = _raw_http(
        relay.port, b"POST /x HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"
    )
    assert post.startswith("HTTP/1.1 400")


def test_relay_room_forwarding_and_errors(relay: RelayServer) -> None:
    url = relay.url
    host_client, guest_client, third_client = (
        RelayClient(),
        RelayClient(),
        RelayClient(),
    )
    host_probe = ClientProbe(host_client)
    guest_probe = ClientProbe(guest_client)
    third_probe = ClientProbe(third_client)
    try:
        host_client.connect(url)
        guest_client.connect(url)
        third_client.connect(url)
        for probe in (host_probe, guest_probe, third_probe):
            probe.wait("connected")
        assert relay.room_count == 0

        # 未进房时转发 → no_peer；未知消息 → bad_request
        host_client.send_to_peer({"type": "x"})
        assert host_probe.wait("error")["code"] == "no_peer"
        host_client.send_raw({"t": "nope"})
        assert host_probe.wait("error")["code"] == "bad_request"

        # 建房 + 重复建房 → already_in_room
        host_client.send_raw({"t": "create"})
        code = host_probe.wait("created")["room"]
        assert len(code) == 6 and code == code.upper()
        assert set(code) <= set(ROOM_ALPHABET)
        assert relay.room_count == 1
        host_client.send_raw({"t": "create"})
        assert host_probe.wait("error")["code"] == "already_in_room"

        # 加入不存在的房间 / 非法房间码
        guest_client.send_raw({"t": "join", "room": "zzzzzz"})
        assert guest_probe.wait("error")["code"] == "room_not_found"
        guest_client.send_raw({"t": "join", "room": "abc"})
        assert guest_probe.wait("error")["code"] == "bad_request"
        guest_client.send_raw({"t": "join", "room": 123456})
        assert guest_probe.wait("error")["code"] == "bad_request"

        # 小写房间码归一后加入，房主收到 peer_joined
        guest_client.send_raw({"t": "join", "room": code.lower()})
        assert guest_probe.wait("joined")["room"] == code
        host_probe.wait("peer_joined")

        # 第三人加入同一房间 → room_full；房内成员再建房/加入 → already_in_room
        third_client.send_raw({"t": "join", "room": code})
        assert third_probe.wait("error")["code"] == "room_full"
        guest_client.send_raw({"t": "create"})
        assert guest_probe.wait("error")["code"] == "already_in_room"
        guest_client.send_raw({"t": "join", "room": code})
        assert guest_probe.wait("error")["code"] == "already_in_room"

        # 双向转发：只给同房间的对端，第三人不收
        guest_client.send_to_peer({"type": "input", "dir": [0, -1]})
        assert host_probe.wait("peer")["data"] == {"type": "input", "dir": [0, -1]}
        host_client.send_to_peer({"type": "snap", "seq": 1, "s": {"k": 1}, "ev": []})
        assert guest_probe.wait("peer")["data"]["seq"] == 1
        time.sleep(0.05)
        third_probe.pump()
        assert third_probe.events == []

        # 加入者离开 → 房主收到 peer_left；房间保留，可再进新人
        guest_client.leave()
        host_probe.wait("peer_left")
        assert relay.room_count == 1
        third_client.send_raw({"t": "join", "room": code})
        assert third_probe.wait("joined")["room"] == code
        host_probe.wait("peer_joined")

        # 房主离开 → 房间销毁，加入者收到 peer_left
        host_client.leave()
        third_probe.wait("peer_left")
        assert relay.room_count == 0
    finally:
        for client in (host_client, guest_client, third_client):
            client.close()


def test_relay_ping_pong_and_bad_json(relay: RelayServer) -> None:
    events: list[tuple[str, Any]] = []
    conn = WsConnection(
        relay.url, lambda kind, payload: events.append((kind, payload)), timeout=3.0
    )
    conn.open()
    conn.start_reader()
    try:
        conn.send_text(encode_msg({"t": "ping"}))
        wait_for(lambda: any(p == {"t": "pong"} for _, p in events))
        conn.send_text("not-json")
        wait_for(
            lambda: any(
                isinstance(p, dict) and p.get("code") == "bad_request"
                for _, p in events
            )
        )
        count_errors = len(
            [
                p
                for _, p in events
                if isinstance(p, dict) and p.get("code") == "bad_request"
            ]
        )
        conn.send_text(encode_msg(["not", "a", "dict"]))
        wait_for(
            lambda: len(
                [
                    p
                    for _, p in events
                    if isinstance(p, dict) and p.get("code") == "bad_request"
                ]
            )
            > count_errors
        )
        assert relay.room_count == 0
    finally:
        conn.close()


# ------------------------------------------------------------------ 联机规则模型


def online_sandbox(cols: int = 36, rows: int = 22) -> dict[str, Any]:
    """联机沙盒配置：空场地、无随机生成物、无单机打断式玩法。"""
    settings = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    settings["difficulties"] = {}
    settings["display"].update(
        {
            "cols": cols,
            "rows": rows,
            "view_cols": min(36, cols),
            "view_rows": min(22, rows),
        }
    )
    settings["spawn"]["food_target"] = 0
    settings["spawn"]["strong_target"] = 0
    settings["spawn"]["min_food_distance"] = 0
    settings["hazards"]["initial"] = 0
    settings["hazards"]["max_active"] = 0
    settings["hazards"]["spawn_delay"] = 999.0
    settings["medium"]["obstacle_count"] = 0
    settings["medium"]["gate_count"] = 0
    settings["medium"]["enabled"] = False
    settings["episodes"]["enabled"] = False
    settings["quiz"]["revive_enabled"] = False
    settings["quiz"]["fuse_quiz_enabled"] = False
    settings["collection"]["element_crystals"] = False
    settings["collection"]["history_enabled"] = False
    settings["collection"]["hazard_tips"] = False
    return settings


def make_online(
    role: str = "host", settings: dict[str, Any] | None = None, **kwargs: Any
) -> GameModel:
    return GameModel(
        settings or online_sandbox(),
        rng=random.Random(2026),
        mode="online",
        online_role=role,
        **kwargs,
    )


def step_both_once(model: GameModel) -> None:
    """双方各走一格（同一拍）。"""
    assert model.rival is not None
    speed = model._online_speed(model.eaten_count)
    rival_speed = model._online_speed(model.rival.eaten_count)
    dt = 1.0 / min(speed, rival_speed) + 1e-6
    model.move_acc = 0.0
    model.rival.move_acc = 0.0
    model.update(dt)
    model.move_acc = 0.0
    model.rival.move_acc = 0.0


def step_host_once(model: GameModel) -> None:
    """只让房主蛇走一格（对方蛇的进度压成本拍不触发）。"""
    speed = model._online_speed(model.eaten_count)
    model.move_acc = 0.0
    assert model.rival is not None
    model.rival.move_acc = -1.0
    model.update(1.0 / speed + 1e-6)
    model.move_acc = 0.0
    model.rival.move_acc = 0.0


def step_rival_once(model: GameModel) -> None:
    """只让对手蛇走一格。"""
    assert model.rival is not None
    speed = model._online_speed(model.rival.eaten_count)
    model.move_acc = -1.0
    model.rival.move_acc = 0.0
    model.update(1.0 / speed + 1e-6)
    model.move_acc = 0.0
    model.rival.move_acc = 0.0


def place_host(
    model: GameModel, coords: list[tuple[int, int]], direction: tuple[int, int]
) -> None:
    model.segments = [Segment(x, y) for x, y in coords]
    model.direction = direction
    model.pending_dirs.clear()
    model.move_acc = 0.0


def place_rival(
    model: GameModel, coords: list[tuple[int, int]], direction: tuple[int, int]
) -> None:
    assert model.rival is not None
    model.rival.segments = [Segment(x, y) for x, y in coords]
    model.rival.direction = direction
    model.rival.pending_dirs.clear()
    model.rival.move_acc = 0.0


SAFE_HOST = ([(10, 15), (9, 15), (8, 15), (7, 15)], (1, 0))
SAFE_RIVAL = ([(30, 5), (31, 5), (32, 5), (33, 5)], (-1, 0))


def test_online_init_is_symmetric_and_has_no_single_player_content() -> None:
    settings = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    model = GameModel(
        settings, rng=random.Random(11), mode="online", online_role="host"
    )
    assert model.mode == "online" and model.online_role == "host"
    assert (model.cols, model.rows) == (72, 46)
    rival = model.rival
    assert rival is not None
    # 两条同长蛇镜像：房主在左朝右，对手在右朝左；对手错开一行避免开局对撞
    assert len(rival.segments) == model.length == model._initial_length
    assert rival.head.x == model.cols - 1 - model.head.x
    assert rival.head.y != model.head.y
    assert 0 <= rival.head.y < model.rows
    assert rival.direction == (-1, 0) and model.direction == (1, 0)
    assert [s.x for s in model.segments] == [
        model.head.x - i for i in range(model.length)
    ]
    assert [s.x for s in rival.segments] == [
        rival.head.x + i for i in range(rival.length)
    ]
    # 密度补偿 3×：食物 24、强化基 12、障碍 36、接触危险品 2
    assert len(model.foods) == 24
    assert len(model.strongs) == 12
    assert len(model.obstacles) == 36
    assert len(model.hazards) == int(model.cfg["hazards"]["initial"]) == 2
    for hazard in model.hazards:
        assert hazard.kind in ONLINE_CONTACT_HAZARDS
        for head in (model.head, rival.head):
            dist = abs(hazard.x - head.x) + abs(hazard.y - head.y)
            assert dist >= ONLINE_MIN_HAZARD_DIST
    # 普通基只保留能加分加长的类型
    weights = model._online_food_weights()
    assert "OH" in weights and "CH3" in weights
    assert len(weights) < len(settings["spawn"]["food_weights"])
    for gid in weights:
        gdef = settings["groups"][gid]
        assert int(gdef.get("grow", 1)) > 0
        assert gdef.get("effect") in (None, "", "inert")
    assert all(f.type_id in weights for f in model.foods)
    # 单机专属内容清空；敌人蛇按 online.opponent_count 由房主模拟
    assert model.opponents and len(model.opponents) == int(
        model.cfg["online"]["opponent_count"]
    )
    for opponent in model.opponents:
        assert 0 <= opponent.cells[0][0] < model.cols
        assert 0 <= opponent.cells[0][1] < model.rows
    assert model.fh_pairs == [] and model.node is None
    assert model.gate_walls == [] and model.particles == [] and model.crystals == []
    assert model.element_chips == [] and model.pools == [] and model.impurities == []
    assert model.drops == [] and model.fh_pairs == []
    assert model.episode_kind is None and model.episode_count == 0
    assert model._episodes_enabled is False
    assert model._medium_enabled() is False
    assert model.current_event is None and model.history_triggered is True
    # 场上物件不压在两条蛇或敌人蛇身上
    occupied = {(s.x, s.y) for s in model.segments} | set(rival.cells)
    for opponent in model.opponents:
        occupied |= set(opponent.cells)
    for item in [*model.foods, *model.strongs, *model.hazards]:
        assert (item.x, item.y) not in occupied
    assert all((o.x, o.y) not in occupied for o in model.obstacles)


def test_online_speed_ladder_matches_gameplay() -> None:
    model = make_online()
    gameplay = model.cfg["gameplay"]
    base = float(gameplay["base_speed"])
    step = float(gameplay["speed_step"])
    every = int(gameplay["speed_step_every"])
    cap = float(gameplay["max_speed"])
    assert model._online_speed(0) == base
    assert model._online_speed(every - 1) == base
    assert model._online_speed(every) == min(base + step, cap)
    assert model._online_speed(every * 2) == min(base + step * 2, cap)
    assert model._online_speed(10**6) == cap


def test_online_guest_model_does_not_simulate() -> None:
    model = make_online("guest")
    rival = model.rival
    assert rival is not None
    before = (model.head.x, model.head.y, rival.head.x, rival.head.y, model.time)
    model.update(1.0)
    model.update(1.0)
    after = (model.head.x, model.head.y, rival.head.x, rival.head.y, model.time)
    assert after == before
    assert model.pop_events() == []


def test_online_host_steps_and_snapshot_swaps_view() -> None:
    host = make_online("host", environment="ice")
    guest = make_online("guest")
    rival = host.rival
    assert rival is not None
    hx, hy = host.head.x, host.head.y
    rx, ry = rival.head.x, rival.head.y
    for _ in range(3):
        step_both_once(host)
    assert (host.head.x, host.head.y) == (hx + 3, hy)
    assert (rival.head.x, rival.head.y) == (rx - 3, ry)
    assert [s.x for s in host.segments] == [hx + 3, hx + 2, hx + 1, hx]
    assert [s.x for s in rival.segments] == [rx - 3, rx - 2, rx - 1, rx]

    # 快照携带场地物件、分数与状态
    host.foods.append(FieldItem("food", "OH", 1, 1))
    host.strongs.append(FieldItem("strong", "OX", 2, 2))
    host.obstacles.append(Obstacle(3, 3, 1))
    host.hazards.append(HazardItem("cro3", "CrO3", 4, 4, -1.0))
    host.score = 9
    rival.score = 4
    snap = host.snapshot()
    assert snap["env"] == "ice" and snap["state"] == "running"

    guest.apply_snapshot(snap)
    # 视角交换：快照里的 guest 当加入者的本机蛇，host 当对手蛇
    assert (guest.head.x, guest.head.y) == (rival.head.x, rival.head.y)
    assert guest.direction == rival.direction == (-1, 0)
    assert guest.score == 4 and guest.eaten_count == rival.eaten_count
    assert guest.rival is not None
    assert (guest.rival.head.x, guest.rival.head.y) == (host.head.x, host.head.y)
    assert guest.rival.direction == host.direction == (1, 0)
    assert guest.rival.score == 9
    assert [s.x for s in guest.segments] == [s.x for s in rival.segments]
    assert [s.x for s in guest.rival.segments] == [s.x for s in host.segments]
    assert guest.time == round(host.time, 3)
    assert guest.environment == "ice"
    assert [(f.type_id, f.x, f.y) for f in guest.foods] == [("OH", 1, 1)]
    assert [(s.type_id, s.x, s.y) for s in guest.strongs] == [("OX", 2, 2)]
    assert [(o.x, o.y, o.variant) for o in guest.obstacles] == [(3, 3, 1)]
    assert [(h.kind, h.type_id, h.x, h.y) for h in guest.hazards] == [
        ("cro3", "CrO3", 4, 4)
    ]
    # 加入者端的 update 不跑规则：只认快照
    before = (guest.head.x, guest.head.y)
    guest.update(1.0)
    assert (guest.head.x, guest.head.y) == before

    # 房主端忽略快照
    host_head = (host.head.x, host.head.y)
    host.apply_snapshot(snap)
    assert (host.head.x, host.head.y) == host_head


def test_online_apply_snapshot_game_over_emits_event() -> None:
    host = make_online("host")
    guest = make_online("guest")
    running = host.snapshot()
    guest.apply_snapshot(running)
    assert guest.state == "running"
    assert guest.pop_events() == []

    host.online_forfeit_guest()
    final = host.snapshot()
    assert final["state"] == "game_over"
    assert final["winner"] == "host" and final["reason"] == "forfeit"
    guest.apply_snapshot(final)
    assert guest.state == "game_over"
    assert guest.won is False and guest.game_over_reason == "forfeit"
    assert guest.online_winner == "host" and guest.online_reason == "forfeit"
    assert guest.online_dead == {"guest"}
    assert guest.rival is not None and guest.rival.alive is True
    events = guest.pop_events()
    assert {"kind": "online_over", "winner": "host", "reason": "forfeit"} in events
    # 终局后的快照不会再触发第二次结算事件
    guest.apply_snapshot(final)
    assert guest.pop_events() == []


def test_online_host_eats_food_scores_and_grows() -> None:
    model = make_online()
    gdef = model.cfg["groups"]["CH3"]
    assert int(gdef["grow"]) == 1
    hx, hy = model.head.x, model.head.y
    model.foods.append(FieldItem("food", "CH3", hx + 1, hy))
    step_host_once(model)
    assert (model.head.x, model.head.y) == (hx + 1, hy)
    assert model.score == int(gdef["score"])
    assert model.length == model._initial_length + 1
    assert model.eaten_count == 1
    assert int(model.stats["food_eaten"]) == 1
    events = model.pop_events()
    eats = [e for e in events if e["kind"] == "online_eat"]
    assert eats == [
        {
            "kind": "online_eat",
            "who": "host",
            "group": "CH3",
            "x": hx + 1,
            "y": hy,
            "score": int(gdef["score"]),
            "grow": 1,
        }
    ]
    assert all((f.x, f.y) != (hx + 1, hy) for f in model.foods)
    # 吃完后补刷的普通基只来自允许清单
    assert all(f.type_id in model._online_food_weights() for f in model.foods)


def test_online_rival_eats_food_and_strong_updates_rival_only() -> None:
    model = make_online()
    rival = model.rival
    assert rival is not None
    rx, ry = rival.head.x, rival.head.y
    c6h5 = model.cfg["groups"]["C6H5"]
    model.foods.append(FieldItem("food", "C6H5", rx - 1, ry))
    step_rival_once(model)
    assert (rival.head.x, rival.head.y) == (rx - 1, ry)
    assert rival.score == int(c6h5["score"])
    assert rival.length == model._initial_length + 1
    assert rival.eaten_count == 1
    assert model.score == 0 and model.length == model._initial_length
    eats = [e for e in model.pop_events() if e["kind"] == "online_eat"]
    assert len(eats) == 1
    assert eats[0]["who"] == "guest" and eats[0]["group"] == "C6H5"
    assert (eats[0]["x"], eats[0]["y"]) == (rx - 1, ry)

    # 对手蛇吃强化基（F 一级：+3 分、长 1）
    nx = rival.head.x
    model.strongs.append(FieldItem("strong", "F", nx - 1, ry))
    step_rival_once(model)
    fdef = model.cfg["strongs"]["F"]
    gain = 2 * int(fdef["tier"]) + 1
    assert rival.score == int(c6h5["score"]) + gain
    assert rival.length == model._initial_length + 2
    strongs = [e for e in model.pop_events() if e["kind"] == "online_strong"]
    assert strongs == [
        {
            "kind": "online_strong",
            "who": "guest",
            "type": "F",
            "x": nx - 1,
            "y": ry,
            "score": gain,
            "grow": int(fdef["tier"]),
        }
    ]
    assert model.score == 0


def test_online_strong_bonus_by_tier() -> None:
    model = make_online()
    hx, hy = model.head.x, model.head.y
    ox_tier = int(model.cfg["strongs"]["OX"]["tier"])
    assert ox_tier == 2
    model.strongs.append(FieldItem("strong", "OX", hx + 1, hy))
    step_host_once(model)
    assert model.score == 2 * ox_tier + 1 == 5
    assert model.length == model._initial_length + ox_tier == 6
    assert model.eaten_count == 1
    events = model.pop_events()
    strongs = [e for e in events if e["kind"] == "online_strong"]
    assert strongs == [
        {
            "kind": "online_strong",
            "who": "host",
            "type": "OX",
            "x": hx + 1,
            "y": hy,
            "score": 5,
            "grow": 2,
        }
    ]

    # 一级强化基：+3 分、长 1
    model2 = make_online()
    hx2, hy2 = model2.head.x, model2.head.y
    model2.strongs.append(FieldItem("strong", "F", hx2 + 1, hy2))
    step_host_once(model2)
    assert model2.score == 3 and model2.length == model2._initial_length + 1


def test_online_rival_direction_queue_rejects_reverse_and_invalid() -> None:
    model = make_online()
    rival = model.rival
    assert rival is not None
    assert rival.direction == (-1, 0)
    assert model.queue_rival_direction(-1, 0) is False  # 同向
    assert model.queue_rival_direction(1, 0) is False  # 反向
    assert model.queue_rival_direction(2, 0) is False  # 非法方向
    assert model.queue_rival_direction(0, 1) is True
    assert model.queue_rival_direction(0, -1) is False  # 与排队中方向相反
    assert model.queue_rival_direction(0, 1) is False  # 重复
    assert model.queue_rival_direction(-1, 0) is True
    assert model.queue_rival_direction(0, -1) is False  # 队列已满
    step_both_once(model)
    assert rival.direction == (0, 1)
    step_both_once(model)
    assert rival.direction == (-1, 0)
    assert list(rival.pending_dirs) == []


HOST_CRASH_CASES = ("wall", "self", "rival", "obstacle", "hazard")
RIVAL_CRASH_CASES = ("wall", "self", "rival", "obstacle", "hazard")


def _host_crash_model(kind: str) -> GameModel:
    model = make_online()
    place_rival(model, *SAFE_RIVAL)
    if kind == "wall":
        place_host(model, [(0, 15), (1, 15), (2, 15), (3, 15)], (-1, 0))
    elif kind == "self":
        place_host(model, [(5, 15), (5, 16), (6, 16), (6, 15)], (0, 1))
    elif kind == "rival":
        place_host(model, [(10, 15), (9, 15), (8, 15), (7, 15)], (1, 0))
        place_rival(model, [(11, 15), (12, 15), (13, 15), (14, 15)], (-1, 0))
    elif kind == "obstacle":
        place_host(model, [(10, 15), (9, 15), (8, 15), (7, 15)], (1, 0))
        model.obstacles.append(Obstacle(11, 15, 0))
    else:
        place_host(model, [(10, 15), (9, 15), (8, 15), (7, 15)], (1, 0))
        model.hazards.append(
            HazardItem("mn2o7", HAZARD_TYPES["mn2o7"][0], 11, 15, -1.0)
        )
    return model


@pytest.mark.parametrize("kind", HOST_CRASH_CASES)
def test_online_host_crash_reasons(kind: str) -> None:
    model = _host_crash_model(kind)
    step_host_once(model)
    assert model.state == "game_over"
    assert model.online_winner == "guest" and model.online_reason == kind
    assert model.game_over_reason == kind and model.won is False
    assert model.online_dead == {"host"}
    assert model.rival is not None and model.rival.alive is True
    events = model.pop_events()
    over = [e for e in events if e["kind"] == "online_over"]
    assert over == [{"kind": "online_over", "winner": "guest", "reason": kind}]
    if kind == "hazard":
        hz = [e for e in events if e["kind"] == "online_hazard"]
        assert len(hz) == 1 and hz[0]["who"] == "host"
        assert hz[0]["hazard"] == "mn2o7"
        assert (hz[0]["x"], hz[0]["y"]) == (11, 15)
        assert model.hazards == []
    else:
        assert all(e["kind"] != "online_hazard" for e in events)
    # 终局后不再推进
    head = (model.head.x, model.head.y)
    model.update(1.0)
    assert (model.head.x, model.head.y) == head
    assert model.pop_events() == []


def _rival_crash_model(kind: str) -> GameModel:
    model = make_online()
    place_host(model, *SAFE_HOST)
    if kind == "wall":
        place_rival(model, [(35, 5), (34, 5), (33, 5), (32, 5)], (1, 0))
    elif kind == "self":
        place_rival(model, [(5, 5), (5, 6), (6, 6), (6, 5)], (0, 1))
    elif kind == "rival":
        place_rival(model, [(12, 5), (13, 5), (14, 5), (15, 5)], (-1, 0))
        place_host(model, [(11, 5), (10, 5), (9, 5), (8, 5)], (1, 0))
    elif kind == "obstacle":
        place_rival(model, [(12, 5), (13, 5), (14, 5), (15, 5)], (-1, 0))
        model.obstacles.append(Obstacle(11, 5, 0))
    else:
        place_rival(model, [(12, 5), (13, 5), (14, 5), (15, 5)], (-1, 0))
        model.hazards.append(
            HazardItem("dryice", HAZARD_TYPES["dryice"][0], 11, 5, -1.0)
        )
    return model


@pytest.mark.parametrize("kind", RIVAL_CRASH_CASES)
def test_online_rival_crash_reasons(kind: str) -> None:
    model = _rival_crash_model(kind)
    step_rival_once(model)
    assert model.state == "game_over"
    assert model.online_winner == "host" and model.online_reason == kind
    assert model.game_over_reason == kind and model.won is True
    assert model.online_dead == {"guest"}
    assert model.rival is not None and model.rival.alive is False
    events = model.pop_events()
    over = [e for e in events if e["kind"] == "online_over"]
    assert over == [{"kind": "online_over", "winner": "host", "reason": kind}]
    if kind == "hazard":
        hz = [e for e in events if e["kind"] == "online_hazard"]
        assert len(hz) == 1 and hz[0]["who"] == "guest"
        assert hz[0]["hazard"] == "dryice"
        assert (hz[0]["x"], hz[0]["y"]) == (11, 5)
        assert model.hazards == []
    else:
        assert all(e["kind"] != "online_hazard" for e in events)


def _both_wall_model() -> GameModel:
    model = make_online()
    place_host(model, [(0, 5), (1, 5), (2, 5), (3, 5)], (-1, 0))
    place_rival(model, [(35, 15), (34, 15), (33, 15), (32, 15)], (1, 0))
    return model


def test_online_simultaneous_crash_uses_score_then_draw() -> None:
    draw = _both_wall_model()
    step_both_once(draw)
    assert draw.state == "game_over"
    assert draw.online_winner == "draw" and draw.online_reason == "draw"
    assert draw.online_dead == {"host", "guest"} and draw.won is False
    assert draw.rival is not None and draw.rival.alive is False
    assert {"kind": "online_over", "winner": "draw", "reason": "draw"} in (
        draw.pop_events()
    )

    host_ahead = _both_wall_model()
    host_ahead.score = 5
    step_both_once(host_ahead)
    assert host_ahead.online_winner == "host" and host_ahead.online_reason == "wall"
    assert host_ahead.won is True and host_ahead.online_dead == {"host", "guest"}

    guest_ahead = _both_wall_model()
    assert guest_ahead.rival is not None
    guest_ahead.rival.score = 7
    step_both_once(guest_ahead)
    assert guest_ahead.online_winner == "guest"
    assert guest_ahead.online_reason == "wall"
    assert guest_ahead.won is False and guest_ahead.online_dead == {"host", "guest"}


def test_online_forfeit_paths() -> None:
    host = make_online()
    host.online_forfeit()
    assert host.state == "game_over"
    assert host.online_winner == "guest" and host.online_reason == "forfeit"
    assert host.won is False and host.online_dead == {"host"}
    assert {
        "kind": "online_over",
        "winner": "guest",
        "reason": "forfeit",
    } in host.pop_events()
    # 重复认输幂等，不再产生事件
    host.online_forfeit()
    assert host.online_winner == "guest"
    assert host.pop_events() == []

    host2 = make_online()
    host2.online_forfeit_guest()
    assert host2.online_winner == "host" and host2.online_reason == "forfeit"
    assert host2.won is True and host2.online_dead == {"guest"}
    assert host2.rival is not None and host2.rival.alive is False

    # 加入者端模型不处理步进与认输
    guest = make_online("guest")
    guest.online_forfeit()
    guest.online_forfeit_guest()
    assert guest.state == "running" and guest.online_winner is None


def test_online_does_not_trigger_single_player_content() -> None:
    settings = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    settings["episodes"]["first_delay"] = 0.5
    model = GameModel(
        settings,
        rng=random.Random(5),
        mode="online",
        online_role="host",
        environment="furnace",
    )
    assert model.environment == "furnace"
    for _ in range(54):
        model.update(DT)
    assert model.state == "running"
    assert model.time > 0.8
    assert model.episode_kind is None and model.episode_count == 0
    assert model.episode_pos is None
    assert model.gate_walls == [] and model.particles == []
    assert model.crystals == [] and model.element_chips == []
    assert model.pools == [] and model.impurities == [] and model.drops == []
    assert model.fh_pairs == [] and model.node is None
    assert len(model.opponents) == int(model.cfg["online"]["opponent_count"])
    assert model.quiz_mode is None and model.revive_quiz is None
    assert model.fuse_quiz is None
    assert model.current_event is None and model.history_triggered is True
    assert int(model.stats.get("elements_collected", 0)) == 0
    assert len(model.hazards) <= int(model.cfg["hazards"]["initial"])  # 0.9 秒内不刷新
    host_head = model.head
    assert model.rival is not None
    assert host_head.x > model.cols // 4
    assert model.rival.head.x < model.cols - 1 - model.cols // 4


# -------------------------------------------------------- 无头应用：菜单/大厅/对局


def online_app(tmp_path: Path, name: str, url: str) -> App:
    data_dir = tmp_path / name
    data_dir.mkdir(exist_ok=True)
    settings = online_sandbox(72, 46)
    settings["online"]["server_url"] = url
    return App(data_dir=data_dir, settings=settings)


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


def key(application: App, key_code: int, unicode_text: str = "") -> None:
    application.handle_event(
        pygame.event.Event(
            pygame.KEYDOWN,
            key=key_code,
            mod=0,
            unicode=unicode_text,
            scancode=0,
        )
    )


def type_text(application: App, text: str) -> None:
    for ch in text:
        code = getattr(pygame, f"K_{ch}", 0) if ch.isalnum() else 0
        key(application, code, ch)


def pump(applications: list[App], seconds: float, dt: float = DT) -> None:
    for _ in range(max(1, int(round(seconds / dt)))):
        for application in applications:
            application.step(dt)


def pump_until(
    applications: list[App],
    predicate: Callable[[], Any],
    max_sim: float = 3.0,
    timeout: float = 10.0,
    dt: float = DT,
) -> None:
    deadline = time.monotonic() + timeout
    elapsed = 0.0
    while True:
        for application in applications:
            application.step(dt)
        elapsed += dt
        if predicate():
            return
        if elapsed > max_sim or time.monotonic() >= deadline:
            raise AssertionError(f"pump_until timed out (sim={elapsed:.2f}s)")
        time.sleep(0.002)


def menu_button(application: App, text_key: str) -> pygame.Rect:
    button = next(b for b in application.scene.buttons if b.text_key == text_key)
    return button.rect


def enter_lobby(application: App) -> Any:
    click(application, menu_button(application, "menu.online").center)
    assert application.scene_name == "online"
    return application.scene


def join_and_start(host: App, guest: App) -> str:
    """两名玩家进入大厅、建房、加入并开始对局，返回房间码。"""
    apps = [host, guest]
    host_lobby = enter_lobby(host)
    guest_lobby = enter_lobby(guest)
    pump_until(apps, lambda: host_lobby.connected and guest_lobby.connected)
    click(host, host_lobby.create_btn.rect.center)
    pump_until(
        apps, lambda: host_lobby.role == "host" and len(host_lobby.room_code) == 6
    )
    code = host_lobby.room_code
    click(guest, guest_lobby.code_rect.center)
    type_text(guest, code)
    click(guest, guest_lobby.join_btn.rect.center)
    pump_until(apps, lambda: guest_lobby.role == "guest" and host_lobby.peer_joined)
    click(host, host_lobby.start_btn.rect.center)
    pump_until(apps, lambda: host.scene_name == "game" and guest.scene_name == "game")
    return code


def test_menu_has_six_buttons_with_online_under_start(tmp_path: Path) -> None:
    application = online_app(tmp_path, "menu", closed_port_url())
    try:
        menu = application.scene
        assert application.scene_name == "menu"
        keys = [b.text_key for b in menu.buttons]
        assert keys == [
            "menu.start",
            "menu.online",
            "menu.mixing",
            "menu.lab",
            "menu.language",
            "menu.quit",
        ]
        start, online, mixing = menu.buttons[0], menu.buttons[1], menu.buttons[2]
        assert online.rect.top > start.rect.bottom
        assert (
            online.rect.top - start.rect.bottom == mixing.rect.top - online.rect.bottom
        )
        assert menu.panel_rect.contains(online.rect)
        for upper, lower in pairwise(menu.buttons):
            assert upper.rect.bottom <= lower.rect.top
        # 面板加高后不与底部工具条、标语重叠，也不压住上方副标题
        assert menu.toolbar_rect.top >= menu.panel_rect.bottom
        assert menu.toolbar_rect.bottom <= 706 - 14
        assert menu.panel_rect.top >= 162 + 14
        assert menu.panel_rect.bottom <= menu.height
        application.step(DT)
    finally:
        application.close()


def test_lobby_errors_text_input_and_escape(tmp_path: Path) -> None:
    url = closed_port_url()
    application = online_app(tmp_path, "solo", url)
    application.online_client.timeout = 0.3  # 连接被拒/超时尽快返回，避免等待重试
    try:
        lobby = enter_lobby(application)
        assert lobby.server_text == url
        assert lobby.connected is False
        pump_until(
            [application], lambda: lobby.error_code == "online.err_connect_failed"
        )
        assert lobby.conn_state == "failed" and lobby.connected is False
        text, _ = lobby._status_line()
        assert text == application.tr.t("online.err_connect_failed")

        # 中继错误码 → 中文提示键
        expected = {
            "room_not_found": "online.err_room_not_found",
            "room_full": "online.err_room_full",
            "bad_request": "online.err_bad_request",
            "no_peer": "online.err_no_peer",
            "already_in_room": "online.err_already_in_room",
            "server_full": "online.err_server_full",
        }
        assert set(expected.values()) == set(ERROR_KEYS.values())
        for code, key_name in expected.items():
            lobby._handle_net({"type": "error", "code": code})
            assert lobby.error_code == key_name
            shown, _ = lobby._status_line()
            assert shown == application.tr.t(key_name) and shown != key_name
        lobby._handle_net({"type": "error", "code": "weird_code"})
        assert lobby.error_code == "online.err_unknown"
        assert lobby.error_detail == "weird_code"
        assert "weird_code" in lobby._status_line()[0]

        # 编辑服务器地址时 B/L/M 不被全局快捷键截走；无效地址回车恢复原值
        lang = application.profile["language"]
        muted = bool(application.profile.get("muted", False))
        music = bool(application.profile.get("music_on", True))
        click(application, lobby.server_rect.center)
        assert lobby.focus == "server" and lobby.text_input_active is True
        for _ in range(len(lobby.server_text)):
            key(application, pygame.K_BACKSPACE)
        assert lobby.server_text == ""
        type_text(application, "http://blm")
        assert lobby.server_text == "http://blm"
        key(application, pygame.K_RETURN)
        assert lobby.focus is None and lobby.text_input_active is False
        assert lobby.server_text == url
        assert application.settings["online"]["server_url"] == url
        assert application.profile["language"] == lang
        assert bool(application.profile.get("muted", False)) == muted
        assert bool(application.profile.get("music_on", True)) == music

        # 合法地址回车写入设置并落盘
        click(application, lobby.server_rect.center)
        for _ in range(len(lobby.server_text)):
            key(application, pygame.K_BACKSPACE)
        type_text(application, DEFAULT_SERVER_URL)
        assert lobby.server_text == DEFAULT_SERVER_URL
        key(application, pygame.K_RETURN)
        assert lobby.focus is None
        assert application.settings["online"]["server_url"] == DEFAULT_SERVER_URL
        saved = config_store.load_settings(application.data_dir)
        assert saved["online"]["server_url"] == DEFAULT_SERVER_URL

        # 房间码输入框：同样不被截键，满 6 位不再追加
        click(application, lobby.code_rect.center)
        assert lobby.focus == "code" and lobby.text_input_active is True
        type_text(application, "bml9z2")
        assert lobby.code_text == "BML9Z2"
        type_text(application, "x")
        assert lobby.code_text == "BML9Z2"
        assert application.profile["language"] == lang
        assert bool(application.profile.get("muted", False)) == muted
        # ESC 在输入中也能随时返回主菜单
        key(application, pygame.K_ESCAPE)
        assert application.scene_name == "menu"
        assert lobby.focus is None and lobby.text_input_active is False
        # 未聚焦输入框时单键全局快捷键恢复生效
        key(application, pygame.K_l)
        assert application.profile["language"] != lang
        key(application, pygame.K_l)
        assert application.profile["language"] == lang
    finally:
        application.close()


def test_app_stops_ime_text_input_and_lobby_paste(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    original_stop = pygame.key.stop_text_input

    def spy() -> None:
        calls.append("stop")
        original_stop()

    monkeypatch.setattr(pygame.key, "stop_text_input", spy)
    application = online_app(tmp_path, "ime", closed_port_url())
    application.online_client.timeout = 0.3
    try:
        # 回归：pygame 2 默认启用文本输入，中文输入法会把字母键转成 TextEditing 组合，
        # 大厅房间码既打不进字也粘贴不了；App 启动时须关闭文本输入让按键回到 KEYDOWN。
        assert calls, "App 启动应调用 pygame.key.stop_text_input() 关闭输入法组合"
        lobby = enter_lobby(application)
        click(application, lobby.code_rect.center)
        assert lobby.focus == "code"
        type_text(application, "ab")
        assert lobby.code_text == "AB"
        monkeypatch.setattr(lobby, "_clipboard_text", lambda: "c2-3!4xyz")

        def paste() -> None:
            application.handle_event(
                pygame.event.Event(
                    pygame.KEYDOWN,
                    key=pygame.K_v,
                    mod=pygame.KMOD_LCTRL,
                    unicode="\x16",
                    scancode=0,
                )
            )

        paste()
        assert lobby.code_text == "ABC234"
        paste()
        assert lobby.code_text == "ABC234"
        key(application, pygame.K_BACKSPACE)
        assert lobby.code_text == "ABC23"
        monkeypatch.setattr(lobby, "_clipboard_text", lambda: "4")
        paste()
        assert lobby.code_text == "ABC234"
    finally:
        application.close()


def test_settle_online_game_summary_and_no_records(tmp_path: Path) -> None:
    application = online_app(tmp_path, "solo", closed_port_url())
    try:
        before_highscores = copy.deepcopy(application.highscores)
        before_state = copy.deepcopy(application.achievement_state)

        draw_model = make_online("host")
        draw_model.state = "game_over"
        draw_model.online_winner = "draw"
        draw_model.online_reason = "draw"
        draw_model.online_dead = {"host", "guest"}
        application.settle_online_game(draw_model, room="ABC234")
        assert application.scene_name == "result"
        summary = application.scene.summary
        assert summary["mode"] == "online" and summary["online"] is True
        assert summary["outcome"] == "draw" and summary["winner"] == "draw"
        assert summary["role"] == "host" and summary["room"] == "ABC234"
        assert summary["reason"] == "draw"
        assert summary["new_record"] is False and summary["best"] == 0
        assert summary["achievements"] == [] and summary["certs"] == []
        assert summary["level"] == 0 and summary["credits"] == 0
        application.step(DT)

        lose_model = make_online("guest")
        lose_model.score = 2
        assert lose_model.rival is not None
        lose_model.rival.score = 6
        lose_model.state = "game_over"
        lose_model.online_winner = "host"
        lose_model.online_reason = "obstacle"
        application.settle_online_game(lose_model, room="ABC234")
        summary = application.scene.summary
        assert summary["outcome"] == "lose" and summary["won"] is False
        assert summary["score"] == 2 and summary["rival_score"] == 6
        assert summary["role"] == "guest" and summary["reason"] == "obstacle"
        application.step(DT)

        win_model = make_online("guest")
        win_model.state = "game_over"
        win_model.online_winner = "guest"
        win_model.online_reason = "forfeit"
        application.settle_online_game(win_model, room="ABC234")
        summary = application.scene.summary
        assert summary["outcome"] == "win" and summary["won"] is True
        assert summary["role"] == "guest" and summary["winner"] == "guest"
        application.step(DT)

        # 联机结算不写单机最高分、成就与证书
        assert application.highscores == before_highscores
        assert application.achievement_state == before_state

        # 联机结果页按 R 返回大厅而不是重开单机
        key(application, pygame.K_r)
        assert application.scene_name == "online"
    finally:
        application.close()


def test_lobby_create_join_and_start_match(tmp_path: Path, relay: RelayServer) -> None:
    host = online_app(tmp_path, "host", relay.url)
    guest = online_app(tmp_path, "guest", relay.url)
    apps = [host, guest]
    try:
        host.profile["environment"] = "ice"
        host_lobby = enter_lobby(host)
        guest_lobby = enter_lobby(guest)
        pump_until(apps, lambda: host_lobby.connected and guest_lobby.connected)
        assert host_lobby.role is None and guest_lobby.role is None
        assert host_lobby.server_text == relay.url
        assert guest_lobby.server_text == relay.url
        assert host_lobby.error_code is None and guest_lobby.error_code is None

        # 不足 6 位 → 客户端直接提示格式错误
        click(guest, guest_lobby.code_rect.center)
        assert guest_lobby.focus == "code" and guest_lobby.text_input_active
        type_text(guest, "abc12")
        assert guest_lobby.code_text == "ABC12"
        click(guest, guest_lobby.join_btn.rect.center)
        assert guest_lobby.error_code == "online.err_bad_request"
        assert guest_lobby.role is None
        # 6 位但不存在的房间 → 中继返回 room_not_found
        click(guest, guest_lobby.code_rect.center)
        type_text(guest, "z")
        assert guest_lobby.code_text == "ABC12Z"
        click(guest, guest_lobby.join_btn.rect.center)
        pump_until(apps, lambda: guest_lobby.error_code == "online.err_room_not_found")
        assert guest_lobby.role is None and guest_lobby.room_code == ""
        assert guest_lobby.connected

        # 房主创建房间：6 位房间码，复制按钮可点
        click(host, host_lobby.create_btn.rect.center)
        pump_until(
            apps, lambda: host_lobby.role == "host" and len(host_lobby.room_code) == 6
        )
        code = host_lobby.room_code
        assert set(code) <= set(ROOM_ALPHABET)
        assert host_lobby.peer_joined is False
        assert relay.room_count == 1
        click(host, host_lobby.copy_btn.rect.center)

        # 加入者改输真实房间码（小写自动转大写）加入，房主看到对方到齐
        click(guest, guest_lobby.code_rect.center)
        for _ in range(len(guest_lobby.code_text)):
            key(guest, pygame.K_BACKSPACE)
        assert guest_lobby.code_text == ""
        type_text(guest, code.lower())
        assert guest_lobby.code_text == code
        click(guest, guest_lobby.join_btn.rect.center)
        pump_until(
            apps,
            lambda: guest_lobby.role == "guest"
            and guest_lobby.room_code == code
            and host_lobby.peer_joined,
        )
        assert guest_lobby.error_code is None and host_lobby.error_code is None

        # 房主开始对局：双方进入联机对局，沿用房主所选环境
        click(host, host_lobby.start_btn.rect.center)
        pump_until(
            apps, lambda: host.scene_name == "game" and guest.scene_name == "game"
        )
        host_game, guest_game = host.scene, guest.scene
        assert host_game.mode == "online" and guest_game.mode == "online"
        assert host_game.online_role == "host" and guest_game.online_role == "guest"
        assert host_game.online_room == code and guest_game.online_room == code
        assert host_game.environment == "ice" and guest_game.environment == "ice"
        assert host_game.difficulty == "normal" and guest_game.difficulty == "normal"
        assert host_game.control_mode == "arrows"
        assert guest_game.control_mode == "arrows"
        assert host_game.model is not None and host_game.model.rival is not None
        assert guest_game.model is not None and guest_game.model.rival is not None
        assert guest_game.model.environment == "ice"

        # 房主蛇的移动同步到加入者（加入者视角：对手蛇 = 房主的蛇）
        host_start_x = host_game.model.head.x
        pump_until(
            apps,
            lambda: guest_game.model.rival is not None
            and guest_game.model.rival.head.x >= host_start_x + 2
            and abs(guest_game.model.rival.head.x - host_game.model.head.x) <= 1
            and guest_game.model.rival.head.y == host_game.model.head.y,
        )
        # 加入者视角：自己的蛇 = 房主端模拟的对手蛇（向左）
        rival_start_x = host_game.model.rival.head.x
        pump_until(
            apps,
            lambda: guest_game.model.head.x <= rival_start_x - 2
            and abs(guest_game.model.head.x - host_game.model.rival.head.x) <= 1
            and guest_game.model.head.y == host_game.model.rival.head.y,
        )
        assert guest_game.model.score == host_game.model.rival.score
        assert guest_game.model.rival.score == host_game.model.score

        # 加入者按 ↑：输入经中继到房主，对手蛇转向并同步回加入者
        key(guest, pygame.K_UP)
        pump_until(
            apps,
            lambda: host_game.model.rival.direction == (0, -1)
            and guest_game.model.direction == (0, -1),
        )
        # 加入者按 A（WASD 兼容）向左
        key(guest, pygame.K_a)
        pump_until(
            apps,
            lambda: host_game.model.rival.direction == (-1, 0)
            and guest_game.model.direction == (-1, 0),
        )
    finally:
        host.close()
        guest.close()


def test_online_match_pause_forfeit_and_result(
    tmp_path: Path, relay: RelayServer
) -> None:
    host = online_app(tmp_path, "host", relay.url)
    guest = online_app(tmp_path, "guest", relay.url)
    apps = [host, guest]
    try:
        before_host_hs = copy.deepcopy(host.highscores)
        before_host_state = copy.deepcopy(host.achievement_state)
        before_guest_hs = copy.deepcopy(guest.highscores)
        before_guest_state = copy.deepcopy(guest.achievement_state)

        code = join_and_start(host, guest)
        host_game, guest_game = host.scene, guest.scene
        assert host_game.online_role == "host"
        assert guest_game.online_role == "guest"
        assert host_game.model is not None and guest_game.model is not None
        # 本用例验暂停/投降/结算，跳过开赛准备（真实开赛会先站定 1.5 秒）
        host_game.model.start_grace_remaining = 0.0
        guest_game.model.start_grace_remaining = 0.0

        # 房主暂停：只冻结输入，联机对局本身继续推进；方向键不生效
        key(host, pygame.K_SPACE)
        assert host_game.paused is True
        host.step(DT)  # 渲染联机暂停面板
        head_x = host_game.model.head.x
        key(host, pygame.K_DOWN)
        assert not host_game.model.pending_dirs
        pump(apps, 0.25)
        assert host_game.paused is True
        assert host_game.model.state == "running"
        assert host_game.model.head.x > head_x
        # 点击「继续」恢复
        click(host, host_game.online_pause_buttons[0].rect.center)
        assert host_game.paused is False

        # 加入者 ESC 暂停 → 点击「认输并结算」
        key(guest, pygame.K_ESCAPE)
        assert guest_game.paused is True
        guest.step(DT)
        click(guest, guest_game.online_pause_buttons[1].rect.center)
        pump_until(
            apps, lambda: host.scene_name == "result" and guest.scene_name == "result"
        )
        host_summary = host.scene.summary
        guest_summary = guest.scene.summary
        assert host_summary["outcome"] == "win" and guest_summary["outcome"] == "lose"
        assert host_summary["winner"] == "host" and guest_summary["winner"] == "host"
        assert host_summary["reason"] == "forfeit"
        assert guest_summary["reason"] == "forfeit"
        assert host_summary["won"] is True and guest_summary["won"] is False
        for summary, role in ((host_summary, "host"), (guest_summary, "guest")):
            assert summary["mode"] == "online" and summary["online"] is True
            assert summary["role"] == role and summary["room"] == code
            assert summary["new_record"] is False and summary["best"] == 0
            assert summary["achievements"] == [] and summary["certs"] == []
            assert summary["level"] == 0 and summary["credits"] == 0
            assert summary["length"] > 0 and summary["rival_length"] > 0
        # 结算页渲染（徽章 + 联机双方分数主体）
        host.step(DT)
        guest.step(DT)
        # 单机最高分 / 成就 / 职阶状态均未被联机对局改动
        assert host.highscores == before_host_hs
        assert host.achievement_state == before_host_state
        assert guest.highscores == before_guest_hs
        assert guest.achievement_state == before_guest_state

        # 房主结算页按 R 返回大厅并自动重连；加入者同样可回大厅
        key(host, pygame.K_r)
        assert host.scene_name == "online"
        pump_until(apps, lambda: host.scene.connected)
        key(guest, pygame.K_r)
        assert guest.scene_name == "online"
        pump_until(apps, lambda: guest.scene.connected)
        assert host.scene.role is None and host.scene.room_code == ""
        assert guest.scene.role is None and guest.scene.room_code == ""
    finally:
        host.close()
        guest.close()


def test_online_leave_to_lobby_lets_guest_win(
    tmp_path: Path, relay: RelayServer
) -> None:
    host = online_app(tmp_path, "host", relay.url)
    guest = online_app(tmp_path, "guest", relay.url)
    apps = [host, guest]
    try:
        code = join_and_start(host, guest)
        host_game = host.scene
        # 暂停面板点击「认输并返回大厅」
        key(host, pygame.K_ESCAPE)
        assert host_game.paused is True
        host.step(DT)
        click(host, host_game.online_pause_buttons[2].rect.center)
        assert host.scene_name == "online"
        assert host_game.model.online_winner == "guest"
        assert host_game.model.online_reason == "forfeit"
        # 加入者收到终局快照并判胜
        pump_until(apps, lambda: guest.scene_name == "result" and host.scene.connected)
        guest_summary = guest.scene.summary
        assert guest_summary["outcome"] == "win"
        assert guest_summary["winner"] == "guest"
        assert guest_summary["reason"] == "forfeit"
        guest.step(DT)
        wait_for(lambda: relay.room_count == 0)
        # 房主回到大厅后可立即再建新房
        click(host, host.scene.create_btn.rect.center)
        pump_until(
            apps, lambda: host.scene.role == "host" and len(host.scene.room_code) == 6
        )
        assert host.scene.room_code != code
    finally:
        host.close()
        guest.close()


def test_online_disconnect_settles_both_sides(
    tmp_path: Path, relay: RelayServer
) -> None:
    host = online_app(tmp_path, "host", relay.url)
    guest = online_app(tmp_path, "guest", relay.url)
    apps = [host, guest]
    try:
        before_host_hs = copy.deepcopy(host.highscores)
        before_host_state = copy.deepcopy(host.achievement_state)
        join_and_start(host, guest)
        assert relay.room_count == 1
        # 模拟加入者网络中断：直接关掉底层 WebSocket 连接
        guest.online_client._conn.close()  # type: ignore[union-attr]
        pump_until(
            apps, lambda: host.scene_name == "result" and guest.scene_name == "result"
        )
        host_summary = host.scene.summary
        guest_summary = guest.scene.summary
        assert host_summary["outcome"] == "win"
        assert host_summary["winner"] == "host"
        assert host_summary["reason"] == "forfeit"
        assert guest_summary["outcome"] == "lose"
        assert guest_summary["winner"] == "host"
        assert guest_summary["reason"] == "forfeit"
        host.step(DT)
        guest.step(DT)
        wait_for(lambda: relay.room_count == 0)
        assert host.highscores == before_host_hs
        assert host.achievement_state == before_host_state
    finally:
        host.close()
        guest.close()


# ---------------------------------------------------------------- 网页纯主线程轮询模式


class FakePolledConnection:
    """网页轮询模式假连接：begin_open 立即返回，事件由测试逐帧放入 queue。"""

    def __init__(self, url: str, sink: Any, timeout: float) -> None:
        self.url = url
        self.sink = sink
        self.timeout = timeout
        self.queue: list[tuple[str, Any]] = []
        self.sent: list[str] = []
        self.closed = 0
        self.begin_error: Exception | None = None

    def begin_open(self) -> None:
        if self.begin_error is not None:
            raise self.begin_error

    def poll(self) -> list[tuple[str, Any]]:
        items, self.queue = self.queue, []
        return items

    def send_text(self, text: str) -> bool:
        if self.closed:
            return False
        self.sent.append(text)
        return True

    def close(self, code: int = 1000) -> None:
        self.closed += 1


def polled_client(
    conns: list[FakePolledConnection], timeout: float = 5.0
) -> RelayClient:
    def factory(url: str, sink: Any, conn_timeout: float) -> FakePolledConnection:
        conn = FakePolledConnection(url, sink, conn_timeout)
        conns.append(conn)
        return conn

    return RelayClient(connection_factory=factory, timeout=timeout, use_threads=False)


def test_polled_client_connects_sends_intent_and_handles_events() -> None:
    conns: list[FakePolledConnection] = []
    client = polled_client(conns)
    client.create_room("ws://relay.test/ws")
    assert len(conns) == 1
    conn = conns[0]
    assert conn.url == "ws://relay.test/ws"
    assert client.state == "connecting" and not client.is_open
    assert conn.sent == []
    # 空轮询不阻塞、不产生事件（旧实现会在这里卡 5 秒后报超时）
    assert client.poll_events() == []

    # 浏览器上报 open：转成 connected 并自动发送 intent 首包
    conn.queue += [("open", None)]
    assert client.poll_events() == [{"type": "connected"}]
    assert client.state == "open" and client.is_open
    assert conn.sent == [encode_msg({"t": "create"})]

    # 业务消息转事件；pong 等未知类型按原规则过滤
    conn.queue += [("message", {"t": "created", "room": "ABC234"})]
    assert client.poll_events() == [{"type": "created", "room": "ABC234"}]
    conn.queue += [("message", {"t": "pong"}), ("message", {"t": "peer_joined"})]
    assert client.poll_events() == [{"type": "peer_joined"}]
    assert client.send_to_peer({"type": "input"}) is True
    assert conn.sent[-1] == encode_msg({"t": "to_peer", "data": {"type": "input"}})

    # 已打开后收到 close：上报 disconnected 并收尾
    conn.queue += [("close", None)]
    assert client.poll_events() == [{"type": "disconnected"}]
    assert client.state == "closed" and not client.is_open
    assert conn.closed == 1
    assert client.send_to_peer({"type": "input"}) is False
    assert client.poll_events() == []
    client.close()
    assert conn.closed == 1


def test_polled_client_reports_connect_failure_error_and_timeout() -> None:
    conns: list[FakePolledConnection] = []
    client = polled_client(conns)
    client.join_room("ws://relay.test/ws", "ab12cd")
    conn = conns[0]
    assert conn.sent == []
    # 建连期间浏览器上报 error：connect_failed，intent 不再发送
    conn.queue += [("error", None)]
    assert client.poll_events() == [{"type": "connect_failed"}]
    assert client.state == "closed" and conn.closed == 1 and conn.sent == []

    # 建连中收到 close 同样算连接失败
    client.connect("ws://relay.test/ws", {"t": "create"})
    conn = conns[1]
    conn.queue += [("close", None)]
    assert client.poll_events() == [{"type": "connect_failed"}]
    assert conn.closed == 1

    # begin_open 抛错（如浏览器 ccNet 不可用）：立即投递 connect_failed
    client3 = polled_client(conns)
    original_factory = client3._factory

    def failing_factory(url: str, sink: Any, timeout: float) -> FakePolledConnection:
        conn = original_factory(url, sink, timeout)
        conn.begin_error = ConnectionError("window.ccNet unavailable")
        return conn

    client3._factory = failing_factory
    client3.connect("ws://relay.test/ws")
    assert client3.state == "closed"
    assert conns[-1].closed == 1
    assert client3.poll_events() == [{"type": "connect_failed"}]

    # 浏览器迟迟不回报 open：超过 timeout 后按连接失败处理
    conns4: list[FakePolledConnection] = []
    client4 = polled_client(conns4, timeout=0.05)
    client4.connect("ws://relay.test/ws")
    assert client4.poll_events() == []
    time.sleep(0.08)
    assert client4.poll_events() == [{"type": "connect_failed"}]
    assert conns4[0].closed == 1 and client4.state == "closed"


def test_polled_client_reconnect_closes_previous_connection() -> None:
    conns: list[FakePolledConnection] = []
    client = polled_client(conns)
    client.create_room("ws://relay.test/ws")
    first = conns[0]
    first.queue += [("open", None)]
    assert client.poll_events() == [{"type": "connected"}]
    client.join_room("ws://relay.test/ws", "zz99yy")
    second = conns[1]
    assert first.closed == 1 and second.closed == 0
    assert client.state == "connecting" and not client.is_open
    # 新连接 open 之前不发送 join
    assert second.sent == []
    second.queue += [("open", None)]
    assert client.poll_events() == [{"type": "connected"}]
    assert second.sent == [encode_msg({"t": "join", "room": "ZZ99YY"})]
    # 应用层主动断开：关闭底层连接并清空状态
    client.leave()
    assert second.closed == 1 and client.state == "closed"


class FakeCcNet:
    """模拟 web/cc_net.js 暴露的 window.ccNet（同步调用，队列换行拼接）。"""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.urls: list[str] = []
        self.sent: list[str] = []
        self.closes = 0
        self.fail_connect: Exception | None = None

    def connect(self, url: str) -> None:
        if self.fail_connect is not None:
            raise self.fail_connect
        self.urls.append(url)

    def poll(self) -> str:
        out = "\n".join(self.lines)
        self.lines = []
        return out

    def send(self, text: str) -> bool:
        self.sent.append(text)
        return True

    def close(self) -> None:
        self.closes += 1


def test_js_ws_connection_maps_ccnet_shim_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import platform as platform_mod

    shim = FakeCcNet()
    monkeypatch.setattr(
        platform_mod, "window", SimpleNamespace(ccNet=shim), raising=False
    )
    conn = JsWsConnection("ws://relay.test/ws", lambda kind, data: None, timeout=1.0)
    # 尚未 begin_open 时不可发送、轮询为空
    assert conn.send_text("x") is False
    assert conn.poll() == []
    conn.begin_open()
    assert shim.urls == ["ws://relay.test/ws"]
    assert conn.poll() == []

    # 浏览器队列：open + 非法行 + 业务消息 + 重复 open（忽略）
    shim.lines += [
        encode_msg({"t": "__open"}),
        "not-json",
        encode_msg({"t": "created", "room": "ABC234"}),
        encode_msg({"t": "__open"}),
    ]
    assert conn.poll() == [
        ("open", None),
        ("message", {"t": "created", "room": "ABC234"}),
    ]
    assert conn.send_text("payload") is True
    assert shim.sent == ["payload"]

    # 打开后的 close 只上报一次，后续残留帧不再产生事件
    shim.lines += [encode_msg({"t": "__close"}), encode_msg({"t": "__close"})]
    assert conn.poll() == [("close", None)]
    assert conn.poll() == []
    conn.close()
    assert shim.closes == 1
    conn.close()
    assert shim.closes == 1
    assert conn.send_text("after") is False

    # 打开前收到 error：只上报一次 error
    shim.lines.clear()
    conn2 = JsWsConnection("ws://relay.test/ws", lambda kind, data: None)
    conn2.begin_open()
    shim.lines += [
        encode_msg({"t": "__error"}),
        encode_msg({"t": "__error"}),
        encode_msg({"t": "__close"}),
    ]
    assert conn2.poll() == [("error", None)]
    assert conn2.poll() == []
    conn2.close()

    # 没有 error 直接 close（握手失败）：视为 error
    conn3 = JsWsConnection("ws://relay.test/ws", lambda kind, data: None)
    conn3.begin_open()
    shim.lines += [encode_msg({"t": "__close"})]
    assert conn3.poll() == [("error", None)]
    conn3.close()

    # JS 侧 connect 抛错：begin_open 抛 ConnectionError
    shim.fail_connect = RuntimeError("bad url")
    conn4 = JsWsConnection("ws://relay.test/ws", lambda kind, data: None)
    with pytest.raises(ConnectionError):
        conn4.begin_open()
    assert conn4.send_text("x") is False
    conn4.close()
    shim.fail_connect = None

    # 页面没有注入 ccNet：begin_open 抛 ConnectionError
    monkeypatch.setattr(platform_mod, "window", SimpleNamespace(), raising=False)
    conn5 = JsWsConnection("ws://relay.test/ws", lambda kind, data: None)
    with pytest.raises(ConnectionError):
        conn5.begin_open()
    monkeypatch.delattr(platform_mod, "window", raising=False)
    with pytest.raises(ConnectionError):
        JsWsConnection("ws://relay.test/ws", lambda kind, data: None).begin_open()


def test_relay_client_thread_mode_default_and_emscripten_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 桌面默认走后台线程；sys.platform == "emscripten" 时自动切到轮询模式
    desktop = RelayClient()
    assert desktop._threaded is True
    monkeypatch.setattr(sys, "platform", "emscripten")
    web = RelayClient()
    assert web._threaded is False
    assert RelayClient(use_threads=True)._threaded is True


def test_polled_client_talks_to_real_relay_through_js_shim_bridge(
    monkeypatch: pytest.MonkeyPatch, relay: RelayServer
) -> None:
    """轮询模式接入真实中继：用线程版 WsConnection 充当浏览器后台搬运工。"""

    import platform as platform_mod

    class ThreadBridgeShim:
        """把 WsConnection 后台线程收到的消息转成 ccNet 事件队列。"""

        def __init__(self) -> None:
            self.ws: WsConnection | None = None
            self.lines: list[str] = []
            self.sent: list[str] = []
            self.closes = 0

        def connect(self, url: str) -> None:
            self.close()

            def bridge_sink(kind: str, payload: Any) -> None:
                if kind == "message" and isinstance(payload, dict):
                    self.lines.append(encode_msg(payload))
                elif kind == "closed":
                    self.lines.append(encode_msg({"t": "__close"}))

            ws = WsConnection(url, bridge_sink, timeout=3.0)
            ws.open()
            self.ws = ws
            ws.start_reader()
            self.lines.append(encode_msg({"t": "__open"}))

        def poll(self) -> str:
            out = "\n".join(self.lines)
            self.lines = []
            return out

        def send(self, text: str) -> bool:
            if self.ws is None:
                return False
            self.sent.append(text)
            return self.ws.send_text(text)

        def close(self) -> None:
            self.closes += 1
            if self.ws is not None:
                ws, self.ws = self.ws, None
                ws.close()

    shim = ThreadBridgeShim()
    monkeypatch.setattr(
        platform_mod, "window", SimpleNamespace(ccNet=shim), raising=False
    )
    client = RelayClient(
        connection_factory=lambda url, sink, timeout: JsWsConnection(
            url, sink, timeout
        ),
        timeout=5.0,
        use_threads=False,
    )
    probe = ClientProbe(client)
    peer = RelayClient(timeout=5.0)
    peer_probe = ClientProbe(peer)
    try:
        client.create_room(relay.url)
        assert probe.wait("connected")["type"] == "connected"
        created = probe.wait("created")
        room = created["room"]
        assert len(room) == 6 and room.isalnum()
        peer.join_room(relay.url, room)
        assert peer_probe.wait("joined")["room"] == room
        assert probe.wait("peer_joined")["type"] == "peer_joined"
        # 上行：网页轮询客户端发给中继，再转发到对端
        assert client.send_to_peer({"type": "input", "dir": [0, -1]}) is True
        relayed = peer_probe.wait("peer", timeout=5.0)
        assert relayed["data"] == {"type": "input", "dir": [0, -1]}
        # 下行：对端发给网页轮询客户端的消息经 poll 逐帧送达
        assert peer.send_to_peer({"type": "state", "tick": 3}) is True
        received = probe.wait("peer", timeout=5.0)
        assert received["data"] == {"type": "state", "tick": 3}
        client.leave()
        assert client.state == "closed"
    finally:
        peer.close()
        client.close()
