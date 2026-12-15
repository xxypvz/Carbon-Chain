"""固相三扉门答题题库（纯逻辑，不依赖 pygame）。

题库共 26 题：
- 12 道方程式产物题：由 settings 的 equations 表自动生成（`{lhs} → ?`），
  正确项为该方程式的产物，干扰项为其它方程式的产物，选项顺序随机；
- 14 道化学性质判断题：题干与选项文案在 i18n（quiz.p1..p14），正确项在本模块。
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
)

OPTION_LETTERS: tuple[str, ...] = ("A", "B", "C")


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
    """由方程式表生成产物题，并入 14 道化学性质题，返回完整题库。"""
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
