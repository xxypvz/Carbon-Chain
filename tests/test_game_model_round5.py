"""第五轮模型机制测试：元素晶片、化学史事件、延迟伤害拆弹答题与死亡复活考核。"""

from __future__ import annotations

import copy
import random
from typing import Any

import pytest
from src.modules import achievements, science
from src.modules.config_store import DEFAULT_SETTINGS
from src.modules.core.game_model import (
    DIR_LEFT,
    DIR_RIGHT,
    FieldItem,
    GameModel,
    GasCloud,
    HazardItem,
    Obstacle,
    OpponentSnake,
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
    """沙盒配置：关闭随机生成与第五轮默认开启的打断式玩法，专项测试按需开启。"""
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    settings["difficulties"] = {}
    # 沙盒固定经典 36×22 世界：机制断言用的坐标不随对局地图放大而漂移
    settings["display"].update(
        {"cols": 36, "rows": 22, "view_cols": 36, "view_rows": 22}
    )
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
    settings["medium"]["enabled"] = False
    settings["quiz"]["revive_enabled"] = False
    settings["quiz"]["fuse_quiz_enabled"] = False
    settings["collection"]["element_crystals"] = False
    settings["collection"]["history_enabled"] = False
    settings["collection"]["hazard_tips"] = False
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
) -> None:
    model.segments = [Segment(x, y) for x, y in coords]
    model.direction = direction
    model.pending_dirs.clear()


def event_kinds(model: GameModel) -> list[str]:
    return [e["kind"] for e in model.pop_events()]


def coords_of(model: GameModel) -> list[tuple[int, int]]:
    return [(s.x, s.y) for s in model.segments]


class RecordingRng(random.Random):
    """记录最近一次 choices 调用的候选池与权重。"""

    def __init__(self, seed: int = 7) -> None:
        super().__init__(seed)
        self.last_choices: tuple[list[int], list[float]] | None = None

    def choices(self, population, weights=None, *, cum_weights=None, k=1):  # type: ignore[override]
        self.last_choices = (list(population), list(weights or []))
        return super().choices(
            population, weights=weights, cum_weights=cum_weights, k=k
        )


# ------------------------------------------------------------------ 元素晶片


def test_element_chip_spawn_timer_interval_and_cap() -> None:
    # 沙盒默认关闭晶片：不生成也不消耗计时
    off = make_model()
    off._update_element_chips(100.0)
    assert off.element_chips == []
    assert off._element_spawn_timer == pytest.approx(6.0)

    settings = bare_settings()
    settings["collection"]["element_crystals"] = True
    settings["collection"]["element_first_delay"] = 1.0
    settings["collection"]["element_spawn_interval"] = 2.0
    settings["collection"]["element_max_active"] = 2
    model = make_model(settings)
    assert model._element_spawn_timer == pytest.approx(1.0)
    model._update_element_chips(0.5)
    assert model.element_chips == []
    assert model._element_spawn_timer == pytest.approx(0.5)
    model._update_element_chips(0.6)
    assert len(model.element_chips) == 1
    assert model._element_spawn_timer == pytest.approx(2.0)
    chip = model.element_chips[0]
    assert chip.kind == "element"
    assert chip.type_id.isdigit() and int(chip.type_id) in science.CORE_SET
    assert (chip.x, chip.y) not in coords_of(model)

    model._update_element_chips(2.0)
    assert len(model.element_chips) == 2
    cells = {(c.x, c.y) for c in model.element_chips}
    assert len(cells) == 2 and (chip.x, chip.y) in cells
    # 达到上限后不再生成，计时也不再消耗
    model._update_element_chips(5.0)
    assert len(model.element_chips) == 2
    assert model._element_spawn_timer == pytest.approx(2.0)

    # 通过 update 主循环也会按时生成
    settings["collection"]["element_first_delay"] = 0.5
    model2 = make_model(settings)
    model2.update(0.6)
    assert len(model2.element_chips) == 1
    assert model2.time == pytest.approx(0.6)


def test_pick_element_chip_z_pool_and_weights() -> None:
    model = make_model()
    model._science_rng = RecordingRng(11)
    z = model._pick_element_chip_z()
    assert z in science.CORE_SET
    pool, weights = model._science_rng.last_choices
    assert pool == list(science.CORE_ELEMENTS)
    assert weights == [3.0] * len(science.CORE_ELEMENTS)

    # 点亮过的核心元素权重降低
    state = achievements.new_state()
    state["collection"]["elements"] = {"1": "x", "8": "x", "86": "x", "118": "x"}
    model = make_model(achievement_state=state)
    model.current_event = science.EVENT_BY_ID["boyle_1661"]
    model._science_rng = RecordingRng(13)
    z = model._pick_element_chip_z()
    pool, weights = model._science_rng.last_choices
    expected_pool = list(science.CORE_ELEMENTS) + [36, 54, 86, 118, 37, 55, 87]
    assert pool == expected_pool
    expected_weights = []
    lit = {1, 8, 86, 118}
    for value in expected_pool:
        if value in science.CORE_SET:
            expected_weights.append(1.0 if value in lit else 3.0)
        else:
            expected_weights.append(0.3 if value in lit else 3.0)
    assert weights == expected_weights
    assert z in expected_pool

    # 关联元素全为核心元素时不会额外加入非核心元素
    model.current_event = science.EVENT_BY_ID["li_ion_2019"]
    assert set(model.current_event.elements) <= science.CORE_SET
    model._pick_element_chip_z()
    pool, _ = model._science_rng.last_choices
    assert pool == list(science.CORE_ELEMENTS)


def test_eat_element_chip_scores_marks_run_and_persists() -> None:
    state = achievements.new_state()
    model = make_model(achievement_state=state)
    model.element_chips.append(FieldItem("element", "8", 10, 11))
    model.pop_events()
    model.step()
    events = model.pop_events()
    assert {
        "kind": "element_collect",
        "z": 8,
        "symbol": "O",
        "x": 10,
        "y": 11,
        "score": 1,
        "new": True,
    } in events
    assert model.score == 1
    assert model.run_elements == {8}
    assert model.stats["elements_collected"] == 1
    assert achievements.element_lit(state, 8)
    assert "8" in state["collection"]["elements"]

    # 重复点亮同一元素：new=False，分数与统计继续累加
    model.element_chips.append(FieldItem("element", "8", 11, 11))
    model.step()
    events = model.pop_events()
    collected = next(e for e in events if e["kind"] == "element_collect")
    assert collected["new"] is False and collected["score"] == 1
    assert model.score == 2
    assert model.stats["elements_collected"] == 2
    assert model.run_elements == {8}

    # 超重元素/非法序号：_collect_element 忽略越界编号
    model.pop_events()
    model._collect_element(0, 5, 5)
    model._collect_element(119, 5, 5)
    assert model.pop_events() == []
    assert model.stats["elements_collected"] == 2

    # 无成就存档时也能收集，只是不写收藏
    plain = make_model()
    plain.element_chips.append(FieldItem("element", "118", 10, 11))
    plain.step()
    collected = next(e for e in plain.pop_events() if e["kind"] == "element_collect")
    assert collected["z"] == 118 and collected["symbol"] == "Og"
    assert collected["new"] is False
    assert plain.run_elements == {118}


# ------------------------------------------------------------------ 化学史事件


def test_history_event_pick_respects_switch_and_prefers_unseen() -> None:
    off = make_model()
    assert off.current_event is None and off.history_triggered is False

    settings = bare_settings()
    settings["collection"]["history_enabled"] = True
    model = make_model(settings)
    assert model.current_event in science.HISTORY_EVENTS
    assert model.history_triggered is False

    state = achievements.new_state()
    state["collection"]["events"] = {
        e.id: "x" for e in science.HISTORY_EVENTS if e.id != "haber_1909"
    }
    model = make_model(settings, achievement_state=state)
    assert model.current_event is not None
    assert model.current_event.id == "haber_1909"

    state["collection"]["events"] = {e.id: "x" for e in science.HISTORY_EVENTS}
    model = make_model(settings, achievement_state=state)
    assert model.current_event in science.HISTORY_EVENTS


def test_history_event_requires_time_score_level_and_hits() -> None:
    settings = bare_settings()
    settings["collection"]["history_enabled"] = True
    state = achievements.new_state()
    model = make_model(settings, achievement_state=state)
    evt = science.EVENT_BY_ID["curie_1898"]
    model.current_event = evt
    model.pop_events()

    def ready() -> None:
        model.time = evt.min_time
        model.score = evt.min_score
        model.level = evt.min_level
        model.run_elements = {1, 8}

    # 时间不够
    ready()
    model.time = evt.min_time - 0.1
    model._check_history_event()
    assert model.history_triggered is False
    # 分数不够
    ready()
    model.score = evt.min_score - 1
    model._check_history_event()
    assert model.history_triggered is False
    # 等阶不够
    ready()
    model.level = evt.min_level - 1
    model._check_history_event()
    assert model.history_triggered is False
    # 关联元素命中不足
    ready()
    model.run_elements = {1, 7}
    model._check_history_event()
    assert model.history_triggered is False
    assert model.pop_events() == []

    # 全部满足：触发一次，奖励未点亮的非核心元素并写入收藏
    ready()
    model._check_history_event()
    assert model.history_triggered is True
    events = model.pop_events()
    assert [e["kind"] for e in events] == ["history_event"]
    ev = events[0]
    assert ev["event"] == "curie_1898" and ev["year"] == "1898"
    assert ev["reward"] in {88, 89, 90, 91, 92, 93, 94}
    assert ev["reward_new"] is True and ev["new"] is True
    assert ev["x"] == model.head.x and ev["y"] == model.head.y
    assert ev["reward"] in model.run_elements
    assert achievements.event_seen(state, "curie_1898")
    assert achievements.element_lit(state, ev["reward"])

    # 同一局不重复触发
    model._check_history_event()
    assert model.pop_events() == []


def test_history_reward_prefers_unlit_noncore_then_core_then_none() -> None:
    settings = bare_settings()
    settings["collection"]["history_enabled"] = True
    evt = science.EVENT_BY_ID["curie_1898"]
    noncore = [z for z in evt.elements if z not in science.CORE_SET]
    core = [z for z in evt.elements if z in science.CORE_SET]
    assert noncore and core

    # 非核心已全部点亮 → 改奖励未点亮的核心元素
    state = achievements.new_state()
    for z in noncore:
        state["collection"]["elements"][str(z)] = "x"
    model = make_model(settings, achievement_state=state)
    model.current_event = evt
    model.time = evt.min_time
    model.score = evt.min_score
    model.level = evt.min_level
    model.run_elements = {1, 8}
    model.pop_events()
    model._check_history_event()
    ev = model.pop_events()[0]
    assert ev["reward"] in core
    assert ev["reward_new"] is True
    assert str(ev["reward"]) in state["collection"]["elements"]

    # 关联元素全部点亮 → 无奖励但仍记录事件
    state2 = achievements.new_state()
    for z in evt.elements:
        state2["collection"]["elements"][str(z)] = "x"
    model2 = make_model(settings, achievement_state=state2)
    model2.current_event = evt
    model2.time = evt.min_time
    model2.score = evt.min_score
    model2.level = evt.min_level
    model2.run_elements = {1, 8}
    model2.pop_events()
    model2._check_history_event()
    ev2 = model2.pop_events()[0]
    assert ev2["reward"] is None and ev2["reward_new"] is False
    assert ev2["new"] is True
    assert achievements.event_seen(state2, "curie_1898")


def test_collecting_chip_can_trigger_history_event_in_step() -> None:
    settings = bare_settings()
    settings["collection"]["history_enabled"] = True
    state = achievements.new_state()
    model = make_model(settings, achievement_state=state)
    evt = science.EVENT_BY_ID["boyle_1661"]
    model.current_event = evt
    model.time = evt.min_time
    model.score = evt.min_score
    model.level = evt.min_level
    model.run_elements = {1}
    model.pop_events()
    model.element_chips.append(FieldItem("element", "8", 10, 11))
    model.step()
    events = model.pop_events()
    kinds = [e["kind"] for e in events]
    assert "element_collect" in kinds and "history_event" in kinds
    assert kinds.index("element_collect") < kinds.index("history_event")
    hist = next(e for e in events if e["kind"] == "history_event")
    assert hist["event"] == "boyle_1661"
    noncore = [z for z in evt.elements if z not in science.CORE_SET]
    assert hist["reward"] in noncore and hist["reward_new"] is True
    assert model.history_triggered is True
    assert achievements.event_seen(state, "boyle_1661")
    assert achievements.element_lit(state, hist["reward"])
    assert "8" in state["collection"]["elements"]
    assert model.score == evt.min_score + 1


# ------------------------------------------------------------------ 拆弹答题


def fuse_quiz_settings() -> dict[str, Any]:
    settings = bare_settings()
    settings["quiz"]["fuse_quiz_enabled"] = True
    return settings


def test_fuse_quiz_starts_freezes_and_correct_answer_disarms() -> None:
    model = make_model(fuse_quiz_settings())
    model.foods.append(FieldItem("food", "PEROX", 10, 11))
    model.pop_events()
    model.step()
    assert model.fuse_kind == "peroxide"
    assert model.fuse_timer == pytest.approx(3.0)
    assert model.quiz_mode == "fuse"
    fq = model.fuse_quiz
    assert isinstance(fq, dict) and fq["kind"] == "peroxide"
    question = fq["question"]
    # 优先抽过氧化物/安全题，第一顺位为 p63
    assert question.id == "p63"
    assert model.current_quiz_question() is question
    assert model.quiz_time_limit == pytest.approx(10.0)
    assert model.quiz_timer == pytest.approx(10.0)
    assert "fuse_start" in event_kinds(model)

    # 冻结：只走答题倒计时，引信/温度/各类状态计时与蛇身全部不动
    model.protect_timer = 4.0
    model.burning_timer = 4.0
    model.flammable_timer = 4.0
    temp_before = model.temp
    coords_before = coords_of(model)
    for _ in range(5):
        model.update(0.1)
    assert model.quiz_timer == pytest.approx(9.5)
    assert model.time == 0.0
    assert model.fuse_timer == pytest.approx(3.0)
    assert model.temp == pytest.approx(temp_before)
    assert model.protect_timer == pytest.approx(4.0)
    assert model.burning_timer == pytest.approx(4.0)
    assert model.flammable_timer == pytest.approx(4.0)
    assert coords_of(model) == coords_before
    assert model.state == "running"

    # 非法选项不消耗题目
    assert model.answer_quiz(9) is False
    assert model.answer_quiz("x") is False
    assert model.quiz_mode == "fuse" and model.fuse_quiz is fq

    # 答错：不拆弹，引信保持剩余时间继续
    wrong = (question.answer + 1) % 3
    assert model.answer_quiz(wrong) is True
    assert model.quiz_mode is None and model.fuse_quiz is None
    assert model.fuse_kind == "peroxide"
    assert model.fuse_timer == pytest.approx(3.0)
    assert model.quiz_timer == 0.0
    assert model.stats["fuse_disarms"] == 0
    assert model.score == 2  # 只算吃 PEROX 的 2 分
    events = model.pop_events()
    wrong_ev = next(e for e in events if e["kind"] == "fuse_quiz_result")
    assert wrong_ev["correct"] is False and wrong_ev["reason"] == "answer"
    assert wrong_ev["qid"] == "p63" and wrong_ev["fuse"] == "peroxide"
    assert wrong_ev["remaining"] == pytest.approx(3.0)
    assert "p63" in model._quiz_used

    # 再吃叠氮化物：换成叠氮引信并弹新的拆弹题，优先顺位换到 p64
    model.foods.append(FieldItem("food", "AZIDO", 11, 11))
    model.step()
    assert model.fuse_kind == "azide"
    assert model.fuse_timer == pytest.approx(2.2)
    assert model.quiz_mode == "fuse"
    q2 = model.fuse_quiz["question"]
    assert q2.id == "p64"
    assert model.quiz_timer == pytest.approx(10.0)
    assert model.score == 2 + 4

    # 答对：拆除引信、+2 分、累计拆弹统计、发出结果事件
    model.pop_events()
    assert model.answer_quiz(q2.answer) is True
    assert model.quiz_mode is None and model.fuse_quiz is None
    assert model.fuse_kind is None
    assert model.fuse_timer == 0.0 and model.fuse_total == 0.0
    assert model.quiz_timer == 0.0
    assert model.stats["fuse_disarms"] == 1
    assert model.score == 6 + 2
    events = model.pop_events()
    assert "fuse_disarm" in [e["kind"] for e in events]
    disarm = next(e for e in events if e["kind"] == "fuse_disarm")
    assert disarm["reason"] == "quiz"
    result = next(e for e in events if e["kind"] == "fuse_quiz_result")
    assert result["correct"] is True and result["reason"] == "answer"
    assert result["qid"] == "p64" and result["fuse"] == "azide"
    assert result["score"] == 2
    # 拆弹后对局恢复推进
    model.update(0.5)
    assert model.time == pytest.approx(0.5)
    assert model.fuse_kind is None
    assert model.answer_quiz(0) is False


def test_fuse_quiz_timeout_skip_and_disabled() -> None:
    # 超时：按答错处理，引信从剩余时间继续
    model = make_model(fuse_quiz_settings())
    model.foods.append(FieldItem("food", "PEROX", 10, 11))
    model.step()
    model.pop_events()
    model.update(9.5)
    assert model.quiz_mode == "fuse"
    assert model.quiz_timer == pytest.approx(0.5)
    assert model.fuse_timer == pytest.approx(3.0)
    assert model.time == 0.0
    model.update(0.6)
    assert model.quiz_mode is None and model.fuse_quiz is None
    assert model.fuse_kind == "peroxide"
    assert model.fuse_timer == pytest.approx(3.0)
    assert model.time == 0.0
    events = model.pop_events()
    result = next(e for e in events if e["kind"] == "fuse_quiz_result")
    assert result["correct"] is False and result["reason"] == "timeout"
    assert result["qid"] == "p63" and result["fuse"] == "peroxide"
    assert result["remaining"] == pytest.approx(3.0)
    assert model.stats["fuse_disarms"] == 0
    model.update(0.5)
    assert model.time == pytest.approx(0.5)
    assert model.fuse_timer == pytest.approx(2.5)

    # 跳过：同样不拆弹
    model2 = make_model(fuse_quiz_settings())
    model2.foods.append(FieldItem("food", "PEROX", 10, 11))
    model2.step()
    model2.pop_events()
    assert model2.skip_quiz("skip") is True
    assert model2.quiz_mode is None
    assert model2.fuse_kind == "peroxide"
    assert model2.fuse_timer == pytest.approx(3.0)
    result = next(e for e in model2.pop_events() if e["kind"] == "fuse_quiz_result")
    assert result["correct"] is False and result["reason"] == "skip"
    assert model2.skip_quiz() is False

    # 关闭拆弹答题：只起引信，不弹题、不冻结
    model3 = make_model()
    model3.foods.append(FieldItem("food", "PEROX", 10, 11))
    model3.step()
    assert model3.fuse_kind == "peroxide"
    assert model3.fuse_quiz is None and model3.quiz_mode is None
    assert model3.quiz_timer == 0.0
    model3.update(0.2)
    assert model3.fuse_timer == pytest.approx(2.8)
    assert model3.time == pytest.approx(0.2)


# ------------------------------------------------------------------ 复活考核


def revive_settings() -> dict[str, Any]:
    settings = bare_settings()
    settings["quiz"]["revive_enabled"] = True
    return settings


def test_revive_enters_freezes_and_success_restores_safely() -> None:
    model = make_model(revive_settings(), initial_length=8)
    # 场上摆放多种障碍与负面状态，验证安全落点与状态清理
    model.obstacles = [Obstacle(12, y, 0) for y in range(model.rows)]
    model.obstacles.append(Obstacle(10, 11, 0))
    model.hazards.append(HazardItem("p4", "P4", 15, 11))
    model.opponents.append(
        OpponentSnake(
            cells=[(20, 11), (21, 11), (22, 11), (23, 11), (24, 11)],
            ions=["Na"] * 5,
            direction=(1, 0),
        )
    )
    model.element_chips.append(FieldItem("element", "6", 8, 11))
    model.clouds.append(GasCloud("cl2", 30.0, 11.0, 2.0, 20.0, 20.0))
    model.fuse_kind = "peroxide"
    model.fuse_timer = 2.0
    model.fuse_total = 3.0
    model.consuming_timer = 3.0
    model.burning_timer = 2.0
    model.flammable_timer = 2.0
    model.toxicity = 85.0
    model.inert_pressure = 1.5
    model.pressure = float(model.cfg["pressure"]["max"])
    temp_cfg = model.cfg["temperature"]
    model.temp = float(temp_cfg["max"]) + 50.0

    # 撞左墙阵亡 → 进入复活考核而非直接结算
    set_snake(model, [(0, 11), (1, 11), (2, 11)], direction=DIR_LEFT)
    model.pop_events()
    model.step()
    assert model.state == "running"
    assert model.quiz_mode == "revive"
    assert model.revive_used == 1
    rq = model.revive_quiz
    assert isinstance(rq, dict)
    questions = rq["questions"]
    assert len(questions) == 3 and len({q.id for q in questions}) == 3
    assert rq["index"] == 0 and rq["correct"] == 0 and rq["wrong"] == 0
    assert rq["needed"] == 2 and rq["total"] == 3
    assert rq["time_seconds"] == pytest.approx(12.0)
    assert rq["reason"] == "wall"
    assert model.quiz_time_limit == pytest.approx(12.0)
    assert model.quiz_timer == pytest.approx(12.0)
    assert model.current_quiz_question() is questions[0]
    prompt = next(e for e in model.pop_events() if e["kind"] == "revive_prompt")
    assert prompt["reason"] == "wall"
    assert prompt["total"] == 3 and prompt["needed"] == 2
    assert prompt["seconds"] == pytest.approx(12.0)
    assert (prompt["x"], prompt["y"]) == (0, 11)
    blocked = model._revive_blocked_cells()

    # 冻结：答题期间只走倒计时
    model.protect_timer = 4.0
    coords_before = coords_of(model)
    model.update(1.0)
    assert model.quiz_timer == pytest.approx(11.0)
    assert model.time == 0.0
    assert model.fuse_timer == pytest.approx(2.0)
    assert model.burning_timer == pytest.approx(2.0)
    assert model.protect_timer == pytest.approx(4.0)
    assert coords_of(model) == coords_before
    assert model.state == "running" and model.quiz_mode == "revive"

    # 非法输入不推进
    assert model.answer_quiz(9) is False
    assert model.answer_quiz("x") is False
    assert model.revive_quiz is rq and rq["index"] == 0

    # 第 1 题答对
    assert model.answer_quiz(questions[0].answer) is True
    assert rq["index"] == 1 and rq["correct"] == 1 and rq["wrong"] == 0
    assert model.quiz_timer == pytest.approx(12.0)
    ev = next(e for e in model.pop_events() if e["kind"] == "revive_answer")
    assert ev["correct"] is True and ev["reason"] == ""
    assert ev["qid"] == questions[0].id
    assert ev["index"] == 0 and ev["total"] == 3
    assert ev["correct_count"] == 1 and ev["wrong_count"] == 0
    assert ev["needed"] == 2 and (ev["x"], ev["y"]) == (0, 11)

    # 第 2 题答错，仍可继续
    wrong1 = (questions[1].answer + 1) % 3
    assert model.answer_quiz(wrong1) is True
    assert rq["index"] == 2 and rq["correct"] == 1 and rq["wrong"] == 1
    assert model.quiz_timer == pytest.approx(12.0)
    ev = next(e for e in model.pop_events() if e["kind"] == "revive_answer")
    assert ev["correct"] is False and ev["correct_count"] == 1
    assert ev["wrong_count"] == 1 and ev["index"] == 1
    assert model.quiz_mode == "revive"

    # 第 3 题答对：答够 2 题，复活成功
    model.catalyst_timer = 0.0
    assert model.answer_quiz(questions[2].answer) is True
    assert model.quiz_mode is None and model.revive_quiz is None
    assert model.quiz_timer == 0.0
    assert model.state == "running"
    assert model.stats["revives"] == 1
    events = model.pop_events()
    last_answer = next(
        e
        for e in events
        if e["kind"] == "revive_answer" and e["qid"] == questions[2].id
    )
    assert last_answer["correct"] is True
    assert last_answer["correct_count"] == 2 and last_answer["index"] == 2
    success = next(e for e in events if e["kind"] == "revive_success")
    assert success["grace"] == pytest.approx(3.0)

    # 还原为初始长度（≥6），方向朝右、蛇身连续且落在安全位置
    assert model.length == 8
    assert model.direction == DIR_RIGHT
    coords = coords_of(model)
    assert len(coords) == 8
    ys = {y for _, y in coords}
    assert len(ys) == 1
    assert [x for x, _ in coords] == list(range(coords[0][0], coords[0][0] - 8, -1))
    assert all(0 <= x < model.cols and 0 <= y < model.rows for x, y in coords)
    assert set(coords).isdisjoint(blocked)
    assert (success["x"], success["y"]) == coords[0]

    # 随身引信与负面状态被清空
    assert model.fuse_kind is None
    assert model.fuse_timer == 0.0 and model.fuse_total == 0.0
    assert model.fuse_quiz is None
    assert model.consuming_timer == 0.0
    assert model.burning_timer == 0.0 and model.flammable_timer == 0.0
    assert model.toxicity == pytest.approx(
        float(model.cfg["toxicity"].get("start", 0.0))
    )
    assert model.poison_tick == 0.0
    assert model.pressure == pytest.approx(float(model.cfg["pressure"]["min"]))
    assert model.inert_pressure == 0.0
    assert model.temp == pytest.approx(float(temp_cfg["comfort_max"]))
    assert model.revive_grace_timer == pytest.approx(3.0)
    assert model.stats["max_length"] >= 8
    assert model.hit_cooldown == 0.0 and model.move_acc == 0.0

    # 每局仅 1 次：无敌结束后再次阵亡直接结算
    model.revive_grace_timer = 0.0
    model.pop_events()
    model._game_over("self")
    assert model.state == "game_over"
    assert model.game_over_reason == "self"
    assert model.revive_quiz is None
    assert model.revive_used == 1
    assert model.stats["revives"] == 1
    assert event_kinds(model) == ["game_over"]


def test_revive_restores_at_least_min_length_and_clears_fuse() -> None:
    model = make_model(revive_settings(), initial_length=4)
    assert model._initial_length == 4
    model.fuse_kind = "azide"
    model.fuse_timer = 1.5
    model.fuse_total = 2.2
    model.pop_events()
    model._game_over("wall")
    assert model.quiz_mode == "revive"
    rq = model.revive_quiz
    questions = rq["questions"]
    for question in questions[:2]:
        assert model.answer_quiz(question.answer) is True
    assert model.revive_quiz is None
    assert model.length == 6  # max(6, 初始长度 4)
    assert model.fuse_kind is None and model.fuse_timer == 0.0
    assert model.stats["revives"] == 1
    assert model.revive_grace_timer == pytest.approx(3.0)
    # 按右方向继续前进不会立刻撞墙
    coords_before = coords_of(model)
    model.update(0.2)
    assert model.time == pytest.approx(0.2)
    assert model.revive_grace_timer == pytest.approx(2.8)
    assert model.state == "running" or model.length > 0
    assert model.head.x >= coords_before[0][0]


def test_revive_failure_paths_wrong_answers_and_skip() -> None:
    # ① 连错两题：剩余 1 题且 0 对 → 提前判失败
    model = make_model(revive_settings())
    model.pop_events()
    model._game_over("poison")
    assert model.quiz_mode == "revive"
    questions = model.revive_quiz["questions"]
    model.pop_events()
    for idx in (0, 1):
        wrong = (questions[idx].answer + 1) % 3
        assert model.answer_quiz(wrong) is True
    assert model.quiz_mode is None and model.revive_quiz is None
    assert model.state == "game_over"
    assert model.game_over_reason == "poison"
    assert model.quiz_timer == 0.0
    assert model.stats["revives"] == 0
    assert model.revive_used == 1
    events = model.pop_events()
    answers = [e for e in events if e["kind"] == "revive_answer"]
    assert len(answers) == 2
    assert all(e["correct"] is False for e in answers)
    assert [e["index"] for e in answers] == [0, 1]
    assert [e["wrong_count"] for e in answers] == [1, 2]
    failed = next(e for e in events if e["kind"] == "revive_failed")
    assert failed["reason"] == "poison"
    # 结算后再次 _game_over 不会重复发事件
    model._game_over("wall")
    assert model.game_over_reason == "poison"
    assert model.pop_events() == []

    # ② 答对 1 题后连错两题：剩余题数用尽 → 失败
    model2 = make_model(revive_settings())
    model2._game_over("self")
    qs2 = model2.revive_quiz["questions"]
    model2.pop_events()
    assert model2.answer_quiz(qs2[0].answer) is True
    assert model2.answer_quiz((qs2[1].answer + 1) % 3) is True
    assert model2.quiz_mode == "revive"
    assert model2.answer_quiz((qs2[2].answer + 1) % 3) is True
    assert model2.state == "game_over"
    assert model2.game_over_reason == "self"
    events2 = model2.pop_events()
    failed2 = next(e for e in events2 if e["kind"] == "revive_failed")
    assert failed2["reason"] == "self"
    assert model2.revive_quiz is None and model2.stats["revives"] == 0
    assert model2.length == 4  # 未复活，长度不变

    # ③ 跳过与答对混合：跳过计错
    model3 = make_model(revive_settings())
    model3._game_over("wall")
    qs3 = model3.revive_quiz["questions"]
    model3.pop_events()
    assert model3.skip_quiz("skip") is True
    assert model3.quiz_mode == "revive"
    assert model3.revive_quiz["index"] == 1 and model3.revive_quiz["wrong"] == 1
    assert model3.answer_quiz(qs3[1].answer) is True
    assert model3.revive_quiz["index"] == 2 and model3.revive_quiz["correct"] == 1
    assert model3.skip_quiz() is True
    assert model3.state == "game_over"
    events3 = model3.pop_events()
    answers3 = [e for e in events3 if e["kind"] == "revive_answer"]
    # 鼠标/数字键作答不带 reason，跳过带 "skip"
    assert [e["reason"] for e in answers3] == ["skip", "", "skip"]
    assert any(e["kind"] == "revive_failed" for e in events3)


def test_revive_timeout_via_update_advances_and_fails() -> None:
    model = make_model(revive_settings())
    model.pop_events()
    model._game_over("wall")
    questions = model.revive_quiz["questions"]
    model.pop_events()
    model.update(12.1)
    assert model.quiz_mode == "revive"
    assert model.revive_quiz["index"] == 1
    assert model.revive_quiz["wrong"] == 1
    assert model.quiz_timer == pytest.approx(12.0)
    ev = next(e for e in model.pop_events() if e["kind"] == "revive_answer")
    assert ev["correct"] is False and ev["reason"] == "timeout"
    assert ev["qid"] == questions[0].id
    assert model.time == 0.0
    model.update(12.1)
    assert model.state == "game_over"
    assert model.game_over_reason == "wall"
    assert model.quiz_mode is None and model.revive_quiz is None
    assert model.quiz_timer == 0.0
    assert model.stats["revives"] == 0
    events = model.pop_events()
    assert any(
        e["kind"] == "revive_answer" and e["reason"] == "timeout" for e in events
    )
    assert any(e["kind"] == "revive_failed" for e in events)


def test_revive_disabled_keeps_direct_game_over() -> None:
    model = make_model()
    model.pop_events()
    set_snake(model, [(0, 5), (1, 5), (2, 5), (3, 5)], direction=DIR_LEFT)
    model.step()
    assert model.state == "game_over"
    assert model.game_over_reason == "wall"
    assert model.revive_quiz is None and model.revive_used == 0
    assert model.stats["revives"] == 0
    assert event_kinds(model) == ["game_over"]


def test_revive_grace_blocks_damage_then_expires() -> None:
    model = make_model(revive_settings())
    model._game_over("wall")
    questions = model.revive_quiz["questions"]
    assert model.answer_quiz(questions[0].answer) is True
    assert model.answer_quiz(questions[1].answer) is True
    assert model.revive_quiz is None
    assert model.length == 6
    assert model.revive_grace_timer == pytest.approx(3.0)
    model.pop_events()

    # 无敌期间：截断无效、消耗不启动、长度判负无效、阵亡直接忽略
    model._apply_tier(1)
    assert model.length == 6
    assert model.pop_events() == []
    model._apply_tier(2)
    assert model.length == 6
    assert model.consuming_timer == 0.0
    assert model.pop_events() == []
    set_snake(model, [(10, 11), (11, 11)], direction=DIR_RIGHT)
    assert model._check_length_lost() is False
    assert model.state == "running"
    model._game_over("self")
    assert model.state == "running"
    assert model.revive_quiz is None
    assert model.revive_used == 1
    assert model.pop_events() == []

    # 无敌计时随 update 递减
    set_snake(model, [(15, 11), (14, 11), (13, 11), (12, 11), (11, 11), (10, 11)])
    model.update(1.0)
    assert model.revive_grace_timer == pytest.approx(2.0)
    assert model.time == pytest.approx(1.0)
    assert model.state == "running"

    # 归零后恢复正常判定：可被截断，再次阵亡直接结算
    model._update_timers(2.5)
    assert model.revive_grace_timer == 0.0
    set_snake(model, [(15, 11), (14, 11), (13, 11), (12, 11), (11, 11), (10, 11)])
    model.pop_events()
    model._apply_tier(1)
    assert model.length < 6
    assert any(e["kind"] == "truncate" for e in model.pop_events())
    model.revive_grace_timer = 0.0
    model._game_over("wall")
    assert model.state == "game_over"
    assert model.game_over_reason == "wall"
    assert event_kinds(model) == ["game_over"]


def test_revive_fallback_position_clears_blockers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = make_model(revive_settings())
    model._initial_length = 9
    model.obstacles = [Obstacle(5, 11, 0)]
    model.hazards = [HazardItem("p4", "P4", 6, 11)]
    model.element_chips = [
        FieldItem("element", "8", 2, 11),
        FieldItem("element", "1", 8, 11),
    ]
    model.opponents = [
        OpponentSnake(cells=[(3, 11), (4, 11)], ions=["Na", "Cl"], direction=(1, 0))
    ]
    monkeypatch.setattr(
        model,
        "_revive_blocked_cells",
        lambda: {(x, y) for x in range(model.cols) for y in range(model.rows)},
    )
    model._restore_after_revive()
    expected = [(9 - i, 11) for i in range(9)]
    assert coords_of(model) == expected
    assert model.direction == DIR_RIGHT
    assert model.obstacles == []
    assert model.hazards == []
    assert model.element_chips == []
    assert model.opponents == []
    assert model.revive_grace_timer == pytest.approx(3.0)
    assert model.stats["max_length"] >= 9


# ------------------------------------------------------------------ 统计快照


def test_round5_stats_keys_exist_in_fresh_model_and_run_stats() -> None:
    model = make_model()
    assert model.stats["fuse_disarms"] == 0
    assert model.stats["revives"] == 0
    assert model.stats["elements_collected"] == 0
    stats = model.run_stats()
    assert stats["fuse_disarms"] == 0
    assert stats["revives"] == 0
    assert stats["elements_collected"] == 0
    assert "fuse_kind" not in stats
