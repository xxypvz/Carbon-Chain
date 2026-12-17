"""science 静态数据单元测试：118 元素、周期表布局、化学史事件、化学家条件与科普条。"""

from __future__ import annotations

from src.modules import achievements, quiz, science
from src.modules.config_store import DEFAULT_SETTINGS

LANTHANIDES = set(range(57, 72))
ACTINIDES = set(range(89, 104))


def test_elements_cover_all_118_with_valid_fields() -> None:
    elements = science.ELEMENTS
    assert sorted(elements) == list(range(1, 119))
    symbols = [e.symbol for e in elements.values()]
    assert len(set(symbols)) == 118
    for z, item in elements.items():
        assert item.z == z
        assert item.symbol and item.symbol.isalpha()
        assert item.en and item.en.isascii()
        assert item.category in science.CATEGORY_COLORS, (z, item.category)
        assert item.mass >= z, (z, item.mass)
        assert 1 <= item.period <= 7
        # 中英文显示名始终非空；无中文名时回退英文名
        assert science.element_display_name(z, "zh")
        assert science.element_display_name(z, "en") == item.en
        if item.zh:
            assert science.element_display_name(z, "zh") == item.zh
        else:
            assert science.element_display_name(z, "zh") == item.en
        if item.group == 0:
            assert z in LANTHANIDES or z in ACTINIDES
        else:
            assert 1 <= item.group <= 18
    # 超重元素留空中文名以规避字体缺字
    assert elements[104].zh == ""
    assert science.element_display_name(118, "zh") == "Oganesson"
    assert science.element(0) is None and science.element(119) is None
    assert science.element_display_name(999, "zh") == "999"


def test_core_and_noncore_partition_and_layout() -> None:
    core = list(science.CORE_ELEMENTS)
    noncore = list(science.NONCORE_ELEMENTS)
    assert len(core) == 36 and len(set(core)) == 36
    assert len(noncore) == 82 and len(set(noncore)) == 82
    assert set(core).isdisjoint(noncore)
    assert sorted(set(core) | set(noncore)) == list(range(1, 119))
    for z in core:
        assert science.ELEMENTS[z].is_core
    for z in noncore:
        assert not science.ELEMENTS[z].is_core

    cells: dict[tuple[int, int], int] = {}
    for z in range(1, 119):
        row, col = science.layout_cell(z)
        assert 0 <= col <= 17, (z, row, col)
        assert (row, col) not in cells, (z, cells[(row, col)])
        cells[(row, col)] = z
        if z in LANTHANIDES:
            assert row == 7 and 2 <= col <= 16
        elif z in ACTINIDES:
            assert row == 8 and 2 <= col <= 16
        else:
            assert 0 <= row <= 6
    assert science.layout_cell(1) == (0, 0)
    assert science.layout_cell(2) == (0, 17)
    assert science.layout_cell(118) == (6, 17)
    assert science.layout_cell(57) == (7, 2)
    assert science.layout_cell(89) == (8, 2)


def test_history_events_valid_and_cover_every_noncore_element() -> None:
    events = science.HISTORY_EVENTS
    assert len(events) == 12
    assert len({e.id for e in events}) == 12
    assert science.EVENT_BY_ID == {e.id: e for e in events}
    covered: set[int] = set()
    for evt in events:
        assert evt.year and evt.id
        assert evt.title_zh and evt.title_en and evt.title_zh != evt.title_en
        assert evt.blurb_zh and evt.blurb_en and evt.blurb_zh != evt.blurb_en
        assert evt.title("zh") == evt.title_zh
        assert evt.title("en") == evt.title_en
        assert evt.blurb("en") == evt.blurb_en
        assert len(set(evt.elements)) == len(evt.elements)
        assert all(z in science.ELEMENTS for z in evt.elements)
        assert evt.required_hits == 2
        assert 1 <= evt.required_hits <= len(evt.elements)
        # 关联元素不能太早凑齐：至少比触发门槛多出一项
        assert len(evt.elements) > evt.required_hits
        assert evt.min_time >= 30.0
        assert evt.min_score >= 12
        assert evt.min_level >= 2
        covered.update(evt.elements)
    # 每个非核心元素至少出现在一个史实事件里，保证整面周期表都可点亮
    assert set(science.NONCORE_ELEMENTS) <= covered
    assert set(range(1, 119)) <= covered | set(science.CORE_ELEMENTS)


def test_chemists_conditions_and_portraits() -> None:
    chemists = science.CHEMISTS
    assert len(chemists) == 14
    assert len({c.id for c in chemists}) == 14
    assert science.CHEMIST_BY_ID == {c.id: c for c in chemists}
    eq_ids = {str(eq["id"]) for eq in DEFAULT_SETTINGS["equations"]}
    quiz_ids = {pid for pid, _ in quiz.CURATED_ANSWERS}
    for c in chemists:
        assert c.zh and c.en and c.zh != c.en
        assert c.bio_zh and c.bio_en and c.bio_zh != c.bio_en
        assert c.years
        assert c.name("zh") == c.zh and c.name("en") == c.en
        assert c.bio("zh") == c.bio_zh and c.bio("en") == c.bio_en
        assert len(c.conditions) == 3
        path = science.portrait_path(c)
        assert path is not None and path.is_file(), c.id
        assert path.suffix == ".jpg"
        for cond in c.conditions:
            kind = cond["kind"]
            targets = cond["targets"]
            assert kind in {"elements", "equations", "quiz", "history"}
            assert targets
            assert 1 <= cond["need"] <= len(targets)
            if kind == "elements":
                assert all(
                    isinstance(z, int) and z in science.ELEMENTS for z in targets
                )
            elif kind == "equations":
                assert all(eq in eq_ids for eq in targets), targets
            elif kind == "quiz":
                assert all(q in quiz_ids for q in targets), targets
            else:
                assert all(e in science.EVENT_BY_ID for e in targets), targets


def test_hazard_tips_bilingual() -> None:
    assert set(science.HAZARD_TIPS) == {"peroxide", "azide"}
    for tip in science.HAZARD_TIPS.values():
        assert tip["zh"] and tip["en"]
        assert tip["zh"] != tip["en"]


def test_group_label_and_series_names() -> None:
    assert science.group_label(26) == "8"
    assert science.group_label(8) == "16"
    assert science.group_label(57, "zh") == "镧系"
    assert science.group_label(57, "en") == "Lanthanide"
    assert science.group_label(92, "zh") == "锕系"
    assert science.group_label(92, "en") == "Actinide"
    assert science.group_label(0) == ""


def test_condition_progress_and_chemist_unlock_flow() -> None:
    state = achievements.new_state()
    boyle = science.CHEMIST_BY_ID["boyle"]
    progress = science.chemist_progress(state, boyle)
    assert [p["kind"] for p in progress] == ["elements", "quiz", "history"]
    assert all(
        p["got"] == 0 and p["need"] >= 1 and p["done"] is False for p in progress
    )
    assert science.chemist_ready(state, boyle) is False

    state["collection"]["elements"] = {"1": "2026-01-01", "8": "2026-01-02"}
    state["collection"]["quiz"] = {"p39": "2026-01-03"}
    progress = science.chemist_progress(state, boyle)
    assert progress[0]["got"] == 2 and progress[0]["done"] is True
    assert progress[1]["done"] is True
    assert progress[2]["done"] is False
    assert science.chemist_ready(state, boyle) is False
    state["collection"]["events"] = {"boyle_1661": "2026-01-04"}
    assert science.chemist_ready(state, boyle) is True
    assert achievements.sync_chemists(state) == ["boyle"]

    # 方程式条件走图鉴计数，且容错字符串与非法值；quiz 条件需答对才记录
    davy = science.CHEMIST_BY_ID["davy"]
    state["collection"]["elements"].update({"11": "x", "19": "x"})
    state["collection"]["quiz"]["p53"] = "x"
    state["codex"] = {"kcl": 0}
    cond_eq = davy.conditions[1]
    assert science.condition_progress(cond_eq, state)["done"] is False
    state["codex"] = {"kcl": "bad", "nacl": "3"}
    prog = science.condition_progress(cond_eq, state)
    assert prog == {"kind": "equations", "got": 1, "need": 1, "done": True}
    assert science.chemist_ready(state, davy) is True

    # 进度封顶不超过 need；非 dict 存档容错
    capped = science.condition_progress(
        {"kind": "elements", "targets": [1, 2, 3], "need": 1},
        {"collection": {"elements": {"1": "x", "2": "x", "3": "x"}}},
    )
    assert capped["got"] == 1 and capped["done"] is True
    assert science.chemist_ready("bad", boyle) is False
