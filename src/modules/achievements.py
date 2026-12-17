"""成就定义与判定（纯逻辑，不依赖 pygame）。

39 项成就按 8 个勋章种类（8 种纹样）归组：
- 得分家为 15 级幂函数曲线 T(n)=5n(n+1)（10/30/60/100/…/1200），按累计总得分
  total_score 判定；最高 Lv.15 需累计 1200 分；
- 其余 7 个种类各 2–4 级（Lv.1 铜 / Lv.2 银 / Lv.3 金 / Lv.4 铂金）。
全局段位：Lv.1–4 铜/银/金/铂金，Lv.5–8 钻石，Lv.9–12 星耀，Lv.13–15 传奇。

永久职阶 7 档：按 8 个勋章种类当前等级之和（上限 39）解锁，阈值 0/5/10/15/21/27/33，
每档颁发一张游戏内职阶证书，记录在 achievements.json 的 certs 中。

四类触发范围：
- run：单局内达成的长度、稳定碳链、等阶、无尽阶数、方程式数量；
- source：单局内特定来源的进食次数（掉落物、晶体、强基团、惰性气体）；
- event：单局内触发特定事件（中毒恢复、拆弹、氧化还原吞噬、自组装）；
- cumulative：跨局累计计数（位于 achievements.json 的 counters），含得分家 15 级。

成就数据存档结构：
{"unlocked": {id: UTC ISO 时间}, "counters": {...}, "codex": {eq_id: 次数},
 "certs": {rank_id: {"rank": 1..7, "date": "YYYY-MM-DD", "no": "CC-YYYY-NN"}},
 "collection": {"elements": {z: 时间}, "events": {id: 时间}, "chemists": {id: 时间},
                "hazards": {kind: 时间}, "quiz": {qid: 时间},
                "elements_complete": "YYYY-MM-DD"}}。
"""

from __future__ import annotations

import re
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


def score_target(level: int) -> int:
    """得分家第 level 级所需累计总得分：T(n) = 5n(n+1)。"""
    n = max(1, int(level))
    return 5 * n * (n + 1)


SCORE_TIER_COUNT = 15
SCORE_TIER_IDS: tuple[str, ...] = (
    "score_10",
    "score_30",
    "score_60",
    "cum_score_100",
    "score_150",
    "score_210",
    "score_280",
    "score_360",
    "score_450",
    "score_550",
    "score_660",
    "score_780",
    "score_910",
    "score_1050",
    "score_1200",
)

_SCORE_DEFS: tuple[AchievementDef, ...] = tuple(
    AchievementDef(
        aid, "cumulative", "total_score", score_target(index + 1), scope="cumulative"
    )
    for index, aid in enumerate(SCORE_TIER_IDS)
)

_OTHER_DEFS: tuple[AchievementDef, ...] = (
    # run —— 单局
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
        "cum_carbon_c6", "cumulative", "best_carbon_chain", 6, scope="cumulative"
    ),
    AchievementDef(
        "cum_credits_30", "cumulative", "total_credits", 30, scope="cumulative"
    ),
)

DEFINITIONS: tuple[AchievementDef, ...] = _SCORE_DEFS + _OTHER_DEFS

DEF_BY_ID: dict[str, AchievementDef] = {d.id: d for d in DEFINITIONS}


@dataclass(frozen=True)
class FamilyDef:
    """勋章种类：同一纹样下按等级递进的成就 id（下标 + 1 即等级）。"""

    id: str
    motif: str
    levels: tuple[str, ...]


FAMILIES: tuple[FamilyDef, ...] = (
    FamilyDef("score", "star", SCORE_TIER_IDS),
    FamilyDef("chain", "chain", ("length_12", "length_20", "carbon_c6", "carbon_c8")),
    FamilyDef(
        "flask",
        "flask",
        ("equation_5", "equation_advanced_2", "self_assembly", "cum_equations_20"),
    ),
    FamilyDef("ladder", "ladder", ("chemist_lv3", "chemist_lv5")),
    FamilyDef("infinity", "infinity", ("endless_stage_4", "endless_stage_6")),
    FamilyDef("drop", "drop", ("strong_3", "crystal_5", "inert_5", "drop_10")),
    FamilyDef(
        "spark",
        "spark",
        ("carbon_c4", "disarm_fuse", "poison_comeback", "redox_swallow"),
    ),
    FamilyDef(
        "medal",
        "medal",
        ("cum_runs_5", "cum_food_100", "cum_carbon_c6", "cum_credits_30"),
    ),
)

FAMILY_BY_ID: dict[str, FamilyDef] = {f.id: f for f in FAMILIES}
FAMILY_OF_ID: dict[str, str] = {
    aid: family.id for family in FAMILIES for aid in family.levels
}
TIER_BY_ID: dict[str, int] = {
    aid: index + 1 for family in FAMILIES for index, aid in enumerate(family.levels)
}

# 成就徽章纹样（8 种纹样，由勋章种类派生），供 badges.py 矢量绘制
BADGE_MOTIFS: dict[str, str] = {
    aid: FAMILY_BY_ID[FAMILY_OF_ID[aid]].motif for aid in FAMILY_OF_ID
}

# 勋章等级配色：Lv.1 铜 / Lv.2 银 / Lv.3 金 / Lv.4 铂金
TIER_COLORS: dict[int, tuple[int, int, int]] = {
    1: (206, 132, 82),
    2: (200, 214, 230),
    3: (255, 208, 84),
    4: (190, 224, 242),
}

# 15 级得分家的高段位色带：Lv.5–8 钻石 / Lv.9–12 星耀 / Lv.13–15 传奇
TIER_BANDS: tuple[tuple[int, int, tuple[int, int, int]], ...] = (
    (5, 8, (120, 230, 255)),
    (9, 12, (196, 150, 255)),
    (13, 15, (255, 122, 102)),
)


def family_of(aid: str) -> FamilyDef | None:
    fid = FAMILY_OF_ID.get(aid)
    return FAMILY_BY_ID.get(fid) if fid else None


def tier_of(aid: str) -> int:
    return TIER_BY_ID.get(aid, 1)


def tier_color(tier: int) -> tuple[int, int, int]:
    if tier in TIER_COLORS:
        return TIER_COLORS[tier]
    for low, high, color in TIER_BANDS:
        if low <= tier <= high:
            return color
    return TIER_COLORS[1]


def medal_level(state: dict[str, Any], family_id: str) -> int:
    """该勋章种类当前达到的等级（0 = 未解锁；以已解锁的最高阶成就计）。"""
    family = FAMILY_BY_ID.get(family_id)
    if family is None:
        return 0
    unlocked = state.get("unlocked", {}) if isinstance(state, dict) else {}
    level = 0
    for index, aid in enumerate(family.levels):
        if aid in unlocked:
            level = index + 1
    return level


def medal_name(tr: Any, aid: str) -> str:
    """成就的勋章展示名，如「得分家 · Lv.2 银」；用于飘字、徽章弹窗与结算列表。"""
    family = family_of(aid)
    tier = tier_of(aid)
    fam_name = tr.t(f"ach.family.{family.id}") if family else aid
    return tr.t("ach.medal_title", family=fam_name, tier=tr.t(f"lab.tier_{tier}"))


# ---------------------------------------------------------------------- 永久职阶与证书


@dataclass(frozen=True)
class RankDef:
    """永久职阶：按 8 个勋章种类当前等级之和解锁，每档颁发一张职阶证书。"""

    index: int
    id: str
    threshold: int
    color: tuple[int, int, int]


RANKS: tuple[RankDef, ...] = (
    RankDef(1, "trainee", 0, (160, 184, 208)),
    RankDef(2, "assistant", 5, (120, 200, 240)),
    RankDef(3, "chemist", 10, (110, 224, 196)),
    RankDef(4, "assistant_researcher", 15, (146, 220, 150)),
    RankDef(5, "associate_researcher", 21, (132, 170, 255)),
    RankDef(6, "researcher", 27, (196, 150, 255)),
    RankDef(7, "chief_chemist", 33, (255, 198, 96)),
)
RANK_BY_INDEX: dict[int, RankDef] = {r.index: r for r in RANKS}
RANK_BY_ID: dict[str, RankDef] = {r.id: r for r in RANKS}


def rank_total(state: dict[str, Any]) -> int:
    """8 个勋章种类当前等级之和（上限 39）。"""
    return sum(medal_level(state, family.id) for family in FAMILIES)


def rank_of(state: dict[str, Any]) -> RankDef:
    """当前永久职阶（按勋章等级总和达到的最高档位；新存档为第 1 档）。"""
    total = rank_total(state)
    current = RANKS[0]
    for rank in RANKS:
        if total >= rank.threshold:
            current = rank
    return current


def make_cert(rank: RankDef, now: datetime | None = None) -> dict[str, Any]:
    moment = now or datetime.now()
    return {
        "rank": rank.index,
        "date": moment.strftime("%Y-%m-%d"),
        "no": f"CC-{moment.strftime('%Y')}-{rank.index:02d}",
    }


def sync_ranks(
    state: dict[str, Any], now: datetime | None = None
) -> list[dict[str, Any]]:
    """为所有已达档位但尚未持有证书的职阶颁发证书，返回本次新颁发的证书列表。"""
    if not isinstance(state, dict):
        return []
    certs = state.setdefault("certs", {})
    if not isinstance(certs, dict):
        certs = {}
        state["certs"] = certs
    total = rank_total(state)
    issued: list[dict[str, Any]] = []
    for rank in RANKS:
        if total < rank.threshold or rank.id in certs:
            continue
        cert = make_cert(rank, now)
        certs[rank.id] = cert
        issued.append(dict(cert))
    return issued


def cert_of(state: dict[str, Any], rank: RankDef) -> dict[str, Any] | None:
    certs = state.get("certs", {}) if isinstance(state, dict) else {}
    if not isinstance(certs, dict):
        return None
    cert = certs.get(rank.id)
    return cert if isinstance(cert, dict) else None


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
    "total_score",
    "best_score",
    "best_length",
    "best_level",
    "endless_best_stage",
    "best_carbon_chain",
)


def new_collection() -> dict[str, Any]:
    return {
        "elements": {},
        "events": {},
        "chemists": {},
        "hazards": {},
        "quiz": {},
        "elements_complete": "",
    }


_QUIZ_KEY_RE = re.compile(r"^(p\d+|eq_[A-Za-z0-9_]+)$")


def _clean_stamp(value: Any) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "1" if value else ""
    return str(value)[:32]


def sanitize_collection(raw: Any) -> dict[str, Any]:
    from . import science

    coll = new_collection()
    if not isinstance(raw, dict):
        return coll

    def _dict_entries(name: str, valid) -> dict[str, str]:
        out: dict[str, str] = {}
        src = raw.get(name)
        if not isinstance(src, dict):
            return out
        for key, value in src.items():
            if not isinstance(key, (str, int)) or isinstance(key, bool):
                continue
            norm = valid(key)
            if norm is None or norm in out:
                continue
            out[norm] = _clean_stamp(value) or "1"
        return out

    def _valid_z(key):
        try:
            z = int(key)
        except (TypeError, ValueError):
            return None
        return str(z) if 1 <= z <= 118 else None

    def _valid_quiz(key):
        text = str(key)
        return text if _QUIZ_KEY_RE.match(text) else None

    coll["elements"] = _dict_entries("elements", _valid_z)
    coll["events"] = _dict_entries(
        "events", lambda k: k if str(k) in science.EVENT_BY_ID else None
    )
    coll["chemists"] = _dict_entries(
        "chemists", lambda k: k if str(k) in science.CHEMIST_BY_ID else None
    )
    coll["hazards"] = _dict_entries(
        "hazards", lambda k: k if str(k) in science.HAZARD_TIPS else None
    )
    coll["quiz"] = _dict_entries("quiz", _valid_quiz)
    coll["elements_complete"] = _clean_stamp(raw.get("elements_complete"))[:10]
    return coll


def new_state() -> dict[str, Any]:
    return {
        "unlocked": {},
        "counters": {key: 0 for key in COUNTER_KEYS},
        "codex": {},
        "certs": {},
        "collection": new_collection(),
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
    # 旧存档没有 total_score：按最佳单局与已解锁的旧得分成就折算，避免丢进度
    total_score = state["counters"]["total_score"]
    if "cum_score_100" in state["unlocked"]:
        total_score = max(total_score, score_target(4))
    if "score_30" in state["unlocked"]:
        total_score = max(total_score, score_target(2))
    if "score_10" in state["unlocked"]:
        total_score = max(total_score, score_target(1))
    state["counters"]["total_score"] = max(total_score, state["counters"]["best_score"])
    certs = raw.get("certs")
    if isinstance(certs, dict):
        for key, value in certs.items():
            if not isinstance(key, str) or key not in RANK_BY_ID:
                continue
            if not isinstance(value, dict):
                continue
            rank = RANK_BY_ID[key]
            try:
                rank_no = int(value.get("rank", rank.index))
            except (TypeError, ValueError):
                rank_no = rank.index
            if rank_no != rank.index:
                continue
            date = str(value.get("date", "") or "")[:10]
            number = str(value.get("no", "") or "")[:24]
            if not number:
                number = f"CC-{rank.index:02d}"
            state["certs"][key] = {"rank": rank.index, "date": date, "no": number}
    state["collection"] = sanitize_collection(raw.get("collection"))
    return state


def progress_value(
    state: dict[str, Any],
    definition: AchievementDef,
    run_stats: dict[str, Any] | None = None,
    live_total: bool = True,
) -> int:
    """某成就当前进度值（累计类取 counters，其余取本局统计）。

    live_total=True 时，累计得分 total_score 会计入本局尚未结算的得分，
    使得分家在局中实时解锁；结算已写入 counters 后应传 live_total=False。
    """
    if definition.scope == "cumulative":
        try:
            base = max(0, int(state.get("counters", {}).get(definition.stat, 0)))
        except (TypeError, ValueError):
            base = 0
        if live_total and definition.stat == "total_score" and run_stats:
            try:
                base += max(0, int(run_stats.get("score", 0)))
            except (TypeError, ValueError):
                pass
        return base
    stats = run_stats or {}
    try:
        return max(0, int(stats.get(definition.stat, 0)))
    except (TypeError, ValueError):
        return 0


def evaluate(
    state: dict[str, Any], run_stats: dict[str, Any], live_total: bool = True
) -> list[str]:
    """返回当前满足条件但尚未解锁的成就 id（按定义顺序）。"""
    unlocked = state.get("unlocked", {})
    ready: list[str] = []
    for definition in DEFINITIONS:
        if definition.id in unlocked:
            continue
        if (
            progress_value(state, definition, run_stats, live_total=live_total)
            >= definition.target
        ):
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
    counters["total_score"] += _num("score")
    counters["best_score"] = max(counters["best_score"], _num("score"))
    counters["best_length"] = max(counters["best_length"], _num("max_length"))
    counters["best_level"] = max(counters["best_level"], _num("level"))
    counters["endless_best_stage"] = max(
        counters["endless_best_stage"], _num("endless_max_stage")
    )
    counters["best_carbon_chain"] = max(
        counters["best_carbon_chain"], _num("max_carbon_chain")
    )


def _collection(state: dict[str, Any]) -> dict[str, Any]:
    coll = state.get("collection")
    if not isinstance(coll, dict):
        coll = new_collection()
        state["collection"] = coll
    for key in ("elements", "events", "chemists", "hazards", "quiz"):
        if not isinstance(coll.get(key), dict):
            coll[key] = {}
    if not isinstance(coll.get("elements_complete"), str):
        coll["elements_complete"] = ""
    return coll


def _stamp(stamp: str | None = None) -> str:
    return stamp or datetime.now(timezone.utc).isoformat(timespec="seconds")


def element_lit(state: dict[str, Any], z: int) -> bool:
    coll = state.get("collection", {})
    if not isinstance(coll, dict):
        return False
    have = coll.get("elements", {})
    return isinstance(have, dict) and str(int(z)) in have


def event_seen(state: dict[str, Any], event_id: str) -> bool:
    coll = state.get("collection", {})
    if not isinstance(coll, dict):
        return False
    have = coll.get("events", {})
    return isinstance(have, dict) and event_id in have


def record_element(state: dict[str, Any], z: int, stamp: str | None = None) -> bool:
    try:
        z = int(z)
    except (TypeError, ValueError):
        return False
    if not 1 <= z <= 118:
        return False
    coll = _collection(state)
    key = str(z)
    if key in coll["elements"]:
        return False
    now = _stamp(stamp)
    coll["elements"][key] = now
    if len(coll["elements"]) >= 118 and not coll["elements_complete"]:
        coll["elements_complete"] = now[:10]
    return True


def record_event(
    state: dict[str, Any], event_id: str, stamp: str | None = None
) -> bool:
    from . import science

    if event_id not in science.EVENT_BY_ID:
        return False
    coll = _collection(state)
    if event_id in coll["events"]:
        return False
    coll["events"][event_id] = _stamp(stamp)
    return True


def record_hazard(state: dict[str, Any], hazard: str, stamp: str | None = None) -> bool:
    from . import science

    if hazard not in science.HAZARD_TIPS:
        return False
    coll = _collection(state)
    if hazard in coll["hazards"]:
        return False
    coll["hazards"][hazard] = _stamp(stamp)
    return True


def record_quiz_correct(
    state: dict[str, Any], qid: str, stamp: str | None = None
) -> bool:
    if not isinstance(qid, str) or not _QUIZ_KEY_RE.match(qid):
        return False
    coll = _collection(state)
    if qid in coll["quiz"]:
        return False
    coll["quiz"][qid] = _stamp(stamp)
    return True


def sync_chemists(state: dict[str, Any], stamp: str | None = None) -> list[str]:
    """把所有条件已满足的化学家写入收藏，返回本次新解锁的 id 列表。"""
    from . import science

    coll = _collection(state)
    now = _stamp(stamp)
    added: list[str] = []
    for chemist in science.CHEMISTS:
        if chemist.id in coll["chemists"]:
            continue
        if science.chemist_ready(state, chemist):
            coll["chemists"][chemist.id] = now
            added.append(chemist.id)
    return added
