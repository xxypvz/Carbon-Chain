"""化学知识题库（纯逻辑，不依赖 pygame）。

题库共 80 题：
- 12 道方程式产物题：由 settings 的 equations 表自动生成（`{lhs} → ?`），
  正确项为该方程式的产物，干扰项为其它方程式的产物，选项顺序随机；
- 68 道化学判断题：涵盖方程式应用、实验安全、生活化学、化学史与化学家、
  元素周期表与元素性质、危险品处置，题干与选项文案在 i18n
  （quiz.p1..p68），正确项在本模块。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

# 化学性质题：题号 -> 正确选项下标（0=A 1=B 2=C），对应 i18n 的 quiz.pN.q/.a/.b/.c
CURATED_ANSWERS: tuple[tuple[str, int], ...] = (
    ("p1", 1),
    ("p2", 0),
    ("p3", 1),
    ("p4", 0),
    ("p5", 2),
    ("p6", 1),
    ("p7", 1),
    ("p8", 0),
    ("p9", 1),
    ("p10", 1),
    ("p11", 0),
    ("p12", 1),
    ("p13", 0),
    ("p14", 2),
    ("p15", 0),
    ("p16", 1),
    ("p17", 1),
    ("p18", 0),
    ("p19", 1),
    ("p20", 1),
    ("p21", 0),
    ("p22", 1),
    ("p23", 0),
    ("p24", 1),
    ("p25", 0),
    ("p26", 1),
    ("p27", 0),
    ("p28", 1),
    ("p29", 0),
    ("p30", 1),
    ("p31", 0),
    ("p32", 0),
    ("p33", 0),
    ("p34", 1),
    ("p35", 0),
    ("p36", 0),
    ("p37", 1),
    ("p38", 1),
    # 化学史与化学家
    ("p39", 0),
    ("p40", 1),
    ("p41", 2),
    ("p42", 0),
    ("p43", 1),
    ("p44", 0),
    ("p45", 1),
    ("p46", 2),
    ("p47", 0),
    ("p48", 1),
    ("p49", 0),
    ("p50", 2),
    # 元素周期表与元素性质
    ("p51", 0),
    ("p52", 1),
    ("p53", 1),
    ("p54", 2),
    ("p55", 0),
    ("p56", 1),
    ("p57", 0),
    ("p58", 1),
    ("p59", 2),
    ("p60", 0),
    ("p61", 2),
    ("p62", 1),
    # 实验安全与生活化学
    ("p63", 1),
    ("p64", 0),
    ("p65", 1),
    ("p66", 1),
    ("p67", 1),
    ("p68", 2),
)

OPTION_LETTERS: tuple[str, ...] = ("A", "B", "C")

# 延迟伤害拆弹题优先从安全/危险品题中抽取
FUSE_TOPIC_IDS: tuple[str, ...] = ("p63", "p64", "p65", "p66", "p67", "p68")
FUSE_TOPIC_BY_KIND: dict[str, tuple[str, ...]] = {
    "peroxide": ("p63", "p66", "p65", "p67", "p68", "p64"),
    "azide": ("p64", "p65", "p66", "p67", "p68", "p63"),
}


@dataclass(frozen=True)
class Question:
    id: str
    is_equation: bool
    text: str
    options: tuple[str, str, str]
    answer: int


def question_view(question: Question, translator: Any) -> tuple[str, list[str]]:
    """返回 (题干, [A, B, C] 选项文案)，按当前语言翻译。"""
    if question.is_equation:
        prompt = translator.t("quiz.eq_prompt", lhs=question.text)
        options = list(question.options)
    else:
        prompt = translator.t(f"{question.text}.q")
        options = [translator.t(key) for key in question.options]
    return prompt, options


def build_bank(cfg: dict[str, Any], rng: random.Random) -> list[Question]:
    """由方程式表生成产物题，并入 68 道化学判断题
    （性质、化学史与化学家、元素周期、实验安全与生活化学），返回完整题库。
    """
    equations = cfg.get("equations", [])
    parsed: list[tuple[str, str, str]] = []
    for eq in equations:
        if not isinstance(eq, dict):
            continue
        text = str(eq.get("text", ""))
        parts = text.split("→")
        if len(parts) != 2:
            continue
        lhs, rhs = parts[0].strip(), parts[1].strip()
        if not lhs or not rhs:
            continue
        parsed.append((str(eq.get("id", len(parsed))), lhs, rhs))

    rhs_pool: list[str] = []
    for _, _, rhs in parsed:
        if rhs not in rhs_pool:
            rhs_pool.append(rhs)

    questions: list[Question] = []
    for eq_id, lhs, rhs in parsed:
        candidates = [other for other in rhs_pool if other != rhs]
        rng.shuffle(candidates)
        distractors = candidates[:2]
        if len(distractors) < 2:
            continue
        options = [rhs, distractors[0], distractors[1]]
        rng.shuffle(options)
        questions.append(
            Question(
                id=f"eq_{eq_id}",
                is_equation=True,
                text=lhs,
                options=(options[0], options[1], options[2]),
                answer=options.index(rhs),
            )
        )
    for pid, answer in CURATED_ANSWERS:
        key = f"quiz.{pid}"
        questions.append(
            Question(
                id=pid,
                is_equation=False,
                text=key,
                options=(f"{key}.a", f"{key}.b", f"{key}.c"),
                answer=answer,
            )
        )
    return questions


def pick_many(
    bank: list[Question], used_ids: set[str], rng: random.Random, count: int
) -> list[Question]:
    """一次抽多道不重复的题（如复活考核）；余量不足时清空已用记录。"""
    if not bank or count <= 0:
        return []
    need = min(int(count), len(bank))
    available = [q for q in bank if q.id not in used_ids]
    if len(available) < need:
        used_ids.clear()
        available = list(bank)
    rng.shuffle(available)
    picked = available[:need]
    for q in picked:
        used_ids.add(q.id)
    return picked


def pick_from_topics(
    bank: list[Question],
    topic_ids: tuple[str, ...] | list[str],
    used_ids: set[str],
    rng: random.Random,
) -> Question | None:
    """按给定题号顺序优先抽未用过的题（拆弹考核），都没有则返回 None。"""
    index = {q.id: q for q in bank}
    for qid in topic_ids:
        q = index.get(qid)
        if q is not None and q.id not in used_ids:
            used_ids.add(q.id)
            return q
    return None


def pick_question(
    bank: list[Question], used_ids: set[str], rng: random.Random
) -> Question | None:
    """从题库抽一道未出过的题；全部出过后清空记录重新开始。"""
    if not bank:
        return None
    available = [q for q in bank if q.id not in used_ids]
    if not available:
        used_ids.clear()
        available = list(bank)
    question = rng.choice(available)
    used_ids.add(question.id)
    return question
