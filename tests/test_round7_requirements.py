"""第七轮需求测试（R1–R4）：

R1 联机出局一律走复活考核（撞对方蛇身/撞墙/危险品/敌人蛇都不再直接判负）；
R2 固液相变时长拉长，并受温度/压力加速；
R3 我方蛇随对局时间极缓慢提速；
R4 更多智能敌人蛇与更多危险品（含联机 2 条 AI 敌人蛇）。
"""

from __future__ import annotations

import copy
import random
from typing import Any

import pytest
from src.modules import config_store
from src.modules.core.game_model import (
    DIR_LEFT,
    DIR_RIGHT,
    GameModel,
    HazardItem,
    Segment,
)

# ----------------------------------------------------------------- 通用沙盒


def sandbox(**kwargs: Any) -> dict[str, Any]:
    """干净沙盒：空场地、无随机生成物、无单机打断式玩法。"""
    settings = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    settings["difficulties"] = {}
    settings["display"].update({"cols": 36, "rows": 22})
    settings["spawn"]["food_target"] = 0
    settings["spawn"]["strong_target"] = 0
    settings["spawn"]["min_food_distance"] = 0
    settings["hazards"]["initial"] = 0
    settings["hazards"]["max_active"] = 0
    settings["hazards"]["spawn_delay"] = 999.0
    settings["medium"]["enabled"] = False
    settings["medium"]["obstacle_count"] = 0
    settings["medium"]["gate_count"] = 0
    settings["episodes"]["enabled"] = False
    settings["quiz"]["revive_enabled"] = False
    settings["quiz"]["fuse_quiz_enabled"] = False
    settings["collection"]["element_crystals"] = False
    settings["collection"]["history_enabled"] = False
    settings["collection"]["hazard_tips"] = False
    for key, value in kwargs.items():
        settings.setdefault(key, {}).update(value) if isinstance(value, dict) else None
    return settings


def make_online(role: str = "host", **online: Any) -> GameModel:
    settings = sandbox()
    settings["online"].update({"opponent_count": 0, **online})
    return GameModel(settings, rng=random.Random(2026), mode="online", online_role=role)


def put_snake(
    model: GameModel, coords: list[tuple[int, int]], direction: tuple[int, int]
) -> None:
    model.segments = [Segment(x, y) for x, y in coords]
    model.direction = direction
    model.pending_dirs.clear()
    model.move_acc = 0.0


def put_rival(
    model: GameModel, coords: list[tuple[int, int]], direction: tuple[int, int]
) -> None:
    assert model.rival is not None
    model.rival.segments = [Segment(x, y) for x, y in coords]
    model.rival.direction = direction
    model.rival.pending_dirs.clear()
    model.rival.move_acc = 0.0


def step_host_only(model: GameModel, dt: float = 1.0) -> None:
    """只推进房主蛇一格（对方蛇进度压住）。"""
    assert model.rival is not None
    model.move_acc = 0.0
    model.rival.move_acc = -1.0
    model.update(dt / model._online_speed(model.eaten_count) + 1e-6)
    model.move_acc = 0.0
    model.rival.move_acc = 0.0


def revive_on(model: GameModel) -> GameModel:
    model.cfg["quiz"]["revive_enabled"] = True
    model.cfg["quiz"]["revive_total"] = 3
    model.cfg["quiz"]["revive_needed"] = 2
    model.cfg["quiz"]["revive_time_seconds"] = 12.0
    return model


def answer_all_correct(model: GameModel) -> int:
    """把当前复活考核全部答对，返回答题次数。"""
    count = 0
    while model.revive_quiz is not None and count < 8:
        rq = model.revive_quiz
        index = int(rq["index"])
        answer = int(rq["questions"][index].answer)
        assert model.answer_quiz(answer) is True
        count += 1
    return count


# ------------------------------------------------------- R1 联机复活考核


def test_r1_rival_body_crash_opens_revive_quiz_instead_of_game_over() -> None:
    model = revive_on(make_online())
    put_snake(model, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(model, [(11, 10), (12, 10), (13, 10), (14, 10)], DIR_RIGHT)

    step_host_only(model)

    # 头撞对方蛇身：不再直接判负，而是进入原有的复活考核
    assert model.state == "running"
    assert model.online_winner is None
    assert model.revive_quiz is not None
    assert model.quiz_mode == "revive"
    assert model.revive_quiz["who"] == "host"
    assert model.revive_quiz["online"] is True
    assert model.revive_quiz["reason"] == "rival"
    assert model.revive_used == 1
    assert model.quiz_timer > 0.0
    events = [e["kind"] for e in model.pop_events()]
    assert "revive_prompt" in events

    # 答对 2 题复活：位置回到安全格、长度恢复、双方继续对局
    assert answer_all_correct(model) == 2
    assert model.revive_quiz is None
    assert model.state == "running"
    assert model.length == max(
        model._initial_length, int(model.cfg["quiz"]["revive_min_length"])
    )
    assert model.quiz_timer == 0.0
    assert "revive_success" in [e["kind"] for e in model.pop_events()]


def test_r1_wall_and_hazard_crashes_also_ask_the_quiz() -> None:
    # 撞墙
    model = revive_on(make_online())
    put_snake(model, [(0, 5), (1, 5), (2, 5), (3, 5)], DIR_LEFT)
    put_rival(model, [(20, 15), (21, 15), (22, 15), (23, 15)], DIR_RIGHT)
    step_host_only(model)
    assert model.state == "running"
    assert model.revive_quiz is not None and model.revive_quiz["reason"] == "wall"

    # 撞接触型危险品：同样先答题，不直接判负
    hazard_model = revive_on(make_online())
    put_snake(hazard_model, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(hazard_model, [(25, 15), (26, 15), (27, 15), (28, 15)], DIR_RIGHT)
    hazard_model.hazards.append(HazardItem("cro3", "CrO3", 11, 10, -1.0))
    step_host_only(hazard_model)
    assert hazard_model.state == "running"
    assert hazard_model.revive_quiz is not None
    assert hazard_model.revive_quiz["reason"] == "hazard"


def test_r1_quiz_failure_ends_the_match_with_existing_rules() -> None:
    model = revive_on(make_online())
    put_snake(model, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(model, [(11, 10), (12, 10), (13, 10), (14, 10)], DIR_RIGHT)
    step_host_only(model)
    assert model.revive_quiz is not None

    # 全部跳过（等同超时）→ 判负，赢家与原因沿用原联机规则
    for _ in range(8):
        if model.revive_quiz is None:
            break
        assert model.skip_quiz("timeout") is True

    assert model.state == "game_over"
    assert model.online_winner == "guest"
    assert model.revive_quiz is None
    assert model.online_dead == {"host"}
    assert model.rival is not None and model.rival.alive is True


def test_r1_second_crash_in_same_match_is_immediate_loss() -> None:
    model = revive_on(make_online())
    put_snake(model, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(model, [(11, 10), (12, 10), (13, 10), (14, 10)], DIR_RIGHT)
    step_host_only(model)
    answer_all_correct(model)
    assert model.revive_quiz is None and model.state == "running"

    # 第二次出局：本局复活机会已用完，直接判负
    head_x, head_y = model.head.x, model.head.y
    put_rival(
        model,
        [(head_x + 1, head_y), (head_x + 2, head_y), (head_x + 3, head_y)],
        DIR_RIGHT,
    )
    step_host_only(model)
    assert model.revive_quiz is None
    assert model.state == "game_over"
    assert model.online_winner == "guest"


def test_r1_disabled_revive_keeps_immediate_loss() -> None:
    model = make_online()  # 沙盒里 revive_enabled 关闭
    put_snake(model, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(model, [(11, 10), (12, 10), (13, 10), (14, 10)], DIR_RIGHT)
    step_host_only(model)
    assert model.revive_quiz is None
    assert model.state == "game_over"
    assert model.online_winner == "guest"


def test_r1_quiz_freezes_both_snakes_while_timer_runs() -> None:
    model = revive_on(make_online())
    put_snake(model, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(model, [(11, 10), (12, 10), (13, 10), (14, 10)], DIR_RIGHT)
    step_host_only(model)
    assert model.revive_quiz is not None

    host_before = (model.head.x, model.head.y)
    rival_before = (model.rival.head.x, model.rival.head.y)  # type: ignore[union-attr]
    time_before = model.time
    timer_before = model.quiz_timer
    for _ in range(30):
        model.update(1.0 / 30.0)
    # 双方冻结、对局时钟不走，只有答题倒计时在减少
    assert (model.head.x, model.head.y) == host_before
    assert (model.rival.head.x, model.rival.head.y) == rival_before  # type: ignore[union-attr]
    assert model.time == pytest.approx(time_before)
    assert model.quiz_timer < timer_before


def test_r1_snapshot_carries_quiz_so_guest_can_answer() -> None:
    host = revive_on(make_online())
    guest = make_online("guest")
    put_snake(host, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(host, [(11, 10), (12, 10), (13, 10), (14, 10)], DIR_RIGHT)
    step_host_only(host)
    assert host.revive_quiz is not None

    snap = host.snapshot()
    assert snap["quiz"] is not None
    assert snap["quiz"]["who"] == "host"
    assert len(snap["quiz"]["questions"]) == 3

    guest.apply_snapshot(snap)
    assert guest.revive_quiz is not None
    assert guest.quiz_mode == "revive"
    assert guest.quiz_timer > 0.0
    question = guest.current_quiz_question()
    assert question is not None and question.text

    # 复活结束后快照不再带题目，加入者端同步关闭弹窗
    answer_all_correct(host)
    guest.apply_snapshot(host.snapshot())
    assert guest.revive_quiz is None and guest.quiz_mode is None


def test_r1_guest_quiz_answers_are_applied_by_host() -> None:
    host = revive_on(make_online())
    put_snake(host, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(host, [(11, 10), (12, 10), (13, 10), (14, 10)], DIR_RIGHT)
    step_host_only(host)
    rq = host.revive_quiz
    assert rq is not None

    # 房主权威判定：加入者的答案只是一个 idx，正确性由房主模型裁决
    correct = int(rq["questions"][int(rq["index"])].answer)
    assert host.answer_quiz(correct) is True
    assert host.revive_quiz is not None
    assert host.revive_quiz["correct"] == 1


# ------------------------------------------------- R4 联机敌人蛇与危险品


def test_r4_online_spawns_ai_opponents_only_on_host() -> None:
    settings = sandbox()
    settings["online"].update({"opponent_count": 2})
    host = GameModel(settings, rng=random.Random(9), mode="online", online_role="host")
    guest = GameModel(
        copy.deepcopy(settings),
        rng=random.Random(9),
        mode="online",
        online_role="guest",
    )
    assert len(host.opponents) == 2
    assert guest.opponents == []
    for opponent in host.opponents:
        assert 6 <= len(opponent.cells) <= 8
        assert len(opponent.ions) == len(opponent.cells)
        assert all(0 <= x < host.cols and 0 <= y < host.rows for x, y in opponent.cells)


def test_r4_online_opponents_are_synced_to_guest_snapshot() -> None:
    settings = sandbox()
    settings["online"].update({"opponent_count": 2})
    host = GameModel(settings, rng=random.Random(4), mode="online", online_role="host")
    guest = GameModel(
        copy.deepcopy(settings),
        rng=random.Random(4),
        mode="online",
        online_role="guest",
    )
    # 推进一拍，确认敌人蛇会自己移动（开局宽限期内敌人蛇不动，先跳过宽限）
    before = [list(op.cells) for op in host.opponents]
    host.time = float(settings["online"].get("opponent_grace_seconds", 2.5)) + 0.1
    host.rival.move_acc = -1.0  # type: ignore[union-attr]
    host.update(1.0)
    after = [list(op.cells) for op in host.opponents]
    assert before != after

    snap = host.snapshot()
    assert len(snap["opponents"]) == 2
    guest.apply_snapshot(snap)
    assert len(guest.opponents) == 2
    assert [op.cells for op in guest.opponents] == [op.cells for op in host.opponents]
    assert [op.ions for op in guest.opponents] == [op.ions for op in host.opponents]


def test_r4_online_opponent_body_crash_asks_quiz() -> None:
    model = revive_on(make_online())
    put_snake(model, [(10, 10), (9, 10), (8, 10), (7, 10)], DIR_RIGHT)
    put_rival(model, [(25, 15), (26, 15), (27, 15), (28, 15)], DIR_RIGHT)
    from src.modules.core.game_model import OpponentSnake

    model.opponents.append(
        OpponentSnake(
            cells=[(11, 10), (12, 10), (13, 10)],
            ions=["Na", "K", "Cl"],
            direction=DIR_RIGHT,
        )
    )
    step_host_only(model)
    assert model.state == "running"
    assert model.revive_quiz is not None
    assert model.revive_quiz["reason"] == "opponent"


def test_r4_more_hazards_and_enemy_snakes_by_default() -> None:
    settings = copy.deepcopy(config_store.DEFAULT_SETTINGS)
    normal = settings["difficulties"]["normal"]
    assert normal["opponent"]["count"] == 7
    assert normal["hazards"]["max_active"] == 4 and normal["hazards"]["initial"] == 3
    assert normal["fh"]["max_pairs"] == 3 and normal["fh"]["initial_pairs"] == 2
    hard = settings["difficulties"]["hard"]
    assert hard["opponent"]["count"] == 10
    assert hard["hazards"]["max_active"] == 5 and hard["hazards"]["initial"] == 4
    easy = settings["difficulties"]["easy"]
    assert easy["opponent"]["count"] == 5
    # 联机基线：更多危险品 + 2 条 AI 敌人蛇
    assert (
        settings["hazards"]["max_active"] == 4 and settings["hazards"]["initial"] == 2
    )
    assert settings["online"]["opponent_count"] == 2
    assert config_store.CUSTOM_RANGES["opponent_count"] == (1, 12, 1)


# ------------------------------------------------- R2 相变时长与环境加速


def medium_model(**medium: Any) -> GameModel:
    settings = sandbox()
    settings["medium"].update({"enabled": True, **medium})
    return GameModel(settings, rng=random.Random(3))


def test_r2_phase_durations_are_longer() -> None:
    model = medium_model()
    assert model.medium_progress_cap == pytest.approx(110.0)
    model.time = 49.0
    assert model.medium_stage == "solid"
    model.time = 50.0
    assert model.medium_stage == "liquid"
    model.time = 109.0
    assert model.medium_stage == "liquid"
    model.time = 110.0
    assert model.medium_stage == "gas"


def test_r2_temperature_and_pressure_speed_up_the_phase_change() -> None:
    calm = medium_model()
    assert calm.medium_time_scale == pytest.approx(1.0)

    hot = medium_model()
    hot.temp = 100.0
    assert hot.medium_time_scale == pytest.approx(2.5)

    pressed = medium_model()
    pressed.pressure = 100.0
    assert pressed.medium_time_scale == pytest.approx(2.5)

    both = medium_model()
    both.temp = 100.0
    both.pressure = 100.0
    assert both.medium_time_scale == pytest.approx(2.5)  # 合计封顶

    mild = medium_model()
    mild.temp = 80.0
    assert 1.0 < mild.medium_time_scale < 2.5

    cold = medium_model()
    cold.temp = 10.0
    cold.pressure = 10.0
    assert cold.medium_time_scale == pytest.approx(1.0)


def test_r2_hot_environment_advances_progress_faster_than_time() -> None:
    model = medium_model()
    model.segments = [Segment(5, 5)]
    model.temp = 100.0
    model.update(10.0)
    # 10 秒真实时间 → 进程推进约 25（2.5×）
    assert model.medium_progress == pytest.approx(25.0, rel=0.05)
    assert model.medium_stage == "solid"

    calm = medium_model()
    calm.segments = [Segment(5, 5)]
    calm.update(10.0)
    assert calm.medium_progress == pytest.approx(10.0, rel=0.05)


def test_r2_disabled_medium_ignores_environment() -> None:
    settings = sandbox()  # medium 关闭
    model = GameModel(settings, rng=random.Random(3))
    model.temp = 100.0
    model.pressure = 100.0
    model.update(10.0)
    assert model.medium_progress == 0.0
    assert model.medium_stage == "liquid"


# ------------------------------------------------------ R3 随时间缓慢提速


def speed_model(**ramp: Any) -> GameModel:
    settings = sandbox()
    settings["speed_ramp"].update(ramp)
    model = GameModel(settings, rng=random.Random(8))
    model.segments = [Segment(10, 10 + i) for i in range(model.length)]
    return model


def test_r3_speed_ramp_grows_slowly_and_caps() -> None:
    model = speed_model()
    assert model._speed_ramp_mult() == pytest.approx(1.0)
    model.time = 60.0
    assert model._speed_ramp_mult() == pytest.approx(1.02)
    model.time = 120.0
    assert model._speed_ramp_mult() == pytest.approx(1.04)
    model.time = 300.0
    assert model._speed_ramp_mult() == pytest.approx(1.10)
    model.time = 600.0
    assert model._speed_ramp_mult() == pytest.approx(1.10)  # 封顶 +10%


def test_r3_speed_ramp_applies_to_player_speed() -> None:
    model = speed_model()
    base = model.cfg["gameplay"]["base_speed"]
    model.eaten_count = 0
    model.time = 0.0
    start = model.current_speed
    assert start == pytest.approx(base * model._stage_speed_mult())
    model.time = 300.0
    later = model.current_speed
    assert later == pytest.approx(start * 1.10, rel=1e-6)
    assert later > start


def test_r3_speed_ramp_does_not_touch_ai_interval() -> None:
    model = speed_model()
    interval = model.opponent_interval
    model.time = 300.0
    assert model.opponent_interval == pytest.approx(interval)


def test_r3_speed_ramp_applies_to_online_both_sides() -> None:
    model = make_online()
    base = model._online_speed(0)
    model.time = 300.0
    assert model._online_speed(0) == pytest.approx(base * 1.10, rel=1e-6)


def test_r3_speed_ramp_can_be_disabled() -> None:
    model = speed_model(enabled=False)
    model.time = 600.0
    assert model._speed_ramp_mult() == pytest.approx(1.0)
