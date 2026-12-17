"""成就模块单元测试：定义完整性、存档清理、判定/解锁顺序与累计计数。"""

from __future__ import annotations

from datetime import datetime, timezone

from src.modules import achievements as ach


def test_definition_table_is_complete_and_unique() -> None:
    defs = ach.DEFINITIONS
    assert len(defs) == 39
    ids = [d.id for d in defs]
    assert len(set(ids)) == 39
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
        "run": 11,
        "source": 4,
        "event": 4,
        "cumulative": 20,
    }
    # 得分家 15 级全部按累计总得分判定
    assert len(ach.SCORE_TIER_IDS) == 15
    for aid in ach.SCORE_TIER_IDS:
        definition = ach.DEF_BY_ID[aid]
        assert definition.category == "cumulative"
        assert definition.stat == "total_score"
        assert definition.scope == "cumulative"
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
        "certs": {},
        "collection": {
            "elements": {},
            "events": {},
            "chemists": {},
            "hazards": {},
            "quiz": {},
            "elements_complete": "",
        },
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
    # 旧档没有 total_score，按已解锁的 score_10 折算为 10
    assert cleaned["counters"]["total_score"] == 10
    assert cleaned["codex"] == {"kcl": 4}
    assert cleaned["certs"] == {}
    assert cleaned["collection"] == ach.new_collection()
    assert "extra" not in cleaned


def test_sanitize_collection_filters_bad_entries() -> None:
    raw = {
        "collection": {
            "elements": {
                "1": "2026-01-01",
                "118": "",
                "0": "x",
                "119": "x",
                "bad": "x",
                "H": "x",
            },
            "events": {"boyle_1661": "2026-01-02", "nope": "x"},
            "chemists": {"boyle": "2026-01-03", "nope": "x"},
            "hazards": {"peroxide": "2026-01-04", "unknown": "x"},
            "quiz": {"p1": "t", "eq_kcl": "t", "p39": "t", "bad": "t", "p": "t"},
            "elements_complete": "2026-02-03T04:05:06+00:00",
        }
    }
    coll = ach.sanitize_state(raw)["collection"]
    assert set(coll["elements"]) == {"1", "118"}
    assert coll["elements"]["1"] == "2026-01-01" and coll["elements"]["118"] == "1"
    assert coll["events"] == {"boyle_1661": "2026-01-02"}
    assert coll["chemists"] == {"boyle": "2026-01-03"}
    assert coll["hazards"] == {"peroxide": "2026-01-04"}
    assert set(coll["quiz"]) == {"p1", "eq_kcl", "p39"}
    assert coll["elements_complete"] == "2026-02-03"
    bad = ach.sanitize_collection(["nope"])
    assert bad == ach.new_collection()


def test_record_collection_and_sync_chemists() -> None:
    state = ach.new_state()
    assert ach.record_element(state, 0) is False
    assert ach.record_element(state, 119) is False
    assert ach.record_element(state, "bad") is False
    assert ach.record_element(state, 8, stamp="2026-12-15T01:00:00+00:00") is True
    assert ach.record_element(state, 8, stamp="2026-12-16T01:00:00+00:00") is False
    assert ach.element_lit(state, 8) is True
    assert ach.element_lit(state, 1) is False

    assert ach.record_event(state, "nope") is False
    assert (
        ach.record_event(state, "boyle_1661", stamp="2026-12-15T02:00:00+00:00") is True
    )
    assert ach.record_event(state, "boyle_1661") is False
    assert ach.event_seen(state, "boyle_1661") is True
    assert ach.event_seen(state, "curie_1898") is False

    assert ach.record_hazard(state, "nope") is False
    assert (
        ach.record_hazard(state, "peroxide", stamp="2026-12-15T03:00:00+00:00") is True
    )
    assert ach.record_hazard(state, "peroxide") is False

    assert ach.record_quiz_correct(state, "bad") is False
    assert (
        ach.record_quiz_correct(state, "p39", stamp="2026-12-15T04:00:00+00:00") is True
    )
    assert ach.record_quiz_correct(state, "p39") is False
    assert ach.record_quiz_correct(state, "eq_kcl") is True

    # 波义耳：点亮 2 个关联元素（1/8/17 中 2 个）+ 答对 p39 + 收录 boyle_1661
    assert ach.sync_chemists(state) == []
    ach.record_element(state, 1, stamp="2026-12-15T05:00:00+00:00")
    added = ach.sync_chemists(state, stamp="2026-12-15T06:00:00+00:00")
    assert added == ["boyle"]
    assert state["collection"]["chemists"]["boyle"] == "2026-12-15T06:00:00+00:00"
    assert ach.sync_chemists(state) == []

    # 集齐 118 个元素时记录完成日期，只写一次
    state2 = ach.new_state()
    for z in range(1, 119):
        ach.record_element(state2, z, stamp="2026-12-15T08:09:10+00:00")
    assert state2["collection"]["elements_complete"] == "2026-12-15"
    stamp = state2["collection"]["elements_complete"]
    ach.record_element(state2, 1, stamp="2027-01-01T00:00:00+00:00")
    assert state2["collection"]["elements_complete"] == stamp
    assert len(state2["collection"]["elements"]) == 118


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
    assert counters["total_score"] == 20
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
    assert counters["total_score"] == 25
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
    assert counters["total_score"] == 145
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


def test_families_cover_all_definitions_with_2_to_4_tiers() -> None:
    assert len(ach.FAMILIES) == 8
    assert [f.id for f in ach.FAMILIES] == [
        "score",
        "chain",
        "flask",
        "ladder",
        "infinity",
        "drop",
        "spark",
        "medal",
    ]
    seen: list[str] = []
    for family in ach.FAMILIES:
        assert family.id in ach.FAMILY_BY_ID
        if family.id == "score":
            assert len(family.levels) == 15
        else:
            assert 2 <= len(family.levels) <= 4
        assert family.motif in ach.BADGE_MOTIF_COLORS
        for aid in family.levels:
            assert aid in ach.DEF_BY_ID
            assert ach.FAMILY_OF_ID[aid] == family.id
            assert ach.BADGE_MOTIFS[aid] == family.motif
            assert ach.family_of(aid) == family
            seen.append(aid)
    assert len(seen) == len(set(seen)) == len(ach.DEFINITIONS) == 39
    assert set(ach.BADGE_MOTIFS) == set(ach.DEF_BY_ID)
    assert [ach.tier_of(aid) for aid in ach.FAMILIES[0].levels] == list(range(1, 16))
    assert ach.tier_of(ach.FAMILIES[1].levels[-1]) == 4
    # 等级配色：铜 / 银 / 金 / 铂金 四色互不相同
    colors = [ach.tier_color(k) for k in (1, 2, 3, 4)]
    assert len(set(colors)) == 4
    # Lv.5–8 钻石 / Lv.9–12 星耀 / Lv.13–15 传奇
    assert ach.tier_color(5) == ach.tier_color(8) == (120, 230, 255)
    assert ach.tier_color(9) == ach.tier_color(12) == (196, 150, 255)
    assert ach.tier_color(13) == ach.tier_color(15) == (255, 122, 102)
    assert ach.tier_color(99) == colors[0]
    assert ach.tier_color(0) == colors[0]


def test_score_family_curve_and_cumulative_live_total() -> None:
    targets = [ach.score_target(n) for n in range(1, 16)]
    assert targets == [5 * n * (n + 1) for n in range(1, 16)]
    assert targets[0] == 10 and targets[-1] == 1200
    assert targets == sorted(targets)
    assert [ach.DEF_BY_ID[aid].target for aid in ach.SCORE_TIER_IDS] == targets
    assert ach.score_target(0) == 10

    state = ach.new_state()
    # 局中实时累计：本局得分 + 历史总得分共用同一曲线
    assert ach.evaluate(state, {"score": 35}) == ["score_10", "score_30"]
    assert ach.progress_value(state, ach.DEF_BY_ID["score_60"], {"score": 35}) == 35
    # 已有历史总分 130 + 本局 25 = 155 → 解锁 150 级
    state["counters"]["total_score"] = 130
    ready = ach.evaluate(state, {"score": 25})
    assert "score_150" in ready and "score_210" not in ready
    # 结算已写入 counters 后 live_total=False 不再重复加本局得分
    state2 = ach.new_state()
    ach.record_run(state2, {"score": 35})
    assert state2["counters"]["total_score"] == 35
    assert (
        ach.progress_value(
            state2, ach.DEF_BY_ID["score_10"], {"score": 35}, live_total=False
        )
        == 35
    )
    assert ach.evaluate(state2, {"score": 35}, live_total=False) == [
        "score_10",
        "score_30",
    ]
    # 单局 1200 也不越级解锁最高阶以下的全部等级
    big = ach.evaluate(ach.new_state(), {"score": 1200})
    assert big == list(ach.SCORE_TIER_IDS)


def test_medal_level_maps_legacy_unlocked_save_without_loss() -> None:
    # 旧存档只记录 unlocked 成就 id：按 id 直接映射到勋章等级
    legacy = {
        "unlocked": {
            "score_10": "2026-01-01T00:00:00+00:00",
            "score_30": "2026-01-02T00:00:00+00:00",
            "carbon_c8": "2026-01-03T00:00:00+00:00",
            "equation_5": "2026-01-04T00:00:00+00:00",
        },
        "counters": {"runs": 3, "total_food": 40},
        "codex": {"kcl": 2},
    }
    state = ach.sanitize_state(legacy)
    assert set(state["unlocked"]) == set(legacy["unlocked"])
    assert ach.medal_level(state, "score") == 2  # 银
    assert ach.medal_level(state, "chain") == 4  # 仅最高阶铜/银/金未解锁也按最高阶计
    assert ach.medal_level(state, "flask") == 1
    assert ach.medal_level(state, "ladder") == 0
    assert ach.medal_level(state, "medal") == 0
    assert ach.medal_level({}, "score") == 0
    assert ach.medal_level(state, "unknown") == 0
    # 8 个种类各自独立计数
    assert {f.id: ach.medal_level(state, f.id) for f in ach.FAMILIES} == {
        "score": 2,
        "chain": 4,
        "flask": 1,
        "ladder": 0,
        "infinity": 0,
        "drop": 0,
        "spark": 0,
        "medal": 0,
    }
    # 解锁高阶成就后等级即时提升（cum_score_100 现为 Lv.4 铂金）
    ach.unlock(state, ["score_10", "cum_score_100"], timestamp="t")
    assert ach.medal_level(state, "score") == 4
    assert ach.tier_of("cum_score_100") == 4


def test_rank_thresholds_and_certificate_sync() -> None:
    assert [r.index for r in ach.RANKS] == [1, 2, 3, 4, 5, 6, 7]
    assert [r.threshold for r in ach.RANKS] == [0, 5, 10, 15, 21, 27, 33]
    assert len(set(ach.RANK_BY_ID)) == 7
    state = ach.new_state()
    assert ach.rank_total(state) == 0
    assert ach.rank_of(state).id == "trainee"
    first = ach.sync_ranks(state, now=datetime(2026, 12, 15, 10, 30, 0))
    assert first == [{"rank": 1, "date": "2026-12-15", "no": "CC-2026-01"}]
    assert state["certs"]["trainee"] == first[0]
    assert ach.sync_ranks(state, now=datetime(2026, 12, 15, 10, 30, 0)) == []

    # chain 4 级 + ladder 1 级 = 5 → 第 2 档
    ach.unlock(state, ["carbon_c8", "chemist_lv3"], timestamp="t")
    assert ach.rank_total(state) == 5
    assert ach.rank_of(state).id == "assistant"
    second = ach.sync_ranks(state, now=datetime(2027, 1, 2, 9, 0, 0))
    assert second == [{"rank": 2, "date": "2027-01-02", "no": "CC-2027-02"}]
    assert set(state["certs"]) == {"trainee", "assistant"}

    # flask 解锁 4 级（… + cum_equations_20）+ medal 1 级 → 5 + 4 + 1 = 10
    ach.unlock(
        state,
        [
            "equation_5",
            "equation_advanced_2",
            "self_assembly",
            "cum_equations_20",
            "cum_runs_5",
        ],
    )
    assert ach.rank_total(state) == 10
    assert ach.rank_of(state).id == "chemist"
    third = ach.sync_ranks(state, now=datetime(2027, 1, 3, 9, 0, 0))
    assert [c["no"] for c in third] == ["CC-2027-03"]
    assert ach.cert_of(state, ach.RANK_BY_ID["chemist"])["rank"] == 3
    assert ach.cert_of(state, ach.RANK_BY_ID["researcher"]) is None
    assert ach.cert_of(None, ach.RANKS[0]) is None  # type: ignore[arg-type]

    # 满级：8 家族全部解锁 → 39 级 → 最高档
    ach.unlock(state, list(ach.DEF_BY_ID.keys()), timestamp="t")
    assert ach.rank_total(state) == 39
    assert ach.rank_of(state).id == "chief_chemist"
    issued = ach.sync_ranks(state, now=datetime(2028, 2, 29, 12, 0, 0))
    assert [c["rank"] for c in issued] == [4, 5, 6, 7]
    assert all(c["no"].startswith("CC-2028-") for c in issued)
    assert len(state["certs"]) == 7


def test_sanitize_certs_and_total_score_migration() -> None:
    raw = {
        "unlocked": {
            "score_10": "t",
            "score_30": "t",
            "cum_score_100": "t",
        },
        "counters": {"total_score": 0, "best_score": 40},
        "certs": {
            "trainee": {"rank": 1, "date": "2026-01-02T03:04:05", "no": "CC-2026-01"},
            "chemist": {"rank": 2, "date": "2026-01-02", "no": "CC-2026-02"},
            "assistant": "bad",
            "nope": {"rank": 1, "date": "x", "no": "y"},
            "assistant_researcher": {"rank": 4, "date": "", "no": ""},
            "researcher": {"rank": "x", "date": "2026-03-04", "no": "CC-2026-06"},
        },
    }
    cleaned = ach.sanitize_state(raw)
    assert cleaned["counters"]["total_score"] == 100
    assert cleaned["certs"] == {
        "trainee": {"rank": 1, "date": "2026-01-02", "no": "CC-2026-01"},
        "assistant_researcher": {"rank": 4, "date": "", "no": "CC-04"},
        "researcher": {"rank": 6, "date": "2026-03-04", "no": "CC-2026-06"},
    }
    # 只有最佳单局与 score_10：按最佳单局折算（55 > 10）
    raw2 = {"unlocked": {"score_10": "t"}, "counters": {"best_score": 55}}
    assert ach.sanitize_state(raw2)["counters"]["total_score"] == 55
    # 已有更高的 total_score 不被覆盖
    raw3 = {"counters": {"total_score": 200, "best_score": 40}}
    assert ach.sanitize_state(raw3)["counters"]["total_score"] == 200
    # certs 非字典时回退为空
    raw4 = {"certs": ["bad"], "unlocked": {}, "counters": {}}
    assert ach.sanitize_state(raw4)["certs"] == {}
