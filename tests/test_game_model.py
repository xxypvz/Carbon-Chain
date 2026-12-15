"""GameModel 单元测试：移动、进食、截断、消耗、温度压力、成对反应、危险品、
气体云与火焰、对手蛇（剪断/生长）、位阻，以及第三批的组合反应、中毒、
延迟引信与连锁引爆、易燃燃烧、三态相变与结晶。"""

from __future__ import annotations

import copy
import random
from typing import Any

import pytest
from src.modules.chemistry import OPPONENT_ION_ORDER, OPPONENT_IONS
from src.modules.config_store import CUSTOM_DEFAULTS, DEFAULT_SETTINGS
from src.modules.core.game_model import (
    DIR_DOWN,
    DIR_LEFT,
    DIR_RIGHT,
    DIR_UP,
    HAZARD_TYPES,
    MAX_IMPURITIES,
    DropItem,
    ExplosionFx,
    FhPair,
    FieldItem,
    FireZone,
    GameModel,
    GasCloud,
    HazardItem,
    Impurity,
    LiquidPool,
    NodeState,
    OpponentSnake,
    PendingBurst,
    SaltCrystal,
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
    # 清空难度预设：沙盒测试直接改顶层字段，不叠加预设覆盖
    settings["difficulties"] = {}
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
    assert len(model.opponents) == int(DEFAULT_SETTINGS["opponent"]["count"]) == 3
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
    assert [e["kind"] for e in events].count("opponent_spawn") == 3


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
    opponent.turn_straight = 0
    model._update_opponents(0.15)
    assert opponent.cells[0] == old_head
    model._update_opponents(0.05)  # move_acc 0.20 >= 0.19 → 走一步
    assert opponent.cells[0] != old_head
    assert len(opponent.cells) == start_len
    assert len(opponent.ions) == start_len
    assert len(set(opponent.cells)) == start_len
    head = model.head
    assert all(
        (x, y) != (head.x, head.y) for x, y in opponent.cells
    ), "对手不会走进玩家蛇所在格"

    # 生长：grow_acc 达阈值后下一次移动尾部保留一节，长度 +1
    opponent.move_acc = 0.0
    opponent.turn_straight = 0
    opponent.grow_acc = 7.0 - 0.19
    model._update_opponents(0.19)
    assert opponent.growing == 1
    opponent.move_acc = 0.0
    opponent.turn_straight = 0
    model._update_opponents(0.19)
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


def test_opponent_non_cleavage_hit_truncates_player_and_shatters() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    model = make_model(settings, rng=FixedRng(uniform_value=0.0))
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 8))
    opponent.cells = [(9, 5), (20, 15), (21, 15), (22, 15)]
    opponent.ions = ["Na", "Cl", "MnO4", "K"]
    model.pop_events()
    model.step()  # 落在对手蛇头格（非强离子）→ 我方一级截断，对手解体为掉落
    assert model.state == "running"
    assert model.length == 8 - int(8 * 0.3)
    assert model.opponents == []
    assert model.opponent_respawn_timer == pytest.approx(4.0)
    assert model.hit_cooldown == pytest.approx(1.5)
    # 碰撞格 (9,5) 不产生掉落；其余节段各留一个掉落，强离子 → 易爆掉落
    assert [(d.ion, d.x, d.y) for d in model.drops] == [
        ("Cl", 20, 15),
        ("MnO4", 21, 15),
        ("K", 22, 15),
    ]
    safe = [d for d in model.drops if d.fuse < 0]
    volatile = [d for d in model.drops if d.fuse >= 0]
    assert len(safe) == 2 and len(volatile) == 1
    assert volatile[0].ion == "MnO4"
    assert volatile[0].fuse == pytest.approx(1.8)
    assert volatile[0].total == pytest.approx(1.8)
    assert volatile[0].score == 2 and volatile[0].grow == 1
    assert all(d.score == 1 and d.grow == 1 for d in safe)
    events = model.pop_events()
    assert {"kind": "opponent_hit", "x": 9, "y": 5} in events
    assert {"kind": "truncate", "tier": 1, "removed": 2} in events
    assert {
        "kind": "shatter",
        "x": 9,
        "y": 5,
        "count": 3,
        "volatile": 1,
        "safe": 2,
    } in events
    assert not any(e["kind"] == "cleave" for e in events)

    # 冷却期内再次触发碰撞检查无效
    length_now = model.length
    model._check_opponent_collision()
    assert model.length == length_now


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
    # 护盾挡下截断，但对手蛇仍被撞散为掉落
    assert model.opponents == []
    assert [(d.ion, d.x, d.y) for d in model.drops] == [("Cl", 20, 15), ("Cl", 21, 15)]
    assert all(d.fuse < 0 for d in model.drops)
    events = model.pop_events()
    assert {"kind": "shield_block", "tier": 1} in events
    assert any(e["kind"] == "opponent_hit" for e in events)
    assert any(e["kind"] == "shatter" and e["count"] == 2 for e in events)
    assert not any(e["kind"] == "truncate" for e in events)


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
    assert model.opponents == []
    assert len(model.drops) == 2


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
    assert len(groups) == 22
    assert set(DEFAULT_SETTINGS["spawn"]["food_weights"]) == set(groups)
    for key, data in groups.items():
        assert data["attach"] in ("main", "side", "effect"), key
        assert isinstance(data["label"], str) and data["label"]
    # 延迟引信基团：过氧化物（O-O）与叠氮基（N3）
    assert groups["PEROX"]["effect"] == "peroxide"
    assert groups["AZIDO"]["effect"] == "azide"
    assert groups["PEROX"]["grow"] == 0 and groups["AZIDO"]["grow"] == 0
    assert DEFAULT_SETTINGS["spawn"]["food_weights"]["PEROX"] == 3
    assert DEFAULT_SETTINGS["spawn"]["food_weights"]["AZIDO"] == 2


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


# ------------------------------------------------------------------ 达标模式与无尽模式


def test_goal_mode_win_by_score_enters_win_pending() -> None:
    model = make_model(mode="goal")
    model.score = 29
    put_food(model, "HOT", 10, 11)  # +2 分
    model.step()
    assert model.score == 31
    assert model.state == "win_pending"
    assert model.won is True
    assert {"kind": "win"} in model.pop_events()

    model.update(1.0)  # win_pending 状态不推进模拟
    assert model.head.x == 10
    model.step()
    assert model.head.x == 10


def test_goal_mode_win_by_length() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(30, 11, 25))
    assert model.state == "running"
    model.step()
    assert model.length == 25
    assert model.state == "win_pending"
    assert model.won is True
    assert "win" in event_kinds(model)


def test_goal_mode_win_event_only_once() -> None:
    model = make_model()
    model.score = 29
    put_food(model, "HOT", 10, 11)
    model.step()
    assert model.state == "win_pending"
    assert "win" in event_kinds(model)
    model.state = "running"  # 人为恢复后再次检查不应重复触发
    model._check_win()
    assert model.state == "running"
    assert "win" not in event_kinds(model)


def test_endless_mode_reaching_goal_keeps_running_with_milestone() -> None:
    model = make_model(mode="endless")
    assert model.mode == "endless"
    model.score = 29
    put_food(model, "HOT", 10, 11)  # +2 分 → 31
    model.step()
    assert model.score == 31
    assert model.state == "running"
    assert model.won is True
    kinds = event_kinds(model)
    assert "milestone" in kinds
    assert "win" not in kinds

    # 之后继续吃、继续移动，不再重复触发里程碑
    put_food(model, "OH", 11, 11)
    model.step()
    assert model.state == "running"
    assert model.score == 32
    assert "milestone" not in event_kinds(model)

    # 无尽模式只有失败才结束
    set_snake(model, horizontal_coords(35, 11, 2))
    model.step()
    assert model.state == "game_over"
    assert model.game_over_reason == "wall"


def test_endless_mode_milestone_by_length() -> None:
    model = make_model(mode="endless")
    set_snake(model, horizontal_coords(30, 11, 25))
    model.step()
    assert model.length == 25
    assert model.state == "running"
    assert model.won is True
    kinds = event_kinds(model)
    assert "milestone" in kinds
    assert "win" not in kinds


def test_invalid_mode_falls_back_to_goal() -> None:
    model = make_model(mode="unknown")
    assert model.mode == "goal"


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


# ------------------------------------------------------------------ 难度选择器


class ConstRng(random.Random):
    """random() 恒为给定值、choice() 取首个候选的确定性随机源。"""

    def __init__(self, value: float = 0.5) -> None:
        super().__init__(0)
        self.value = value

    def random(self) -> float:
        return self.value

    def choice(self, seq: Any) -> Any:
        return seq[0]


def prepare_ai_model(level: int, rng_value: float = 0.5) -> GameModel:
    settings = bare_settings()
    settings["opponent"]["ai_level"] = level
    model = make_model(settings)
    model.rng = ConstRng(rng_value)
    set_snake(model, horizontal_coords(3, 20, 4), DIR_RIGHT)
    return model


def make_opponent() -> OpponentSnake:
    return OpponentSnake(
        cells=[(15, 10), (14, 10), (13, 10)],
        ions=["Na"] * 3,
        direction=DIR_RIGHT,
    )


def test_difficulty_normal_preset_matches_legacy_defaults() -> None:
    model = GameModel(copy.deepcopy(DEFAULT_SETTINGS), rng=random.Random(5))
    assert model.difficulty == "normal"
    assert model.current_speed == pytest.approx(6.0)
    cfg = model.cfg
    assert cfg["opponent"]["count"] == 3
    assert cfg["opponent"]["move_interval"] == pytest.approx(0.19)
    assert cfg["opponent"]["ai_level"] == 1
    assert cfg["opponent"]["turn_inertia"] == 2
    assert cfg["hazards"]["max_active"] == 2
    assert cfg["hazards"]["initial"] == 1
    assert cfg["hazards"]["spawn_interval"] == pytest.approx(7.0)
    assert cfg["hazards"]["weights"]["he"] == 5
    assert cfg["fh"]["max_pairs"] == 2
    assert cfg["fh"]["initial_pairs"] == 1
    assert cfg["fh"]["respawn_delay"] == pytest.approx(4.0)
    # normal 预设与原顶层默认数值保持一致
    preset = DEFAULT_SETTINGS["difficulties"]["normal"]
    for section, keys in {
        "gameplay": ("base_speed", "speed_step", "speed_step_every", "max_speed"),
        "hazards": ("max_active", "initial", "spawn_delay", "spawn_interval"),
        "fh": ("max_pairs", "initial_pairs", "respawn_delay"),
        "opponent": ("count", "move_interval", "turn_inertia"),
    }.items():
        for key in keys:
            assert preset[section][key] == DEFAULT_SETTINGS[section][key]
    assert preset["hazards"]["weights"] == DEFAULT_SETTINGS["hazards"]["weights"]
    assert preset["fh"]["spawn_weights"] == DEFAULT_SETTINGS["fh"]["spawn_weights"]
    assert (
        preset["opponent"]["move_interval"]
        == DEFAULT_SETTINGS["opponent"]["move_interval"]
    )


def test_difficulty_easy_preset_applies() -> None:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    model = GameModel(settings, rng=random.Random(11), difficulty="easy")
    assert model.difficulty == "easy"
    assert model.current_speed == pytest.approx(5.2)
    cfg = model.cfg
    assert cfg["opponent"]["count"] == 2
    assert cfg["opponent"]["move_interval"] == pytest.approx(0.26)
    assert cfg["opponent"]["ai_level"] == 0
    assert cfg["opponent"]["turn_inertia"] == 2
    assert cfg["hazards"]["max_active"] == 1
    assert cfg["hazards"]["initial"] == 0
    assert cfg["hazards"]["spawn_interval"] == pytest.approx(10.0)
    assert cfg["hazards"]["weights"]["ng"] == 2
    assert cfg["hazards"]["weights"]["na2o2"] == 8
    assert cfg["hazards"]["weights"]["he"] == 3
    assert cfg["fh"]["max_pairs"] == 1
    assert cfg["fh"]["initial_pairs"] == 0
    assert cfg["fh"]["respawn_delay"] == pytest.approx(6.0)
    assert cfg["fh"]["spawn_weights"]["cl2"] > cfg["fh"]["spawn_weights"]["hf"]
    # 轻松难度开局不生成危险品与成对反应，对手蛇仍有 2 条
    assert model.hazards == []
    assert model.fh_pairs == []
    assert len(model.opponents) == 2
    # 传入的 settings 未被预设改写
    assert settings["gameplay"]["base_speed"] == 6.0
    assert settings["hazards"]["max_active"] == 2
    # 每吃 6 个提速 1，上限 12
    model.eaten_count = 6
    assert model.current_speed == pytest.approx(6.2)
    model.eaten_count = 600
    assert model.current_speed == pytest.approx(12.0)


def test_difficulty_hard_preset_applies() -> None:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    model = GameModel(settings, rng=random.Random(13), difficulty="hard")
    assert model.difficulty == "hard"
    assert model.current_speed == pytest.approx(7.0)
    cfg = model.cfg
    assert cfg["opponent"]["count"] == 4
    assert cfg["opponent"]["move_interval"] == pytest.approx(0.14)
    assert cfg["opponent"]["ai_level"] == 2
    assert cfg["opponent"]["turn_inertia"] == 2
    assert cfg["hazards"]["max_active"] == 3
    assert cfg["hazards"]["initial"] == 2
    assert cfg["hazards"]["spawn_delay"] == pytest.approx(2.0)
    assert cfg["hazards"]["spawn_interval"] == pytest.approx(5.0)
    assert cfg["hazards"]["weights"]["ng"] == 8
    assert cfg["hazards"]["weights"]["mn2o7"] == 6
    assert cfg["hazards"]["weights"]["cro3"] == 6
    assert cfg["hazards"]["weights"]["he"] == 8
    assert cfg["fh"]["max_pairs"] == 2
    assert cfg["fh"]["initial_pairs"] == 2
    assert cfg["fh"]["respawn_delay"] == pytest.approx(3.0)
    assert cfg["fh"]["spawn_weights"]["hcl"] > cfg["fh"]["spawn_weights"]["cl2"]
    assert len(model.hazards) == 2
    assert len(model.fh_pairs) == 2
    assert len(model.opponents) == 4
    # 每吃 4 个提速 1，上限 15
    model.eaten_count = 4
    assert model.current_speed == pytest.approx(8.0)
    model.eaten_count = 400
    assert model.current_speed == pytest.approx(15.0)


def test_invalid_or_missing_difficulty_falls_back_to_normal() -> None:
    model = GameModel(
        copy.deepcopy(DEFAULT_SETTINGS), rng=random.Random(3), difficulty="nightmare"
    )
    assert model.difficulty == "normal"
    assert model.cfg["opponent"]["ai_level"] == 1

    # 无预设时沿用顶层数值，不报错
    bare = bare_settings()
    model = GameModel(bare, rng=FixedRng(), difficulty="hard")
    assert model.difficulty == "hard"
    assert model.current_speed == pytest.approx(6.0)
    assert model.cfg["opponent"]["ai_level"] == 0


def test_opponent_ai_legacy_level_ignores_danger() -> None:
    model = prepare_ai_model(level=0, rng_value=0.1)
    opponent = make_opponent()
    model.opponents.append(opponent)
    model.fires.append(FireZone(16.0, 10.0, 1.5, 5.0, 5.0))
    model._opponent_step(opponent)
    assert opponent.cells[0] == (16, 10)
    assert opponent.direction == DIR_RIGHT


def test_opponent_ai_normal_avoids_immediate_danger() -> None:
    # 火区在 (17,10)：直行下一格 (16,10) 危险，转向两格安全
    model = prepare_ai_model(level=1, rng_value=0.5)
    opponent = make_opponent()
    model.opponents.append(opponent)
    model.fires.append(FireZone(17.0, 10.0, 1.4, 5.0, 5.0))
    model._opponent_step(opponent)
    assert opponent.cells[0] in ((15, 9), (15, 11))
    assert opponent.direction in (DIR_UP, DIR_DOWN)

    # 标准级仍有小概率失误：随机数落在失误区间时沿用旧游走
    err_model = prepare_ai_model(level=1, rng_value=0.0)
    err_opponent = make_opponent()
    err_model.opponents.append(err_opponent)
    err_model.fires.append(FireZone(17.0, 10.0, 1.4, 5.0, 5.0))
    err_model._opponent_step(err_opponent)
    assert err_opponent.cells[0] == (16, 10)


def test_opponent_ai_normal_avoids_armed_pair_and_hazard_zones() -> None:
    # HCl 成对反应已点燃，中点 (17.2,10) 半径 2.2 → 直行下一格 (16,10) 危险
    model = prepare_ai_model(level=1, rng_value=0.5)
    opponent = make_opponent()
    model.opponents.append(opponent)
    model.fh_pairs.append(FhPair(17.2, 9.0, 17.2, 11.0, fuse=0.3, kind="hcl"))
    model._opponent_step(opponent)
    assert opponent.cells[0] in ((15, 9), (15, 11))

    # 接触型危险品 CrO₃ 在 (17,10)：直行下一格 (16,10) 与其相邻 → 回避
    model2 = prepare_ai_model(level=1, rng_value=0.5)
    opponent2 = make_opponent()
    model2.opponents.append(opponent2)
    model2.hazards.append(HazardItem("cro3", "CrO3", 17, 10, -1.0))
    model2._opponent_step(opponent2)
    assert opponent2.cells[0] in ((15, 9), (15, 11))


def test_opponent_danger_zones_cover_hazards_clouds_and_pairs() -> None:
    model = make_model()
    model.hazards.append(HazardItem("ng", "NG", 10, 10, -1.0))
    model.hazards.append(HazardItem("cro3", "CrO3", 20, 5, -1.0))
    model.hazards.append(HazardItem("na2o2", "Na2O2", 25, 15, 0.5))
    model.clouds.append(GasCloud("cl2", 12.0, 12.0, 2.0, 3.0, 3.0))
    model.clouds.append(GasCloud("o2", 28.0, 3.0, 2.0, 2.0, 2.0))
    model.fh_pairs.append(FhPair(5.0, 5.0, 5.2, 5.0, fuse=-1.0, kind="hf"))
    zones = model._opponent_danger_zones()
    assert model._cell_danger(10, 10, zones) == 1  # NG 警戒圈
    assert model._cell_danger(20, 5, zones) == 1  # CrO₃ 接触危险
    assert model._cell_danger(12, 12, zones) == 1  # 氯气云
    assert model._cell_danger(25, 15, zones) == 0  # Na₂O₂ / O₂ 云无害
    assert model._cell_danger(28, 3, zones) == 0
    assert model._cell_danger(5, 5, zones) == 0  # 未点燃的成对反应不预判
    # 挑战级按引信与靠拢速度预判：即将点燃的 HF 对进入回避区
    hard_zones = model._opponent_danger_zones(margin=0.0, horizon=1.5)
    assert model._cell_danger(5, 5, hard_zones) >= 1


def test_opponent_ai_hard_two_step_lookahead() -> None:
    # 三个火区只封锁“直行后再一步”的三个格子，直行下一格本身安全
    def scenario(level: int) -> OpponentSnake:
        model = prepare_ai_model(level=level, rng_value=0.5)
        opponent = make_opponent()
        model.opponents.append(opponent)
        for cx, cy in ((17.0, 10.0), (16.0, 9.0), (16.0, 11.0)):
            model.fires.append(FireZone(cx, cy, 0.6, 5.0, 5.0))
        model._opponent_step(opponent)
        return opponent

    # 标准级只看一步：直行下一格安全，惯性直行
    normal = scenario(1)
    assert normal.cells[0] == (16, 10)
    # 挑战级两步前瞻：发现再下一步全是火，提前在路口转向
    hard = scenario(2)
    assert hard.cells[0] in ((15, 9), (15, 11))
    assert hard.direction in (DIR_UP, DIR_DOWN)


def test_opponent_ai_hard_keeps_distance_from_player() -> None:
    model = prepare_ai_model(level=2, rng_value=0.5)
    # 玩家蛇头 (20,10) 向左，正前方一格 (19,10) 恰是对手直行下一格
    set_snake(model, [(20, 10), (21, 10), (22, 10), (23, 10)], DIR_LEFT)
    opponent = OpponentSnake(
        cells=[(18, 10), (17, 10), (16, 10)],
        ions=["Na"] * 3,
        direction=DIR_RIGHT,
    )
    model.opponents.append(opponent)
    model._opponent_step(opponent)
    assert opponent.cells[0] in ((18, 9), (18, 11))
    assert opponent.direction in (DIR_UP, DIR_DOWN)


# ------------------------------------------------------------------ 对手解体掉落


def test_safe_drop_eaten_adds_score_grow_and_emits_event() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(8, 5, 4))
    model.drops = [DropItem("Na", 9, 5, score=1, grow=1)]
    model.pop_events()
    model.step()
    assert model.length == 5
    assert model.score == 1
    assert model.eaten_count == 1
    assert model.drops == []
    events = model.pop_events()
    assert {
        "kind": "eat_drop",
        "ion": "Na",
        "score": 1,
        "x": 9,
        "y": 5,
        "mult": 1,
        "volatile": False,
    } in events


def test_eating_volatile_drop_disarms_and_applies_catalyst() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(8, 5, 4))
    model.catalyst_timer = 3.0
    model.drops = [DropItem("MnO4", 9, 5, score=2, grow=1, fuse=0.4, total=1.8)]
    model.pop_events()
    model.step()  # 吃下易爆掉落：拆除引信，不爆炸；得分吃催化 2 倍
    assert model.drops == []
    assert model.score == 4
    assert model.length == 5
    events = model.pop_events()
    assert {
        "kind": "eat_drop",
        "ion": "MnO4",
        "score": 4,
        "x": 9,
        "y": 5,
        "mult": 2,
        "volatile": True,
    } in events
    assert not any(e["kind"] == "explode" for e in events)
    # 掉落已被吃掉，引信不再推进也不会爆炸
    model._update_drops(2.0)
    assert model.drops == []
    assert model.explosions == []
    assert model.state == "running"


def test_volatile_drop_fuse_explodes_into_smoke_or_fire() -> None:
    # MnO₄⁻ 易爆掉落：引信烧完 → 小范围爆炸 + 升温 + 白烟
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, horizontal_coords(10, 5, 5))
    model.drops = [DropItem("MnO4", 7, 5, score=2, grow=1, fuse=0.3, total=1.8)]
    model.pop_events()
    model._update_drops(0.2)
    assert len(model.drops) == 1
    assert model.drops[0].fuse == pytest.approx(0.1)
    assert model.explosions == []
    model._update_drops(0.2)  # 引信烧完 → 爆炸
    assert model.drops == []
    assert model.state == "running"
    assert len(model.explosions) == 1
    ex = model.explosions[0]
    assert ex.source == "volatile"
    assert ex.radius == pytest.approx(1.3)
    events = model.pop_events()
    explode = [e for e in events if e["kind"] == "explode"][0]
    assert explode["source"] == "volatile"
    assert explode["radius"] == pytest.approx(1.3)
    assert explode["tier"] == 1
    assert {
        "kind": "gas",
        "gas": "smoke",
        "x": 7.0,
        "y": 5.0,
        "radius": 1.6,
        "ttl": 1.4,
    } in events
    assert len(model.clouds) == 1 and model.clouds[0].kind == "smoke"
    # 蛇头 (10,5) 距爆点 3 格安全；蛇身 (8,5) 距爆点 1 格被波及 → 升温 + 一级截断
    assert model.temp == pytest.approx(25.0 + 4.0)
    assert model.length == 5 - int(5 * 0.3)
    assert {"kind": "truncate", "tier": 1, "removed": 1} in events

    # Cr₂O₇²⁻ 易爆掉落：爆后留下火焰区，不留烟雾
    model2 = make_model()
    set_snake(model2, horizontal_coords(10, 15, 4))
    model2.drops = [DropItem("Cr2O7", 20, 5, score=2, grow=1, fuse=0.1, total=1.8)]
    model2.pop_events()
    model2._update_drops(0.1)
    assert model2.drops == []
    assert len(model2.fires) == 1
    fire = model2.fires[0]
    assert fire.radius == pytest.approx(1.1)
    assert fire.ttl == pytest.approx(1.4)
    events2 = model2.pop_events()
    assert any(e["kind"] == "fire" and e["source"] == "volatile" for e in events2)
    assert not any(e["kind"] == "gas" for e in events2)
    assert model2.clouds == []


def test_volatile_drop_explosion_can_end_game_on_head_hit() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(10, 5, 5))
    model.drops = [DropItem("MnO4", 10, 5, fuse=0.1, total=1.8)]
    model.pop_events()
    model._update_drops(0.2)
    assert model.state == "game_over"
    assert model.game_over_reason == "explosion"
    # 蛇头被炸后不再追加烟雾/火焰事件
    assert model.clouds == []
    assert model.fires == []
    assert event_kinds(model) == ["explode", "game_over"]


def test_shatter_drops_relocate_when_cell_occupied() -> None:
    settings = bare_settings()
    settings["opponent"]["count"] = 1
    model = make_model(settings)
    opponent = model.opponents[0]
    set_snake(model, horizontal_coords(8, 5, 8))
    opponent.cells = [(9, 5), (20, 15), (21, 15)]
    opponent.ions = ["Na", "Cl", "K"]
    put_food(model, "CH3", 20, 15)  # 占用首节位置
    model.pop_events()
    model.step()
    assert model.opponents == []
    assert sorted((d.ion, d.x, d.y) for d in model.drops) == [
        ("Cl", 20, 14),  # (20,15) 被食物占用 → 就近移到相邻空格
        ("K", 21, 15),
    ]
    assert (20, 14) in model._occupied_cells()
    assert (21, 15) in model._occupied_cells()
    assert any(e["kind"] == "shatter" and e["count"] == 2 for e in model.pop_events())


def test_opponent_danger_zones_include_volatile_drops_and_impurities() -> None:
    model = make_model()
    model.drops.append(DropItem("Na", 15, 10))  # 安全掉落不构成危险
    model.drops.append(DropItem("MnO4", 25, 10, fuse=1.2, total=1.8))
    model.impurities.append(Impurity(5.0, 5.0, 0.95, 6.0, 6.0))
    zones = model._opponent_danger_zones()
    assert model._cell_danger(15, 10, zones) == 0
    assert model._cell_danger(25, 10, zones) == 1
    assert model._cell_danger(5, 5, zones) == 1
    # horizon 预判：引信超过 horizon 的易爆掉落暂不回避
    short = model._opponent_danger_zones(margin=0.0, horizon=0.5)
    assert model._cell_danger(25, 10, short) == 0
    far = model._opponent_danger_zones(margin=0.0, horizon=1.5)
    assert model._cell_danger(25, 10, far) == 1


def test_opponent_ai_normal_avoids_volatile_drop_but_not_safe_drop() -> None:
    # 易爆掉落正前方：标准级 AI 绕开
    model = prepare_ai_model(level=1, rng_value=0.5)
    opponent = make_opponent()
    model.opponents.append(opponent)
    model.drops.append(DropItem("MnO4", 17, 10, fuse=1.0, total=1.8))
    model._opponent_step(opponent)
    assert opponent.cells[0] in ((15, 9), (15, 11))
    assert opponent.direction in (DIR_UP, DIR_DOWN)

    # 安全掉落不构成危险：照常直行
    model2 = prepare_ai_model(level=1, rng_value=0.5)
    opponent2 = make_opponent()
    model2.opponents.append(opponent2)
    model2.drops.append(DropItem("Na", 17, 10))
    model2._opponent_step(opponent2)
    assert opponent2.cells[0] == (16, 10)
    assert opponent2.direction == DIR_RIGHT


# ------------------------------------------------------------------ 转向惯性


class AlwaysTurnRng(random.Random):
    """legacy 选择必转向：random 落在转向区间，choice 总取第二个候选。"""

    def __init__(self) -> None:
        super().__init__(0)

    def random(self) -> float:
        return 0.99

    def choice(self, seq: Any) -> Any:
        return seq[1]


def test_opponent_turn_inertia_forces_straight_steps() -> None:
    model = prepare_ai_model(level=0)
    model.rng = AlwaysTurnRng()
    opponent = make_opponent()
    model.opponents.append(opponent)
    # 第一步自由转向：RIGHT → DOWN，并累计 2 步必须直行
    model._opponent_step(opponent)
    assert opponent.direction == DIR_DOWN
    assert opponent.cells[0] == (15, 11)
    assert opponent.turn_straight == 2
    # 之后两步即使随机源想转向也只能直行
    model._opponent_step(opponent)
    assert opponent.direction == DIR_DOWN and opponent.cells[0] == (15, 12)
    assert opponent.turn_straight == 1
    model._opponent_step(opponent)
    assert opponent.direction == DIR_DOWN and opponent.cells[0] == (15, 13)
    assert opponent.turn_straight == 0
    # 惯性耗尽后恢复自由：再次转弯 LEFT，重新累计惯性
    model._opponent_step(opponent)
    assert opponent.direction == DIR_LEFT and opponent.cells[0] == (14, 13)
    assert opponent.turn_straight == 2


def test_opponent_turn_inertia_emergency_turn_when_straight_blocked() -> None:
    model = prepare_ai_model(level=0)
    model.rng = AlwaysTurnRng()
    opponent = OpponentSnake(
        cells=[(35, 10), (34, 10), (33, 10)],
        ions=["Na"] * 3,
        direction=DIR_RIGHT,
        turn_straight=2,
    )
    model.opponents.append(opponent)
    model._opponent_step(opponent)
    # 直行会撞墙：允许紧急转向，转向后重新累计惯性
    assert opponent.cells[0] == (35, 9)
    assert opponent.direction == DIR_UP
    assert opponent.turn_straight == 2


def test_opponent_turn_inertia_zero_allows_turning_every_step() -> None:
    model = prepare_ai_model(level=0)
    model.cfg["opponent"]["turn_inertia"] = 0
    model.rng = AlwaysTurnRng()
    opponent = make_opponent()
    model.opponents.append(opponent)
    model._opponent_step(opponent)
    assert opponent.direction == DIR_DOWN and opponent.cells[0] == (15, 11)
    assert opponent.turn_straight == 0
    model._opponent_step(opponent)  # 无惯性：立刻再次转弯
    assert opponent.direction == DIR_LEFT
    assert opponent.cells[0] == (14, 11)
    assert opponent.turn_straight == 0


# ------------------------------------------------------------------ 高能结合与杂质


def test_he_hazard_explodes_with_smoke_without_catalyst() -> None:
    model = make_model()
    set_snake(model, [(3, 20), (2, 20), (1, 20), (0, 20)])
    put_hazard(model, "he", "HE", 20, 5, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.hazards == []
    assert model.state == "running"
    assert len(model.explosions) == 1
    ex = model.explosions[0]
    assert ex.source == "he"
    assert ex.radius == pytest.approx(2.0)
    assert len(model.clouds) == 1
    smoke = model.clouds[0]
    assert smoke.kind == "smoke"
    assert smoke.radius == pytest.approx(1.8)
    assert smoke.ttl == pytest.approx(1.5)
    events = model.pop_events()
    explode = [e for e in events if e["kind"] == "explode"][0]
    assert explode["source"] == "he"
    assert explode["radius"] == pytest.approx(2.0)
    assert explode["tier"] == 1
    assert {
        "kind": "gas",
        "gas": "smoke",
        "x": 20.0,
        "y": 5.0,
        "radius": 1.8,
        "ttl": 1.5,
    } in events
    assert not any(e["kind"] == "impurity" for e in events)
    assert model.impurities == []
    assert model.temp == pytest.approx(25.0)


def test_he_hazard_body_in_blast_adds_temp_and_tier1_truncate() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.0))
    set_snake(model, [(17, 6), (18, 6), (19, 6), (20, 6), (21, 6), (22, 6)])
    put_hazard(model, "he", "HE", 20, 5, timer=0.05)
    model.pop_events()
    model._update_hazards(0.1)
    assert model.state == "running"
    assert model.hazards == []
    # 蛇头 (17,6) 距爆心 ≈3.16 > 2.0 安全；蛇身 (19,6) 距爆心 ≈1.41 在爆区内
    assert model.temp == pytest.approx(25.0 + 10.0)
    assert model.length == 6 - int(6 * 0.3)
    events = model.pop_events()
    assert {"kind": "truncate", "tier": 1, "removed": 1} in events
    assert any(e["kind"] == "explode" and e["source"] == "he" for e in events)


def test_he_hazard_with_catalyst_spawns_impurities() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.5))
    set_snake(model, [(3, 20), (2, 20), (1, 20), (0, 20)])
    put_hazard(model, "he", "HE", 20, 5, timer=0.05)
    model.catalyst_timer = 3.0
    model.pop_events()
    model._update_hazards(0.1)
    assert model.hazards == []
    assert len(model.impurities) == 3
    # uniform 取中点：角度 π、距离 1.5 → 杂质落在爆点左侧 1.5 格
    for imp in model.impurities:
        assert imp.x == pytest.approx(18.5)
        assert imp.y == pytest.approx(5.0)
        assert imp.radius == pytest.approx(0.95)
        assert imp.ttl == pytest.approx(6.0)
        assert imp.total == pytest.approx(6.0)
    events = model.pop_events()
    assert {"kind": "impurity", "x": 20.0, "y": 5.0, "count": 3} in events
    assert len(model.clouds) == 1 and model.clouds[0].kind == "smoke"
    # 玩家不在杂质内，催化不受影响
    assert model.catalyst_timer == pytest.approx(3.0)


def test_he_hazard_head_hit_ends_game_without_side_effects() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.5))
    set_snake(model, horizontal_coords(9, 11, 4))
    put_hazard(model, "he", "HE", 10, 11, timer=0.05)
    model.catalyst_timer = 3.0
    model.pop_events()
    model._update_hazards(0.1)
    assert model.state == "game_over"
    assert model.game_over_reason == "explosion"
    assert model.clouds == []
    assert model.impurities == []
    events = model.pop_events()
    assert any(e["kind"] == "explode" and e["source"] == "he" for e in events)
    assert not any(e["kind"] == "gas" for e in events)
    assert not any(e["kind"] == "impurity" for e in events)


def test_impurity_slows_player_and_blocks_catalyst() -> None:
    model = make_model()
    set_snake(model, horizontal_coords(9, 11, 4))
    model.impurities = [Impurity(9.0, 11.0, 0.95, 6.0, 6.0)]
    model.pop_events()
    assert model.in_impurity is True
    assert model.current_speed == pytest.approx(6.0 * 0.7)
    model._update_impurities(0.1)
    assert model.impurities[0].ttl == pytest.approx(5.9)
    assert event_kinds(model) == ["impurity_slow"]
    assert model._was_in_impurity is True

    # 催化中被杂质覆盖 → 催化立即终止，并广播一次
    model.catalyst_timer = 4.0
    assert model.current_speed == pytest.approx(6.0 * 1.25 * 0.7)
    model.pop_events()
    model._update_impurities(0.1)
    assert model.catalyst_timer == 0.0
    assert event_kinds(model) == ["catalyst_blocked"]
    model._update_impurities(0.1)  # 仍在杂质内：不重复广播
    assert event_kinds(model) == []

    # 离开杂质范围后恢复速度；再次进入重新广播减速
    set_snake(model, horizontal_coords(20, 3, 4))
    assert model.in_impurity is False
    assert model.current_speed == pytest.approx(6.0)
    model._update_impurities(0.1)
    assert model._was_in_impurity is False
    assert event_kinds(model) == []
    set_snake(model, horizontal_coords(9, 11, 4))
    model._update_impurities(0.1)
    assert event_kinds(model) == ["impurity_slow"]

    # 杂质寿命耗尽后消失
    model.impurities[0].ttl = 0.05
    model._update_impurities(0.1)
    assert model.impurities == []
    assert model.in_impurity is False


def test_spawn_impurities_caps_at_max_and_drops_oldest() -> None:
    model = make_model(rng=FixedRng(uniform_value=0.5))
    model.impurities = [
        Impurity(1.0 + i, 1.0, 0.95, 5.0, 5.0) for i in range(MAX_IMPURITIES)
    ]
    created = model._spawn_impurities(10.0, 5.0, 3, 6.0)
    assert created == 3
    assert len(model.impurities) == MAX_IMPURITIES
    assert model.impurities[0].x == pytest.approx(4.0)  # 最早的 3 个被挤掉
    assert all(imp.x == pytest.approx(8.5) for imp in model.impurities[-3:])
    assert all(imp.ttl == pytest.approx(6.0) for imp in model.impurities[-3:])


def test_spawn_hazard_he_uses_warning_timer() -> None:
    class HeRng(random.Random):
        def __init__(self) -> None:
            super().__init__(0)

        def choices(self, population: Any, weights: Any = None, *, k: int = 1) -> list:
            return ["he"]

        def choice(self, seq: Any) -> Any:
            return seq[0]

    model = make_model()
    model.rng = HeRng()
    assert model._spawn_hazard() is True
    assert len(model.hazards) == 1
    hazard = model.hazards[0]
    assert hazard.kind == "he"
    assert hazard.type_id == "HE"
    assert hazard.timer == pytest.approx(1.2)


# ------------------------------------------------------------------ 自定义难度


def test_difficulty_custom_overrides_applied() -> None:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    custom = {
        "player_speed": 8.0,
        "opponent_interval": 0.12,
        "opponent_count": 4,
        "opponent_inertia": 1,
        "opponent_ai": 2,
        "blast_scale": 1.5,
        "hazard_max": 3,
        "hazard_initial": 2,
        "pair_max": 3,
        "pair_initial": 2,
        "food_target": 10,
        "strong_target": 5,
    }
    model = GameModel(
        settings, rng=random.Random(17), difficulty="custom", custom=custom
    )
    assert model.difficulty == "custom"
    assert model.custom == custom
    cfg = model.cfg
    assert model.current_speed == pytest.approx(8.0)
    assert cfg["gameplay"]["max_speed"] >= 8.0
    assert cfg["gameplay"]["blast_scale"] == pytest.approx(1.5)
    assert model.blast_scale == pytest.approx(1.5)
    assert cfg["opponent"]["count"] == 4
    assert cfg["opponent"]["move_interval"] == pytest.approx(0.12)
    assert cfg["opponent"]["turn_inertia"] == 1
    assert cfg["opponent"]["ai_level"] == 2
    # 未自定义的项沿用标准预设（每 5 个提速 1）
    assert cfg["gameplay"]["speed_step_every"] == 5
    assert cfg["hazards"]["max_active"] == 3
    assert cfg["hazards"]["initial"] == 2
    assert cfg["fh"]["max_pairs"] == 3
    assert cfg["fh"]["initial_pairs"] == 2
    assert len(model.foods) == 10
    assert len(model.strongs) == 5
    assert len(model.fh_pairs) == 2
    assert len(model.hazards) == 2
    assert len(model.opponents) == 4
    # 传入的 settings 未被改写
    assert settings["gameplay"]["base_speed"] == 6.0
    assert settings["opponent"]["count"] == 3
    assert settings["hazards"]["max_active"] == 2
    assert settings["spawn"]["food_target"] == 8


def test_difficulty_custom_defaults_and_clamping() -> None:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    model = GameModel(settings, rng=random.Random(19), difficulty="custom")
    assert model.difficulty == "custom"
    assert model.custom == CUSTOM_DEFAULTS
    cfg = model.cfg
    assert model.current_speed == pytest.approx(6.0)
    assert cfg["opponent"]["count"] == 3
    assert cfg["opponent"]["move_interval"] == pytest.approx(0.19)
    assert cfg["opponent"]["ai_level"] == 1
    assert cfg["opponent"]["turn_inertia"] == 2
    assert model.blast_scale == pytest.approx(1.0)
    assert len(model.opponents) == 3
    assert len(model.hazards) == 1
    assert len(model.fh_pairs) == 1

    # 越界输入被收敛：hazard_initial 不超过 hazard_max，对手数量封顶 6
    model2 = GameModel(
        settings,
        rng=random.Random(21),
        difficulty="custom",
        custom={"hazard_max": 1, "hazard_initial": 5, "opponent_count": 99},
    )
    assert model2.custom["hazard_initial"] == 1
    assert model2.custom["opponent_count"] == 6
    assert model2.cfg["hazards"]["max_active"] == 1
    assert len(model2.hazards) == 1
    assert len(model2.opponents) == 6

    # 非自定义难度忽略传入的 custom
    easy = GameModel(
        settings,
        rng=random.Random(23),
        difficulty="easy",
        custom={"player_speed": 12.0},
    )
    assert easy.custom is None
    assert easy.current_speed == pytest.approx(5.2)


def test_custom_blast_scale_scales_explosions_fire_and_zones() -> None:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    model = GameModel(
        settings,
        rng=FixedRng(uniform_value=0.5),
        difficulty="custom",
        custom={"blast_scale": 0.5},
    )
    model.foods.clear()
    model.strongs.clear()
    model.hazards.clear()
    model.fh_pairs.clear()
    model.opponents.clear()
    set_snake(model, [(3, 20), (2, 20), (1, 20), (0, 20)])
    model.pop_events()

    model._blast(20.0, 5.0, 2.0, source="test")
    assert model.explosions[-1].radius == pytest.approx(1.0)
    explode = [e for e in model.pop_events() if e["kind"] == "explode"][-1]
    assert explode["radius"] == pytest.approx(1.0)

    model._add_fire(20.0, 5.0, 1.8, 2.0, "alkali")
    assert model.fires[-1].radius == pytest.approx(0.9)
    fire = [e for e in model.pop_events() if e["kind"] == "fire"][-1]
    assert fire["radius"] == pytest.approx(0.9)

    put_hazard(model, "mg", "Mg", 25, 5, timer=0.05)
    model._update_hazards(0.1)
    flash = [e for e in model.pop_events() if e["kind"] == "flash"][0]
    assert flash["radius"] == pytest.approx(0.75)

    model._trigger_contact_hazard(HazardItem("mn2o7", "Mn2O7", 28, 5, -1.0))
    mn = [e for e in model.pop_events() if e["kind"] == "explode"][-1]
    assert mn["source"] == "mn2o7"
    assert mn["radius"] == pytest.approx(0.9)

    # 危险区预判半径同样缩放：NG 1.2、HE 1.0、易爆掉落 0.65；杂质不缩放 0.95
    model.hazards.append(HazardItem("ng", "NG", 30, 15, -1.0))
    model.hazards.append(HazardItem("he", "HE", 10, 15, 1.0))
    model.drops.append(DropItem("MnO4", 30, 3, fuse=1.0, total=1.8))
    model.impurities.append(Impurity(5.0, 3.0, 0.95, 6.0, 6.0))
    zones = model._opponent_danger_zones()
    assert model._cell_danger(31.0, 15.0, zones) == 1
    assert model._cell_danger(31.5, 15.0, zones) == 0
    assert model._cell_danger(10.0, 15.9, zones) == 1
    assert model._cell_danger(10.0, 16.2, zones) == 0
    assert model._cell_danger(30.0, 3.0, zones) == 1
    assert model._cell_danger(30.0, 3.8, zones) == 0
    assert model._cell_danger(5.0, 3.9, zones) == 1
    assert model._cell_danger(5.0, 4.1, zones) == 0


# ------------------------------------------------------------------ 组合反应（双触发）


def test_combo_kcl_window_trigger_shield_and_conc() -> None:
    model = make_model()
    model.drops.append(DropItem("K", 10, 11))
    model.drops.append(DropItem("Cl", 11, 11))
    model.pop_events()
    model.step()
    assert model.shield is False
    assert model.conc == pytest.approx(5.0)
    model.step()
    events = model.pop_events()
    combos = [e for e in events if e["kind"] == "combo"]
    assert combos == [
        {"kind": "combo", "id": "kcl", "x": 11, "y": 11, "score": 5, "via": "window"}
    ]
    assert model.shield is True
    assert {"kind": "shield"} in events
    # K / Cl 掉落各 +5 浓度，KCl 反应再 +20
    assert model.conc == pytest.approx(30.0)
    assert model.score == 1 + 1 + 5
    assert list(model.recent_eaten) == []


def test_combo_kcl_with_existing_shield_grants_bonus() -> None:
    model = make_model()
    model.shield = True
    model.drops.append(DropItem("K", 10, 11))
    model.drops.append(DropItem("Cl", 11, 11))
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "kcl"
    assert combo["score"] == 5 + 3
    assert model.score == 1 + 1 + 8
    assert model.shield is True
    assert all(e["kind"] != "shield" for e in events)


def test_combo_nacl_window_trigger() -> None:
    model = make_model()
    model.drops.append(DropItem("Na", 10, 11))
    model.drops.append(DropItem("Cl", 11, 11))
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "nacl"
    assert combo["score"] == 3
    assert combo["via"] == "window"
    assert model.shield is True
    assert model.conc == pytest.approx(5.0 + 5.0 + 12.0)
    assert model.score == 1 + 1 + 3


@pytest.mark.parametrize(
    ("acid", "acid_score", "acid_pressure"),
    [("COOH", 2, -8.0), ("SO3H", 3, -12.0), ("PO3H2", 2, -8.0)],
)
def test_combo_neutralize_temp_pressure_conc(
    acid: str, acid_score: int, acid_pressure: float
) -> None:
    model = make_model()
    model.temp = 25.0
    model.pressure = 50.0
    put_food(model, acid, 10, 11)
    put_food(model, "NH2", 11, 11)
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "neutralize"
    assert combo["score"] == 2
    assert combo["via"] == "window"
    # 酸/胺各自的减压叠加中和反应的 −10；升温 +4；浓度 +10
    assert model.pressure == pytest.approx(50.0 + acid_pressure - 8.0 - 10.0)
    assert model.temp == pytest.approx(25.0 + 4.0)
    assert model.conc == pytest.approx(10.0)
    assert model.score == acid_score + 1 + 2
    assert all(e["kind"] != "boil" for e in events)


def test_combo_neutralize_boils_when_hot() -> None:
    model = make_model(initial_length=3)
    model.temp = 62.0
    put_food(model, "COOH", 10, 11)
    put_food(model, "NH2", 11, 11)
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    boils = [e for e in events if e["kind"] == "boil"]
    assert boils == [{"kind": "boil", "x": 11, "y": 11, "amount": 1}]
    assert model.temp == pytest.approx(62.0 + 4.0 + 6.0)
    # 暴沸掉 1 节但保留增长，且不会直接判负
    assert model.length == 3 + 2 - 1
    assert model.state == "running"


def test_combo_methanol_raises_toxicity_and_crosses_mild() -> None:
    model = make_model()
    model.toxicity = 30.0
    put_food(model, "CH3", 10, 11)
    put_food(model, "OH", 11, 11)
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "methanol"
    assert combo["score"] == 3
    assert model.toxicity == pytest.approx(50.0)
    assert model.toxicity_level == 1
    assert [e for e in events if e["kind"] == "poison"] == [
        {"kind": "poison", "level": 1, "x": 11, "y": 11}
    ]


def test_combo_ethanol_flammable_speed_boost() -> None:
    model = make_model()
    base_speed = model.current_speed
    put_food(model, "C2H5", 10, 11)
    put_food(model, "OH", 11, 11)
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "ethanol"
    assert combo["score"] == 3
    assert model.flammable_timer == pytest.approx(6.0)
    assert model.current_speed == pytest.approx(base_speed * 1.1)


def test_combo_nitrobenzene_toxicity_and_temp() -> None:
    model = make_model()
    put_food(model, "C6H5", 10, 11)
    put_food(model, "NO2", 11, 11)
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "nitrobenzene"
    assert combo["score"] == 4
    # C6H5 自带毒性 +10、NO2 自带毒性 +8 与升温 +4，硝基苯再 +25 毒性
    assert model.toxicity == pytest.approx(10.0 + 8.0 + 25.0)
    assert model.toxicity_level == 1
    assert model.temp == pytest.approx(25.0 + 4.0)


@pytest.mark.parametrize(
    ("reductant", "food_score", "expected_toxicity"),
    [("CHO", 1, 15.0), ("C2H3", 2, 15.0), ("SH", 1, 25.0)],
)
def test_combo_redox_with_permanganate_drop(
    reductant: str, food_score: int, expected_toxicity: float
) -> None:
    model = make_model()
    model.toxicity = 25.0
    put_food(model, reductant, 10, 11)
    model.drops.append(DropItem("MnO4", 11, 11, 1, 1, 1.8, 1.8))
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "redox"
    assert combo["score"] == 4
    assert {"kind": "redox", "x": 11, "y": 11} in events
    # 还原解毒 −10（SH 自身另带 +10 毒性）
    assert model.toxicity == pytest.approx(expected_toxicity)
    # 被吃掉的 MnO4 不爆炸
    assert model.explosions == []
    assert model.score == food_score + 1 + 4


def test_combo_window_expired_no_reaction() -> None:
    model = make_model()
    model.drops.append(DropItem("K", 10, 11))
    model.drops.append(DropItem("Cl", 12, 11))
    model.pop_events()
    model.step()
    model.step()  # 空走一步，带 K 标签的尾节被弹出，链尾不再相邻
    model.time += 4.01
    model.step()
    events = model.pop_events()
    assert all(e["kind"] != "combo" for e in events)
    assert model.shield is False
    # 过期搭档被清理，只记录本次吃下的 Cl
    assert [token for token, _ in model.recent_eaten] == ["Cl"]


def test_combo_window_boundary_still_matches() -> None:
    model = make_model()
    model.drops.append(DropItem("K", 10, 11))
    model.drops.append(DropItem("Cl", 11, 11))
    model.pop_events()
    model.step()
    model.time += 4.0
    model.step()
    events = model.pop_events()
    assert [e["kind"] for e in events].count("combo") == 1


def test_combo_consecutive_bites_fire_once_and_chain_trigger_reachable() -> None:
    model = make_model()
    put_food(model, "OH", 10, 11)
    put_food(model, "CH3", 11, 11)
    put_food(model, "OH", 12, 11)
    model.pop_events()
    # 第一口 OH 只记录
    model.step()
    assert all(e["kind"] != "combo" for e in model.pop_events())
    # 第二口 CH3：时间窗与链尾相邻同时满足，只触发一次（时间窗优先）
    model.step()
    events = model.pop_events()
    combos = [e for e in events if e["kind"] == "combo"]
    assert len(combos) == 1
    assert combos[0]["id"] == "methanol"
    assert combos[0]["via"] == "window"
    assert model.toxicity == pytest.approx(20.0)
    assert list(model.recent_eaten) == []
    # 第三口 OH：时间窗无搭档，但上一节链尾 CH3 与新尾节 OH 相邻 → 链尾相邻触发
    model.step()
    events = model.pop_events()
    combos = [e for e in events if e["kind"] == "combo"]
    assert len(combos) == 1
    assert combos[0]["id"] == "methanol"
    assert combos[0]["via"] == "chain"
    assert combos[0]["x"] == 12 and combos[0]["y"] == 11
    assert model.toxicity == pytest.approx(40.0)
    assert model.toxicity_level == 1


def test_combo_tail_adjacency_reads_last_two_segments() -> None:
    model = make_model()
    set_snake(
        model,
        [(5, 10), (4, 10), (3, 10), (2, 10), (1, 10)],
        groups={3: "CH3", 4: "OH"},
    )
    put_food(model, "OH", 6, 10)
    model.pop_events()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "methanol"
    assert combo["via"] == "chain"
    assert combo["x"] == 6 and combo["y"] == 10


def test_combo_score_doubled_under_catalyst() -> None:
    model = make_model()
    model.catalyst_timer = 3.0
    model.drops.append(DropItem("Na", 10, 11))
    model.drops.append(DropItem("Cl", 11, 11))
    model.pop_events()
    model.step()
    model.step()
    events = model.pop_events()
    combo = next(e for e in events if e["kind"] == "combo")
    assert combo["id"] == "nacl"
    assert combo["score"] == 6


# ------------------------------------------------------------------ 中毒系统


def test_toxicity_initial_decay_and_group_deltas() -> None:
    model = make_model()
    assert model.toxicity == 0.0
    assert model.toxicity_level == 0
    # 自然衰减 1.0/s
    model.toxicity = 10.0
    model.update(1.0)
    assert model.toxicity == pytest.approx(9.0)
    # 基团毒性增量：CN +12、SH +10、NO2 +8、C6H5 +10
    for type_id, delta in (("CN", 12.0), ("SH", 10.0), ("NO2", 8.0), ("C6H5", 10.0)):
        m = make_model()
        put_food(m, type_id, 10, 11)
        m.step()
        assert m.toxicity == pytest.approx(delta), type_id
        assert m.toxicity_level == 0, type_id


def test_toxicity_mild_slow_and_level_crossing_event() -> None:
    model = make_model()
    model.toxicity = 35.0
    put_food(model, "CN", 10, 11)
    model.pop_events()
    model.step()
    events = model.pop_events()
    assert model.toxicity == pytest.approx(47.0)
    assert model.toxicity_level == 1
    poison = [e for e in events if e["kind"] == "poison"]
    assert poison == [{"kind": "poison", "level": 1, "x": 10, "y": 11}]
    # 轻度中毒：减速 ×0.85
    assert model.current_speed == pytest.approx(6.0 * 0.85)
    # 同一档位内继续上升不重复播报
    put_food(model, "CN", 11, 11)
    model.step()
    events = model.pop_events()
    assert model.toxicity == pytest.approx(59.0)
    assert [e for e in events if e["kind"] == "poison"] == []
    assert model.toxicity_level == 1


def test_toxicity_severe_crossing_and_tail_loss_tick() -> None:
    model = make_model()
    model.toxicity = 60.0
    put_food(model, "CN", 10, 11)
    model.pop_events()
    model.step()
    events = model.pop_events()
    assert model.toxicity == pytest.approx(72.0)
    assert model.toxicity_level == 2
    assert [e for e in events if e["kind"] == "poison"] == [
        {"kind": "poison", "level": 2, "x": 10, "y": 11}
    ]
    # 重度中毒每 2.0 秒掉 1 节尾
    length_before = model.length
    model.poison_tick = 0.0
    for _ in range(4):
        model._update_toxicity(0.5)
    assert model.length == length_before - 1
    assert any(
        e == {"kind": "poison_tick", "amount": 1, "x": 10, "y": 11}
        for e in model.pop_events()
    )
    assert model.state == "running"
    # 脱离重度区间后节拍清零
    model.toxicity = 60.0
    model.poison_tick = 1.5
    model._update_toxicity(0.1)
    assert model.poison_tick == 0.0


def test_toxicity_reaches_max_is_game_over_poison() -> None:
    model = make_model()
    model.toxicity = 90.0
    put_food(model, "CN", 10, 11)
    model.pop_events()
    model.step()
    assert model.toxicity == pytest.approx(100.0)
    assert model.state == "game_over"
    assert model.game_over_reason == "poison"
    events = model.pop_events()
    assert {"kind": "game_over", "reason": "poison"} in events


def test_toxicity_relief_by_buffer_and_node() -> None:
    # 缓冲剂 Buf：解毒 −30，同时给盾、不增长
    model = make_model()
    model.toxicity = 50.0
    put_food(model, "BUFFER", 10, 11)
    model.pop_events()
    model.step()
    assert model.toxicity == pytest.approx(20.0)
    assert model.shield is True
    assert model.length == 4
    assert model.toxicity_level == 0
    # 降温节点：毒性清零并拆除随身引信
    model2 = make_model()
    model2.toxicity = 45.0
    model2.fuse_kind = "peroxide"
    model2.fuse_timer = 1.5
    model2.fuse_total = 3.0
    model2.node = NodeState(10, 11)
    model2.node_cooldown = 10.0
    model2.pop_events()
    model2.step()
    events = model2.pop_events()
    assert model2.toxicity == 0.0
    assert model2.poison_tick == 0.0
    assert model2.fuse_kind is None
    assert {"kind": "node"} in events
    assert {"kind": "fuse_disarm", "reason": "node", "x": 10, "y": 11} in events


@pytest.mark.parametrize("gas", ["cl2", "so2", "h2s", "co", "br2"])
def test_toxic_gas_clouds_accumulate_toxicity(gas: str) -> None:
    model = make_model()
    model.clouds.append(
        GasCloud(gas, float(model.head.x), float(model.head.y), 2.2, 3.2, 3.2)
    )
    model._update_toxicity(0.1)
    assert model.toxicity == pytest.approx(0.8)


def test_br2_pool_exposure_adds_toxicity() -> None:
    model = make_model()
    model.pools.append(
        LiquidPool(float(model.head.x), float(model.head.y), 1.8, 5.0, 8.0, 1.8)
    )
    model._update_toxicity(0.5)
    assert model.toxicity == pytest.approx(4.0)


# ------------------------------------------------------------------ 延迟引信与连锁引爆


def test_peroxide_and_azide_start_fuse_events() -> None:
    model = make_model()
    put_food(model, "PEROX", 10, 11)
    model.pop_events()
    model.step()
    events = model.pop_events()
    eat = next(e for e in events if e["kind"] == "eat")
    assert eat["group"] == "PEROX" and eat["score"] == 2
    assert model.fuse_kind == "peroxide"
    assert model.fuse_timer == pytest.approx(3.0)
    assert model.fuse_total == pytest.approx(3.0)
    assert model.length == 4  # grow 0
    assert {
        "kind": "fuse_start",
        "fuse": "peroxide",
        "seconds": 3.0,
        "x": 10,
        "y": 11,
    } in events
    # 再吃 AZIDO：替换为更短的叠氮引信
    put_food(model, "AZIDO", 11, 11)
    model.step()
    events = model.pop_events()
    assert model.fuse_kind == "azide"
    assert model.fuse_timer == pytest.approx(2.2)
    assert model.fuse_total == pytest.approx(2.2)
    assert {
        "kind": "fuse_start",
        "fuse": "azide",
        "seconds": 2.2,
        "x": 11,
        "y": 11,
    } in events
    assert model.score == 2 + 4


def test_fuse_timer_ticks_down_with_update() -> None:
    model = make_model()
    put_food(model, "PEROX", 10, 11)
    model.step()
    model.update(0.2)
    assert model.fuse_kind == "peroxide"
    assert model.fuse_timer == pytest.approx(3.0 - 0.2)


def test_fuse_disarmed_by_buffer_and_node() -> None:
    model = make_model()
    put_food(model, "PEROX", 10, 11)
    put_food(model, "BUFFER", 11, 11)
    model.pop_events()
    model.step()
    assert model.fuse_kind == "peroxide"
    model.step()
    events = model.pop_events()
    assert model.fuse_kind is None
    assert model.fuse_timer == 0.0 and model.fuse_total == 0.0
    assert model.shield is True
    assert {"kind": "fuse_disarm", "reason": "buffer", "x": 11, "y": 11} in events
    # 节点拆除
    model2 = make_model()
    put_food(model2, "AZIDO", 10, 11)
    model2.node = NodeState(11, 11)
    model2.node_cooldown = 10.0
    model2.pop_events()
    model2.step()
    model2.step()
    events = model2.pop_events()
    assert model2.fuse_kind is None
    assert {"kind": "fuse_disarm", "reason": "node", "x": 11, "y": 11} in events


def test_peroxide_fuse_detonation_tier1_temp_smoke_and_opponent_shatter() -> None:
    model = make_model()
    put_food(model, "PEROX", 10, 11)
    model.opponents.append(
        OpponentSnake(
            cells=[(12, 11), (12, 12), (13, 12), (13, 13)],
            ions=["Na", "Cl", "K", "Cl"],
            direction=DIR_RIGHT,
        )
    )
    model.pop_events()
    model.step()
    assert (model.head.x, model.head.y) == (10, 11)
    model.fuse_timer = 0.05
    temp_before = model.temp
    model._update_fuse(0.1)
    events = model.pop_events()
    assert model.fuse_kind is None
    assert model.state == "running"
    assert model.length == 3  # 一级截断切掉 1 节（4 节的 30%~50%）
    explode = next(e for e in events if e["kind"] == "explode")
    assert explode == {
        "kind": "explode",
        "x": 10.0,
        "y": 11.0,
        "radius": 2.0,
        "source": "peroxide",
        "tier": 1,
    }
    assert model.temp == pytest.approx(temp_before + 4.0)
    assert model.explosions[-1].source == "peroxide"
    assert model.explosions[-1].radius == pytest.approx(2.0)
    # 白烟
    smoke = model.clouds[-1]
    assert smoke.kind == "smoke"
    assert smoke.radius == pytest.approx(1.6)
    assert smoke.ttl == pytest.approx(1.4)
    # 半径内对手蛇解体为掉落（都是安全离子，不会再连锁）
    assert model.opponents == []
    assert len(model.drops) == 4
    assert model.pending_bursts == []
    kinds = [e["kind"] for e in events]
    assert "truncate" in kinds and "shatter" in kinds


def test_fuse_detonation_shield_blocks_tier1() -> None:
    model = make_model()
    model.shield = True
    put_food(model, "AZIDO", 10, 11)
    model.pop_events()
    model.step()
    assert model.fuse_kind == "azide"
    model.fuse_timer = 0.05
    temp_before = model.temp
    model._update_fuse(0.1)
    events = model.pop_events()
    assert model.shield is False
    assert model.length == 4
    assert {"kind": "shield_block", "tier": 1} in events
    assert model.state == "running"
    explode = next(e for e in events if e["kind"] == "explode")
    assert explode["radius"] == pytest.approx(2.4)
    assert explode["source"] == "azide"
    assert model.temp == pytest.approx(temp_before + 6.0)
    smoke = model.clouds[-1]
    assert smoke.radius == pytest.approx(2.0)
    assert smoke.ttl == pytest.approx(1.6)


def test_explosion_chain_triggers_volatile_drop_after_delay() -> None:
    model = make_model()
    put_food(model, "PEROX", 10, 11)
    model.drops.append(DropItem("MnO4", 12, 11, 2, 1, 1.8, 1.8))
    model.step()
    model.pop_events()
    model._update_fuse(3.0)
    events = model.pop_events()
    # 引信爆炸先结算，范围内易爆掉落排入 0.3 秒后的连锁队列
    assert model.drops == []
    assert len(model.pending_bursts) == 1
    burst = model.pending_bursts[0]
    assert burst.kind == "drop"
    assert burst.timer == pytest.approx(0.3)
    assert burst.chained is True
    assert not any(e["kind"] == "chain" for e in events)
    score_before = model.score
    model._update_pending_bursts(0.29)
    assert len(model.pending_bursts) == 1
    assert model.score == score_before
    model._update_pending_bursts(0.02)
    events = model.pop_events()
    chain = [e for e in events if e["kind"] == "chain"]
    assert chain == [{"kind": "chain", "x": 12.0, "y": 11.0, "score": 2}]
    assert model.score == score_before + 2
    explode = [e for e in events if e["kind"] == "explode"]
    assert explode[-1]["source"] == "volatile"
    assert model.pending_bursts == []
    assert model.state == "running"


def test_explosion_chain_triggers_ng_and_shield_blocks_second_blast() -> None:
    model = make_model()
    put_food(model, "PEROX", 10, 11)
    model.hazards.append(HazardItem("ng", "NG", 10, 13, -1.0))
    model.step()
    model.pop_events()
    model._update_fuse(3.0)
    model.pop_events()
    assert model.hazards == []
    assert [b.kind for b in model.pending_bursts] == ["ng"]
    score_before = model.score
    # NG 半径 2.4 足以波及蛇头：先把护盾补回来验证不致死
    model.shield = True
    model._update_pending_bursts(0.3)
    events = model.pop_events()
    assert model.state == "running"
    assert model.shield is False
    assert {"kind": "shield_block"} in events
    chain = [e for e in events if e["kind"] == "chain"]
    assert chain == [{"kind": "chain", "x": 10.0, "y": 13.0, "score": 2}]
    assert model.score == score_before + 2
    explode = [e for e in events if e["kind"] == "explode"]
    assert explode[-1]["source"] == "ng"
    assert explode[-1]["radius"] == pytest.approx(2.4)


def test_explosion_chain_ignites_fuel_cloud_and_evaporates_pool() -> None:
    model = make_model()
    put_food(model, "PEROX", 10, 11)
    model.clouds.append(GasCloud("fuel", 12.0, 11.0, 1.0, 3.0, 3.0))
    model.pools.append(LiquidPool(11.0, 12.0, 0.6, 6.0, 8.0, 1.8))
    model.step()
    model.pop_events()
    model._update_fuse(3.0)
    events = model.pop_events()
    # 液溴池被爆炸波及立即蒸发为溴蒸气云；燃气云排入连锁队列（云本身已移除）
    assert model.pools == []
    assert model.clouds[-1].kind == "br2"
    gas = [e for e in events if e["kind"] == "gas" and e["gas"] == "br2"]
    assert gas and gas[0]["cause"] == "blast"
    assert [c.kind for c in model.clouds if c.kind == "fuel"] == []
    assert [b.kind for b in model.pending_bursts] == ["fuel"]
    score_before = model.score
    model._update_pending_bursts(0.3)
    events = model.pop_events()
    assert model.state == "running"
    chain = [e for e in events if e["kind"] == "chain"]
    assert chain == [{"kind": "chain", "x": 12.0, "y": 11.0, "score": 2}]
    assert model.score == score_before + 2
    explode = [e for e in events if e["kind"] == "explode"]
    assert explode[-1]["source"] == "fuel"
    assert explode[-1]["radius"] == pytest.approx(0.9)  # 云半径 1.0 × 0.9
    fire = next(e for e in events if e["kind"] == "fire")
    assert fire["source"] == "fuel"
    assert fire["radius"] == pytest.approx(1.6)
    assert fire["ttl"] == pytest.approx(1.8)
    assert model.fires[-1].radius == pytest.approx(1.6)


def test_explosion_chain_sublimates_dry_ice_with_chain_score() -> None:
    model = make_model()
    put_food(model, "PEROX", 10, 11)
    model.hazards.append(HazardItem("dryice", "CO2", 11, 12, 18.0))
    model.step()
    model.pop_events()
    model._update_fuse(3.0)
    events = model.pop_events()
    assert model.hazards == []
    assert [b.kind for b in model.pending_bursts] == ["dryice"]
    assert not any(e["kind"] == "sublimate" for e in events)
    score_before = model.score
    model._update_pending_bursts(0.3)
    events = model.pop_events()
    assert model.score == score_before + 2
    assert {"kind": "chain", "x": 11.0, "y": 12.0, "score": 2} in events
    assert {"kind": "sublimate", "x": 11.0, "y": 12.0} in events
    assert model.clouds[-1].kind == "co2"
    assert model.clouds[-1].radius == pytest.approx(2.0)


# ------------------------------------------------------------------ 易燃与燃烧


def test_flammable_timer_counts_down_and_expires() -> None:
    model = make_model()
    model.flammable_timer = 1.5
    model.update(1.0)
    assert model.flammable_timer == pytest.approx(0.5)
    assert model.current_speed == pytest.approx(6.0 * 1.1)
    model.flammable_timer = 0.2
    model.update(0.5)
    assert model.flammable_timer == 0.0
    assert model.current_speed == pytest.approx(6.0)


def test_flammable_snake_ignites_in_fire() -> None:
    model = make_model()
    model.flammable_timer = 6.0
    model.fires.append(
        FireZone(float(model.head.x), float(model.head.y), 1.2, 5.0, 5.0)
    )
    model.pop_events()
    model._update_hazards(0.1)
    events = model.pop_events()
    assert [e for e in events if e["kind"] == "ignite"] == [
        {"kind": "ignite", "source": "fire", "x": 9, "y": 11}
    ]
    assert model.burning_timer == pytest.approx(5.0)
    assert model.flammable_timer == 0.0
    # 未处于易燃状态的蛇进火区不会被点燃
    model2 = make_model()
    model2.fires.append(
        FireZone(float(model2.head.x), float(model2.head.y), 1.2, 5.0, 5.0)
    )
    model2.pop_events()
    model2._update_hazards(0.1)
    assert all(e["kind"] != "ignite" for e in model2.pop_events())
    assert model2.burning_timer == 0.0


def test_burning_ticks_lose_tail_and_can_end_game_by_length() -> None:
    # 长链燃烧：每秒掉 1 节，5 秒后自然熄灭
    model = make_model(initial_length=8)
    model.burning_timer = 5.0
    model.pop_events()
    for _ in range(4):
        model._update_status(1.0)
    assert model.length == 4
    burns = [e for e in model.pop_events() if e["kind"] == "burn"]
    assert len(burns) == 4
    assert all(e["source"] == "burning" and e["amount"] == 1 for e in burns)
    assert model.burning_timer == pytest.approx(1.0)
    model._update_status(1.0)
    events = model.pop_events()
    assert model.burning_timer == 0.0
    assert {"kind": "extinguish", "reason": "timeout", "x": 9, "y": 11} in events
    assert model.length == 4
    assert model.state == "running"
    # 短链燃烧：持续掉尾可能导致长度失败
    short = make_model()
    short.burning_timer = 5.0
    short.pop_events()
    short._update_status(1.0)
    assert short.length == 3
    assert short.state == "running"
    short._update_status(1.0)
    assert short.length == 2
    assert short.state == "game_over"
    assert short.game_over_reason == "length"


def test_burning_in_oxygen_cloud_ticks_faster() -> None:
    model = make_model()
    model.clouds.append(
        GasCloud("o2", float(model.head.x), float(model.head.y), 3.0, 5.0, 5.0)
    )
    model.burning_timer = 5.0
    model.burning_tick = 0.0
    model.pop_events()
    model._update_status(0.5)
    events = model.pop_events()
    burns = [e for e in events if e["kind"] == "burn"]
    assert len(burns) == 1
    assert burns[0]["amount"] == 1
    assert model.length == 3
    assert model.burning_timer == pytest.approx(4.5)
    # 对照：无氧气云时 0.5 秒不足一个燃烧节拍
    plain = make_model()
    plain.burning_timer = 5.0
    plain.burning_tick = 0.0
    plain._update_status(0.5)
    assert plain.length == 4


def test_burning_extinguished_by_co2_cloud_cool_food_and_node() -> None:
    # CO₂ 冷雾
    model = make_model(initial_length=8)
    model.burning_timer = 3.0
    model.clouds.append(
        GasCloud("co2", float(model.head.x), float(model.head.y), 2.0, 2.5, 2.5)
    )
    model.pop_events()
    model._update_status(0.05)
    events = model.pop_events()
    assert model.burning_timer == 0.0
    assert {"kind": "extinguish", "reason": "co2", "x": 9, "y": 11} in events
    # COLD（T−）降温熄灭
    model2 = make_model(initial_length=8)
    model2.burning_timer = 3.0
    put_food(model2, "COLD", 10, 11)
    model2.pop_events()
    model2.step()
    events = model2.pop_events()
    assert model2.burning_timer == 0.0
    assert [e for e in events if e["kind"] == "extinguish"] == [
        {"kind": "extinguish", "reason": "cool", "x": 10, "y": 11}
    ]
    # 降温节点
    model3 = make_model(initial_length=8)
    model3.burning_timer = 3.0
    model3.node = NodeState(10, 11)
    model3.node_cooldown = 10.0
    model3.pop_events()
    model3.step()
    events = model3.pop_events()
    assert model3.burning_timer == 0.0
    assert {"kind": "extinguish", "reason": "node", "x": 10, "y": 11} in events


def test_flammable_snake_ignites_from_mg_flash() -> None:
    model = make_model()
    model.flammable_timer = 6.0
    model.hazards.append(HazardItem("mg", "Mg", 10, 11, 0.05))
    model.pop_events()
    model._update_hazards(0.1)
    events = model.pop_events()
    assert model.state == "running"
    assert model.burning_timer == pytest.approx(5.0)
    assert model.flammable_timer == 0.0
    assert [e for e in events if e["kind"] == "ignite"] == [
        {"kind": "ignite", "source": "mg", "x": 9, "y": 11}
    ]
    assert any(e["kind"] == "burn" and e["source"] == "mg" for e in events)


def test_flammable_snake_ignites_from_fuel_blast() -> None:
    model = make_model(initial_length=8)
    set_snake(
        model,
        [(13, 11), (12, 11), (11, 11), (10, 11), (9, 11), (8, 11), (7, 11), (6, 11)],
    )
    model.flammable_timer = 6.0
    # 燃气云压在蛇身上（蛇头在前一格之外），火区引燃燃气云 → 0.3 秒后爆燃
    model.clouds.append(GasCloud("fuel", 11.5, 11.0, 1.0, 3.0, 3.0))
    model.fires.append(FireZone(11.5, 11.0, 0.5, 5.0, 5.0))
    model.pop_events()
    model._update_phase(0.05)
    assert [b.kind for b in model.pending_bursts] == ["fuel"]
    assert all(c.kind != "fuel" for c in model.clouds)
    model._update_pending_bursts(0.3)
    events = model.pop_events()
    assert model.state == "running"
    assert any(e["kind"] == "explode" and e["source"] == "fuel" for e in events)
    assert any(e["kind"] == "truncate" for e in events)
    assert model.burning_timer == pytest.approx(5.0)
    assert model.flammable_timer == 0.0
    ignite = [e for e in events if e["kind"] == "ignite"]
    assert ignite == [{"kind": "ignite", "source": "fuel", "x": 13, "y": 11}]


def test_burning_head_ignites_touching_fuel_cloud() -> None:
    model = make_model(initial_length=8)
    model.burning_timer = 3.0
    model.clouds.append(
        GasCloud("fuel", float(model.head.x) + 0.5, float(model.head.y), 1.0, 3.0, 3.0)
    )
    model._update_phase(0.05)
    assert [b.kind for b in model.pending_bursts] == ["fuel"]
    assert all(c.kind != "fuel" for c in model.clouds)


# ------------------------------------------------------------------ 三态相变与结晶


def test_dry_ice_contact_tier1_and_immediate_sublimation() -> None:
    model = make_model()
    model.hazards.append(HazardItem("dryice", "CO2", 10, 11, 18.0))
    model.pop_events()
    model.step()
    events = model.pop_events()
    assert model.hazards == []
    assert model.length == 3  # 一级截断
    assert model.state == "running"
    kinds = [e["kind"] for e in events]
    assert "truncate" in kinds and "sublimate" in kinds
    co2 = model.clouds[-1]
    assert co2.kind == "co2"
    assert co2.radius == pytest.approx(2.0)
    assert co2.ttl == pytest.approx(2.5)
    # 护盾挡下截断，但干冰仍被撞碎升华
    model2 = make_model()
    model2.shield = True
    model2.hazards.append(HazardItem("dryice", "CO2", 10, 11, 18.0))
    model2.pop_events()
    model2.step()
    events = model2.pop_events()
    assert model2.length == 4
    assert model2.shield is False
    assert {"kind": "shield_block", "tier": 1} in events
    assert model2.hazards == []
    assert model2.clouds[-1].kind == "co2"


def test_dry_ice_natural_sublimation_forms_co2_cloud_and_puts_out_fires() -> None:
    model = make_model()
    model.hazards.append(HazardItem("dryice", "CO2", 20, 5, 18.0))
    model.pop_events()
    model._update_hazards(18.1)
    events = model.pop_events()
    assert model.hazards == []
    assert {"kind": "sublimate", "x": 20.0, "y": 5.0} in events
    co2 = model.clouds[-1]
    assert co2.kind == "co2"
    assert co2.radius == pytest.approx(2.0)
    assert co2.ttl == pytest.approx(2.5)
    # 升华的冷雾扑灭 2.5 格内火焰，更远的保留
    model2 = make_model()
    hazard = HazardItem("dryice", "CO2", 20, 5, 18.0)
    model2.hazards.append(hazard)
    model2.fires.append(FireZone(21.0, 5.0, 0.8, 5.0, 5.0))
    model2.fires.append(FireZone(23.0, 5.0, 0.8, 5.0, 5.0))
    model2.pop_events()
    model2._trigger_hazard(hazard)
    assert [(f.x, f.y) for f in model2.fires] == [(23.0, 5.0)]
    assert {"kind": "sublimate", "x": 20.0, "y": 5.0} in model2.pop_events()


def test_dry_ice_sublimates_on_heat_fire_and_mg_flash() -> None:
    # 温度 ≥ 60
    model = make_model()
    model.temp = 62.0
    model.hazards.append(HazardItem("dryice", "CO2", 20, 5, 18.0))
    model.pop_events()
    model._update_phase(0.05)
    assert model.hazards == []
    assert any(e["kind"] == "sublimate" for e in model.pop_events())
    assert model.clouds[-1].kind == "co2"
    # 火区
    model2 = make_model()
    model2.hazards.append(HazardItem("dryice", "CO2", 20, 5, 18.0))
    model2.fires.append(FireZone(20.5, 5.0, 0.6, 2.0, 2.0))
    model2.pop_events()
    model2._update_phase(0.05)
    assert model2.hazards == []
    assert model2.clouds[-1].kind == "co2"
    # 镁光
    model3 = make_model()
    model3.hazards.append(HazardItem("dryice", "CO2", 11, 11, 18.0))
    model3.hazards.append(HazardItem("mg", "Mg", 10, 11, 0.05))
    model3.pop_events()
    model3._update_hazards(0.1)
    events = model3.pop_events()
    assert model3.hazards == []
    assert any(e["kind"] == "sublimate" for e in events)
    assert model3.clouds[-1].kind == "co2"
    assert model3.clouds[-1].radius == pytest.approx(2.0)


def test_co2_cloud_slows_without_damage_and_does_not_poison() -> None:
    model = make_model()
    model.clouds.append(
        GasCloud("co2", float(model.head.x), float(model.head.y), 2.0, 2.5, 2.5)
    )
    assert model.current_speed == pytest.approx(6.0 * 0.8)
    model._update_toxicity(0.5)
    assert model.toxicity == 0.0


def test_br2_hazard_creates_spreading_pool() -> None:
    model = make_model()
    model.hazards.append(HazardItem("br2", "BR2", 15, 11, 1.0))
    model.pop_events()
    model._update_hazards(1.01)
    events = model.pop_events()
    assert model.hazards == []
    assert len(model.pools) == 1
    pool = model.pools[0]
    assert (pool.x, pool.y) == (15.0, 11.0)
    assert pool.radius == pytest.approx(0.8)
    assert pool.max_radius == pytest.approx(1.8)
    assert pool.ttl == pytest.approx(8.0)
    assert next(e for e in events if e["kind"] == "pool") == {
        "kind": "pool",
        "x": 15.0,
        "y": 11.0,
        "radius": 1.8,
        "ttl": 8.0,
    }
    # 1.5 秒内从 0.8 扩散到 1.8 后封顶
    model._update_phase(0.75)
    assert model.pools[0].radius == pytest.approx(1.3)
    assert model.pools[0].ttl == pytest.approx(7.25)
    model._update_phase(0.75)
    assert model.pools[0].radius == pytest.approx(1.8)
    assert model.pools[0].ttl == pytest.approx(6.5)
    model._update_phase(0.5)
    assert model.pools[0].radius == pytest.approx(1.8)
    # 8 秒后自然干涸消失
    model._update_phase(7.0)
    assert model.pools == []


def test_br2_pool_evaporates_on_heat_and_fire() -> None:
    # 温度 ≥ 50
    model = make_model()
    model.pools.append(LiquidPool(15.0, 11.0, 1.8, 5.0, 8.0, 1.8))
    model.temp = 52.0
    model.pop_events()
    model._update_phase(0.01)
    assert model.pools == []
    cloud = model.clouds[-1]
    assert cloud.kind == "br2"
    assert cloud.radius == pytest.approx(2.2)
    assert cloud.ttl == pytest.approx(2.8)
    gas = [e for e in model.pop_events() if e["kind"] == "gas"]
    assert gas[0]["gas"] == "br2" and gas[0]["cause"] == "heat"
    # 火区靠近
    model2 = make_model()
    model2.pools.append(LiquidPool(15.0, 11.0, 1.8, 5.0, 5.0, 1.8))
    model2.fires.append(FireZone(16.0, 11.0, 1.0, 2.0, 2.0))
    model2.pop_events()
    model2._update_phase(0.01)
    assert model2.pools == []
    assert model2.clouds[-1].kind == "br2"


def test_br2_pool_corrodes_tail_each_tick_and_can_end_game() -> None:
    model = make_model(initial_length=6)
    model.pools.append(
        LiquidPool(float(model.head.x), float(model.head.y), 1.8, 5.0, 8.0, 1.8)
    )
    model.pop_events()
    model._update_phase(0.5)
    assert model.length == 5
    assert {"kind": "corrode", "amount": 1, "x": 9, "y": 11} in model.pop_events()
    for _ in range(3):
        model._update_phase(0.5)
    assert model.length == 2
    assert model.state == "game_over"
    assert model.game_over_reason == "length"


@pytest.mark.parametrize(
    ("type_id", "gas"), [("SO2", "so2"), ("H2S", "h2s"), ("CO", "co")]
)
def test_toxic_hazard_releases_named_cloud(type_id: str, gas: str) -> None:
    model = make_model()
    model.hazards.append(HazardItem("toxic", type_id, 20, 5, 1.0))
    model.pop_events()
    model._update_hazards(1.01)
    events = model.pop_events()
    assert model.hazards == []
    cloud = model.clouds[-1]
    assert cloud.kind == gas
    assert cloud.radius == pytest.approx(2.2)
    assert cloud.ttl == pytest.approx(3.2)
    assert abs(cloud.vx) <= 0.25 + 1e-9
    assert abs(cloud.vy) <= 0.25 + 1e-9
    gas_ev = next(e for e in events if e["kind"] == "gas")
    assert gas_ev["gas"] == gas
    assert gas_ev["radius"] == pytest.approx(2.2)
    assert gas_ev["ttl"] == pytest.approx(3.2)


def test_fuel_hazard_releases_drifting_cloud() -> None:
    model = make_model()
    model.hazards.append(HazardItem("fuel", "FUEL", 20, 5, 1.0))
    model.pop_events()
    model._update_hazards(1.01)
    events = model.pop_events()
    assert model.hazards == []
    cloud = model.clouds[-1]
    assert cloud.kind == "fuel"
    assert cloud.radius == pytest.approx(2.2)
    assert cloud.ttl == pytest.approx(4.0)
    assert abs(cloud.vx) <= 0.25 + 1e-9
    assert abs(cloud.vy) <= 0.25 + 1e-9
    assert any(e["kind"] == "gas" and e["gas"] == "fuel" for e in events)


def test_toxic_cloud_poisons_and_slows_head() -> None:
    model = make_model()
    model.clouds.append(
        GasCloud("so2", float(model.head.x), float(model.head.y), 2.2, 3.2, 3.2)
    )
    assert model.current_speed == pytest.approx(6.0 * 0.85)
    model._update_toxicity(0.5)
    assert model.toxicity == pytest.approx(4.0)
    # 离开毒云后缓慢衰减
    model.clouds.clear()
    model._update_toxicity(1.0)
    assert model.toxicity == pytest.approx(3.0)


def test_phase_conc_limits_and_decay() -> None:
    model = make_model()
    assert model.conc == 0.0
    assert model.saturation_limit == pytest.approx(30.0 + 0.7 * 25.0)
    assert model.supersaturated is False
    assert model.saturation_fraction == 0.0
    model.temp = 100.0
    assert model.saturation_limit == pytest.approx(100.0)  # 封顶 conc_max
    model.temp = 0.0
    assert model.saturation_limit == pytest.approx(30.0)
    model.temp = 25.0
    model.conc = 48.0
    assert model.supersaturated is True
    assert model.saturation_fraction == pytest.approx((48.0 - 47.5) / (100.0 - 47.5))
    # 自然衰减 0.4/s
    model.conc = 10.0
    model._update_phase(1.0)
    assert model.conc == pytest.approx(9.6)
    # 离子掉落 +5 浓度
    model2 = make_model()
    model2.drops.append(DropItem("Na", 10, 11))
    model2.step()
    assert model2.conc == pytest.approx(5.0)


def test_supersaturated_spawns_crystals_periodically_up_to_cap() -> None:
    model = make_model()
    model.temp = 25.0
    model.conc = 70.0
    model.pop_events()
    model._update_phase(0.01)
    assert len(model.crystals) == 1
    crystal = model.crystals[0]
    assert (crystal.x, crystal.y) not in {(s.x, s.y) for s in model.segments}
    assert any(e["kind"] == "crystal" for e in model.pop_events())
    # 3 秒节拍内不再生成
    model._update_phase(2.0)
    assert len(model.crystals) == 1
    model._update_phase(0.9)
    assert len(model.crystals) == 1
    model._update_phase(0.2)
    assert len(model.crystals) == 2
    # 上限 4 个
    model.crystals = [
        SaltCrystal(20, 5),
        SaltCrystal(21, 5),
        SaltCrystal(22, 5),
        SaltCrystal(23, 5),
    ]
    model.conc = 70.0
    model._update_phase(3.5)
    assert len(model.crystals) == 4


def test_crystal_cells_are_occupied_for_spawning() -> None:
    model = make_model()
    model.crystals.append(SaltCrystal(5, 5))
    assert (5, 5) not in model._free_cells()
    assert (5, 5) in model._occupied_cells()


def test_eating_salt_crystal_scores_grows_and_lowers_conc() -> None:
    model = make_model()
    model.conc = 80.0
    model.crystals.append(SaltCrystal(10, 11))
    model.pop_events()
    model.step()
    events = model.pop_events()
    assert model.crystals == []
    assert model.length == 5
    assert model.score == 3
    assert model.conc == pytest.approx(72.0)
    assert {
        "kind": "eat_crystal",
        "x": 10,
        "y": 11,
        "score": 3,
        "mult": 1,
    } in events


def test_crystals_dissolve_when_concentration_drops_below_limit() -> None:
    model = make_model()
    model.temp = 25.0  # limit = 47.5
    model.crystals.extend([SaltCrystal(20, 5), SaltCrystal(21, 5)])
    model.conc = 40.0  # 40 + 8 = 48 ≥ 47.5 不触发
    model.pop_events()
    model._update_phase(0.01)
    assert len(model.crystals) == 2
    assert all(e["kind"] != "dissolve" for e in model.pop_events())
    # 降到 39：39 + 8 < 47.5 → 全部回溶
    model.conc = 39.0
    model._update_phase(0.01)
    assert model.crystals == []
    events = model.pop_events()
    dissolve = next(e for e in events if e["kind"] == "dissolve")
    assert dissolve["count"] == 2
    assert (dissolve["x"], dissolve["y"]) == (21, 5)


def test_cooling_promotes_supersaturation_and_heat_redissolves() -> None:
    # 吃 T− 降温 → 溶解度上限下降 → 原本未饱和的浓度变成过饱和
    model = make_model()
    model.temp = 25.0
    model.conc = 44.0
    assert model.supersaturated is False
    put_food(model, "COLD", 10, 11)
    model.step()
    assert model.temp == pytest.approx(17.0)
    assert model.saturation_limit == pytest.approx(30.0 + 0.7 * 17.0)
    assert model.supersaturated is True
    # 吃 T+ 升温 → 上限抬升 → 已有盐晶回溶（8 的余量需要两次升温才跨过）
    model2 = make_model()
    model2.temp = 25.0
    model2.conc = 48.0
    model2.crystals.extend([SaltCrystal(20, 5), SaltCrystal(21, 5)])
    assert model2.supersaturated is True
    put_food(model2, "HOT", 10, 11)
    put_food(model2, "HOT", 11, 11)
    model2.pop_events()
    model2.step()
    model2.step()
    assert model2.temp == pytest.approx(41.0)
    assert model2.saturation_limit == pytest.approx(30.0 + 0.7 * 41.0)
    assert model2.supersaturated is False
    model2._update_phase(0.01)
    assert model2.crystals == []
    assert any(e["kind"] == "dissolve" for e in model2.pop_events())


def test_opponent_danger_zones_include_new_phase_and_fuse_threats() -> None:
    model = make_model()
    model.clouds.append(GasCloud("so2", 5.0, 5.0, 2.0, 3.0, 3.0))
    model.clouds.append(GasCloud("fuel", 10.0, 5.0, 2.0, 3.0, 3.0))
    model.clouds.append(GasCloud("co2", 25.0, 5.0, 2.0, 3.0, 3.0))
    model.pools.append(LiquidPool(15.0, 5.0, 1.8, 5.0, 8.0, 1.8))
    model.hazards.append(HazardItem("dryice", "CO2", 20, 5, 18.0))
    model.hazards.append(HazardItem("br2", "BR2", 28, 5, 1.0))
    model.hazards.append(HazardItem("fuel", "FUEL", 5, 15, 1.0))
    model.hazards.append(HazardItem("toxic", "SO2", 28, 15, 1.0))
    model.pending_bursts.append(PendingBurst("drop", 15.0, 15.0, 0.2, 0.3, True))
    zones = model._opponent_danger_zones()
    assert model._cell_danger(5.0, 5.0, zones) == 1  # 毒气云
    assert model._cell_danger(10.0, 5.0, zones) == 1  # 燃气云
    assert model._cell_danger(25.0, 5.0, zones) == 0  # CO₂ 冷雾无害
    assert model._cell_danger(15.0, 5.0, zones) == 1  # 液溴池
    assert model._cell_danger(20.0, 5.0, zones) == 1  # 干冰块（碰撞危险）
    assert model._cell_danger(28.0, 5.0, zones) == 1  # 液溴预警（按最大池半径）
    assert model._cell_danger(5.0, 15.0, zones) == 1  # 燃气泄漏警戒
    assert model._cell_danger(28.0, 15.0, zones) == 1  # 有毒气体警戒
    assert model._cell_danger(15.0, 15.0, zones) == 1  # 连锁引爆队列
    # 燃气云危险半径 = 云半径 × 0.9 = 1.8
    assert model._cell_danger(11.8, 5.0, zones) == 1
    assert model._cell_danger(12.0, 5.0, zones) == 0


@pytest.mark.parametrize(
    ("kind", "expected_timer"),
    [("dryice", 18.0), ("br2", 1.0), ("fuel", 1.0), ("toxic", 1.0)],
)
def test_spawn_hazard_new_kinds_use_phase_timers(
    kind: str, expected_timer: float
) -> None:
    class KindRng(random.Random):
        def __init__(self, k: str) -> None:
            super().__init__(0)
            self._k = k

        def choices(self, population: Any, weights: Any = None, *, k: int = 1) -> list:
            return [self._k]

        def choice(self, seq: Any) -> Any:
            return seq[0]

    model = make_model()
    model.rng = KindRng(kind)
    assert model._spawn_hazard() is True
    hazard = model.hazards[0]
    assert hazard.kind == kind
    assert hazard.type_id in HAZARD_TYPES[kind]
    assert hazard.timer == pytest.approx(expected_timer)


def test_custom_blast_scale_scales_new_phase_and_fuse_radii() -> None:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    model = GameModel(
        settings,
        rng=FixedRng(uniform_value=0.5),
        difficulty="custom",
        custom={"blast_scale": 0.5},
    )
    model.foods.clear()
    model.strongs.clear()
    model.hazards.clear()
    model.fh_pairs.clear()
    model.opponents.clear()
    set_snake(model, [(3, 20), (2, 20), (1, 20), (0, 20)])
    model.pop_events()

    # 液溴：池半径 0.8→1.8 缩放为 0.4→0.9；蒸气云 2.2 → 1.1
    model._trigger_hazard(HazardItem("br2", "BR2", 20, 5, 0.0))
    pool = model.pools[-1]
    assert pool.radius == pytest.approx(0.4)
    assert pool.max_radius == pytest.approx(0.9)
    model.temp = 60.0
    model._update_phase(0.01)
    assert model.pools == []
    assert model.clouds[-1].kind == "br2"
    assert model.clouds[-1].radius == pytest.approx(1.1)
    model.temp = 25.0

    # 干冰：冷雾半径 1.0；灭火半径 1.25（1.5 格外的火保留）
    model.fires.append(FireZone(26.5, 5.0, 0.5, 2.0, 2.0))
    dry = HazardItem("dryice", "CO2", 25, 5, 0.0)
    model.hazards.append(dry)
    model._trigger_hazard(dry)
    co2 = model.clouds[-1]
    assert co2.kind == "co2"
    assert co2.radius == pytest.approx(1.0)
    assert co2.ttl == pytest.approx(2.5)
    assert [f.x for f in model.fires] == [26.5]

    # 燃气：泄漏云半径 1.1，爆燃半径 = 1.1 × 0.9 = 0.99，火区 0.8
    fuel = HazardItem("fuel", "FUEL", 15, 15, 0.0)
    model._trigger_hazard(fuel)
    fuel_cloud = model.clouds[-1]
    assert fuel_cloud.kind == "fuel"
    assert fuel_cloud.radius == pytest.approx(1.1)
    model._ignite_fuel_cloud(fuel_cloud)
    explode = [e for e in model.pop_events() if e["kind"] == "explode"][-1]
    assert explode["source"] == "fuel"
    assert explode["radius"] == pytest.approx(0.99)
    assert model.fires[-1].radius == pytest.approx(0.8)

    # 有毒气体云半径 1.1
    model._trigger_hazard(HazardItem("toxic", "H2S", 28, 15, 0.0))
    assert model.clouds[-1].kind == "h2s"
    assert model.clouds[-1].radius == pytest.approx(1.1)

    # 随身引信爆炸半径：过氧化物 1.0、叠氮 1.2
    model.fuse_kind = "peroxide"
    model.fuse_timer = 0.0
    model.pop_events()
    model._update_fuse(0.1)
    assert model.explosions[-1].radius == pytest.approx(1.0)
    model.fuse_kind = "azide"
    model.fuse_timer = 0.0
    model._update_fuse(0.1)
    assert model.explosions[-1].radius == pytest.approx(1.2)
