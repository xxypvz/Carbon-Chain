"""成就定义与判定（纯逻辑，不依赖 pygame）。

27 项成就分四类：
- run：单局内达成的分数、长度、稳定碳链、等阶、无尽阶数、方程式数量；
- source：单局内特定来源的进食次数（掉落物、晶体、强基团、惰性气体）；
- event：单局内触发特定事件（中毒恢复、拆弹、氧化还原吞噬、自组装）；
- cumulative：跨局累计计数（位于 achievements.json 的 counters）。

成就数据存档结构：
{"unlocked": {id: UTC ISO 时间}, "counters": {...}, "codex": {eq_id: 次数}}。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class AchievementDef:
    id: str
    category: str
    stat: str
    target: int
    scope: str = "run"


DEFINITIONS: tuple[AchievementDef, ...] = (
    # run —— 单局
    AchievementDef("score_10", "run", "score", 10),
    AchievementDef("score_30", "run", "score", 30),
    AchievementDef("length_12", "run", "length", 12),
    AchievementDef("length_20", "run", "length", 20),
    AchievementDef("carbon_c4", "run", "max_carbon_chain", 4),
    AchievementDef("carbon_c6", "run", "max_carbon_chain", 6),
    AchievementDef("carbon_c8", "run", "max_carbon_chain", 8),
    AchievementDef("chemist_lv3", "run", "level", 3),
    AchievementDef("chemist_lv5", "run", "level", 5),
    AchievementDef("endless_stage_4", "run", "endless_max_stage", 4),
    AchievementDef("endless_stage_6", "run", "endless_max_stage", 6),
    AchievementDef("equation_5", "run", "equations", 5),
    AchievementDef("equation_advanced_2", "run", "equations_advanced", 2),
    # source —— 特定来源
    AchievementDef("drop_10", "source", "drop_eaten", 10),
    AchievementDef("crystal_5", "source", "crystal_eaten", 5),
    AchievementDef("strong_3", "source", "strong_eaten", 3),
    AchievementDef("inert_5", "source", "inert_eaten", 5),
    # event —— 事件
    AchievementDef("poison_comeback", "event", "poison_recoveries", 1),
    AchievementDef("disarm_fuse", "event", "fuse_disarms", 1),
    AchievementDef("redox_swallow", "event", "swallows", 1),
    AchievementDef("self_assembly", "event", "equations_assembly", 1),
    # cumulative —— 跨局累计
    AchievementDef("cum_runs_5", "cumulative", "runs", 5, scope="cumulative"),
    AchievementDef("cum_food_100", "cumulative", "total_food", 100, scope="cumulative"),
    AchievementDef(
        "cum_equations_20", "cumulative", "total_equations", 20, scope="cumulative"
    ),
    AchievementDef(
        "cum_score_100", "cumulative", "best_score", 100, scope="cumulative"
    ),
    AchievementDef(
        "cum_carbon_c6", "cumulative", "best_carbon_chain", 6, scope="cumulative"
    ),
    AchievementDef(
        "cum_credits_30", "cumulative", "total_credits", 30, scope="cumulative"
    ),
)

DEF_BY_ID: dict[str, AchievementDef] = {d.id: d for d in DEFINITIONS}

# 第五批：成就徽章纹样（8 种纹样 + 外环主色），供 badges.py 矢量绘制
BADGE_MOTIFS: dict[str, str] = {
    "score_10": "star",
    "score_30": "star",
    "cum_score_100": "star",
    "length_12": "chain",
    "length_20": "chain",
    "carbon_c4": "chain",
    "carbon_c6": "chain",
    "carbon_c8": "chain",
    "cum_carbon_c6": "chain",
    "equation_5": "flask",
    "equation_advanced_2": "flask",
    "self_assembly": "flask",
    "cum_equations_20": "flask",
    "chemist_lv3": "ladder",
    "chemist_lv5": "ladder",
    "endless_stage_4": "infinity",
    "endless_stage_6": "infinity",
    "drop_10": "drop",
    "crystal_5": "drop",
    "strong_3": "drop",
    "inert_5": "drop",
    "poison_comeback": "spark",
    "disarm_fuse": "spark",
    "redox_swallow": "spark",
    "cum_runs_5": "medal",
    "cum_food_100": "medal",
    "cum_credits_30": "medal",
}

# 每种纹样对应的徽章主色（外环 / 填充）
BADGE_MOTIF_COLORS: dict[str, tuple[int, int, int]] = {
    "star": (255, 208, 84),
    "chain": (120, 226, 176),
    "flask": (120, 190, 255),
    "ladder": (255, 170, 110),
    "infinity": (188, 150, 255),
    "drop": (110, 220, 240),
    "spark": (255, 128, 150),
    "medal": (240, 196, 120),
}

COUNTER_KEYS: tuple[str, ...] = (
    "runs",
    "total_food",
    "total_equations",
    "total_credits",
    "best_score",
    "best_length",
    "best_level",
    "endless_best_stage",
    "best_carbon_chain",
)


def new_state() -> dict[str, Any]:
    return {
        "unlocked": {},
        "counters": {key: 0 for key in COUNTER_KEYS},
        "codex": {},
    }


def sanitize_state(raw: Any) -> dict[str, Any]:
    """把任意外部读入的数据收敛成合法成就存档。"""
    state = new_state()
    if not isinstance(raw, dict):
        return state
    unlocked = raw.get("unlocked")
    if isinstance(unlocked, dict):
        for key, value in unlocked.items():
            if isinstance(key, str) and key in DEF_BY_ID:
                state["unlocked"][key] = str(value) if value else ""
    counters = raw.get("counters")
    if isinstance(counters, dict):
        for key in COUNTER_KEYS:
            value = counters.get(key, 0)
            try:
                num = int(value)
            except (TypeError, ValueError):
                num = 0
            state["counters"][key] = max(0, num)
    codex = raw.get("codex")
    if isinstance(codex, dict):
        for key, value in codex.items():
            if not isinstance(key, str):
                continue
            try:
                num = int(value)
            except (TypeError, ValueError):
                continue
            if num > 0:
                state["codex"][key] = num
    return state


def progress_value(
    state: dict[str, Any],
    definition: AchievementDef,
    run_stats: dict[str, Any] | None = None,
) -> int:
    """某成就当前进度值（累计类取 counters，其余取本局统计）。"""
    if definition.scope == "cumulative":
        try:
            return max(0, int(state.get("counters", {}).get(definition.stat, 0)))
        except (TypeError, ValueError):
            return 0
    stats = run_stats or {}
    try:
        return max(0, int(stats.get(definition.stat, 0)))
    except (TypeError, ValueError):
        return 0


def evaluate(state: dict[str, Any], run_stats: dict[str, Any]) -> list[str]:
    """返回当前满足条件但尚未解锁的成就 id（按定义顺序）。"""
    unlocked = state.get("unlocked", {})
    ready: list[str] = []
    for definition in DEFINITIONS:
        if definition.id in unlocked:
            continue
        if progress_value(state, definition, run_stats) >= definition.target:
            ready.append(definition.id)
    return ready


def unlock(
    state: dict[str, Any], ids: list[str], timestamp: str | None = None
) -> list[str]:
    """解锁指定成就 id，返回本次真正新增的 id；时间戳为 UTC ISO 字符串。"""
    stamp = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    added: list[str] = []
    unlocked = state.setdefault("unlocked", {})
    for aid in ids:
        if aid in DEF_BY_ID and aid not in unlocked:
            unlocked[aid] = stamp
            added.append(aid)
    return added


def record_run(state: dict[str, Any], run_stats: dict[str, Any]) -> None:
    """把一局结算统计并入累计计数（每次结算调用一次）。"""
    counters = state.setdefault("counters", {key: 0 for key in COUNTER_KEYS})
    for key in COUNTER_KEYS:
        counters.setdefault(key, 0)

    def _num(key: str) -> int:
        try:
            return max(0, int(run_stats.get(key, 0)))
        except (TypeError, ValueError):
            return 0

    food = (
        _num("food_eaten")
        + _num("drop_eaten")
        + _num("crystal_eaten")
        + _num("strong_eaten")
    )
    counters["runs"] += 1
    counters["total_food"] += food
    counters["total_equations"] += _num("equations")
    counters["total_credits"] += _num("credits")
    counters["best_score"] = max(counters["best_score"], _num("score"))
    counters["best_length"] = max(counters["best_length"], _num("max_length"))
    counters["best_level"] = max(counters["best_level"], _num("level"))
    counters["endless_best_stage"] = max(
        counters["endless_best_stage"], _num("endless_max_stage")
    )
    counters["best_carbon_chain"] = max(
        counters["best_carbon_chain"], _num("max_carbon_chain")
    )
