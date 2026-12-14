"""GameModel 单元测试：移动、进食、截断、消耗、温度压力、成对反应、危险品、
气体云与火焰、对手蛇（剪断/生长）、位阻。"""

from __future__ import annotations

import copy
import random
from typing import Any

import pytest
from src.modules.chemistry import OPPONENT_ION_ORDER, OPPONENT_IONS
from src.modules.config_store import DEFAULT_SETTINGS
from src.modules.core.game_model import (
    DIR_DOWN,
    DIR_LEFT,
    DIR_RIGHT,
    DIR_UP,
    HAZARD_TYPES,
    ExplosionFx,
    FhPair,
    FieldItem,
    FireZone,
    GameModel,
    GasCloud,
    HazardItem,
    NodeState,
    Segment,
)


class FixedRng(random.Random):
    """可指定 uniform 返回值的随机源：0.0 取下界、1.0 取上界，其余沿用带种子 Random。"""

    def __init__(self, uniform_value: float | None = None, seed: int = 1234) -> None:
        super().__init__(seed)
        self._uniform_value = uniform_value

    def uniform(self, a: float, b: float) -> float:
        if self._uniform_value is not None:
            return a + (b - a) * self._uniform_value
        return super().uniform(a, b)


def bare_settings() -> dict[str, Any]:
    """沙盒配置：不生成食物/强基团/配对体/节点/对手/危险品，方便精确构造场景。"""
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    settings["spawn"]["food_target"] = 0
    settings["spawn"]["strong_target"] = 0
    settings["spawn"]["min_food_distance"] = 0
    settings["fh"]["initial_pairs"] = 0
    settings["fh"]["max_pairs"] = 0
    settings["fh"]["respawn_delay"] = 999.0
    settings["node"]["initial"] = 0
    settings["node"]["cooldown"] = 999.0
    settings["opponent"]["count"] = 0
    settings["hazards"]["initial"] = 0
    settings["hazards"]["max_active"] = 0
    return settings


def make_model(
    settings: dict[str, Any] | None = None,
    rng: random.Random | None = None,
    **kwargs: Any,
) -> GameModel:
    return GameModel(settings or bare_settings(), rng=rng or FixedRng(), **kwargs)


def set_snake(
    model: GameModel,
    coords: list[tuple[int, int]],
    direction: tuple[int, int] = DIR_RIGHT,
    groups: dict[int, str] | None = None,
) -> None:
    groups = groups or {}
    model.segments = [Segment(x, y, groups.get(i)) for i, (x, y) in enumerate(coords)]
    model.direction = direction
    model.pending_dirs.clear()


def horizontal_coords(head_x: int, y: int, length: int) -> list[tuple[int, int]]:
    return [(head_x - i, y) for i in range(length)]


def put_food(model: GameModel, type_id: str, x: int, y: int) -> None:
    model.foods.append(FieldItem("food", type_id, x, y))


def put_strong(model: GameModel, type_id: str, x: int, y: int) -> None:
    model.strongs.append(FieldItem("strong", type_id, x, y))


def put_hazard(
    model: GameModel, kind: str, type_id: str, x: int, y: int, timer: float = -1.0
) -> None:
    model.hazards.append(HazardItem(kind, type_id, x, y, timer))


def event_kinds(model: GameModel) -> list[str]:
    return [e["kind"] for e in model.pop_events()]


# ------------------------------------------------------------------ 初始化


def test_initial_state_with_default_settings() -> None:
    model = GameModel(copy.deepcopy(DEFAULT_SETTINGS), rng=random.Random(7))
    assert model.length == 4
    assert model.score == 0
    assert model.state == "running"
    assert model.direction == DIR_RIGHT
    assert model.head.x > model.segments[-1].x
    assert len(model.foods) == 8
    assert len(model.strongs) == 4
    assert len(model.fh_pairs) == 1
    assert model.node is not None
    assert len(model.opponents) == int(DEFAULT_SETTINGS["opponent"]["count"]) == 2
    assert not hasattr(model, "opponent")
    assert all(0 <= s.x < 36 and 0 <= s.y < 22 for s in model.strongs)

    # 对手蛇：初始长度 6~8、离子与体节对齐、非头部至少有一个强离子
    from src.modules.chemistry import OPPONENT_IONS

    occupied = [(f.x, f.y) for f in model.foods]
    occupied += [(s.x, s.y) for s in model.strongs]
    occupied.append((model.node.x, model.node.y))
    occupied += [(s.x, s.y) for s in model.segments]
    for opponent in model.opponents:
        n = len(opponent.cells)
        assert 6 <= n <= 8
        assert len(opponent.ions) == n
        assert len(set(opponent.cells)) == n
        assert all(0 <= x < 36 and 0 <= y < 22 for x, y in opponent.cells)
        assert any(OPPONENT_IONS[ion]["strong"] for ion in opponent.ions[1:])
        occupied += list(opponent.cells)

    # 初始危险品：数量等于 hazards.initial，类型合法
    assert len(model.hazards) == int(DEFAULT_SETTINGS["hazards"]["initial"]) == 1
    for hazard in model.hazards:
        assert hazard.kind in HAZARD_TYPES
        assert hazard.type_id in HAZARD_TYPES[hazard.kind]
        occupied.append((hazard.x, hazard.y))
    assert len(occupied) == len(set(occupied)), "场地物体不应重叠"

    events = model.pop_events()
    assert [e["kind"] for e in events].count("opponent_spawn") == 2


def test_initial_length_and_injected_group() -> None:
    model = make_model(initial_length=6, injected_group="C6H5")
    assert model.length == 6
    assert model.segments[-1].group == "C6H5"
    assert model.score == 3

    clamped_low = make_model(initial_length=1)
    clamped_high = make_model(initial_length=99)
    assert clamped_low.length == 3
    assert clamped_high.length == 8

    none_group = make_model(injected_group="none")
    assert none_group.segments[-1].group is None
    assert none_group.score == 0

    main_group = make_model(injected_group="CH3")
    assert main_group.segments[-1].group == "CH3"
    assert main_group.score == 1


# ------------------------------------------------------------------ 转向队列


def test_queue_direction_rules() -> None:
    model = make_model()
    assert model.queue_direction(1, 0) is False  # 与当前方向相同
    assert model.queue_direction(-1, 0) is False  # 反向
    assert model.queue_direction(0, 0) is False  # 非法
    assert model.queue_direction(2, 0) is False  # 非法
    assert model.queue_direction(0, 1) is True
    assert model.queue_direction(0, -1) is False  # 与队尾相反
    assert model.queue_direction(0, 1) is False  # 与队尾相同
    assert model.queue_direction(1, 0) is True
    assert len(model.pending_dirs) == 2
    assert model.queue_direction(0, -1) is False  # 队列已满


# ------------------------------------------------------------------ 基础移动


def test_step_moves_head_and_tail_follows() -> None:
    model = make_model()
    head = model.head
    model.step()
    assert (model.head.x, model.head.y) == (head.x + 1, head.y)
    assert model.length == 4


def test_update_accumulates_speed() -> None:
    model = make_model()
    start_x = model.head.x
    model.update(1.0 / 6.0)  # 6 格/秒 → 恰好一步
    assert model.head.x == start_x + 1
    model.update(0.5)  # 再走 3 步
    assert model.head.x == start_x + 4


def test_update_ignored_when_not_running() -> None:
    model = make_model()
    model.state = "win_pending"
    model.update(1.0)
    assert model.head.x == 9
    assert model.time == 0.0


def test_hit_wall_game_over() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(35, 11, 2))
    model.step()
    assert model.state == "game_over"
    assert model.game_over_reason == "wall"
    assert event_kinds(model) == ["game_over"]


def test_hit_self_game_over() -> None:
    model = make_model()
    coords = [(5, 5), (4, 5), (3, 5), (3, 6), (4, 6), (5, 6), (5, 7)]
    set_snake(model, coords, direction=DIR_DOWN)
    model.step()
    assert model.state == "game_over"
    assert model.game_over_reason == "self"


def test_moving_into_tail_cell_is_allowed() -> None:
    model = make_model()
    coords = [(5, 5), (4, 5), (4, 6), (5, 6)]
    set_snake(model, coords, direction=DIR_DOWN)
    model.step()
    assert model.state == "running"
    assert (model.head.x, model.head.y) == (5, 6)


# ------------------------------------------------------------------ 进食


def test_eat_side_group_attaches_to_tail() -> None:
    model = make_model()
    put_food(model, "OH", 10, 11)
    model.step()
    assert model.length == 5
    assert model.score == 1
    assert model.eaten_count == 1
    assert model.segments[-1].group == "OH"
    events = model.pop_events()
    assert events == [
        {"kind": "eat", "group": "OH", "score": 1, "x": 10, "y": 11, "mult": 1}
    ]
    assert model.foods == []


@pytest.mark.parametrize(
    ("type_id", "expected_score", "expect_tag"),
    [("CH3", 1, True), ("C2H5", 1, True), ("C6H5", 3, True)],
)
def test_eat_chain_groups(type_id: str, expected_score: int, expect_tag: bool) -> None:
    model = make_model()
    put_food(model, type_id, 10, 11)
    model.step()
    assert model.score == expected_score
    assert model.length == 5
    assert (model.segments[-1].group == type_id) is expect_tag


def test_eat_temperature_groups() -> None:
    model = make_model()
    put_food(model, "COLD", 10, 11)
    model.step()
    assert model.length == 5
    assert model.score == 1
    assert model.temp == pytest.approx(17.0)
    assert model.segments[-1].group is None

    model2 = make_model()
    put_food(model2, "HOT", 10, 11)
    model2.step()
    assert model2.length == 5
    assert model2.score == 2
    assert model2.temp == pytest.approx(33.0)


def test_temp_group_clamped_to_range() -> None:
    model = make_model()
    model.temp = 0.0
    put_food(model, "COLD", 10, 11)
    model.step()
    assert model.temp == 0.0

    model2 = make_model()
    model2.temp = 96.0
    put_food(model2, "HOT", 10, 11)
    model2.step()
    assert model2.temp == 100.0


def test_catalyst_buff_doubles_score_and_speeds_up() -> None:
    model = make_model()
    put_food(model, "CATALYST", 10, 11)
    put_food(model, "OH", 11, 11)
    model.step()
    assert model.score == 1
    assert model.length == 4  # 不生长
    assert model.catalyst_timer == pytest.approx(6.0)
    assert model.current_speed == pytest.approx(6.0 * 1.25)
    assert event_kinds(model) == ["catalyst", "eat"]

    model.step()  # 催化期间吃羟基：+1×2
    assert model.score == 3
    assert model.length == 5
    events = model.pop_events()
    eat = [e for e in events if e["kind"] == "eat"][0]
    assert eat["score"] == 2 and eat["mult"] == 2

    model._update_timers(6.1)
    assert model.catalyst_timer == 0.0
    assert model.current_speed == pytest.approx(6.0)


def test_eating_again_refreshes_catalyst() -> None:
    model = make_model()
    model.catalyst_timer = 1.0
    put_food(model, "CATALYST", 10, 11)
    model.step()
    assert model.catalyst_timer == pytest.approx(6.0)


def test_buffer_grants_shield_without_growing() -> None:
    model = make_model()
    put_food(model, "BUFFER", 10, 11)
    model.step()
    assert model.shield is True
    assert model.length == 4
    assert model.score == 1
    assert event_kinds(model) == ["shield", "eat"]


def test_eating_refills_food_to_target() -> None:
    settings = bare_settings()
    settings["spawn"]["food_target"] = 8
    settings["spawn"]["min_food_distance"] = 4
    model = make_model(settings)
    assert len(model.foods) == 8
    head = model.head
    free_before = {(f.x, f.y) for f in model.foods}
    target_food = min(
        free_before, key=lambda c: abs(c[0] - head.x) + abs(c[1] - head.y)
    )
    model.foods = [FieldItem("food", "OH", target_food[0], target_food[1])]
    model.score = 0
    # 直接把食物放到蛇头正前方，避免长距离寻路
    model.foods = [FieldItem("food", "OH", head.x + 1, head.y)]
    model.step()
    assert len(model.foods) == 8
    occupied = {(s.x, s.y) for s in model.segments} | {(f.x, f.y) for f in model.foods}
    assert len(occupied) == model.length + len(model.foods)


def test_speed_up_event_every_five_foods() -> None:
    model = make_model()
    model.eaten_count = 4
    put_food(model, "OH", 10, 11)
    model.step()
    assert model.eaten_count == 5
    assert model.current_speed == pytest.approx(7.0)
    assert "speed_up" in event_kinds(model)


def test_speed_tiers_and_cap() -> None:
    model = make_model()
    assert model.current_speed == pytest.approx(6.0)
    model.eaten_count = 5
    assert model.current_speed == pytest.approx(7.0)
    model.eaten_count = 10
    assert model.current_speed == pytest.approx(8.0)
    model.eaten_count = 40
    assert model.current_speed == pytest.approx(14.0)
    model.eaten_count = 500
    assert model.current_speed == pytest.approx(14.0)

    model.pressure = 50.0
    assert model.current_speed == pytest.approx(14.0 * 0.8)
    model.catalyst_timer = 3.0
    assert model.current_speed == pytest.approx(14.0 * 0.8 * 1.25)


# ------------------------------------------------------------------ 一级 / 二级截断


def test_tier1_truncates_random_fraction_of_tail() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, horizontal_coords(20, 5, 12))
    model._apply_tier(1)
    # frac=0.3 → int(12*0.3)=3 → 剩 9 节
    assert model.length == 9
    assert model.state == "running"
    assert event_kinds(model) == ["truncate"]
    events = model.events
    assert events == []

    model2 = make_model(rng=FixedRng(uniform_value=1.0))
    set_snake(model2, horizontal_coords(20, 5, 12))
    model2._apply_tier(1)
    # frac=0.5 → int(12*0.5)=6 → 剩 6 节
    assert model2.length == 6


def test_tier1_cut_is_at_least_one_and_can_lose() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, horizontal_coords(10, 5, 3))
    model._apply_tier(1)
    assert model.length == 2
    assert model.state == "game_over"
    assert model.game_over_reason == "length"


def test_tier1_blocked_by_shield() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, horizontal_coords(20, 5, 12))
    model.shield = True
    model._apply_tier(1)
    assert model.length == 12
    assert model.shield is False
    assert model.state == "running"
    events = model.pop_events()
    assert events == [{"kind": "shield_block", "tier": 1}]


def test_stepping_on_strong_group_truncates() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, horizontal_coords(10, 5, 8))
    put_strong(model, "F", 11, 5)
    model.step()
    assert model.length == 6  # int(8 * 0.3) = 2 被切
    assert model.strongs == []
    assert model.score == 0
    events = model.pop_events()
    assert {"kind": "truncate", "tier": 1, "removed": 2} in events


def test_tier2_instant_cut_and_consuming_state() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(20, 5, 10))
    put_strong(model, "OX", 21, 5)
    model.step()
    assert model.length == 5  # ceil(10 * 0.5) = 5 被切掉
    assert model.state == "running"
    assert model.consuming_timer == pytest.approx(5.0)
    events = model.pop_events()
    assert {"kind": "truncate", "tier": 2, "removed": 5} in events
    assert {"kind": "consume_start"} in events

    model._update_timers(0.5)
    assert model.length == 4
    assert "consume_tick" in event_kinds(model)
    model._update_timers(0.49)
    assert model.length == 4
    model._update_timers(0.01)
    assert model.length == 3
    model._update_timers(0.5)
    assert model.length == 2
    assert model.state == "game_over"
    assert model.game_over_reason == "length"


def test_tier2_blocked_by_shield() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(20, 5, 10))
    model.shield = True
    model._apply_tier(2)
    assert model.length == 10
    assert model.shield is False
    assert model.consuming_timer == 0.0


def test_eating_cancels_consuming_state() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(20, 5, 10))
    model._apply_tier(2)
    assert model.length == 5
    model.pop_events()
    model._update_timers(0.5)
    assert model.length == 4

    put_food(model, "OH", 21, 5)
    model.step()
    assert model.consuming_timer == 0.0
    assert model.state == "running"
    assert "consume_end" in event_kinds(model)
    # 消耗被取消后再推进时间不再掉节段
    length_now = model.length
    model._update_timers(1.0)
    assert model.length == length_now


def test_consuming_state_expires_cleanly_on_long_chain() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(32, 5, 30))
    model._apply_tier(2)
    assert model.length == 15
    model.pop_events()
    model._update_timers(5.0)
    assert model.state == "running"
    assert model.length == 5  # 5 秒 / 0.5 秒 × 1 节 = 10 节
    assert model.consuming_timer == 0.0
    assert "consume_end" in event_kinds(model)
    assert model.consume_remaining == 0.0


# ------------------------------------------------------------------ 降温减压节点


def test_node_cools_to_comfort_zone_and_resets_pressure() -> None:
    model = make_model()
    model.cfg["node"]["cooldown"] = 20.0
    model.temp = 80.0
    model.pressure = 70.0
    model.node = NodeState(10, 11)
    model.step()  # 蛇头默认 (9,11) 向右走到 (10,11)
    assert model.temp == pytest.approx(30.0)
    assert model.pressure == 0.0
    assert model.protect_timer == pytest.approx(3.0)
    assert model.node is None
    assert model.node_cooldown == pytest.approx(20.0)
    assert event_kinds(model) == ["node"]


@pytest.mark.parametrize(
    ("start_temp", "expected"),
    [
        (0.0, 20.0),
        (25.0, 20.0),
        (50.0, 20.0),
        (55.0, 25.0),
        (60.0, 30.0),
        (100.0, 30.0),
    ],
)
def test_node_temperature_formula(start_temp: float, expected: float) -> None:
    model = make_model()
    model.temp = start_temp
    model._trigger_node()
    comfort_min = DEFAULT_SETTINGS["temperature"]["comfort_min"]
    comfort_max = DEFAULT_SETTINGS["temperature"]["comfort_max"]
    assert comfort_min <= model.temp <= comfort_max
    assert model.temp == pytest.approx(expected)


def test_node_respawns_after_cooldown() -> None:
    model = make_model()
    model.cfg["node"]["cooldown"] = 20.0
    model._trigger_node()
    assert model.node is None
    model._update_timers(19.9)
    assert model.node is None
    model._update_timers(0.2)
    assert model.node is not None
    assert model.node_cooldown == 0.0
    assert 0 <= model.node.x < model.cols and 0 <= model.node.y < model.rows


# ------------------------------------------------------------------ 温度与热应力


def test_temperature_rises_and_pressure_follows() -> None:
    model = make_model()
    assert model.temp == pytest.approx(25.0)
    model._update_temperature(2.0)
    assert model.temp == pytest.approx(26.0)
    assert model.pressure == pytest.approx(0.0)

    model.temp = 59.8
    model._update_temperature(1.0)  # 60.3 超出舒适上限
    assert model.temp == pytest.approx(60.3)
    assert model.pressure == pytest.approx(8.0)
    model._update_temperature(1.0)
    assert model.pressure == pytest.approx(16.0)

    model.temp = 10.0
    model.pressure = 20.0
    model._update_temperature(1.0)
    assert model.temp == pytest.approx(10.5)
    assert model.pressure == pytest.approx(28.0)


def test_pressure_decays_in_comfort_zone_and_never_negative() -> None:
    model = make_model()
    model.temp = 30.0
    model.pressure = 40.0
    model._update_temperature(1.0)
    assert model.pressure == pytest.approx(36.0)

    model.pressure = 0.0
    model._update_temperature(1.0)
    assert model.pressure == pytest.approx(0.0)


def test_temperature_caps_at_max() -> None:
    model = make_model()
    model.temp = 99.8
    model._update_temperature(5.0)
    assert model.temp == pytest.approx(100.0)


def test_protection_pauses_pressure_changes() -> None:
    model = make_model()
    model.temp = 10.0
    model.pressure = 40.0
    model.protect_timer = 3.0
    model._update_temperature(1.0)
    assert model.temp == pytest.approx(10.5)  # 温度仍上升
    assert model.pressure == pytest.approx(40.0)  # 压力不变
    model._update_timers(3.1)
    assert model.protect_timer == 0.0
    model._update_temperature(1.0)
    assert model.pressure == pytest.approx(48.0)


def test_pressure_overflow_consumes_tail_and_ignores_shield() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(20, 5, 10))
    model.temp = 70.0
    model.pressure = 100.0
    model.shield = True
    model._update_temperature(0.5)
    assert model.length == 10
    assert model.pressure == pytest.approx(100.0)
    model._update_temperature(0.5)
    assert model.length == 9
    assert model.shield is True
    assert "pressure_drain" in event_kinds(model)
    model._update_temperature(1.0)
    assert model.length == 8


def test_pressure_overflow_can_lose() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(20, 5, 3))
    model.temp = 70.0
    model.pressure = 100.0
    model._update_temperature(1.0)
    assert model.length == 2
    assert model.state == "game_over"
    assert model.game_over_reason == "length"


def test_pressure_slow_threshold() -> None:
    model = make_model()
    model.pressure = 49.9
    assert model.current_speed == pytest.approx(6.0)
    model.pressure = 50.0
    assert model.current_speed == pytest.approx(4.8)


# ------------------------------------------------------------------ 氟—氢配对体


def test_fh_pair_approaches_midpoint() -> None:
    model = make_model()
    model.fh_pairs = [FhPair(5.0, 5.0, 15.0, 5.0)]
    model._update_fh(1.0)
    pair = model.fh_pairs[0]
    assert pair.fx == pytest.approx(5.4)
    assert pair.hx == pytest.approx(14.6)
    assert pair.fy == pytest.approx(5.0)
    assert pair.hy == pytest.approx(5.0)
    assert pair.fuse < 0.0
    model._update_fh(1.0)
    pair = model.fh_pairs[0]
    assert pair.fx == pytest.approx(5.8)
    assert pair.hx == pytest.approx(14.2)


def test_fh_pair_fuses_then_explodes() -> None:
    model = make_model()
    model.fh_pairs = [FhPair(5.0, 5.0, 5.04, 5.0, kind="hf")]
    model._update_fh(0.01)
    pair = model.fh_pairs[0]
    assert pair.fuse == pytest.approx(0.60)  # 逼近到阈值内即点燃引信
    assert pair.fx == pytest.approx(5.02)
    assert pair.hx == pytest.approx(5.02)
    assert model.explosions == []

    model._update_fh(0.2)
    assert model.fh_pairs[0].fuse == pytest.approx(0.40)
    model._update_fh(0.45)
    assert model.fh_pairs == []
    assert len(model.explosions) == 1
    assert model.explosions[0].radius == pytest.approx(3.0)
    assert model.explosions[0].source == "hf"
    assert model.state == "running"  # 蛇头 (9,11) 距离 (5.02,5) 远大于 3
    explode = [e for e in model.pop_events() if e["kind"] == "explode"][0]
    assert explode["source"] == "hf"
    assert explode["tier"] == 2
    assert explode["radius"] == pytest.approx(3.0)


def test_fh_explosion_kills_head() -> None:
    model = make_model()
    model.fh_pairs = [FhPair(9.5, 11.0, 9.5, 11.0, fuse=0.05)]
    model._update_fh(0.1)
    assert model.state == "game_over"
    assert model.game_over_reason == "explosion"
    assert "explode" in event_kinds(model)


def test_fh_explosion_shield_blocks_for_head() -> None:
    model = make_model()
    model.shield = True
    model.fh_pairs = [FhPair(9.5, 11.0, 9.5, 11.0, fuse=0.05)]
    model._update_fh(0.1)
    assert model.state == "running"
    assert model.shield is False
    kinds = event_kinds(model)
    assert "explode" in kinds and "shield_block" in kinds


def test_fh_explosion_on_body_applies_tier2() -> None:
    model = make_model()
    coords = [(2, 2)] + [(10 + i, 5) for i in range(9)]  # 头远离，身体穿过爆炸半径
    set_snake(model, coords)
    model.fh_pairs = [FhPair(10.0, 5.0, 10.0, 5.0, fuse=0.05, kind="hf")]
    model._update_fh(0.1)
    assert model.state == "running"
    assert model.length == 5  # ceil(10*0.5)=5 被切
    assert model.consuming_timer == pytest.approx(5.0)
    events = model.pop_events()
    assert {
        "kind": "explode",
        "x": 10.0,
        "y": 5.0,
        "radius": 3.0,
        "source": "hf",
        "tier": 2,
    } in events
    assert {"kind": "truncate", "tier": 2, "removed": 5} in events


@pytest.mark.parametrize(
    ("kind", "fuse", "radius", "tier"),
    [
        ("hf", 0.60, 3.0, 2),
        ("hcl", 0.45, 2.2, 1),
        ("hbr", 0.40, 2.0, 1),
        ("hi", 0.30, 1.6, 1),
    ],
)
def test_pair_kinds_have_distinct_fuse_radius_and_tier(
    kind: str, fuse: float, radius: float, tier: int
) -> None:
    model = make_model()
    model.fh_pairs = [FhPair(20.0, 5.0, 20.04, 5.0, kind=kind)]
    model._update_fh(0.01)
    pair = model.fh_pairs[0]
    assert pair.fuse == pytest.approx(fuse)  # 本帧刚点燃引信
    assert pair.fx == pytest.approx(20.02)
    assert model.explosions == []
    model._update_fh(0.01)
    assert model.fh_pairs[0].fuse == pytest.approx(fuse - 0.01)

    model._update_fh(fuse)
    assert model.fh_pairs == []
    assert len(model.explosions) == 1
    assert model.explosions[0].radius == pytest.approx(radius)
    assert model.explosions[0].source == kind
    explode = [e for e in model.pop_events() if e["kind"] == "explode"][0]
    assert explode["source"] == kind
    assert explode["tier"] == tier
    assert explode["radius"] == pytest.approx(radius)


@pytest.mark.parametrize(
    ("kind", "uniform_value", "removed"),
    [
        ("hbr", 0.0, 3),  # int(10 * 0.35)
        ("hbr", 1.0, 5),  # int(10 * 0.50)
        ("hi", 0.0, 4),  # int(10 * 0.40)
        ("hi", 1.0, 5),  # int(10 * 0.50)
    ],
)
def test_pair_kind_fraction_override(
    kind: str, uniform_value: float, removed: int
) -> None:
    model = make_model(rng=FixedRng(uniform_value=uniform_value))
    coords = [(2, 2)] + [(20 + i, 5) for i in range(9)]
    set_snake(model, coords)
    model.fh_pairs = [FhPair(20.0, 5.0, 20.0, 5.0, fuse=0.05, kind=kind)]
    model._update_fh(0.1)
    assert model.state == "running"
    assert model.length == 10 - removed
    events = model.pop_events()
    assert {"kind": "truncate", "tier": 1, "removed": removed} in events
    assert events[0]["kind"] == "explode"
    assert events[0]["source"] == kind


def test_cl2_gas_pair_creates_chlorine_cloud() -> None:
    settings = bare_settings()
    settings["fh"]["respawn_delay"] = 3.0
    model = make_model(settings)
    model.fh_spawn_timer = 0.0
    model.fh_pairs = [FhPair(20.0, 5.0, 20.04, 5.0, kind="cl2")]
    model._update_fh(0.01)
    assert model.fh_pairs[0].fuse == pytest.approx(0.70)

    model._update_fh(0.01)
    assert model.fh_pairs[0].fuse == pytest.approx(0.69)

    model._update_fh(0.7)
    assert model.fh_pairs == []
    assert model.explosions == []  # 产气类不爆炸
    assert len(model.clouds) == 1
    cloud = model.clouds[0]
    assert cloud.kind == "cl2"
    assert cloud.x == pytest.approx(20.02)
    assert cloud.y == pytest.approx(5.0)
    assert cloud.radius == pytest.approx(3.5)
    assert cloud.ttl == pytest.approx(3.0)
    assert model.state == "running"
    assert model.fh_spawn_timer == pytest.approx(2.3)  # 重刷延迟 3.0 扣掉本帧 0.7
    gas = [e for e in model.pop_events() if e["kind"] == "gas"][0]
    assert gas["gas"] == "cl2"
    assert gas["radius"] == pytest.approx(3.5)
    assert gas["ttl"] == pytest.approx(3.0)


def test_fh_respawn_timer_and_max_pairs() -> None:
    settings = bare_settings()
    settings["fh"]["max_pairs"] = 1
    settings["fh"]["respawn_delay"] = 4.0
    model = make_model(settings)
    assert model.fh_pairs == []
    model.fh_spawn_timer = 4.0
    model._update_fh(1.0)
    assert model.fh_pairs == []
    assert model.fh_spawn_timer == pytest.approx(3.0)
    model._update_fh(3.1)
    assert model.fh_spawn_timer == 0.0
    assert model.fh_pairs == []
    model._update_fh(0.001)  # 计时归零后的下一帧生成新配对体
    assert len(model.fh_pairs) == 1
    pair = model.fh_pairs[0]
    dist = ((pair.fx - pair.hx) ** 2 + (pair.fy - pair.hy) ** 2) ** 0.5
    assert 6.0 - 1e-6 <= dist <= 9.0 + 1e-6
    for _ in range(20):
        model._update_fh(0.01)
    assert len(model.fh_pairs) == 1  # 不超过 max_pairs


# ------------------------------------------------------------------ 对手蛇


def test_opponents_spawn_at_start_with_length_and_ions() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 2
    model = make_model(settings)
    assert len(model.opponents) == 2
    head = model.head
    for opponent in model.opponents:
        n = len(opponent.cells)
        assert 6 <= n <= 8
        assert len(opponent.ions) == n
        assert len(set(opponent.cells)) == n
        assert all(0 <= x < 36 and 0 <= y < 22 for x, y in opponent.cells)
        assert all(ion in OPPONENT_IONS for ion in opponent.ions)
        assert any(OPPONENT_IONS[ion]["strong"] for ion in opponent.ions[1:])
        dist = abs(opponent.cells[0][0] - head.x) + abs(opponent.cells[0][1] - head.y)
        assert dist >= 8
    spawns = [e for e in model.pop_events() if e["kind"] == "opponent_spawn"]
    assert len(spawns) == 2


def test_make_ions_guarantees_non_head_strong_ion() -> None:
    model = make_model()
    for seed in range(40):
        model.rng = random.Random(seed)
        ions = model._make_ions(7)
        assert len(ions) == 7
        assert all(ion in OPPONENT_IONS for ion in ions)
        assert any(OPPONENT_IONS[ion]["strong"] for ion in ions[1:])
        short = model._make_ions(2)
        assert OPPONENT_IONS[short[1]]["strong"]
    assert set(OPPONENT_ION_ORDER) <= set(OPPONENT_IONS)


def test_opponent_moves_on_interval_and_grows_to_cap() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    settings["opponent"]["respawn_delay"] = 4.0
    model = make_model(settings)
    assert len(model.opponents) == 1
    opponent = model.opponents[0]
    start_len = len(opponent.cells)
    assert 6 <= start_len <= 8
    old_head = opponent.cells[0]
    opponent.move_acc = 0.0
    model._update_opponents(0.2)
    assert opponent.cells[0] == old_head
    model._update_opponents(0.05)  # move_acc 0.25 >= 0.24 → 走一步
    assert opponent.cells[0] != old_head
    assert len(opponent.cells) == start_len
    assert len(opponent.ions) == start_len
    assert len(set(opponent.cells)) == start_len
    head = model.head
    assert all(
        (x, y) != (head.x, head.y) for x, y in opponent.cells
    ), "对手不会走进玩家蛇所在格"

    # 生长：grow_acc 达阈值后下一次移动尾部保留一节，长度 +1
    opponent.grow_acc = 7.0 - 0.24
    model._update_opponents(0.24)
    assert opponent.growing == 1
    model._update_opponents(0.24)
    assert len(opponent.cells) == start_len + 1
    assert len(opponent.ions) == start_len + 1
    assert opponent.growing == 0

    # 持续生长但不超过 max_length
    max_len = int(settings["opponent"]["max_length"])
    for _ in range(20):
        model._update_opponents(7.0)
        assert len(opponent.cells) <= max_len
        assert len(set(opponent.cells)) == len(opponent.cells)
        assert len(opponent.ions) == len(opponent.cells)
        assert all(
            0 <= x < model.cols and 0 <= y < model.rows for x, y in opponent.cells
        )
        if len(opponent.cells) == max_len:
            break
    assert len(opponent.cells) == max_len


def test_opponent_weak_point_cleave_steals_tail() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    model = make_model(settings)
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 6), direction=DIR_RIGHT)
    opponent.cells = [(20, 15), (9, 5), (10, 5), (11, 5), (12, 5), (13, 5)]
    opponent.ions = ["Na", "MnO4", "NO3", "SO4", "K", "Cl"]
    opponent.direction = DIR_RIGHT
    model.pop_events()
    model.step()  # 头 (8,5) → (9,5)，落在强离子 MnO4 前的弱键上
    assert model.state == "running"
    assert model.length == 6 + 5
    assert model.score == 5
    # 移动时尾部 (3,5) 已前移，夺取的尾段接在移动后的链尾 (4,5)
    assert [(s.x, s.y) for s in model.segments[-5:]] == [(4, 5)] * 5
    assert opponent.cells == [(20, 15)]
    assert opponent.ions == ["Na"]
    assert opponent not in model.opponents  # 长度不足 2 被移除，等待重生
    assert model.opponent_respawn_timer == pytest.approx(4.0)
    events = model.pop_events()
    assert {"kind": "cleave", "amount": 5, "score": 5, "x": 4, "y": 5} in events
    assert not any(e["kind"] == "truncate" for e in events)
    assert not hasattr(model, "steal_cooldown")


def test_cleave_middle_strong_ion_leaves_opponent_alive() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    model = make_model(settings)
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 6))
    opponent.cells = [
        (20, 15),
        (21, 15),
        (22, 15),
        (23, 15),
        (9, 5),
        (10, 5),
        (11, 5),
        (12, 5),
    ]
    opponent.ions = ["Na", "Cl", "NO3", "SO4", "MnO4", "K", "Cl", "Na"]
    model.pop_events()
    model.step()
    assert model.length == 10
    assert model.score == 4
    assert opponent in model.opponents
    assert opponent.cells == [(20, 15), (21, 15), (22, 15), (23, 15)]
    assert opponent.ions == ["Na", "Cl", "NO3", "SO4"]
    assert model.opponent_respawn_timer == 0.0
    assert model.hit_cooldown == 0.0
    cleave = [e for e in model.pop_events() if e["kind"] == "cleave"][0]
    assert cleave["amount"] == 4 and cleave["score"] == 4


def test_cleave_score_uses_cleave_score_and_catalyst() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    settings["opponent"]["cleave_score"] = 2
    model = make_model(settings)
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 6))
    opponent.cells = [(20, 15), (9, 5), (10, 5)]
    opponent.ions = ["Na", "MnO4", "Cl"]
    model.catalyst_timer = 1.0
    model.pop_events()
    model.step()
    assert model.length == 8
    assert model.score == 2 * 2 * 2


def test_opponent_non_cleavage_hit_truncates_player() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    model = make_model(settings, rng=FixedRng(uniform_value=0.0))
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 8))
    opponent.cells = [(9, 5), (20, 15), (21, 15), (22, 15)]
    opponent.ions = ["Na", "Cl", "Cl", "K"]
    original = list(opponent.cells)
    model.pop_events()
    model.step()  # 落在对手蛇头格（非强离子）→ 对手不受影响，我方一级截断
    assert model.state == "running"
    assert model.length == 8 - int(8 * 0.3)
    assert opponent.cells == original
    assert opponent in model.opponents
    assert model.hit_cooldown == pytest.approx(1.5)
    events = model.pop_events()
    assert {"kind": "opponent_hit", "x": 9, "y": 5} in events
    assert {"kind": "truncate", "tier": 1, "removed": 2} in events
    assert not any(e["kind"] == "cleave" for e in events)

    # 冷却期内再次触发碰撞检查无效
    length_now = model.length
    model._check_opponent_collision()
    assert model.length == length_now
    model._update_timers(1.5)
    assert model.hit_cooldown == 0.0
    model._check_opponent_collision()
    assert model.length == length_now - 1  # int(6 * 0.3) = 1
    assert model.hit_cooldown == pytest.approx(1.5)


def test_opponent_hit_blocked_by_shield_but_sets_cooldown() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    model = make_model(settings)
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 6))
    opponent.cells = [(9, 5), (20, 15), (21, 15)]
    opponent.ions = ["Na", "Cl", "Cl"]
    model.shield = True
    model.pop_events()
    model.step()
    assert model.length == 6
    assert model.shield is False
    assert model.hit_cooldown == pytest.approx(1.5)
    events = model.pop_events()
    assert {"kind": "shield_block", "tier": 1} in events
    assert any(e["kind"] == "opponent_hit" for e in events)


def test_opponent_hit_can_lose_on_short_chain() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    model = make_model(settings)
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 3))
    opponent.cells = [(9, 5), (20, 15), (21, 15)]
    opponent.ions = ["Na", "Cl", "Cl"]
    model.step()
    assert model.length == 2
    assert model.state == "game_over"
    assert model.game_over_reason == "length"


def test_removed_opponent_respawns_after_delay() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    settings["opponent"]["respawn_delay"] = 4.0
    model = make_model(settings)
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 6))
    opponent.cells = [(20, 15), (9, 5), (10, 5)]
    opponent.ions = ["Na", "MnO4", "Cl"]
    model.step()
    assert model.opponents == []
    assert model.opponent_respawn_timer == pytest.approx(4.0)
    model.pop_events()
    model._update_opponents(3.9)
    assert model.opponents == []
    model._update_opponents(0.2)
    assert len(model.opponents) == 1
    assert model.opponent_respawn_timer == pytest.approx(4.0)
    new_op = model.opponents[0]
    assert len(new_op.cells) == len(new_op.ions)
    assert 6 <= len(new_op.cells) <= 8
    assert "opponent_spawn" in event_kinds(model)


# ------------------------------------------------------------------ 扩展官能团


def test_group_table_has_twenty_groups() -> None:
    groups = DEFAULT_SETTINGS["groups"]
    assert len(groups) == 20
    assert set(DEFAULT_SETTINGS["spawn"]["food_weights"]) == set(groups)
    for key, data in groups.items():
        assert data["attach"] in ("main", "side", "effect"), key
        assert isinstance(data["label"], str) and data["label"]


@pytest.mark.parametrize(
    ("type_id", "score"),
    [
        ("C3H7", 1),
        ("NH2", 1),
        ("COOH", 2),
        ("SO3H", 3),
        ("NO2", 2),
        ("CHO", 1),
        ("CN", 2),
        ("SH", 1),
        ("C2H3", 2),
        ("IPR", 2),
        ("TBU", 3),
        ("PO3H2", 2),
    ],
)
def test_new_groups_eat_score_and_attach_to_tail(type_id: str, score: int) -> None:
    model = make_model()
    put_food(model, type_id, 10, 11)
    model.step()
    assert model.length == 5
    assert model.score == score
    assert model.segments[-1].group == type_id
    assert model.segments[0].group is None


def test_new_group_pressure_and_temperature_effects() -> None:
    cases = [
        ("NH2", "pressure", -8.0),
        ("COOH", "pressure", -8.0),
        ("SO3H", "pressure", -12.0),
        ("PO3H2", "pressure", -8.0),
        ("NO2", "temp", 4.0),
    ]
    for type_id, attr, delta in cases:
        model = make_model()
        if attr == "pressure":
            model.pressure = 20.0
            expected = 20.0 + delta
        else:
            model.temp = 25.0
            expected = 25.0 + delta
        put_food(model, type_id, 10, 11)
        model.step()
        assert getattr(model, attr) == pytest.approx(expected), type_id

    # 减压效果下限夹到 0
    model = make_model()
    model.pressure = 5.0
    put_food(model, "SO3H", 10, 11)
    model.step()
    assert model.pressure == 0.0


# ----------------------------------------------------------------- 危险品、气体云与火焰


def test_hazard_spawn_timer_and_cap() -> None:
    settings = bare_settings()
    settings["hazards"]["max_active"] = 2
    settings["hazards"]["initial"] = 0
    settings["hazards"]["spawn_delay"] = 1.0
    settings["hazards"]["spawn_interval"] = 5.0
    model = make_model(settings)
    assert model.hazards == []
    assert model.hazard_spawn_timer == pytest.approx(1.0)
    model._update_hazards(0.5)
    assert model.hazards == []
    assert model.hazard_spawn_timer == pytest.approx(0.5)
    model._update_hazards(0.5)  # 计时归零的当帧不生成，下一帧才补货
    assert model.hazards == []
    assert model.hazard_spawn_timer == 0.0
    model._update_hazards(0.01)
    assert len(model.hazards) == 1
    assert model.hazard_spawn_timer == pytest.approx(5.0)
    first = model.hazards[0]
    assert first.kind in HAZARD_TYPES
    assert first.type_id in HAZARD_TYPES[first.kind]
    first.timer = -1.0  # 冻结倒计时，只验证补货节奏

    model.hazard_spawn_timer = 0.0
    model._update_hazards(0.01)
    assert len(model.hazards) == 2
    assert model.hazard_spawn_timer == pytest.approx(5.0)
    for hazard in model.hazards:
        hazard.timer = -1.0
    model._update_hazards(5.0)
    assert len(model.hazards) == 2  # 达到 max_active 不再生成
    model.hazards.pop()
    model._update_hazards(0.01)
    assert len(model.hazards) == 2


def test_alkali_hazard_explosion_fire_and_temp() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    coords = [(2, 2)] + [(10 + i, 5) for i in range(9)]
    set_snake(model, coords)
    put_hazard(model, "alkali", "Na", 10, 5, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.state == "running"
    assert model.hazards == []
    assert model.temp == pytest.approx(25.0 + 12.0)
    assert model.length == 10 - 3  # FixedRng 0.0 → 一级 30%
    assert len(model.fires) == 1
    fire = model.fires[0]
    assert (fire.x, fire.y) == (10.0, 5.0)
    assert fire.radius == pytest.approx(1.8)
    assert fire.ttl == pytest.approx(2.0)
    events = model.pop_events()
    explode = [e for e in events if e["kind"] == "explode"][0]
    assert explode["source"] == "alkali"
    assert explode["tier"] == 1
    assert explode["radius"] == pytest.approx(2.0)
    assert {"kind": "truncate", "tier": 1, "removed": 3} in events
    fire_ev = [e for e in events if e["kind"] == "fire"][0]
    assert fire_ev["source"] == "alkali"
    assert fire_ev["radius"] == pytest.approx(1.8)

    # 火焰区到时自动熄灭
    model._update_hazards(2.1)
    assert model.fires == []


def test_alkali_explosion_kills_head_in_radius() -> None:
    model = make_model()
    put_hazard(model, "alkali", "K", 10, 11, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.state == "game_over"
    assert model.game_over_reason == "explosion"
    assert model.fires == []  # 蛇头被炸毁后不再生成火焰区
    events = model.pop_events()
    assert any(e["kind"] == "explode" and e["source"] == "alkali" for e in events)
    assert any(e["kind"] == "game_over" for e in events)


def test_fire_zone_heats_and_burns_over_time() -> None:
    model = make_model()
    model.fires = [FireZone(9.0, 11.0, 1.8, 2.0, 2.0)]
    model.pop_events()
    model._update_hazards(0.25)
    assert model.temp == pytest.approx(25.0 + 6.0 * 0.25)
    assert model.length == 4
    assert model.fires[0].ttl == pytest.approx(1.75)
    assert event_kinds(model) == []

    model._update_hazards(0.25)  # 累计 0.5 秒 → 掉 1 节并记录灼烧事件
    assert model.temp == pytest.approx(25.0 + 6.0 * 0.5)
    assert model.length == 3
    events = model.pop_events()
    assert events == [{"kind": "burn", "amount": 1, "x": 9, "y": 11}]

    # 离开火焰区后不再升温或灼烧
    set_snake(model, horizontal_coords(25, 3, 4))
    temp_before = model.temp
    model._update_hazards(0.5)
    assert model.temp == pytest.approx(temp_before)
    assert model.length == 4
    assert event_kinds(model) == []

    # 火焰区到时消失
    model._update_hazards(2.0)
    assert model.fires == []


def test_fire_zone_burn_can_lose() -> None:
    model = make_model()
    model.fires = [FireZone(10.0, 11.0, 1.8, 2.0, 2.0)]
    set_snake(model, horizontal_coords(10, 11, 3))
    model._update_hazards(0.5)
    assert model.length == 2
    assert model.state == "game_over"
    assert model.game_over_reason == "length"
    assert "burn" in event_kinds(model)


def test_p4_hazard_ignites_by_fuse_into_smoke_and_fire() -> None:
    model = make_model()
    put_hazard(model, "p4", "P4", 20, 5, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.hazards == []
    assert model.state == "running"
    assert len(model.clouds) == 1
    smoke = model.clouds[0]
    assert smoke.kind == "smoke"
    assert (smoke.x, smoke.y) == (20.0, 5.0)
    assert smoke.radius == pytest.approx(2.5)
    assert smoke.ttl == pytest.approx(2.5)
    assert len(model.fires) == 1
    fire = model.fires[0]
    assert fire.radius == pytest.approx(1.5)
    assert fire.ttl == pytest.approx(1.5)
    events = model.pop_events()
    assert {
        "kind": "gas",
        "gas": "smoke",
        "x": 20.0,
        "y": 5.0,
        "radius": 2.5,
        "ttl": 2.5,
    } in events
    assert any(e["kind"] == "fire" and e["source"] == "p4" for e in events)
    assert not any(e["kind"] == "explode" for e in events)


def test_p4_ignites_early_when_temperature_reaches_ignite_point() -> None:
    model = make_model()
    put_hazard(model, "p4", "P4", 20, 5, timer=3.0)
    model.temp = 39.9
    model._update_hazards(0.1)
    assert len(model.hazards) == 1
    assert model.hazards[0].timer == pytest.approx(2.9)
    assert model.clouds == []
    assert model.fires == []

    model.temp = 40.0
    model._update_hazards(0.01)  # 温度达到着火点 → 立即引燃
    assert model.hazards == []
    assert len(model.clouds) == 1 and model.clouds[0].kind == "smoke"
    assert len(model.fires) == 1


def test_mg_hazard_flashes_heats_and_nonlethally_burns_tail() -> None:
    model = make_model()
    set_snake(model, [(2, 2), (19, 5), (20, 5), (21, 5), (22, 5)])
    put_hazard(model, "mg", "Mg", 20, 5, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.state == "running"
    assert model.hazards == []
    assert model.explosions == []
    assert model.temp == pytest.approx(25.0 + 8.0)
    assert model.length == 4  # 灼伤掉 1 节
    events = model.pop_events()
    flash = [e for e in events if e["kind"] == "flash"][0]
    assert flash["radius"] == pytest.approx(1.5)
    assert flash["ttl"] == pytest.approx(0.9)
    burn = [e for e in events if e["kind"] == "burn"][0]
    assert burn == {"kind": "burn", "amount": 1, "x": 20, "y": 5, "source": "mg"}
    assert not any(e["kind"] == "explode" for e in events)


def test_mg_flash_never_kills_short_chain() -> None:
    model = make_model()
    set_snake(model, [(2, 2), (19, 5), (20, 5)])  # 长度 3，仅比失败线多 1 节
    put_hazard(model, "mg", "Mg", 20, 5, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.state == "running"
    assert model.length == 3  # 非致命：不会把长度压到失败阈值
    assert model.temp == pytest.approx(33.0)
    events = model.pop_events()
    assert any(e["kind"] == "flash" for e in events)
    assert not any(e["kind"] == "burn" for e in events)


def test_mg_flash_out_of_range_has_no_effect() -> None:
    model = make_model()
    put_hazard(model, "mg", "Mg", 20, 5, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.temp == pytest.approx(25.0)
    assert model.length == 4
    assert any(e["kind"] == "flash" for e in model.pop_events())


def test_na2o2_hazard_releases_oxygen_cloud_that_slows_without_damage() -> None:
    model = make_model()
    put_hazard(model, "na2o2", "Na2O2", 20, 5, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.hazards == []
    assert len(model.clouds) == 1
    cloud = model.clouds[0]
    assert cloud.kind == "o2"
    assert cloud.radius == pytest.approx(2.5)
    assert cloud.ttl == pytest.approx(2.0)
    events = model.pop_events()
    gas = [e for e in events if e["kind"] == "gas"][0]
    assert gas["gas"] == "o2"
    assert model.state == "running"
    assert model.temp == pytest.approx(25.0)
    assert model.length == 4
    assert model.consuming_timer == 0.0

    # 蛇头位于氧气云内：减速但不受伤害
    model.clouds = [GasCloud("o2", 9.0, 11.0, 2.5, 2.0, 2.0)]
    model.pop_events()
    assert model.current_speed == pytest.approx(6.0 * 0.75)
    model._update_hazards(0.1)
    assert model.current_speed == pytest.approx(4.5)
    assert model.length == 4
    assert model.consuming_timer == 0.0
    assert model.state == "running"
    assert model.fires == []
    assert "consume_start" not in event_kinds(model)

    # 其他气体云（烟雾）不减速
    model.clouds = [GasCloud("smoke", 9.0, 11.0, 2.5, 2.0, 2.0)]
    assert model.current_speed == pytest.approx(6.0)


def test_cl2_cloud_enters_consuming_state_with_source() -> None:
    model = make_model()
    model.clouds = [GasCloud("cl2", 9.0, 11.0, 3.5, 3.0, 3.0)]
    model.pop_events()
    model._update_hazards(0.01)
    assert model.consuming_timer == pytest.approx(5.0)
    events = model.pop_events()
    assert {"kind": "consume_start", "source": "cl2"} in events
    assert model.state == "running"
    assert model.length == 4

    # 已在消耗状态时不会重复触发
    model._update_hazards(0.01)
    assert model.consuming_timer == pytest.approx(5.0)
    assert model.pop_events() == []

    # 离开氯气云后不再触发；消耗状态继续按节拍掉尾
    model.clouds = []
    model._update_timers(0.5)
    assert model.length == 3
    assert "consume_tick" in event_kinds(model)
    model._update_hazards(0.01)
    assert model.consuming_timer == pytest.approx(4.5)


def test_ng_hazard_armed_within_trigger_distance_then_explodes() -> None:
    model = make_model()
    put_hazard(model, "ng", "NG", 12, 11)  # 与蛇头 (9,11) 曼哈顿距离 3 ≤ 4
    model.pop_events()
    model._update_hazards(0.01)  # 进入 0.35 秒引信
    assert len(model.hazards) == 1
    hazard = model.hazards[0]
    assert hazard.timer == pytest.approx(0.35)
    assert model.explosions == []
    model._update_hazards(0.2)
    assert hazard.timer == pytest.approx(0.15)
    assert model.explosions == []
    assert model.hazards == [hazard]
    model._update_hazards(0.2)  # 引信烧完 → 爆炸
    assert model.hazards == []
    assert len(model.explosions) == 1
    ex = model.explosions[0]
    assert ex.radius == pytest.approx(2.4)
    assert ex.source == "ng"
    assert model.state == "running"  # 头距爆心 3 格 > 2.4，未受波及
    explode = [e for e in model.pop_events() if e["kind"] == "explode"][0]
    assert explode["source"] == "ng"
    assert explode["tier"] == 1
    assert explode["radius"] == pytest.approx(2.4)


def test_ng_hazard_body_in_blast_adds_temp_and_tier1() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, [(17, 6), (18, 6), (19, 6), (20, 6), (20, 5), (21, 5)])
    put_hazard(model, "ng", "NG", 20, 5)  # 头到 (20,5) 曼哈顿距离 3+1=4
    model.pop_events()
    model._update_hazards(0.01)
    assert len(model.hazards) == 1
    assert model.hazards[0].timer == pytest.approx(0.35)
    assert model.state == "running"
    model._update_hazards(0.4)
    assert model.state == "running"
    assert model.hazards == []
    assert model.temp == pytest.approx(25.0 + 6.0)
    assert model.length == 6 - 1  # int(6 * 0.3) = 1
    events = model.pop_events()
    assert {"kind": "truncate", "tier": 1, "removed": 1} in events
    explode = [e for e in events if e["kind"] == "explode"][0]
    assert explode["source"] == "ng"


def test_ng_hazard_not_armed_outside_trigger_distance() -> None:
    model = make_model()
    put_hazard(model, "ng", "NG", 20, 18)  # 曼哈顿距离远大于 4
    model.pop_events()
    model._update_hazards(1.0)
    assert len(model.hazards) == 1
    assert model.hazards[0].timer == -1.0
    assert model.explosions == []


def test_mn2o7_contact_small_explosion_tier1_and_consume() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, horizontal_coords(9, 11, 8))
    put_hazard(model, "mn2o7", "Mn2O7", 10, 11)
    model.pop_events()
    model.step()
    assert model.state == "running"
    assert model.hazards == []
    assert model.length == 8 - int(8 * 0.3)
    assert model.consuming_timer == pytest.approx(5.0)
    assert len(model.explosions) == 1
    ex = model.explosions[0]
    assert ex.radius == pytest.approx(1.8)
    assert ex.source == "mn2o7"
    events = model.pop_events()
    explode = [e for e in events if e["kind"] == "explode"][0]
    assert explode["source"] == "mn2o7"
    assert explode["radius"] == pytest.approx(1.8)
    assert {"kind": "truncate", "tier": 1, "removed": 2} in events
    assert {"kind": "consume_start", "source": "mn2o7"} in events


def test_mn2o7_contact_shield_blocks_tail_loss_but_consumes() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, horizontal_coords(9, 11, 8))
    model.shield = True
    put_hazard(model, "mn2o7", "Mn2O7", 10, 11)
    model.step()
    assert model.state == "running"
    assert model.length == 8
    assert model.shield is False
    assert model.consuming_timer == pytest.approx(5.0)
    events = model.pop_events()
    assert {"kind": "shield_block", "tier": 1} in events
    assert {"kind": "consume_start", "source": "mn2o7"} in events
    assert not any(e["kind"] == "truncate" for e in events)


def test_cro3_contact_applies_tier2_and_pressure() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(9, 11, 8))
    put_hazard(model, "cro3", "CrO3", 10, 11)
    model.pop_events()
    model.step()
    assert model.state == "running"
    assert model.hazards == []
    assert model.length == 4  # ceil(8 * 0.5) = 4 被切
    assert model.consuming_timer == pytest.approx(5.0)
    assert model.pressure == pytest.approx(15.0)
    assert model.explosions == []
    events = model.pop_events()
    assert {"kind": "truncate", "tier": 2, "removed": 4} in events
    assert {"kind": "consume_start"} in events


def test_cro3_contact_shield_blocks_tier2_but_pressure_rises() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(9, 11, 8))
    model.shield = True
    put_hazard(model, "cro3", "CrO3", 10, 11)
    model.step()
    assert model.state == "running"
    assert model.length == 8
    assert model.shield is False
    assert model.consuming_timer == 0.0
    assert model.pressure == pytest.approx(15.0)
    events = model.pop_events()
    assert {"kind": "shield_block", "tier": 2} in events


def test_non_contact_hazard_is_not_triggered_by_stepping_on_it() -> None:
    model = make_model()
    put_hazard(model, "alkali", "Na", 10, 11, timer=0.9)
    model.pop_events()
    model.step()  # 蛇头走到危险品格上：定时型危险品不因踩踏触发
    assert len(model.hazards) == 1
    assert model.state == "running"
    assert model.explosions == []
    assert model.fires == []
    assert event_kinds(model) == []


def test_explosion_fx_and_clouds_drift_and_decay() -> None:
    model = make_model()
    model.explosions = [ExplosionFx(9.0, 11.0, 2.0, 0.5, 0.5, "hf")]
    model.clouds = [GasCloud("o2", 10.0, 10.0, 4.0, 1.0, 1.0, 1.0, -0.5)]
    model.update(0.4)
    assert len(model.explosions) == 1
    ex = model.explosions[0]
    assert ex.ttl == pytest.approx(0.1)
    assert ex.total == pytest.approx(0.5)
    assert ex.source == "hf"
    assert len(model.clouds) == 1
    cloud = model.clouds[0]
    assert cloud.x == pytest.approx(10.4)
    assert cloud.y == pytest.approx(9.8)
    assert cloud.ttl == pytest.approx(0.6)
    assert cloud.vx == pytest.approx(1.0)
    model.update(0.7)
    assert model.explosions == []
    assert model.clouds == []


# ------------------------------------------------------------------ 空间位阻


def test_crowded_property() -> None:
    model = make_model()
    sys_path = [(5, 5), (4, 5), (3, 5)]

    set_snake(model, sys_path, groups={0: "OH", 1: "C6H5"})
    assert model.crowded is True

    set_snake(model, sys_path, groups={0: "OH", 1: "OH"})
    assert model.crowded is True  # 1 + 1 >= 2

    set_snake(model, sys_path, groups={0: "OH", 1: "CH3"})
    assert model.crowded is False  # 主链基团不参与位阻

    set_snake(model, sys_path, groups={0: "C6H5", 1: "OH"})
    assert model.crowded is True

    set_snake(model, [(5, 5), (4, 5), (3, 5), (2, 5)], groups={1: "OH", 3: "C6H5"})
    assert model.crowded is False  # 不相邻
    set_snake(model, [(5, 5), (4, 5), (3, 5)], groups={0: "CH3", 1: "C2H5"})
    assert model.crowded is False


def test_steric_lock_forces_straight_and_tension_consumes_tail() -> None:
    model = make_model()
    coords = horizontal_coords(10, 10, 10)
    set_snake(model, coords, groups={0: "OH", 1: "C6H5"})
    assert model.crowded is True

    model.queue_direction(*DIR_DOWN)
    model.step()
    assert model.direction == DIR_DOWN
    assert (model.head.x, model.head.y) == (10, 11)
    assert model.forced_straight == 2
    assert model.tension == 0

    model.queue_direction(*DIR_LEFT)  # 锁定中强行转向
    model.step()
    assert model.direction == DIR_LEFT
    assert (model.head.x, model.head.y) == (9, 11)
    assert model.tension == 1
    assert model.forced_straight == 2

    model.queue_direction(*DIR_DOWN)
    model.step()
    assert model.direction == DIR_DOWN
    assert model.tension == 2

    model.queue_direction(*DIR_LEFT)
    model.step()
    assert model.tension == 0
    assert model.forced_straight == 0
    assert model.length == 9  # 张力满 3 消耗 1 节
    assert "steric" in event_kinds(model)
    assert model.state == "running"

    # 张力清零后再次转向：不再累计张力，但拥挤仍在 → 重新进入直线锁定
    assert model.queue_direction(*DIR_RIGHT) is False  # 反向
    assert model.queue_direction(*DIR_LEFT) is False  # 同向
    model.queue_direction(*DIR_UP)
    model.step()
    assert model.direction == DIR_UP
    assert model.tension == 0
    assert model.forced_straight == 2


def test_steric_straight_steps_clear_tension() -> None:
    model = make_model()
    coords = horizontal_coords(10, 10, 10)
    set_snake(model, coords, groups={0: "OH", 1: "C6H5"})

    model.queue_direction(*DIR_DOWN)
    model.step()
    assert (model.head.x, model.head.y) == (10, 11)
    assert model.forced_straight == 2

    model.queue_direction(*DIR_LEFT)
    model.step()
    assert (model.head.x, model.head.y) == (9, 11)
    assert model.tension == 1
    assert model.forced_straight == 2

    model.step()  # 直行 1 格
    assert (model.head.x, model.head.y) == (8, 11)
    assert model.forced_straight == 1
    assert model.tension == 1

    model.step()  # 直行 2 格 → 锁定解除、张力清零
    assert (model.head.x, model.head.y) == (7, 11)
    assert model.forced_straight == 0
    assert model.tension == 0


def test_turns_are_free_without_steric_hindrance() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(10, 10, 8))
    assert model.crowded is False
    model.queue_direction(*DIR_DOWN)
    model.step()
    assert model.direction == DIR_DOWN
    assert model.forced_straight == 0
    model.queue_direction(*DIR_LEFT)
    model.step()
    assert model.direction == DIR_LEFT
    assert model.tension == 0
    assert model.forced_straight == 0


def test_nullifies_steric_lock_when_no_longer_crowded() -> None:
    model = make_model()
    coords = horizontal_coords(10, 10, 8)
    set_snake(model, coords, groups={0: "OH", 1: "C6H5"})
    model.forced_straight = 2
    model.tension = 1
    # 人为去除侧链基团后不再拥挤
    for seg in model.segments:
        seg.group = None
    model.step()
    assert model.forced_straight == 0
    assert model.tension == 0


# ------------------------------------------------------------------ 胜利与无尽


def test_win_by_score_then_continue_endless() -> None:
    model = make_model()
    model.score = 29
    put_food(model, "HOT", 10, 11)  # +2 分
    model.step()
    assert model.score == 31
    assert model.state == "win_pending"
    assert model.won is True
    events = model.pop_events()
    assert {"kind": "win"} in events

    model.update(1.0)  # win_pending 状态不推进模拟
    assert model.head.x == 10

    model.continue_endless()
    assert model.state == "running"
    put_food(model, "OH", 11, 11)
    model.step()
    assert model.state == "running"  # 达标提示只触发一次
    assert model.won is True
    assert "win" not in event_kinds(model)


def test_win_by_length() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(30, 11, 25))
    assert model.state == "running"
    model.step()
    assert model.length == 25
    assert model.state == "win_pending"
    assert model.won is True
    assert "win" in event_kinds(model)


def test_continue_endless_ignored_when_not_win_pending() -> None:
    model = make_model()
    model.state = "game_over"
    model.game_over_reason = "wall"
    model.continue_endless()
    assert model.state == "game_over"


# ------------------------------------------------------------------ 其他


def test_pop_events_clears_buffer() -> None:
    model = make_model()
    put_food(model, "OH", 10, 11)
    model.step()
    first = model.pop_events()
    assert first
    assert model.pop_events() == []


def test_game_over_stops_further_steps() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(35, 11, 2))
    model.step()
    assert model.state == "game_over"
    model.pop_events()
    model.step()
    model.update(1.0)
    assert model.pop_events() == []
