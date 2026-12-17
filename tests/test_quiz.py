"""quiz 题库单元测试：方程式产物题、化学性质判断题与抽题去重。"""

from __future__ import annotations

import random

from src.modules import quiz
from src.modules.config_store import DEFAULT_SETTINGS
from src.modules.i18n import TEXTS, Translator


def test_build_bank_composition_and_answers() -> None:
    bank = quiz.build_bank(DEFAULT_SETTINGS, random.Random(7))
    assert len(bank) == 80
    assert len({q.id for q in bank}) == 80
    equation_qs = [q for q in bank if q.is_equation]
    curated = [q for q in bank if not q.is_equation]
    assert len(equation_qs) == 12
    assert len(curated) == 68
    assert [q.id for q in curated] == [f"p{i}" for i in range(1, 69)]
    for question in bank:
        assert len(question.options) == 3
        assert len(set(question.options)) == 3
        assert 0 <= question.answer < 3

    # 方程式题：题干为左半式，正确项为该方程式的产物，干扰项来自其它产物
    equations = DEFAULT_SETTINGS["equations"]
    rhs_by_lhs: dict[str, str] = {}
    all_rhs: set[str] = set()
    for eq in equations:
        lhs, rhs = str(eq["text"]).split("→")
        rhs_by_lhs[lhs.strip()] = rhs.strip()
        all_rhs.add(rhs.strip())
    for question in equation_qs:
        assert question.text in rhs_by_lhs
        assert question.options[question.answer] == rhs_by_lhs[question.text]
        for index, option in enumerate(question.options):
            assert option in all_rhs
            if index != question.answer:
                assert option != rhs_by_lhs[question.text]


def test_curated_answers_match_translations() -> None:
    for pid, answer in quiz.CURATED_ANSWERS:
        assert 0 <= answer < 3
        for suffix in (".q", ".a", ".b", ".c"):
            key = f"quiz.{pid}{suffix}"
            assert key in TEXTS, key
            assert TEXTS[key]["zh"] and TEXTS[key]["en"]
            # 题干必须中英不同；化学式类选项（如 NaHCO₃）中英相同属正常
            if suffix == ".q":
                assert TEXTS[key]["zh"] != TEXTS[key]["en"], key


def test_question_view_translates_zh_and_en() -> None:
    bank = quiz.build_bank(DEFAULT_SETTINGS, random.Random(11))
    zh, en = Translator("zh"), Translator("en")
    eq_q = next(q for q in bank if q.is_equation)
    prompt_zh, options_zh = quiz.question_view(eq_q, zh)
    prompt_en, options_en = quiz.question_view(eq_q, en)
    assert prompt_zh == f"{eq_q.text} → ？"
    assert prompt_en == f"{eq_q.text} → ?"
    assert options_zh == list(eq_q.options) == options_en

    curated_q = next(q for q in bank if not q.is_equation)
    prompt_zh, options_zh = quiz.question_view(curated_q, zh)
    prompt_en, options_en = quiz.question_view(curated_q, en)
    assert prompt_zh == TEXTS[f"{curated_q.text}.q"]["zh"]
    assert prompt_en == TEXTS[f"{curated_q.text}.q"]["en"]
    assert options_zh == [TEXTS[key]["zh"] for key in curated_q.options]
    assert options_en == [TEXTS[key]["en"] for key in curated_q.options]


def test_pick_question_cycles_without_repeats() -> None:
    rng = random.Random(3)
    bank = quiz.build_bank(DEFAULT_SETTINGS, rng)
    used: set[str] = set()
    picked = [quiz.pick_question(bank, used, rng) for _ in range(len(bank))]
    assert all(q is not None for q in picked)
    assert len({q.id for q in picked if q is not None}) == len(bank)
    # 全部出过后清空记录重新开始
    again = quiz.pick_question(bank, used, rng)
    assert again is not None and len(used) == 1
    assert quiz.pick_question([], used, rng) is None


def test_build_bank_skips_malformed_equations() -> None:
    cfg = {
        "equations": [{"id": "bad", "text": "no arrow"}, {"id": "ok", "text": "A → B"}]
    }
    bank = quiz.build_bank(cfg, random.Random(5))
    assert all(not q.is_equation for q in bank)
    assert len(bank) == 68


def test_topic_priority_sets_and_pick_helpers() -> None:
    bank = quiz.build_bank(DEFAULT_SETTINGS, random.Random(9))
    by_id = {q.id: q for q in bank}
    assert quiz.FUSE_TOPIC_IDS == ("p63", "p64", "p65", "p66", "p67", "p68")
    for kind in ("peroxide", "azide"):
        order = quiz.FUSE_TOPIC_BY_KIND[kind]
        assert set(order) == set(quiz.FUSE_TOPIC_IDS)
        # 每类危险品的第一顺位题各不相同，优先贴近该危险品
        assert order[0] in quiz.FUSE_TOPIC_IDS
    assert quiz.FUSE_TOPIC_BY_KIND["peroxide"][0] == "p63"
    assert quiz.FUSE_TOPIC_BY_KIND["azide"][0] == "p64"
    for qid in quiz.FUSE_TOPIC_IDS:
        assert by_id[qid].is_equation is False
        assert by_id[qid].text == f"quiz.{qid}"

    rng = random.Random(21)
    used: set[str] = set()
    picked = quiz.pick_many(bank, used, rng, 3)
    assert len(picked) == 3 and len({q.id for q in picked}) == 3
    assert all(q.id in used for q in picked)
    # 余量不足 3 题时清空已用记录再抽，仍保证本次不重复
    used = {q.id for q in bank[:-1]}
    picked = quiz.pick_many(bank, used, rng, 3)
    assert len(picked) == 3 and len({q.id for q in picked}) == 3
    assert quiz.pick_many(bank, set(), rng, 0) == []
    assert quiz.pick_many([], set(), rng, 3) == []

    used = set()
    first = quiz.pick_from_topics(bank, quiz.FUSE_TOPIC_BY_KIND["peroxide"], used, rng)
    assert first is not None and first.id == "p63"
    second = quiz.pick_from_topics(bank, quiz.FUSE_TOPIC_BY_KIND["peroxide"], used, rng)
    assert second is not None and second.id == "p66"
    assert quiz.pick_from_topics(bank, ["missing", "p2"], used, rng).id == "p2"
    used.update(quiz.FUSE_TOPIC_IDS)
    assert (
        quiz.pick_from_topics(bank, quiz.FUSE_TOPIC_BY_KIND["peroxide"], used, rng)
        is None
    )
