"""成就模块单元测试：定义完整性、存档清理、判定/解锁顺序与累计计数。"""

from __future__ import annotations

from datetime import datetime, timezone

from src.modules import achievements as ach


def test_definition_table_is_complete_and_unique() -> None:
    defs = ach.DEFINITIONS
    assert len(defs) == 27
    ids = [d.id for d in defs]
    assert len(set(ids)) == 27
    assert set(ach.DEF_BY_ID) == set(ids)
    by_category: dict[str, int] = {}
    for definition in defs:
        by_category[definition.category] = by_category.get(definition.category, 0) + 1
        assert definition.target >= 1
        assert definition.scope in ("run", "cumulative")
        if definition.category == "cumulative":
            assert definition.scope == "cumulative"
            assert definition.stat in ach.COUNTER_KEYS
        else:
            assert definition.scope == "run"
    assert by_category == {
        "run": 13,
        "source": 4,
        "event": 4,
        "cumulative": 6,
    }
    for key in (
        "score_10",
        "length_12",
        "carbon_c4",
        "chemist_lv5",
        "endless_stage_6",
        "equation_5",
        "drop_10",
        "inert_5",
        "poison_comeback",
        "redox_swallow",
        "cum_runs_5",
        "cum_credits_30",
    ):
        assert key in ach.DEF_BY_ID


def test_new_state_and_sanitize_state() -> None:
    fresh = ach.new_state()
    assert fresh == {
        "unlocked": {},
        "counters": {key: 0 for key in ach.COUNTER_KEYS},
        "codex": {},
    }
    assert ach.sanitize_state(None) == fresh
    assert ach.sanitize_state([]) == fresh
    assert ach.sanitize_state("bad") == fresh

    raw = {
        "unlocked": {
            "score_10": "2026-01-01T00:00:00+00:00",
            "length_12": "",
            "unknown_id": "x",
            5: "y",
        },
        "counters": {
            "runs": "7",
            "best_score": -3,
            "total_food": "bad",
            "best_level": 2.9,
            "junk": 99,
        },
        "codex": {"kcl": "4", "nacl": 0, "neg": -2, "bad": "x", 1: 2},
        "extra": {"a": 1},
    }
    cleaned = ach.sanitize_state(raw)
    assert cleaned["unlocked"] == {
        "score_10": "2026-01-01T00:00:00+00:00",
        "length_12": "",
    }
    assert set(cleaned["counters"]) == set(ach.COUNTER_KEYS)
    assert cleaned["counters"]["runs"] == 7
    assert cleaned["counters"]["best_score"] == 0
    assert cleaned["counters"]["total_food"] == 0
    assert cleaned["counters"]["best_level"] == 2
    assert cleaned["codex"] == {"kcl": 4}
    assert "extra" not in cleaned


def test_progress_value_run_vs_cumulative() -> None:
    state = ach.new_state()
    state["counters"]["runs"] = 4
    cum_def = ach.DEF_BY_ID["cum_runs_5"]
    score_def = ach.DEF_BY_ID["score_10"]
    assert ach.progress_value(state, cum_def, None) == 4
    assert ach.progress_value(state, cum_def, {"runs": 999}) == 4
    assert ach.progress_value(state, score_def, {"score": 17}) == 17
    assert ach.progress_value(state, score_def, {}) == 0
    assert ach.progress_value(state, score_def, None) == 0
    assert ach.progress_value(state, score_def, {"score": -5}) == 0
    assert ach.progress_value(state, score_def, {"score": "bad"}) == 0
    state["counters"]["runs"] = "bad"
    assert ach.progress_value(state, cum_def, None) == 0


def test_evaluate_returns_ready_ids_in_definition_order() -> None:
    state = ach.new_state()
    assert ach.evaluate(state, {}) == []
    run_stats = {
        "score": 10,
        "length": 12,
        "drop_eaten": 10,
        "strong_eaten": 3,
        "equations": 5,
        "level": 2,
        "max_carbon_chain": 4,
        "endless_max_stage": 1,
        "swallows": 1,
    }
    ready = ach.evaluate(state, run_stats)
    assert ready == [
        "score_10",
        "length_12",
        "carbon_c4",
        "equation_5",
        "drop_10",
        "strong_3",
        "redox_swallow",
    ]
    # 已解锁的不再返回
    ach.unlock(state, ["score_10", "drop_10"], timestamp="t")
    assert ach.evaluate(state, run_stats) == [
        "length_12",
        "carbon_c4",
        "equation_5",
        "strong_3",
        "redox_swallow",
    ]
    # 累计类来自 counters 而非本局统计
    state["counters"]["runs"] = 5
    assert "cum_runs_5" in ach.evaluate(state, {"runs": 0})
    assert ach.evaluate(state, {"runs": 99}).count("cum_runs_5") == 1


def test_unlock_adds_only_new_valid_ids_with_utc_timestamp() -> None:
    state = ach.new_state()
    added = ach.unlock(state, ["score_10", "nope", "score_10", "length_12"])
    assert added == ["score_10", "length_12"]
    assert set(state["unlocked"]) == {"score_10", "length_12"}
    stamp = state["unlocked"]["score_10"]
    parsed = datetime.fromisoformat(stamp)
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == timezone.utc.utcoffset(parsed)
    assert state["unlocked"]["length_12"] == stamp

    again = ach.unlock(
        state,
        ["score_10", "length_12", "cum_runs_5"],
        timestamp="2026-05-06T07:08:09+00:00",
    )
    assert again == ["cum_runs_5"]
    assert state["unlocked"]["cum_runs_5"] == "2026-05-06T07:08:09+00:00"
    assert state["unlocked"]["score_10"] == stamp
    assert ach.unlock(state, []) == []


def test_record_run_accumulates_counters_and_keeps_bests() -> None:
    state = ach.new_state()
    first = {
        "food_eaten": 3,
        "drop_eaten": 2,
        "crystal_eaten": 1,
        "strong_eaten": 1,
        "equations": 2,
        "credits": 5,
        "score": 20,
        "max_length": 9,
        "level": 2,
        "endless_max_stage": 3,
        "max_carbon_chain": 4,
    }
    ach.record_run(state, first)
    counters = state["counters"]
    assert counters["runs"] == 1
    assert counters["total_food"] == 7
    assert counters["total_equations"] == 2
    assert counters["total_credits"] == 5
    assert counters["best_score"] == 20
    assert counters["best_length"] == 9
    assert counters["best_level"] == 2
    assert counters["endless_best_stage"] == 3
    assert counters["best_carbon_chain"] == 4

    # 第二局更差：累计增加、最佳值不降
    second = {
        "food_eaten": 4,
        "equations": 1,
        "credits": 1,
        "score": 5,
        "max_length": 4,
        "level": 1,
        "endless_max_stage": 1,
        "max_carbon_chain": 0,
    }
    ach.record_run(state, second)
    assert counters["runs"] == 2
    assert counters["total_food"] == 11
    assert counters["total_equations"] == 3
    assert counters["total_credits"] == 6
    assert counters["best_score"] == 20
    assert counters["best_length"] == 9
    assert counters["best_level"] == 2
    assert counters["endless_best_stage"] == 3
    assert counters["best_carbon_chain"] == 4

    # 第三局刷新最佳并忽略非法值
    ach.record_run(
        state,
        {
            "score": 120,
            "max_length": "oops",
            "level": 5,
            "max_carbon_chain": 6,
            "endless_max_stage": 6,
            "food_eaten": -3,
            "credits": 10,
        },
    )
    assert counters["runs"] == 3
    assert counters["total_food"] == 11
    assert counters["best_score"] == 120
    assert counters["best_length"] == 9
    assert counters["best_level"] == 5
    assert counters["best_carbon_chain"] == 6
    assert counters["endless_best_stage"] == 6
    assert counters["total_credits"] == 16

    ready = ach.evaluate(state, {})
    assert "cum_score_100" in ready
    assert "cum_carbon_c6" in ready
    assert "cum_runs_5" not in ready
    state["counters"]["runs"] = 5
    assert "cum_runs_5" in ach.evaluate(state, {})
    assert "cum_credits_30" not in ach.evaluate(state, {})
    state["counters"]["total_credits"] = 30
    assert "cum_credits_30" in ach.evaluate(state, {})
