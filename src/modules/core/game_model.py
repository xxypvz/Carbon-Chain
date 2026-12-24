"""《碳链》核心游戏逻辑（纯 Python，不依赖 pygame）。

坐标与尺寸：
- 场地为 cols × rows 的网格，格坐标 (x, y)，x 向右、y 向下。
- segments[0] 为蛇头（初始端），segments[-1] 为链尾。
- 事件通过 events 列表输出（kind 字段区分），由界面层读取后播放音效/提示。

V1.1 新增：多种成对反应（HF / HCl / HBr / HI / 制氯气）、气体云
（Cl₂ / P₂O₅ 白烟 / O₂）、火焰区、危险品、可被“剪断弱键”的无机离子对手蛇，
以及压力调节基团。

V1.2 新增：对手蛇更多更快但带转向惯性；非剪断碰撞会解体为可吃离子掉落
（强离子掉落为带引信的易爆物）；「高能结合」危险品（爆炸 + 升温，催化期间
触发会生成阻碍前进的杂质）；自定义难度与爆炸幅度；按化学键属性区分的掉落物。

第三批新增（待验收）：
- 组合反应：时间窗内先后吃下搭档，或链尾两节相邻，双触发彩蛋反应；
- 中毒：毒性值 0~100，轻度减速、重度掉尾、满值失败；
- 延迟引信：过氧基 / 叠氮基吃到后倒计时爆炸，可被缓冲剂或节点拆除；
- 链式引爆：爆炸波及易爆掉落 / NG / 燃气云 / 干冰，0.3 秒后二次爆燃；
- 易燃与燃烧：乙醇组合获得易燃状态，遇火/镁光/燃气爆燃被引燃；
- 三态相变：干冰升华、液溴池蒸发、有毒气体云、燃气泄漏云；
- 过饱和与结晶：浓度超过溶解度时析出可食盐晶，降温促析出、升温促回溶。

第四批新增：
- 无尽活性梯度：按分数升阶，速度与活性离子比例提升，撞上活性离子触发氧化还原反噬；
- 化学方程式与工程师等阶：基础方程由组合反应记录，复合方程由自组装触发；
  等阶提供窗口/得分/毒性/爆炸/反噬等增益；
- 粒子自组装：周期性扫描稳定碳链（C4/C6/C8 一次性奖励）与游离粒子方程式；
- 成就系统：27 项成就，事件 kind="achievement"，由应用层统一落盘；
- 惰性气体（N₂/Ar）：稀释气云、减压解毒；惰性云内免疫点燃、毒性增长与爆炸范围降低；
- 氧化还原护盾：吃掉强基团截断的同时获得护盾，可吞噬同角色且活性更低的对手/强基团。

第五批新增：
- 三态环境：按对局时间单向经历固相（晶体障碍 + 三扉门答题墙）→ 液相（可食微粒）→
  气相（迷雾视野）；玩家/对手速度按介质修正；
- 敌方蛇微粒体系：对手吃微粒或中段转化出挥发性微粒段（VOL），液/气相引信烧完
  原地爆燃并炸断自身（头段再生，尾段可分裂为额外对手蛇）；
- 固相三扉门答题墙：蛇头进入 3 格范围即冻结对局并弹出答题卡（倒计时作答），答对增长
  加分、答错增加危险品或对手蛇；跳过或超时则链长 −1；随后整墙碎裂；
- 升级三选一：升到 Lv2~Lv5 时挂起一次三选一（变长 / 提速 / 缓速）。
"""

from __future__ import annotations

import copy
import math
import random
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from .. import achievements, quiz, science
from ..chemistry import (
    OPPONENT_ION_ORDER,
    OPPONENT_IONS,
    redox_label,
    redox_rank,
    redox_role,
)
from ..config_store import (
    DIFFICULTIES,
    DIFFICULTY_CHOICES,
    custom_overrides,
    deep_merge,
    sanitize_custom,
)
from ..environments import get_environment

DIR_UP = (0, -1)
DIR_DOWN = (0, 1)
DIR_LEFT = (-1, 0)
DIR_RIGHT = (1, 0)
DIRECTIONS: tuple[tuple[int, int], ...] = (DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT)

HAZARD_TYPES: dict[str, tuple[str, ...]] = {
    "alkali": ("Na", "K", "Na2O", "K2O"),
    "p4": ("P4",),
    "mg": ("Mg",),
    "na2o2": ("Na2O2",),
    "ng": ("NG",),
    "mn2o7": ("Mn2O7",),
    "cro3": ("CrO3",),
    "he": ("HE",),
    "dryice": ("CO2",),
    "br2": ("BR2",),
    "fuel": ("FUEL",),
    "toxic": ("SO2", "H2S", "CO"),
}
TIMED_HAZARDS = (
    "alkali",
    "mg",
    "p4",
    "na2o2",
    "ng",
    "he",
    "dryice",
    "br2",
    "fuel",
    "toxic",
)
CONTACT_HAZARDS = ("mn2o7", "cro3", "dryice")
# 第六轮联机对战：同场双人，仅接触型危险品；只有房主端跑规则
ONLINE_ROLES = ("host", "guest")
ONLINE_CONTACT_HAZARDS = ("mn2o7", "cro3", "dryice")
ONLINE_MIN_HAZARD_DIST = 8
MAX_IMPURITIES = 12
# 玩法数值的调校基准：最初整屏可见的 36×22 棋盘
BASE_COLS = 36
BASE_ROWS = 22
MAX_SPAWN_DENSITY = 3.0
MEDIUM_STAGES: tuple[str, ...] = ("solid", "liquid", "gas")
UPGRADE_CHOICES: tuple[str, ...] = ("grow", "speed", "slow")


def _clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def _is_opposite(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] + b[0] == 0 and a[1] + b[1] == 0


@dataclass
class Segment:
    """碳链节段：网格坐标 + 可选基团标记（侧链/主链基团）或离子来源标记。"""

    x: int
    y: int
    group: str | None = None
    ion: str | None = None


@dataclass
class FieldItem:
    """场地静态物体：可吃食物（kind="food"）或强基团（kind="strong"）。"""

    kind: str
    type_id: str
    x: int
    y: int


@dataclass
class FhPair:
    """成对反应物：两点以浮点格坐标表示；fuse < 0 表示靠拢中，kind 区分反应类型。"""

    fx: float
    fy: float
    hx: float
    hy: float
    fuse: float = -1.0
    kind: str = "hf"


@dataclass
class ExplosionFx:
    """爆炸视觉特效（仅用于渲染层，不影响逻辑）。"""

    x: float
    y: float
    radius: float
    ttl: float
    total: float
    source: str = ""


@dataclass
class GasCloud:
    """气体云：cl2（氯气，致消耗）、smoke（P₂O₅ 白烟）、o2（氧气，减速区）。"""

    kind: str
    x: float
    y: float
    radius: float
    ttl: float
    total: float
    vx: float = 0.0
    vy: float = 0.0


@dataclass
class FireZone:
    """燃烧区：蛇头在范围内会升温并按节拍掉尾。"""

    x: float
    y: float
    radius: float
    ttl: float
    total: float


@dataclass
class HazardItem:
    """危险品：timer > 0 为倒计时（预警/引信），timer < 0 等待接触或靠近触发。"""

    kind: str
    type_id: str
    x: int
    y: int
    timer: float = -1.0


@dataclass
class NodeState:
    """降温减压节点。"""

    x: int
    y: int


@dataclass
class OpponentSnake:
    """无机离子对手蛇：cells[0] 为头；ions 与 cells 等长，记录每个节段的离子类型。

    turn_straight 是转向惯性：刚转弯后必须直行的剩余步数。
    vol_timers 与 ions 等长：微粒段（VOL）的引信剩余秒数，非微粒段为 0；
    vol_grows 记录对手吃微粒后待长出的微粒尾节数；
    regrow_remaining/regrow_timer 为被炸断后的再生计数与节拍计时。
    """

    cells: list[tuple[int, int]]
    ions: list[str]
    direction: tuple[int, int]
    move_acc: float = 0.0
    grow_acc: float = 0.0
    growing: int = 0
    turn_straight: int = 0
    vol_timers: list[float] = field(default_factory=list)
    vol_grows: int = 0
    regrow_remaining: int = 0
    regrow_timer: float = 0.0


@dataclass
class DropItem:
    """对手蛇解体后掉落的离子掉落物；fuse >= 0 为带引信的易爆强离子。"""

    ion: str
    x: int
    y: int
    score: int = 1
    grow: int = 1
    fuse: float = -1.0
    total: float = 0.0


@dataclass
class Impurity:
    """高能结合在催化期间产生的杂质：范围内减速并终止催化。"""

    x: float
    y: float
    radius: float
    ttl: float
    total: float


@dataclass
class LiquidPool:
    """液溴池：范围内腐蚀掉尾并带毒，受热蒸发为溴蒸气云。"""

    x: float
    y: float
    radius: float
    ttl: float
    total: float
    max_radius: float


@dataclass
class SaltCrystal:
    """过饱和析出的盐晶：可吃，补链并降低浓度。"""

    x: int
    y: int


@dataclass
class PendingBurst:
    """连锁引爆队列：延迟后结算的二次爆燃（drop / ng / fuel / dryice）。"""

    kind: str
    x: float
    y: float
    timer: float
    total: float
    chained: bool = True
    target: Any = None


@dataclass
class Obstacle:
    """固相析出的晶体障碍：占一格，玩家撞上受一级截断并击碎，进入液相后溶解。"""

    x: int
    y: int
    variant: int = 0


@dataclass
class GateWall:
    """固相三扉门答题墙：两端为实心墙（同时登记在 obstacles），中间三格为门 A/B/C。"""

    ends: list[tuple[int, int]]
    gates: list[tuple[int, int]]
    question: Any = None
    state: str = "idle"  # idle | active | done
    penalty: str = "hazard"  # hazard | opponent
    axis: str = "h"


@dataclass
class RivalSnake:
    """联机对手蛇：房主端模拟加入者的蛇，加入者端由快照重建。"""

    segments: list[Segment]
    direction: tuple[int, int] = DIR_LEFT
    pending_dirs: deque[tuple[int, int]] = field(default_factory=deque)
    move_acc: float = 0.0
    score: int = 0
    eaten_count: int = 0
    alive: bool = True
    revive_used: int = 0

    @property
    def head(self) -> Segment:
        return self.segments[0]

    @property
    def cells(self) -> list[tuple[int, int]]:
        return [(seg.x, seg.y) for seg in self.segments]

    @property
    def length(self) -> int:
        return len(self.segments)


class GameModel:
    """一局游戏的全部规则与状态。

    典型用法：
        model = GameModel(settings, mode="goal")
        model.queue_direction(*DIR_UP)
        model.update(dt)            # 每帧调用
        events = model.pop_events() # 取事件给界面层
    """

    MODES = ("goal", "endless", "online")
    DIFFICULTIES = DIFFICULTIES

    def __init__(
        self,
        settings: dict[str, Any],
        rng: random.Random | None = None,
        initial_length: int | None = None,
        injected_group: str | None = None,
        mode: str = "goal",
        difficulty: str = "normal",
        custom: dict[str, Any] | None = None,
        achievement_state: dict[str, Any] | None = None,
        environment: str | None = None,
        online_role: str | None = None,
    ) -> None:
        self.difficulty = difficulty if difficulty in DIFFICULTY_CHOICES else "normal"
        presets = settings.get("difficulties")
        preset = presets.get(self.difficulty) if isinstance(presets, dict) else None
        if self.difficulty == "custom":
            base_preset = presets.get("normal") if isinstance(presets, dict) else None
            base_override = base_preset if isinstance(base_preset, dict) else {}
            base_cfg = (
                deep_merge(settings, base_override) if base_override else settings
            )
            override = deep_merge(base_override, custom_overrides(custom, base_cfg))
            self.cfg = deep_merge(settings, override)
            self.custom: dict[str, Any] | None = sanitize_custom(custom)
        elif isinstance(preset, dict) and preset and mode != "online":
            # 联机不吃难度预设：1v1 只用顶层基线，保证两端配置一致
            self.cfg = deep_merge(settings, preset)
            self.custom = None
        else:
            self.cfg = settings
            self.custom = None
        settings = self.cfg
        self.blast_scale = max(
            0.05, float(settings["gameplay"].get("blast_scale", 1.0))
        )
        self.rng = rng or random.Random()
        try:
            clone = copy.deepcopy(self.rng)
            self._science_rng = random.Random(clone.getrandbits(64))
        except Exception:
            self._science_rng = random.Random()
        self.mode = mode if mode in self.MODES else "goal"
        self.online_role: str | None = None
        if self.mode == "online":
            self.online_role = online_role if online_role in ONLINE_ROLES else "host"
        self.rival: RivalSnake | None = None
        self.online_winner: str | None = None
        self.online_reason: str | None = None
        self.online_dead: set[str] = set()
        # 联机复活考核：待答的玩家队列、本轮出局原因、已确认出局的玩家
        self.online_revive_queue: list[str] = []
        self.online_crash_pending: dict[str, str] = {}
        self.online_dead_now: dict[str, str] = {}
        # 开局准备时间：>0 时双方蛇原地不动（由大厅在真正开赛时设置）
        self.start_grace_remaining = 0.0
        display = settings["display"]
        self.cols = int(display["cols"])
        self.rows = int(display["rows"])
        # 玩法数值按最初的 36×22 单屏棋盘调校；地图放大后按比例补足可吃物与
        # 地形密度，保证同一屏内看到的东西不变稀（上限 3×，避免满屏刷满）
        self.density = min(
            MAX_SPAWN_DENSITY,
            max(1.0, (self.cols * self.rows) / (BASE_COLS * BASE_ROWS)),
        )
        gameplay = settings["gameplay"]
        lo = int(gameplay["min_initial_length"])
        hi = int(gameplay["max_initial_length"])
        length = int(
            initial_length if initial_length is not None else gameplay["initial_length"]
        )
        length = int(_clamp(length, lo, hi))
        self._initial_length = length

        # 初始碳链：蛇头朝右，身体向左延伸
        head_x = self.cols // 4
        head_y = self.rows // 2
        self.segments: list[Segment] = [
            Segment(head_x - i, head_y) for i in range(length)
        ]
        self.direction: tuple[int, int] = DIR_RIGHT
        self.pending_dirs: deque[tuple[int, int]] = deque()
        self.move_acc = 0.0

        self.score = 0
        self.eaten_count = 0
        self.foods: list[FieldItem] = []
        self.strongs: list[FieldItem] = []
        self.fh_pairs: list[FhPair] = []
        self.explosions: list[ExplosionFx] = []
        self.clouds: list[GasCloud] = []
        self.fires: list[FireZone] = []
        self.hazards: list[HazardItem] = []
        self.fh_spawn_timer = 0.0
        self.hazard_spawn_timer = 0.0
        self.node: NodeState | None = None
        self.node_cooldown = 0.0
        self.opponents: list[OpponentSnake] = []
        self.opponent_respawn_timer = 0.0
        self.hit_cooldown = 0.0
        self.fire_tick_acc = 0.0
        self.drops: list[DropItem] = []
        self.impurities: list[Impurity] = []
        self._was_in_impurity = False
        self.pools: list[LiquidPool] = []
        self.crystals: list[SaltCrystal] = []
        self.pending_bursts: list[PendingBurst] = []
        # 第五批：三态环境 / 微粒 / 答题墙
        self.obstacles: list[Obstacle] = []
        self.gate_walls: list[GateWall] = []
        self.particles: list[FieldItem] = []
        self._quiz_bank: list[Any] = []
        self._quiz_used: set[str] = set()
        self.active_gate: GateWall | None = None
        self.quiz_time_limit = float(
            self.cfg.get("medium", {}).get("gate_time_seconds", 15.0)
        )
        self.quiz_timer = 0.0
        self.fuse_quiz: dict[str, Any] | None = None
        self.revive_quiz: dict[str, Any] | None = None
        self.revive_used = 0
        self.revive_grace_timer = 0.0
        self.element_chips: list[FieldItem] = []
        self._element_spawn_timer = float(
            self.cfg.get("collection", {}).get("element_first_delay", 6.0)
        )
        self.run_elements: set[int] = set()
        self.current_event: science.HistoryEvent | None = None
        self.history_triggered = False
        # 第六轮：场景专属特殊物质微粒桥段（纯表现 + 科普提示，不改主流程）
        self.environment = get_environment(environment).id
        ep_cfg = self.cfg.get("episodes")
        if not isinstance(ep_cfg, dict):
            ep_cfg = {}
        self._episodes_enabled = bool(ep_cfg.get("enabled", True))
        self.episode_interval = max(2.0, float(ep_cfg.get("interval", 18.0)))
        self.episode_duration = max(1.0, float(ep_cfg.get("duration", 6.0)))
        self.episode_next_timer = max(0.5, float(ep_cfg.get("first_delay", 8.0)))
        self.episode_kind: str | None = None
        self.episode_remaining = 0.0
        self.episode_count = 0
        self.episode_pos: tuple[float, float] | None = None

        temp_cfg = settings["temperature"]
        self.temp = float(temp_cfg["start"])
        self.pressure = float(settings["pressure"]["min"])
        self.pressure_drain_acc = 0.0
        self.protect_timer = 0.0
        self.catalyst_timer = 0.0
        self.shield = False
        self.consuming_timer = 0.0
        self.consume_tick = 0.0

        tox_cfg = settings["toxicity"]
        self.toxicity = float(tox_cfg["start"])
        self.poison_tick = 0.0
        phase_cfg = settings["phase"]
        self.conc = float(phase_cfg["conc_start"])
        self._crystal_spawn_timer = 0.0
        self.pool_tick = 0.0
        self.flammable_timer = 0.0
        self.burning_timer = 0.0
        self.burning_tick = 0.0
        self.fuse_kind: str | None = None
        self.fuse_timer = 0.0
        self.fuse_total = 0.0
        self.recent_eaten: deque[tuple[str, float]] = deque()
        self._reaction_pairs: dict[frozenset[str], str] = {}
        for rid, rcfg in settings["reactions"]["kinds"].items():
            for pair in rcfg.get("pairs", []):
                if len(pair) == 2:
                    self._reaction_pairs[frozenset((str(pair[0]), str(pair[1])))] = rid

        # 第四批：方程式 / 等阶 / 无尽活性 / 氧化还原护盾 / 惰性气体 / 自组装 / 成就统计
        self.achievement_state = achievement_state
        equations = settings.get("equations", [])
        self.equations: list[dict[str, Any]] = [
            eq for eq in equations if isinstance(eq, dict) and "id" in eq
        ]
        self._eq_by_id: dict[str, dict[str, Any]] = {
            str(eq["id"]): eq for eq in self.equations
        }
        self.endless_stage = 1
        self.level = 1
        self.credits = 0
        self.equation_counts: dict[str, int] = {}
        self._equation_cooldown: dict[str, float] = {}
        self.redox_shield: dict[str, Any] | None = None
        self.inert_pressure = 0.0
        self._assembly_timer = float(
            settings.get("assembly", {}).get("scan_interval", 2.0)
        )
        self._chain_rewards: set[int] = set()
        # 第五批：升级三选一
        self.upgrade_speed_stacks = 0
        self.upgrade_slow_stacks = 0
        self.pending_upgrades: list[int] = []
        self.stats: dict[str, Any] = {
            "food_eaten": 0,
            "drop_eaten": 0,
            "crystal_eaten": 0,
            "strong_eaten": 0,
            "inert_eaten": 0,
            "equations": 0,
            "equations_advanced": 0,
            "equations_precise": 0,
            "combos": 0,
            "combos_window": 0,
            "combos_chain": 0,
            "equations_assembly": 0,
            "fuse_disarms": 0,
            "poison_recoveries": 0,
            "max_carbon_chain": 0,
            "max_chain_stability": 0.0,
            "endless_max_stage": 1,
            "level": 1,
            "max_length": length,
            "swallows": 0,
            "redox_backlashes": 0,
            "cleaves": 0,
            "revives": 0,
            "elements_collected": 0,
        }

        self.forced_straight = 0
        self.tension = 0

        self.state = "running"  # running | win_pending（仅达标模式）| game_over
        self.won = False
        self.game_over_reason: str | None = None
        self.time = 0.0
        self.medium_bonus = 0.0
        self._medium_extra = 0.0
        self._medium_growth_credit = 0
        self._medium_last = self.medium_stage
        self.events: list[dict[str, Any]] = []

        if self.online_role is not None:
            self._init_online()
        else:
            if injected_group and injected_group in settings["groups"]:
                group_def = settings["groups"][injected_group]
                self.segments[-1].group = injected_group
                self.score += int(group_def.get("score", 0))

            self._spawn_initial_objects()

    # ------------------------------------------------------------------ 属性

    @property
    def head(self) -> Segment:
        return self.segments[0]

    @property
    def length(self) -> int:
        return len(self.segments)

    @property
    def crowded(self) -> bool:
        """链上是否存在相邻两节都带侧链且位阻和达到阈值的“拥挤对”。"""
        groups = self.cfg["groups"]
        threshold = float(self.cfg["steric"]["crowd_threshold"])
        segments = self.segments
        for a, b in zip(segments, segments[1:], strict=False):
            if not a.group or not b.group:
                continue
            ga = groups.get(a.group, {})
            gb = groups.get(b.group, {})
            if ga.get("attach") != "side" or gb.get("attach") != "side":
                continue
            if float(ga.get("steric", 0)) + float(gb.get("steric", 0)) >= threshold:
                return True
        return False

    @property
    def in_impurity(self) -> bool:
        """蛇头是否位于任一杂质范围内（动态计算，不依赖帧更新）。"""
        head = self.segments[0]
        for impurity in self.impurities:
            if self._in_blast(head.x, head.y, impurity.x, impurity.y, impurity.radius):
                return True
        return False

    @property
    def toxicity_level(self) -> int:
        """毒性等级：0 正常、1 轻度（≥ mild）、2 重度（≥ severe）。"""
        tox = self.cfg["toxicity"]
        if self.toxicity >= float(tox["severe_threshold"]):
            return 2
        if self.toxicity >= float(tox["mild_threshold"]):
            return 1
        return 0

    @property
    def saturation_limit(self) -> float:
        """当前温度下的溶解度上限：limit = base + per_temp × temp。"""
        phase = self.cfg["phase"]
        limit = float(phase["limit_base"]) + float(phase["limit_per_temp"]) * self.temp
        return _clamp(limit, 0.0, float(phase["conc_max"]))

    @property
    def supersaturated(self) -> bool:
        return self.conc > self.saturation_limit + 1e-9

    @property
    def saturation_fraction(self) -> float:
        """过饱和程度 0..1，供背景浑浊层使用。"""
        phase = self.cfg["phase"]
        if not self.supersaturated:
            return 0.0
        span = max(1e-6, float(phase["conc_max"]) - self.saturation_limit)
        return _clamp((self.conc - self.saturation_limit) / span, 0.0, 1.0)

    def _speed_ramp_mult(self) -> float:
        """我方蛇随对局时间缓慢提速：每 60 秒 +2%，5 分钟封顶 +10%。"""
        cfg = self.cfg.get("speed_ramp", {})
        if not bool(cfg.get("enabled", True)):
            return 1.0
        window = max(1e-6, float(cfg.get("window_seconds", 60.0)))
        per = max(0.0, float(cfg.get("per_minute", 0.02)))
        cap = max(0.0, float(cfg.get("cap", 0.10)))
        if per <= 0.0 or cap <= 0.0:
            return 1.0
        return 1.0 + min(cap, max(0.0, self.time) / window * per)

    @property
    def current_speed(self) -> float:
        """当前移动速度（格/秒），叠加逐级加速、催化、压力、杂质、雾气与状态修正。"""
        gameplay = self.cfg["gameplay"]
        base = float(gameplay["base_speed"]) + (
            self.eaten_count // int(gameplay["speed_step_every"])
        ) * float(gameplay["speed_step"])
        base = min(base, float(gameplay["max_speed"]))
        mult = 1.0
        if self.catalyst_timer > 0:
            mult *= float(self.cfg["catalyst"]["speed_multiplier"])
        if self.partial_pressure >= float(self.cfg["pressure"]["slow_threshold"]):
            mult *= float(self.cfg["pressure"]["slow_factor"])
        if self.in_impurity:
            mult *= float(self.cfg["hazards"]["he"].get("impurity_slow", 0.7))
        if self._head_in_cloud("o2"):
            mult *= float(self.cfg["hazards"]["cloud"]["o2_slow"])
        if self._head_in_cloud("co2"):
            mult *= float(self.cfg["phase"]["co2_slow"])
        tox_cfg = self.cfg["toxicity"]
        if self.toxicity >= float(tox_cfg["mild_threshold"]):
            mult *= float(tox_cfg["mild_slow"])
        if self.flammable_timer > 0.0:
            mult *= float(self.cfg["flammable"]["speed_mult"])
        if self._head_in_clouds(tuple(tox_cfg.get("toxic_gases", ()))):
            mult *= float(tox_cfg["cloud_slow"])
        mult *= self._stage_speed_mult()
        mult *= self._medium_player_mult()
        mult *= self._upgrade_speed_mult()
        mult *= self._speed_ramp_mult()
        return base * mult

    @property
    def consume_remaining(self) -> float:
        return max(0.0, self.consuming_timer)

    @property
    def partial_pressure(self) -> float:
        """有效分压：总压扣除惰性气体压力，用于压力减速与掉尾判定。"""
        return max(0.0, self.pressure - self.inert_pressure)

    @property
    def redox_shield_active(self) -> bool:
        return (
            self.redox_shield is not None
            and float(self.redox_shield.get("timer", 0.0)) > 0.0
        )

    @property
    def active_ratio(self) -> float:
        """当前无尽阶数下对手活性离子的占比（达标模式恒为 0）。"""
        if self.mode != "endless":
            return 0.0
        cfg = self.cfg.get("endless", {})
        base = float(cfg.get("active_ratio_base", 0.15))
        cap = float(cfg.get("active_ratio_max", 0.85))
        return _clamp(base * (self.endless_stage - 1), 0.0, cap)

    def _stage_speed_mult(self) -> float:
        if self.mode != "endless":
            return 1.0
        cfg = self.cfg.get("endless", {})
        per = float(cfg.get("speed_mult_per_stage", 0.06))
        return 1.0 + per * (self.endless_stage - 1)

    @property
    def medium_progress_cap(self) -> float:
        """相变进程上限：固相时长 + 液相时长（默认 50 + 60 = 110）。"""
        mcfg = self.cfg.get("medium", {})
        if not mcfg.get("enabled", True):
            return 0.0
        return max(
            0.0,
            float(mcfg.get("solid_duration", 50.0))
            + float(mcfg.get("liquid_duration", 60.0)),
        )

    @property
    def medium_time_scale(self) -> float:
        """相变进程的时间倍率（≥1）：高温、高压会让相变明显加快。

        温度超过舒适上限、或压力超过减速阈值后线性加速，单项最多 +1.5，
        合计封顶 2.5（即最短约为标准时长的 40%）。低温/低压不加速。
        """
        mcfg = self.cfg.get("medium", {})
        extra_max = max(0.0, float(mcfg.get("time_scale_max_extra", 1.5)))
        cap = max(1.0, float(mcfg.get("time_scale_cap", 2.5)))
        scale = 1.0
        tcfg = self.cfg.get("temperature", {})
        comfort_max = float(tcfg.get("comfort_max", 60.0))
        temp_max = float(tcfg.get("max", 100.0))
        span = max(1e-6, temp_max - comfort_max)
        if self.temp > comfort_max:
            scale += extra_max * min(1.0, (self.temp - comfort_max) / span)
        pcfg = self.cfg.get("pressure", {})
        threshold = float(pcfg.get("slow_threshold", 50.0))
        pressure_max = float(pcfg.get("max", 100.0))
        pspan = max(1e-6, pressure_max - threshold)
        if self.pressure > threshold:
            scale += extra_max * min(1.0, (self.pressure - threshold) / pspan)
        return min(scale, cap)

    @property
    def medium_progress(self) -> float:
        """相变进程：对局时间 + 环境加速补偿 + 事件加速，封顶 solid + liquid。"""
        if not self._medium_enabled():
            return 0.0
        cap = self.medium_progress_cap
        return _clamp(self.time + self._medium_extra + self.medium_bonus, 0.0, cap)

    @property
    def medium_stage(self) -> str:
        """当前介质：固相 → 液相 → 气相，按相变进程单向推进；关闭时恒为液相。"""
        mcfg = self.cfg.get("medium", {})
        if not self._medium_enabled():
            return "liquid"
        solid = float(mcfg.get("solid_duration", 50.0))
        liquid = float(mcfg.get("liquid_duration", 60.0))
        progress = self.time + self._medium_extra + self.medium_bonus
        if progress < solid:
            return "solid"
        if progress < solid + liquid:
            return "liquid"
        return "gas"

    @property
    def visibility_radius(self) -> float | None:
        """气相迷雾视野半径（格）；非气相或关闭介质时为 None。"""
        mcfg = self.cfg.get("medium", {})
        if not self._medium_enabled():
            return None
        if self.medium_stage != "gas":
            return None
        return float(mcfg.get("fog_radius", 7.0))

    def _medium_mult(self, stage: str, who: str) -> float:
        mcfg = self.cfg.get("medium", {})
        if not mcfg.get("enabled", True):
            return 1.0
        return max(0.05, float(mcfg.get(f"{stage}_speed_{who}", 1.0)))

    def _medium_player_mult(self) -> float:
        return self._medium_mult(self.medium_stage, "player")

    def _medium_opponent_mult(self) -> float:
        return self._medium_mult(self.medium_stage, "opponent")

    def _upgrade_speed_mult(self) -> float:
        if self.upgrade_speed_stacks <= 0:
            return 1.0
        bonus = float(self.cfg.get("upgrades", {}).get("speed_bonus", 0.10))
        return 1.0 + bonus * self.upgrade_speed_stacks

    def _upgrade_slow_mult(self) -> float:
        if self.upgrade_slow_stacks <= 0:
            return 1.0
        bonus = float(self.cfg.get("upgrades", {}).get("slow_interval_bonus", 0.15))
        return 1.0 + bonus * self.upgrade_slow_stacks

    @property
    def opponent_interval(self) -> float:
        """对手蛇实际移动间隔：基础间隔 ÷ 介质速度系数 × 缓速升级倍率。"""
        base = max(1e-6, float(self.cfg["opponent"]["move_interval"]))
        return base / self._medium_opponent_mult() * self._upgrade_slow_mult()

    def _weak_bond_keep(self) -> int:
        """对手蛇非头部保证保留的强离子（弱键）数量；无尽高阶逐步减少。"""
        if self.mode != "endless":
            return 1
        cfg = self.cfg.get("endless", {})
        base = int(cfg.get("weak_bond_base", 2))
        decay = max(1, int(cfg.get("weak_bond_decay_steps", 2)))
        return max(0, base - (self.endless_stage - 1) // decay)

    def _combo_window(self) -> float:
        window = float(self.cfg["reactions"]["window"])
        if self.level >= 2:
            window *= float(
                self.cfg.get("levels", {}).get("lv2", {}).get("combo_window_mult", 1.0)
            )
        return window

    def _add_score(self, base: float, reaction: bool = False) -> int:
        """按等阶增益把基础分换算为实际得分并计入总分。"""
        mult = 1.0
        levels = self.cfg.get("levels", {})
        if self.level >= 5:
            mult *= float(levels.get("lv5", {}).get("score_mult", 1.0))
        if reaction and self.level >= 2:
            mult *= float(levels.get("lv2", {}).get("reaction_score_mult", 1.0))
        gain = int(math.floor(float(base) * mult + 0.5 + 1e-9))
        if gain < 0:
            gain = 0
        self.score += gain
        return gain

    def _scaled_explosion_temp(self, delta: float) -> float:
        """Lv4 反应工程师：正升温爆炸折减。"""
        if delta > 0.0 and self.level >= 4:
            delta *= float(
                self.cfg.get("levels", {})
                .get("lv4", {})
                .get("explosion_temp_mult", 1.0)
            )
        return delta

    def _head_in_cloud(self, kind: str) -> bool:
        head = self.segments[0]
        for cloud in self.clouds:
            if cloud.kind == kind and self._in_blast(
                head.x, head.y, cloud.x, cloud.y, cloud.radius
            ):
                return True
        return False

    def _head_in_clouds(self, kinds: tuple[str, ...] | list[str]) -> bool:
        head = self.segments[0]
        for cloud in self.clouds:
            if cloud.kind in kinds and self._in_blast(
                head.x, head.y, cloud.x, cloud.y, cloud.radius
            ):
                return True
        return False

    def _head_in_pool(self) -> bool:
        head = self.segments[0]
        for pool in self.pools:
            if self._in_blast(head.x, head.y, pool.x, pool.y, pool.radius):
                return True
        return False

    # ------------------------------------------------------------------ 输入

    def queue_direction(self, dx: int, dy: int) -> bool:
        """缓存一个转向输入（最多 2 个），忽略反向与重复方向。"""
        direction = (int(dx), int(dy))
        if direction not in DIRECTIONS:
            return False
        if len(self.pending_dirs) >= 2:
            return False
        last = self.pending_dirs[-1] if self.pending_dirs else self.direction
        if direction == last or _is_opposite(direction, last):
            return False
        self.pending_dirs.append(direction)
        return True

    def pop_events(self) -> list[dict[str, Any]]:
        """取出并清空当前累计的事件列表。"""
        events = self.events
        self.events = []
        return events

    @property
    def quiz_mode(self) -> str | None:
        """当前答题弹窗类型：gate（三扉门）/ fuse（拆弹）/ revive（复活）。"""
        if self.active_gate is not None:
            return "gate"
        if self.fuse_quiz is not None:
            return "fuse"
        if self.revive_quiz is not None:
            return "revive"
        return None

    def _halted(self) -> bool:
        """对局已结束或进入复活考核（不能再继续推进伤害连锁）。"""
        return self.state != "running" or self.revive_quiz is not None

    def _stopped(self) -> bool:
        """对局已结束或任意答题弹窗冻结中。"""
        return self.state != "running" or self.quiz_mode is not None

    def current_quiz_question(self) -> quiz.Question | None:
        mode = self.quiz_mode
        if mode == "gate":
            wall = self.active_gate
            return wall.question if wall is not None else None
        if mode == "fuse":
            fq = self.fuse_quiz
            if isinstance(fq, dict):
                q = fq.get("question")
                return q if isinstance(q, quiz.Question) else None
            return None
        if mode == "revive":
            rq = self.revive_quiz
            if isinstance(rq, dict):
                questions = rq.get("questions") or []
                index = int(rq.get("index", 0))
                if 0 <= index < len(questions):
                    return questions[index]
            return None
        return None

    def answer_quiz(self, option_idx: int) -> bool:
        """统一作答入口：按当前弹窗类型路由（0/1/2 对应 A/B/C）。"""
        mode = self.quiz_mode
        if mode == "gate":
            return self.answer_gate(option_idx)
        if mode == "fuse":
            return self._answer_fuse_quiz(option_idx)
        if mode == "revive":
            return self._resolve_revive(option_idx)
        return False

    def skip_quiz(self, reason: str = "skip") -> bool:
        """统一跳过/超时入口。"""
        mode = self.quiz_mode
        if mode == "gate":
            return self.skip_gate(reason)
        if mode == "fuse":
            return self._resolve_fuse_quiz(False, reason)
        if mode == "revive":
            return self._resolve_revive(None, reason)
        return False

    # ------------------------------------------------------------------ 微粒桥段

    def _update_episode(self, dt: float) -> None:
        """推进环境专属微粒桥段计时；到点发出表现事件，不改动任何玩法状态。"""
        if self.episode_kind is not None:
            self.episode_remaining = max(0.0, self.episode_remaining - dt)
            if self.episode_remaining <= 0.0:
                self.episode_kind = None
                self.episode_pos = None
            else:
                self.episode_pos = (float(self.head.x), float(self.head.y))
            return
        if not self._episodes_enabled:
            return
        self.episode_next_timer -= dt
        if self.episode_next_timer > 0.0:
            return
        self.episode_next_timer = self.episode_interval
        self.episode_kind = get_environment(self.environment).episode_kind
        self.episode_remaining = self.episode_duration
        self.episode_count += 1
        self.episode_pos = (float(self.head.x), float(self.head.y))
        self.events.append(
            {
                "kind": "particle_episode",
                "episode": self.episode_kind,
                "x": float(self.head.x),
                "y": float(self.head.y),
                "duration": self.episode_duration,
            }
        )

    # ------------------------------------------------------------------ 主循环

    def update(self, dt: float) -> None:
        """推进一帧逻辑，dt 为秒。仅在 running 状态下模拟。"""
        if self.state != "running" or dt <= 0:
            return
        if self.online_role is not None:
            self._update_online(dt)
            return
        if self.quiz_mode is not None:
            # 答题弹窗（三扉门 / 拆弹 / 复活）期间冻结全部模拟，只推进倒计时
            self.quiz_timer = max(0.0, self.quiz_timer - dt)
            if self.quiz_timer <= 0.0:
                self.skip_quiz("timeout")
            return
        self.time += dt
        self._advance_medium_clock(dt)
        self._update_episode(dt)
        self._update_medium(dt)
        self.explosions = [
            ExplosionFx(ex.x, ex.y, ex.radius, ex.ttl - dt, ex.total, ex.source)
            for ex in self.explosions
            if ex.ttl - dt > 0
        ]
        self.clouds = [
            GasCloud(
                cloud.kind,
                cloud.x + cloud.vx * dt,
                cloud.y + cloud.vy * dt,
                cloud.radius,
                cloud.ttl - dt,
                cloud.total,
                cloud.vx,
                cloud.vy,
            )
            for cloud in self.clouds
            if cloud.ttl - dt > 0
        ]
        self._update_pending_bursts(dt)
        if self._stopped():
            return
        self._update_hazards(dt)
        if self._stopped():
            return
        self._update_phase(dt)
        if self._stopped():
            return
        self._update_drops(dt)
        if self._stopped():
            return
        self._update_fuse(dt)
        if self._stopped():
            return
        self._update_status(dt)
        if self._stopped():
            return
        self._update_toxicity(dt)
        if self._stopped():
            return
        self._update_impurities(dt)
        self._update_temperature(dt)
        if self._stopped():
            return
        self._update_timers(dt)
        if self._stopped():
            return
        self._update_gate_walls()
        if self.quiz_mode is not None:
            return
        self._update_element_chips(dt)
        self._update_particles(dt)
        self._update_fh(dt)
        if self._stopped():
            return
        self._update_opponents(dt)
        if self._stopped():
            return
        self.move_acc += dt * self.current_speed
        guard = 0
        while self.move_acc >= 1.0 and not self._stopped() and guard < 64:
            self.move_acc -= 1.0
            self.step()
            guard += 1
        if self._stopped():
            return
        self._assembly_timer -= dt
        if self._assembly_timer <= 0.0:
            interval = max(
                0.1, float(self.cfg.get("assembly", {}).get("scan_interval", 2.0))
            )
            self._assembly_timer = interval
            self._evaluate_assembly()
            if self._stopped():
                return
        self._refresh_progress()

    def step(self) -> None:
        """执行单步移动（update 按节拍调用；单元测试也可直接调用）。"""
        if self._stopped():
            return
        crowded = self.crowded
        if not crowded:
            self.forced_straight = 0
            self.tension = 0

        # 1) 取出一个有效转向请求，并处理空间位阻规则
        new_dir: tuple[int, int] | None = None
        while self.pending_dirs:
            cand = self.pending_dirs.popleft()
            if cand == self.direction or _is_opposite(cand, self.direction):
                continue
            new_dir = cand
            break
        if new_dir is not None:
            if crowded and self.forced_straight > 0:
                # 刚性锁定期间的强行转向：照常生效，但累计张力
                self.direction = new_dir
                self.forced_straight = int(self.cfg["steric"]["forced_straight"])
                self.tension += 1
                if self.tension >= int(self.cfg["steric"]["tension_max"]):
                    loss = int(self.cfg["steric"]["tension_tail_loss"])
                    removed = self._remove_tail(loss)
                    self.tension = 0
                    self.forced_straight = 0
                    self.events.append({"kind": "steric", "amount": removed})
                    if self._check_length_lost():
                        return
            else:
                self.direction = new_dir
                if crowded:
                    self.forced_straight = int(self.cfg["steric"]["forced_straight"])
        elif self.forced_straight > 0:
            self.forced_straight -= 1
            if self.forced_straight == 0:
                self.tension = 0

        # 2) 计算新蛇头并检查边界 / 自身碰撞
        head = self.segments[0]
        nx = head.x + self.direction[0]
        ny = head.y + self.direction[1]
        if not (0 <= nx < self.cols and 0 <= ny < self.rows):
            self._game_over("wall")
            return
        body_cells = {(s.x, s.y) for s in self.segments[:-1]}
        if (nx, ny) in body_cells:
            self._game_over("self")
            return

        # 3) 前进并处理新蛇头所在格的事件
        self._advance_head(nx, ny)

    # ------------------------------------------------------------------ 移动与格子事件

    def _advance_head(self, nx: int, ny: int) -> None:
        tail = self.segments.pop()
        prev_tail_token = self._segment_token(tail)
        self.segments.insert(0, Segment(nx, ny))

        if self._hit_obstacle(nx, ny):
            if self._halted():
                return

        grow = 0
        tag: str | None = None
        ion: str | None = None
        token: str | None = None
        food = self._pop_item_at(self.foods, nx, ny)
        if food is not None:
            group_def = self.cfg["groups"][food.type_id]
            grow = int(group_def.get("grow", 1))
            if group_def.get("attach") in ("main", "side"):
                tag = food.type_id
            self._on_eat(food.type_id, nx, ny)
            if group_def.get("effect") != "inert":
                token = food.type_id
            if self._halted():
                return
        drop = self._pop_drop_at(nx, ny)
        if drop is not None:
            drop_grow = self._on_eat_drop(drop, nx, ny)
            grow += drop_grow
            if drop_grow > 0:
                ion = drop.ion
            token = drop.ion
            if self._halted():
                return
        crystal = self._pop_crystal_at(nx, ny)
        if crystal is not None:
            grow += self._on_eat_crystal(crystal, nx, ny)
            if self._halted():
                return
        particle = self._pop_item_at(self.particles, nx, ny)
        if particle is not None:
            gain = self._add_score(
                int(self.cfg.get("medium", {}).get("particle_score", 1))
            )
            self.events.append(
                {"kind": "eat_particle", "x": nx, "y": ny, "score": gain}
            )
        chip = self._pop_item_at(self.element_chips, nx, ny)
        if chip is not None:
            try:
                z = int(chip.type_id)
            except (TypeError, ValueError):
                z = 0
            if z > 0:
                self._collect_element(z, nx, ny)
        if grow > 0:
            self.segments.append(Segment(tail.x, tail.y, tag, ion))
            self._note_medium_growth(grow)
        if self.quiz_mode is not None:
            return
        if token is not None and not self._halted():
            self._try_combo(token, nx, ny, grew=grow > 0, prev_tail=prev_tail_token)
            if self._halted():
                return

        strong = self._pop_item_at(self.strongs, nx, ny)
        if strong is not None:
            self.stats["strong_eaten"] += 1
            tier = int(self.cfg["strongs"][strong.type_id]["tier"])
            role = redox_role(strong.type_id)
            rank = redox_rank(strong.type_id)
            if role is not None and self._redox_shield_swallows(role, rank):
                self._swallow(strong.type_id, role, rank, nx, ny, "field")
            else:
                self._apply_tier(tier)
                if not self._halted() and role is not None:
                    self._grant_redox_shield(role, rank, redox_label(strong.type_id))
            if self._halted():
                return

        contact = self._pop_contact_hazard(nx, ny)
        if contact is not None:
            self._trigger_contact_hazard(contact)
            if self._halted():
                return

        if self.node is not None and (self.node.x, self.node.y) == (nx, ny):
            self._trigger_node()

        self._check_opponent_collision()
        if self._halted():
            return

        self._check_win()
        self._refresh_progress()

    def _on_eat(self, type_id: str, x: int, y: int) -> None:
        group_def = self.cfg["groups"][type_id]
        if group_def.get("effect") == "inert" or type_id in self.cfg.get(
            "inert", {}
        ).get("gases", []):
            self._eat_inert(type_id, x, y, group_def)
            return
        mult = 1
        if self.catalyst_timer > 0:
            mult = int(self.cfg["catalyst"]["score_multiplier"])
        gain = self._add_score(int(group_def.get("score", 1)) * mult)
        self.eaten_count += 1
        self.stats["food_eaten"] += 1

        if self.consuming_timer > 0:
            self.consuming_timer = 0.0
            self.consume_tick = 0.0
            self.events.append({"kind": "consume_end"})

        temp_delta = float(group_def.get("temp", 0.0) or 0.0)
        if temp_delta:
            temp_cfg = self.cfg["temperature"]
            self.temp = _clamp(
                self.temp + temp_delta, float(temp_cfg["min"]), float(temp_cfg["max"])
            )

        pressure_delta = float(group_def.get("pressure", 0.0) or 0.0)
        if pressure_delta:
            pressure_cfg = self.cfg["pressure"]
            self.pressure = _clamp(
                self.pressure + pressure_delta,
                float(pressure_cfg["min"]),
                float(pressure_cfg["max"]),
            )
            self.inert_pressure = min(self.inert_pressure, self.pressure)

        effect = group_def.get("effect")
        if effect == "catalyst":
            self.catalyst_timer = float(self.cfg["catalyst"]["duration"])
            self.events.append({"kind": "catalyst"})
        elif effect == "shield":
            self.shield = True
            self.events.append({"kind": "shield"})
            self._disarm_fuse("buffer")
        elif effect in ("peroxide", "azide"):
            self._start_fuse(str(effect))

        # 中毒基团摄入与缓冲剂/降温解毒
        tox_delta = float(self.cfg["toxicity"]["group_deltas"].get(type_id, 0.0) or 0.0)
        if tox_delta:
            self._change_toxicity(tox_delta)
        if effect == "shield":
            relief = float(self.cfg["toxicity"].get("buf_relief", 0.0))
            if relief > 0.0 and self.toxicity > 0.0:
                self._change_toxicity(-relief)
        if self.burning_timer > 0.0 and (type_id == "COLD" or temp_delta < 0.0):
            self._extinguish("cool")

        self.events.append(
            {
                "kind": "eat",
                "group": type_id,
                "score": gain,
                "x": x,
                "y": y,
                "mult": mult,
            }
        )
        if self.eaten_count % int(self.cfg["gameplay"]["speed_step_every"]) == 0:
            self.events.append({"kind": "speed_up"})

        target = self._scaled_count(self.cfg["spawn"]["food_target"])
        while len(self.foods) < target:
            if not self._spawn_food():
                break

    def _eat_inert(
        self, type_id: str, x: int, y: int, group_def: dict[str, Any]
    ) -> None:
        """吃下惰性气体：不计催化倍率、不参与组合反应，稀释场上气云。"""
        gain = self._add_score(int(group_def.get("score", 1)))
        self.eaten_count += 1
        self.stats["food_eaten"] += 1
        self.stats["inert_eaten"] += 1
        if self.consuming_timer > 0:
            self.consuming_timer = 0.0
            self.consume_tick = 0.0
            self.events.append({"kind": "consume_end"})
        diluted = self._apply_inert_dilution(x, y)
        self.events.append(
            {
                "kind": "eat",
                "group": type_id,
                "score": gain,
                "x": x,
                "y": y,
                "mult": 1,
            }
        )
        self.events.append(
            {
                "kind": "inert",
                "gas": type_id,
                "x": x,
                "y": y,
                "score": gain,
                "diluted": diluted,
                "toxicity": self.toxicity,
                "pressure": self.pressure,
                "inert_pressure": self.inert_pressure,
            }
        )
        if self.eaten_count % int(self.cfg["gameplay"]["speed_step_every"]) == 0:
            self.events.append({"kind": "speed_up"})
        target = self._scaled_count(self.cfg["spawn"]["food_target"])
        while len(self.foods) < target:
            if not self._spawn_food():
                break

    def _apply_inert_dilution(self, x: int, y: int) -> int:
        """惰性稀释：非惰性气云半径与时长打折，降浓度/毒性，升总压与惰性分压，并留下惰性云。"""
        cfg = self.cfg.get("inert", {})
        shrink = float(cfg.get("cloud_shrink", 0.25))
        ttl_cut = float(cfg.get("cloud_ttl_cut", 0.25))
        min_r = float(cfg.get("cloud_min_radius", 0.6))
        diluted = 0
        kept: list[GasCloud] = []
        for cloud in self.clouds:
            if cloud.kind == "inert":
                kept.append(cloud)
                continue
            cloud.radius = max(min_r, cloud.radius * (1.0 - shrink))
            cloud.ttl = cloud.ttl * (1.0 - ttl_cut)
            diluted += 1
            if cloud.ttl > 0.0:
                kept.append(cloud)
        self.clouds = kept
        self._add_conc(-float(cfg.get("conc_reduce", 8.0)))
        self._change_toxicity(-float(cfg.get("toxicity_reduce", 4.0)))
        p_gain = float(cfg.get("pressure_gain", 5.0))
        p_max = float(self.cfg["pressure"]["max"])
        self.pressure = min(p_max, self.pressure + p_gain)
        self.inert_pressure = min(self.pressure, self.inert_pressure + p_gain)
        radius = float(cfg.get("cloud_radius", 2.4))
        ttl = float(cfg.get("cloud_ttl", 4.0))
        self.clouds.append(GasCloud("inert", float(x), float(y), radius, ttl, ttl))
        return diluted

    def _pop_item_at(self, items: list[FieldItem], x: int, y: int) -> FieldItem | None:
        for index, item in enumerate(items):
            if item.x == x and item.y == y:
                return items.pop(index)
        return None

    def _pop_drop_at(self, x: int, y: int) -> DropItem | None:
        for index, drop in enumerate(self.drops):
            if drop.x == x and drop.y == y:
                return self.drops.pop(index)
        return None

    def _on_eat_drop(self, drop: DropItem, x: int, y: int) -> int:
        """吃掉对手掉落离子：计分、增长、补浓度，并解除该掉落物（易爆物被吃即拆除引信）。"""
        mult = 1
        if self.catalyst_timer > 0:
            mult = int(self.cfg["catalyst"]["score_multiplier"])
        gain = self._add_score(max(1, int(drop.score)) * mult)
        self.eaten_count += 1
        self.stats["drop_eaten"] += 1
        self._add_conc(float(self.cfg["phase"]["drop_conc"]))
        if self.consuming_timer > 0:
            self.consuming_timer = 0.0
            self.consume_tick = 0.0
            self.events.append({"kind": "consume_end"})
        self.events.append(
            {
                "kind": "eat_drop",
                "ion": drop.ion,
                "score": gain,
                "x": x,
                "y": y,
                "mult": mult,
                "volatile": drop.fuse >= 0.0,
            }
        )
        if self.eaten_count % int(self.cfg["gameplay"]["speed_step_every"]) == 0:
            self.events.append({"kind": "speed_up"})
        return max(0, int(drop.grow))

    def _pop_crystal_at(self, x: int, y: int) -> SaltCrystal | None:
        for index, crystal in enumerate(self.crystals):
            if crystal.x == x and crystal.y == y:
                return self.crystals.pop(index)
        return None

    def _on_eat_crystal(self, crystal: SaltCrystal, x: int, y: int) -> int:
        """吃掉盐晶：计分、补链并降低过饱和度。"""
        phase = self.cfg["phase"]
        mult = 1
        if self.catalyst_timer > 0:
            mult = int(self.cfg["catalyst"]["score_multiplier"])
        gain = self._add_score(int(phase["crystal_score"]) * mult)
        self.eaten_count += 1
        self.stats["crystal_eaten"] += 1
        if self.consuming_timer > 0:
            self.consuming_timer = 0.0
            self.consume_tick = 0.0
            self.events.append({"kind": "consume_end"})
        self._add_conc(-float(phase["crystal_conc"]))
        self.events.append(
            {
                "kind": "eat_crystal",
                "x": x,
                "y": y,
                "score": gain,
                "mult": mult,
            }
        )
        if self.eaten_count % int(self.cfg["gameplay"]["speed_step_every"]) == 0:
            self.events.append({"kind": "speed_up"})
        return int(phase["crystal_grow"])

    def _add_conc(self, delta: float) -> None:
        phase = self.cfg["phase"]
        self.conc = _clamp(self.conc + delta, 0.0, float(phase["conc_max"]))

    # ------------------------------------------------------------------ 组合反应

    def _prune_recent(self) -> None:
        window = self._combo_window()
        cutoff = self.time - window
        while self.recent_eaten and self.recent_eaten[0][1] < cutoff:
            self.recent_eaten.popleft()

    def _find_reaction(self, a: str, b: str) -> str | None:
        return self._reaction_pairs.get(frozenset((a, b)))

    @staticmethod
    def _segment_token(segment: Segment) -> str | None:
        return segment.group or segment.ion

    def _remove_recent_token(self, token: str) -> None:
        for index in range(len(self.recent_eaten) - 1, -1, -1):
            if self.recent_eaten[index][0] == token:
                del self.recent_eaten[index]
                return

    def _try_combo(
        self,
        token: str,
        x: int,
        y: int,
        grew: bool = True,
        prev_tail: str | None = None,
    ) -> None:
        """尝试组合反应：时间窗内搭档 + 链尾相邻，双触发，同一口只触发一次。

        链尾相邻有两种形态：新尾节与链表尾倒数第二节带的标签配对（合成状态），
        或与刚刚被新尾节顶替的上一节链尾标签配对（正常生长时尾节每步后移一格，
        上一口留下的标签随尾节被弹出，这里显式接住它作为相邻搭档）。
        """
        if self.state != "running":
            return
        reactions = self.cfg["reactions"]
        self._prune_recent()
        window = self._combo_window()
        # 1) 时间窗：与最近吃下的未反应搭档配对（倒序取最近一个）
        for index in range(len(self.recent_eaten) - 1, -1, -1):
            other, eaten_at = self.recent_eaten[index]
            if self.time - eaten_at > window + 1e-9:
                break
            rid = self._find_reaction(other, token)
            if rid is not None:
                del self.recent_eaten[index]
                self._apply_reaction(rid, x, y, "window")
                return
        # 2) 链尾相邻：仅当这一口确实长出了新尾节时才检查
        if grew:
            pairs: list[tuple[str | None, str | None]] = []
            if len(self.segments) >= 2:
                pairs.append(
                    (
                        self._segment_token(self.segments[-2]),
                        self._segment_token(self.segments[-1]),
                    )
                )
            pairs.append((prev_tail, token))
            for a, b in pairs:
                if not a or not b or b != token:
                    continue
                rid = self._find_reaction(a, b)
                if rid is not None:
                    self._remove_recent_token(a)
                    self._apply_reaction(rid, x, y, "chain")
                    return
        self.recent_eaten.append((token, self.time))
        cap = int(reactions.get("max_recent", 24))
        while len(self.recent_eaten) > cap:
            self.recent_eaten.popleft()

    def _apply_reaction(self, rid: str, x: int, y: int, via: str) -> None:
        """结算一次组合反应：计分、护盾、温度/压力/毒性/浓度与特殊状态。"""
        rcfg = self.cfg["reactions"]["kinds"][rid]
        temp_before = self.temp
        mult = 1
        if self.catalyst_timer > 0:
            mult = int(self.cfg["catalyst"]["score_multiplier"])
        gain = int(rcfg.get("score", 0))
        if rcfg.get("shield"):
            if self.shield:
                gain += int(rcfg.get("shield_bonus", 0))
            else:
                self.shield = True
                self.events.append({"kind": "shield"})
        gain *= mult
        gain = self._add_score(gain, reaction=True)
        if rcfg.get("conc"):
            self._add_conc(float(rcfg["conc"]))
        if rcfg.get("temp"):
            temp_cfg = self.cfg["temperature"]
            self.temp = _clamp(
                self.temp + float(rcfg["temp"]),
                float(temp_cfg["min"]),
                float(temp_cfg["max"]),
            )
        if rcfg.get("pressure"):
            pressure_cfg = self.cfg["pressure"]
            self.pressure = _clamp(
                self.pressure + float(rcfg["pressure"]),
                float(pressure_cfg["min"]),
                float(pressure_cfg["max"]),
            )
            self.inert_pressure = min(self.inert_pressure, self.pressure)
        if rcfg.get("flammable"):
            self.flammable_timer = max(self.flammable_timer, float(rcfg["flammable"]))
        if rcfg.get("toxicity"):
            self._change_toxicity(float(rcfg["toxicity"]))
        self.events.append(
            {"kind": "combo", "id": rid, "x": x, "y": y, "score": gain, "via": via}
        )
        self.stats["combos"] += 1
        if via == "window":
            self.stats["combos_window"] += 1
        elif via == "chain":
            self.stats["combos_chain"] += 1
        # 组合反应推进相变进程；同一反应若同时完成方程式也只计一次
        self._add_medium_bonus("reaction")
        eq = self._eq_by_id.get(rid)
        if eq is not None:
            self._record_equation(rid, eq, via)
        if rid == "redox":
            self.events.append({"kind": "redox", "x": x, "y": y})
        elif rid == "neutralize" and self.state == "running":
            if temp_before >= float(rcfg.get("boil_temp", 60.0)):
                temp_cfg = self.cfg["temperature"]
                self.temp = _clamp(
                    self.temp + float(rcfg.get("boil_temp_extra", 6.0)),
                    float(temp_cfg["min"]),
                    float(temp_cfg["max"]),
                )
                lose_len = int(self.cfg["gameplay"]["lose_length"])
                loss = min(
                    int(rcfg.get("boil_tail_loss", 1)),
                    max(0, len(self.segments) - (lose_len + 1)),
                )
                removed = self._remove_tail(loss) if loss > 0 else 0
                self.events.append({"kind": "boil", "x": x, "y": y, "amount": removed})

    # ------------------------------------------------------------------ 中毒

    def _toxicity_gain_mult(self) -> float:
        """正向毒性增量的折算系数：Lv3 合成技师 ×0.7，惰性云内 ×0.5。"""
        mult = 1.0
        if self.level >= 3:
            mult *= float(
                self.cfg.get("levels", {})
                .get("lv3", {})
                .get("toxicity_growth_mult", 1.0)
            )
        if self._head_in_cloud("inert"):
            mult *= float(self.cfg.get("inert", {}).get("toxicity_gain_mult", 0.5))
        return mult

    def _change_toxicity(self, delta: float, pre_scaled: bool = False) -> None:
        cfg = self.cfg["toxicity"]
        before = self.toxicity
        if delta > 0.0 and not pre_scaled:
            delta *= self._toxicity_gain_mult()
        self.toxicity = _clamp(before + delta, 0.0, float(cfg["max"]))
        if self.toxicity == before:
            return
        mild = float(cfg["mild_threshold"])
        severe = float(cfg["severe_threshold"])
        old_level = 2 if before >= severe else 1 if before >= mild else 0
        new_level = 2 if self.toxicity >= severe else 1 if self.toxicity >= mild else 0
        if new_level > old_level:
            head = self.segments[0]
            self.events.append(
                {
                    "kind": "poison",
                    "level": new_level,
                    "x": head.x,
                    "y": head.y,
                }
            )
        elif old_level > 0 and new_level == 0 and delta < 0.0:
            self.stats["poison_recoveries"] += 1
        if self.toxicity >= float(cfg["max"]) - 1e-9 and not self._halted():
            self._game_over("poison")

    def _update_toxicity(self, dt: float) -> None:
        """毒气云/液溴池累积毒性；否则按秒衰减；重度中毒按节拍掉尾。"""
        cfg = self.cfg["toxicity"]
        toxic_gases = tuple(cfg.get("toxic_gases", ()))
        exposed = self._head_in_clouds(toxic_gases) or self._head_in_pool()
        if exposed:
            self._change_toxicity(float(cfg["cloud_per_sec"]) * dt)
        else:
            self._change_toxicity(-float(cfg["decay_per_sec"]) * dt)
        if self._halted():
            return
        if self.toxicity >= float(cfg["severe_threshold"]) - 1e-9:
            self.poison_tick += dt
            interval = max(1e-6, float(cfg["severe_interval"]))
            while self.poison_tick >= interval and not self._halted():
                self.poison_tick -= interval
                removed = self._remove_tail(int(cfg["severe_tail_loss"]))
                head = self.segments[0]
                self.events.append(
                    {
                        "kind": "poison_tick",
                        "amount": removed,
                        "x": head.x,
                        "y": head.y,
                    }
                )
                if self._check_length_lost():
                    return
        else:
            self.poison_tick = 0.0

    # -------------------------------------------------------- 延迟引信与连锁引爆

    def _start_fuse(self, kind: str) -> None:
        cfg = self.cfg["delayed"][kind]
        fuse = float(cfg["fuse"])
        self.fuse_kind = kind
        self.fuse_timer = fuse
        self.fuse_total = fuse
        head = self.segments[0]
        self.events.append(
            {
                "kind": "fuse_start",
                "fuse": kind,
                "seconds": fuse,
                "x": head.x,
                "y": head.y,
            }
        )
        self.fuse_quiz = None
        quiz_cfg = self.cfg.get("quiz", {})
        if bool(quiz_cfg.get("fuse_quiz_enabled", False)):
            if not self._quiz_bank:
                self._quiz_bank = quiz.build_bank(self.cfg, self._science_rng)
            topics = quiz.FUSE_TOPIC_BY_KIND.get(kind, quiz.FUSE_TOPIC_IDS)
            question = quiz.pick_from_topics(
                self._quiz_bank, topics, self._quiz_used, self._science_rng
            )
            if question is None:
                question = quiz.pick_question(
                    self._quiz_bank, self._quiz_used, self._science_rng
                )
            if question is not None:
                self.fuse_quiz = {"kind": kind, "question": question}
                seconds = max(1.0, float(quiz_cfg.get("fuse_time_seconds", 10.0)))
                self.quiz_time_limit = seconds
                self.quiz_timer = seconds

    def _disarm_fuse(self, reason: str) -> None:
        if self.fuse_kind is None:
            return
        self.fuse_kind = None
        self.fuse_timer = 0.0
        self.fuse_total = 0.0
        self.stats["fuse_disarms"] += 1
        head = self.segments[0]
        self.events.append(
            {"kind": "fuse_disarm", "reason": reason, "x": head.x, "y": head.y}
        )

    def _answer_fuse_quiz(self, option_idx: int) -> bool:
        fq = self.fuse_quiz
        if self.state != "running" or not isinstance(fq, dict):
            return False
        question = fq.get("question")
        if not isinstance(question, quiz.Question):
            return False
        try:
            idx = int(option_idx)
        except (TypeError, ValueError):
            return False
        if not 0 <= idx < len(question.options):
            return False
        return self._resolve_fuse_quiz(idx == int(question.answer), "answer")

    def _resolve_fuse_quiz(self, correct: bool, reason: str) -> bool:
        fq = self.fuse_quiz
        if self.state != "running" or not isinstance(fq, dict):
            return False
        question = fq.get("question")
        kind = str(fq.get("kind", "peroxide"))
        qid = question.id if isinstance(question, quiz.Question) else ""
        self.fuse_quiz = None
        self.quiz_timer = 0.0
        head = self.segments[0]
        if correct and self.fuse_kind == kind and kind in ("peroxide", "azide"):
            self._disarm_fuse("quiz")
            gain = self._add_score(
                int(self.cfg.get("quiz", {}).get("fuse_reward_score", 2))
            )
            self.events.append(
                {
                    "kind": "fuse_quiz_result",
                    "correct": True,
                    "reason": reason,
                    "qid": qid,
                    "fuse": kind,
                    "score": gain,
                    "x": head.x,
                    "y": head.y,
                }
            )
        else:
            self.events.append(
                {
                    "kind": "fuse_quiz_result",
                    "correct": False,
                    "reason": reason,
                    "qid": qid,
                    "fuse": kind,
                    "remaining": max(0.0, self.fuse_timer),
                    "x": head.x,
                    "y": head.y,
                }
            )
        return True

    def _update_fuse(self, dt: float) -> None:
        if self.fuse_kind is None:
            return
        self.fuse_timer -= dt
        if self.fuse_timer <= 0.0:
            self._detonate_charge()

    def _detonate_charge(self) -> None:
        """随身引信到时：以蛇头为中心爆炸，对玩家按一级截断（不直接判负），震碎范围内对手蛇。"""
        kind = self.fuse_kind
        if kind not in ("peroxide", "azide"):
            self.fuse_kind = None
            return
        cfg = self.cfg["delayed"][kind]
        self.fuse_kind = None
        self.fuse_timer = 0.0
        self.fuse_total = 0.0
        head = self.segments[0]
        cx, cy = float(head.x), float(head.y)
        radius = float(cfg["radius"]) * self.blast_scale
        if self._head_in_cloud("inert"):
            radius *= float(self.cfg.get("inert", {}).get("blast_radius_mult", 0.8))
        fx_time = float(self.cfg["fh"]["explosion_fx_time"])
        self.explosions.append(ExplosionFx(cx, cy, radius, fx_time, fx_time, kind))
        self.events.append(
            {
                "kind": "explode",
                "x": cx,
                "y": cy,
                "radius": radius,
                "source": kind,
                "tier": 1,
            }
        )
        temp_cfg = self.cfg["temperature"]
        self.temp = _clamp(
            self.temp + self._scaled_explosion_temp(float(cfg.get("temp", 0.0))),
            float(temp_cfg["min"]),
            float(temp_cfg["max"]),
        )
        for opponent in list(self.opponents):
            if any(self._in_blast(ox, oy, cx, cy, radius) for ox, oy in opponent.cells):
                self._shatter_opponent(opponent, skip=None)
        self._apply_tier(1)
        if self._halted():
            return
        smoke_r = float(cfg.get("smoke_radius", 1.6))
        smoke_t = float(cfg.get("smoke_ttl", 1.4))
        self.clouds.append(GasCloud("smoke", cx, cy, smoke_r, smoke_t, smoke_t))
        self.events.append(
            {
                "kind": "gas",
                "gas": "smoke",
                "x": cx,
                "y": cy,
                "radius": smoke_r,
                "ttl": smoke_t,
            }
        )
        self._trigger_chain(cx, cy, radius)

    def _add_chain_score(self, x: float, y: float) -> None:
        score = self._add_score(int(self.cfg["delayed"].get("chain_score", 2)))
        self.events.append(
            {"kind": "chain", "x": float(x), "y": float(y), "score": score}
        )

    def _remove_cloud(self, cloud: GasCloud) -> bool:
        for index, other in enumerate(self.clouds):
            if other is cloud:
                self.clouds.pop(index)
                return True
        return False

    def _schedule_fuel_ignite(self, cloud: GasCloud, chained: bool) -> None:
        if not self._remove_cloud(cloud):
            return
        delay = float(self.cfg["hazards"]["fuel"].get("ignite_delay", 0.3))
        self.pending_bursts.append(
            PendingBurst("fuel", cloud.x, cloud.y, delay, delay, chained, cloud)
        )

    def _trigger_chain(self, cx: float, cy: float, radius: float) -> None:
        """爆炸波及范围内的易爆掉落 / NG / 干冰 / 燃气云排入 0.3 秒连锁队列；
        液溴池立即蒸发。"""
        delay = float(self.cfg["delayed"]["chain_delay"])
        for drop in list(self.drops):
            if drop.fuse >= 0.0 and self._in_blast(drop.x, drop.y, cx, cy, radius):
                self.drops.remove(drop)
                self.pending_bursts.append(
                    PendingBurst(
                        "drop",
                        float(drop.x),
                        float(drop.y),
                        delay,
                        delay,
                        True,
                        drop,
                    )
                )
        for hazard in list(self.hazards):
            if hazard.kind not in ("ng", "dryice"):
                continue
            if not self._in_blast(hazard.x, hazard.y, cx, cy, radius):
                continue
            self.hazards.remove(hazard)
            self.pending_bursts.append(
                PendingBurst(
                    hazard.kind,
                    float(hazard.x),
                    float(hazard.y),
                    delay,
                    delay,
                    True,
                    hazard,
                )
            )
        for cloud in list(self.clouds):
            if cloud.kind != "fuel":
                continue
            if self._in_blast(cloud.x, cloud.y, cx, cy, radius + cloud.radius):
                self._schedule_fuel_ignite(cloud, chained=True)
        for pool in list(self.pools):
            if self._in_blast(pool.x, pool.y, cx, cy, radius + pool.radius):
                self._evaporate_pool(pool, "blast")

    def _update_pending_bursts(self, dt: float) -> None:
        if not self.pending_bursts:
            return
        ready: list[PendingBurst] = []
        kept: list[PendingBurst] = []
        for burst in self.pending_bursts:
            burst.timer -= dt
            if burst.timer <= 0.0:
                ready.append(burst)
            else:
                kept.append(burst)
        self.pending_bursts = kept
        for burst in ready:
            if self._halted():
                return
            self._resolve_burst(burst)

    def _resolve_burst(self, burst: PendingBurst) -> None:
        kind = burst.kind
        if kind == "drop":
            drop = burst.target
            if isinstance(drop, DropItem):
                self._explode_volatile_drop(drop, chained=burst.chained)
        elif kind == "ng":
            cfg = self.cfg["hazards"]["ng"]
            self._blast(
                burst.x,
                burst.y,
                float(cfg["radius"]),
                source="ng",
                tier=int(cfg.get("tier", 1)),
                temp_delta=float(cfg.get("temp", 0.0)),
                chained=burst.chained,
            )
        elif kind == "fuel":
            cloud = burst.target
            if isinstance(cloud, GasCloud):
                self._ignite_fuel_cloud(cloud, chained=burst.chained)
        elif kind == "dryice":
            if burst.chained:
                self._add_chain_score(burst.x, burst.y)
            self._sublimate_dryice(burst.x, burst.y)

    def _ignite_flammable_in_radius(
        self, cx: float, cy: float, radius: float, source: str
    ) -> None:
        if self.flammable_timer <= 0.0 or self.burning_timer > 0.0:
            return
        if any(self._in_blast(s.x, s.y, cx, cy, radius) for s in self.segments):
            self._ignite_player(source)

    def _ignite_player(self, source: str) -> None:
        if self.burning_timer > 0.0 or self.state != "running":
            return
        if self._head_in_cloud("inert"):
            # 惰性气体云内无法被引燃
            return
        self.burning_timer = float(self.cfg["flammable"]["burn_duration"])
        self.burning_tick = 0.0
        self.flammable_timer = 0.0
        head = self.segments[0]
        self.events.append(
            {"kind": "ignite", "source": source, "x": head.x, "y": head.y}
        )

    def _extinguish(self, reason: str) -> None:
        if self.burning_timer <= 0.0:
            return
        self.burning_timer = 0.0
        self.burning_tick = 0.0
        head = self.segments[0]
        self.events.append(
            {"kind": "extinguish", "reason": reason, "x": head.x, "y": head.y}
        )

    def _update_status(self, dt: float) -> None:
        """易燃倒计时与燃烧状态：按节拍掉尾、O₂ 云内加速燃烧、CO₂ 云内熄灭。"""
        if self.flammable_timer > 0.0:
            self.flammable_timer = max(0.0, self.flammable_timer - dt)
        if self.burning_timer <= 0.0:
            self.burning_tick = 0.0
            return
        head = self.segments[0]
        if self._head_in_cloud("inert"):
            self._extinguish("inert")
            return
        if self._head_in_cloud("co2"):
            self._extinguish("co2")
            return
        self.burning_timer -= dt
        if self.burning_timer <= 0.0:
            self.burning_timer = 0.0
            self.burning_tick = 0.0
            self.events.append(
                {
                    "kind": "extinguish",
                    "reason": "timeout",
                    "x": head.x,
                    "y": head.y,
                }
            )
            return
        cfg = self.cfg["flammable"]
        interval = max(1e-6, float(cfg["burn_interval"]))
        if self._head_in_cloud("o2"):
            interval *= max(0.1, float(cfg.get("o2_burn_factor", 0.5)))
        self.burning_tick += dt
        while (
            self.burning_tick >= interval
            and not self._halted()
            and self.burning_timer > 0.0
        ):
            self.burning_tick -= interval
            removed = self._remove_tail(int(cfg.get("burn_tail_loss", 1)))
            self.events.append(
                {
                    "kind": "burn",
                    "amount": removed,
                    "x": head.x,
                    "y": head.y,
                    "source": "burning",
                }
            )
            if self._check_length_lost():
                return

    # ------------------------------------------------------------------ 伤害与治疗

    def _remove_tail(self, count: int) -> int:
        removed = 0
        while removed < count and len(self.segments) > 1:
            self.segments.pop()
            removed += 1
        return removed

    def _check_length_lost(self) -> bool:
        if self.revive_grace_timer > 0.0:
            return False
        if len(self.segments) <= int(self.cfg["gameplay"]["lose_length"]):
            self._game_over("length")
            return True
        return False

    def _game_over(self, reason: str) -> None:
        if self.state == "game_over" or self.revive_quiz is not None:
            return
        if self.revive_grace_timer > 0.0:
            return
        quiz_cfg = self.cfg.get("quiz", {})
        max_revives = int(quiz_cfg.get("revive_max_per_run", 1))
        if bool(quiz_cfg.get("revive_enabled", False)) and self.revive_used < max(
            0, max_revives
        ):
            self._begin_revive(reason)
            return
        self._finalize_game_over(reason)

    def _finalize_game_over(self, reason: str) -> None:
        if self.state == "game_over":
            return
        self.state = "game_over"
        self.game_over_reason = reason
        self.active_gate = None
        self.fuse_quiz = None
        self.revive_quiz = None
        self.quiz_timer = 0.0
        self.events.append({"kind": "game_over", "reason": reason})

    def _begin_revive(self, reason: str) -> None:
        quiz_cfg = self.cfg.get("quiz", {})
        self.revive_used += 1
        if not self._quiz_bank:
            self._quiz_bank = quiz.build_bank(self.cfg, self._science_rng)
        total = max(1, int(quiz_cfg.get("revive_total", 3)))
        needed = min(total, max(1, int(quiz_cfg.get("revive_needed", 2))))
        seconds = max(1.0, float(quiz_cfg.get("revive_time_seconds", 12.0)))
        questions = quiz.pick_many(
            self._quiz_bank, self._quiz_used, self._science_rng, total
        )
        if not questions:
            self._finalize_game_over(reason)
            return
        self.revive_quiz = {
            "questions": questions,
            "index": 0,
            "correct": 0,
            "wrong": 0,
            "needed": needed,
            "total": len(questions),
            "time_seconds": seconds,
            "reason": reason,
        }
        self.quiz_time_limit = seconds
        self.quiz_timer = seconds
        head = self.segments[0] if self.segments else None
        self.events.append(
            {
                "kind": "revive_prompt",
                "reason": reason,
                "total": len(questions),
                "needed": needed,
                "seconds": seconds,
                "x": head.x if head is not None else 0,
                "y": head.y if head is not None else 0,
            }
        )

    def _resolve_revive(self, option_idx: int | None, reason: str = "") -> bool:
        rq = self.revive_quiz
        if self.state != "running" or not isinstance(rq, dict):
            return False
        questions = rq.get("questions") or []
        index = int(rq.get("index", 0))
        if not 0 <= index < len(questions):
            return False
        question = questions[index]
        if option_idx is None:
            correct = False
        else:
            try:
                idx = int(option_idx)
            except (TypeError, ValueError):
                return False
            if not 0 <= idx < len(question.options):
                return False
            correct = idx == int(question.answer)
        needed = int(rq.get("needed", 2))
        total = int(rq.get("total", len(questions)))
        if correct:
            rq["correct"] = int(rq.get("correct", 0)) + 1
        else:
            rq["wrong"] = int(rq.get("wrong", 0)) + 1
        who = str(rq.get("who", "host"))
        head = (
            self._online_head(who) if bool(rq.get("online")) else self._own_head_cell()
        )
        self.events.append(
            {
                "kind": "revive_answer",
                "who": who,
                "qid": question.id,
                "correct": bool(correct),
                "reason": reason,
                "index": index,
                "total": total,
                "correct_count": int(rq["correct"]),
                "wrong_count": int(rq["wrong"]),
                "needed": needed,
                "x": head[0] if head is not None else 0,
                "y": head[1] if head is not None else 0,
            }
        )
        if int(rq["correct"]) >= needed:
            self._finish_revive(True)
            return True
        remaining = total - index - 1
        if remaining <= 0 or int(rq["correct"]) + remaining < needed:
            self._finish_revive(False)
            return True
        rq["index"] = index + 1
        seconds = max(1.0, float(rq.get("time_seconds", 12.0)))
        self.quiz_time_limit = seconds
        self.quiz_timer = seconds
        return True

    def _finish_revive(self, success: bool) -> None:
        rq = self.revive_quiz
        if not isinstance(rq, dict):
            return
        origin = str(rq.get("reason", "wall"))
        online = bool(rq.get("online"))
        who = str(rq.get("who", "host"))
        self.revive_quiz = None
        self.quiz_timer = 0.0
        head = self._online_head(who) if online else self._own_head_cell()
        if success:
            self.stats["revives"] = int(self.stats.get("revives", 0)) + 1
            if online:
                self._restore_online_revive(who)
                head = self._online_head(who)
            else:
                self._restore_after_revive()
                head = self._own_head_cell() or head
            self.events.append(
                {
                    "kind": "revive_success",
                    "who": who,
                    "grace": self.revive_grace_timer,
                    "x": head[0] if head is not None else 0,
                    "y": head[1] if head is not None else 0,
                }
            )
            if online:
                self._continue_online_revive(origin)
            return
        self.events.append(
            {
                "kind": "revive_failed",
                "who": who,
                "reason": origin,
                "x": head[0] if head is not None else 0,
                "y": head[1] if head is not None else 0,
            }
        )
        if online:
            self.online_dead_now[who] = origin
            self.online_revive_queue = []
            self._online_settle_crash()
            return
        self._finalize_game_over(origin)

    def _own_head_cell(self) -> tuple[int, int] | None:
        if not self.segments:
            return None
        head = self.segments[0]
        return (head.x, head.y)

    def _online_head(self, who: str) -> tuple[int, int] | None:
        """联机中某位玩家的蛇头坐标（host = 本机蛇，guest = 对手蛇）。"""
        if who == "guest":
            rival = self.rival
            if rival is None or not rival.segments:
                return None
            head = rival.segments[0]
            return (head.x, head.y)
        return self._own_head_cell()

    def _restore_after_revive(self) -> None:
        """复活成功：回到安全位置，恢复初始/保底长度，清除随身引信与负面状态。"""
        quiz_cfg = self.cfg.get("quiz", {})
        min_length = max(1, int(quiz_cfg.get("revive_min_length", 6)))
        target = max(min_length, int(getattr(self, "_initial_length", min_length)))
        target = min(target, max(1, self.cols - 2))
        blocked = self._revive_blocked_cells()
        candidates: list[tuple[int, int]] = []
        for y in range(self.rows):
            for x0 in range(target - 1, self.cols):
                cells = [(x0 - i, y) for i in range(target)]
                if any(c in blocked for c in cells):
                    continue
                candidates.append((x0, y))
        if candidates:
            x0, y0 = self._science_rng.choice(candidates)
        else:
            y0 = self.rows // 2
            x0 = min(self.cols - 1, max(target - 1, self.cols // 4))
            cells_set = {(x0 - i, y0) for i in range(target)}
            self.obstacles = [o for o in self.obstacles if (o.x, o.y) not in cells_set]
            self.hazards = [h for h in self.hazards if (h.x, h.y) not in cells_set]
            self.element_chips = [
                c for c in self.element_chips if (c.x, c.y) not in cells_set
            ]
            for opponent in self.opponents:
                opponent.cells = [c for c in opponent.cells if c not in cells_set]
            self.opponents = [op for op in self.opponents if op.cells]
        self.segments = [Segment(x0 - i, y0) for i in range(target)]
        self.direction = DIR_RIGHT
        self.hit_cooldown = 0.0
        self.pending_dirs.clear()
        self.move_acc = 0.0
        self.forced_straight = 0
        self.tension = 0
        self.fuse_kind = None
        self.fuse_timer = 0.0
        self.fuse_total = 0.0
        self.fuse_quiz = None
        self.consuming_timer = 0.0
        self.consume_tick = 0.0
        self.burning_timer = 0.0
        self.burning_tick = 0.0
        self.flammable_timer = 0.0
        self.toxicity = float(self.cfg["toxicity"].get("start", 0.0))
        self.poison_tick = 0.0
        self.pressure = float(self.cfg["pressure"]["min"])
        self.pressure_drain_acc = 0.0
        self.inert_pressure = 0.0
        temp_cfg = self.cfg["temperature"]
        self.temp = _clamp(
            self.temp,
            float(temp_cfg["comfort_min"]),
            float(temp_cfg["comfort_max"]),
        )
        self.revive_grace_timer = max(
            0.0, float(quiz_cfg.get("revive_grace_seconds", 3.0))
        )
        self.stats["max_length"] = max(
            int(self.stats.get("max_length", self.length)), self.length
        )

    def _revive_blocked_cells(self) -> set[tuple[int, int]]:
        blocked: set[tuple[int, int]] = set()
        for obstacle in self.obstacles:
            blocked.add((obstacle.x, obstacle.y))
        for wall in self.gate_walls:
            blocked.update(wall.ends)
            blocked.update(wall.gates)
        for opponent in self.opponents:
            blocked.update(opponent.cells)
        for hazard in self.hazards:
            blocked.add((hazard.x, hazard.y))
        for chip in self.element_chips:
            blocked.add((chip.x, chip.y))
        for drop in self.drops:
            blocked.add((drop.x, drop.y))
        for crystal in self.crystals:
            blocked.add((crystal.x, crystal.y))
        for strong in self.strongs:
            blocked.add((strong.x, strong.y))
        zones: list[tuple[float, float, float]] = []
        for fire in self.fires:
            zones.append((fire.x, fire.y, fire.radius + 0.5))
        for pool in self.pools:
            zones.append((pool.x, pool.y, pool.radius + 0.5))
        for cloud in self.clouds:
            if cloud.kind in ("cl2", "br2", "fuel", "toxic", "smoke"):
                zones.append((cloud.x, cloud.y, cloud.radius + 0.5))
        for imp in self.impurities:
            zones.append((imp.x, imp.y, imp.radius + 0.5))
        if zones:
            for y in range(self.rows):
                for x in range(self.cols):
                    if any(
                        (x - zx) ** 2 + (y - zy) ** 2 <= r * r for zx, zy, r in zones
                    ):
                        blocked.add((x, y))
        return blocked

    def _apply_tier(
        self,
        tier: int,
        lo_frac: float | None = None,
        hi_frac: float | None = None,
    ) -> None:
        """应用分级截断：一级随机切尾（默认 30%~50%）；二级切 50% 并进入消耗状态。"""
        if self.revive_grace_timer > 0.0:
            return
        if self.shield:
            self.shield = False
            self.events.append({"kind": "shield_block", "tier": tier})
            return
        gameplay = self.cfg["gameplay"]
        n = len(self.segments)
        if tier == 1:
            lo = float(
                gameplay["truncate_tier1_min_frac"] if lo_frac is None else lo_frac
            )
            hi = float(
                gameplay["truncate_tier1_max_frac"] if hi_frac is None else hi_frac
            )
            frac = self.rng.uniform(lo, hi)
            cut = max(1, int(n * frac))
            cut = min(cut, n - 1)
            softened = False
            if cut > 1 and self.level >= 4:
                chance = float(
                    self.cfg.get("levels", {})
                    .get("lv4", {})
                    .get("tier1_soften_chance", 0.0)
                )
                if chance > 0.0 and self.rng.random() < chance:
                    cut = 1
                    softened = True
            removed = self._remove_tail(cut)
            event: dict[str, Any] = {"kind": "truncate", "tier": 1, "removed": removed}
            if softened:
                event["softened"] = True
            self.events.append(event)
            self._check_length_lost()
            return
        cut = max(1, math.ceil(n * float(gameplay["truncate_tier2_frac"])))
        cut = min(cut, n - 1)
        removed = self._remove_tail(cut)
        self.events.append({"kind": "truncate", "tier": 2, "removed": removed})
        if self._check_length_lost():
            return
        self.consuming_timer = float(gameplay["consume_duration"])
        self.consume_tick = 0.0
        self.events.append({"kind": "consume_start"})

    def _check_win(self) -> None:
        if self.state != "running":
            return
        gameplay = self.cfg["gameplay"]
        reached = self.score >= int(gameplay["win_score"]) or len(self.segments) >= int(
            gameplay["win_length"]
        )
        if not reached:
            return
        if self.mode == "endless":
            # 无尽模式越过达标线只提醒一次，不终止对局
            if self.won:
                return
            self.won = True
            self.events.append({"kind": "milestone"})
            return
        if self.won:
            return
        self.won = True
        self.state = "win_pending"
        self.events.append({"kind": "win"})

    # ------------------------------------------------------------------ 温度与压力

    def _update_temperature(self, dt: float) -> None:
        temp_cfg = self.cfg["temperature"]
        pressure_cfg = self.cfg["pressure"]
        self.temp = _clamp(
            self.temp + float(temp_cfg["rise_per_sec"]) * dt,
            float(temp_cfg["min"]),
            float(temp_cfg["max"]),
        )
        if self.protect_timer > 0:
            return
        too_cold = self.temp < float(temp_cfg["comfort_min"])
        too_hot = self.temp > float(temp_cfg["comfort_max"])
        if too_cold or too_hot:
            self.pressure = min(
                float(pressure_cfg["max"]),
                self.pressure + float(pressure_cfg["gain_per_sec"]) * dt,
            )
        else:
            self.pressure = max(
                float(pressure_cfg["min"]),
                self.pressure - float(pressure_cfg["decay_per_sec"]) * dt,
            )
            self.pressure_drain_acc = 0.0
        self.inert_pressure = min(self.inert_pressure, self.pressure)
        if self.partial_pressure >= float(pressure_cfg["max"]) - 1e-9:
            self.pressure_drain_acc += dt * float(pressure_cfg["drain_per_sec"])
            while self.pressure_drain_acc >= 1.0 and not self._halted():
                self.pressure_drain_acc -= 1.0
                self._remove_tail(1)
                self.events.append({"kind": "pressure_drain"})
                if self._check_length_lost():
                    return

    def _update_timers(self, dt: float) -> None:
        if self.revive_grace_timer > 0.0:
            self.revive_grace_timer = max(0.0, self.revive_grace_timer - dt)
        if self.catalyst_timer > 0:
            self.catalyst_timer = max(0.0, self.catalyst_timer - dt)
        if self.hit_cooldown > 0:
            self.hit_cooldown = max(0.0, self.hit_cooldown - dt)
        if self.protect_timer > 0:
            self.protect_timer = max(0.0, self.protect_timer - dt)
        if self.redox_shield is not None:
            self.redox_shield["timer"] = float(self.redox_shield.get("timer", 0.0)) - dt
            if float(self.redox_shield["timer"]) <= 0.0:
                info = self.redox_shield
                self.redox_shield = None
                head = self.segments[0]
                self.events.append(
                    {
                        "kind": "redox_shield_end",
                        "role": info.get("role"),
                        "label": info.get("label"),
                        "x": head.x,
                        "y": head.y,
                    }
                )
        if self.inert_pressure > 0.0:
            decay = float(self.cfg.get("inert", {}).get("pressure_decay_per_sec", 2.0))
            self.inert_pressure = max(0.0, self.inert_pressure - decay * dt)
        self.inert_pressure = min(self.inert_pressure, self.pressure)

        if self.consuming_timer > 0:
            self.consuming_timer -= dt
            self.consume_tick += dt
            interval = float(self.cfg["gameplay"]["consume_interval"])
            while self.consume_tick >= interval and not self._halted():
                self.consume_tick -= interval
                self._remove_tail(
                    int(self.cfg["gameplay"]["consume_segments_per_tick"])
                )
                self.events.append({"kind": "consume_tick"})
                if self._check_length_lost():
                    break
            if self.consuming_timer <= 0 and not self._halted():
                self.consuming_timer = 0.0
                self.consume_tick = 0.0
                self.events.append({"kind": "consume_end"})

        if self.node is None:
            self.node_cooldown = max(0.0, self.node_cooldown - dt)
            if self.node_cooldown <= 0:
                self._spawn_node()

    def _trigger_node(self) -> None:
        node_cfg = self.cfg["node"]
        temp_cfg = self.cfg["temperature"]
        comfort_min = float(temp_cfg["comfort_min"])
        comfort_max = float(temp_cfg["comfort_max"])
        temp = min(self.temp, comfort_max)
        temp = max(temp - float(node_cfg["cool_amount"]), comfort_min)
        self.temp = min(temp, comfort_max)
        self.pressure = float(self.cfg["pressure"]["min"])
        self.inert_pressure = 0.0
        self.pressure_drain_acc = 0.0
        self.protect_timer = float(node_cfg["protect_time"])
        self.events.append({"kind": "node"})
        self.node = None
        self.node_cooldown = float(node_cfg["cooldown"])
        # 节点同时解毒清零、拆除随身引信、熄灭燃烧（降温本身也会促成过饱和析晶）
        if self.toxicity > 0.0:
            self.stats["poison_recoveries"] += 1
        self.toxicity = 0.0
        self.poison_tick = 0.0
        self._disarm_fuse("node")
        self._extinguish("node")

    # ------------------------------------------------------------------ 成对反应物

    def _update_fh(self, dt: float) -> None:
        fh_cfg = self.cfg["fh"]
        kinds = fh_cfg["kinds"]
        pairs = self.fh_pairs
        kept: list[FhPair] = []
        stopped = False
        for index, pair in enumerate(pairs):
            if pair.fuse >= 0.0:
                pair.fuse -= dt
                if pair.fuse <= 0.0:
                    self._resolve_pair(pair)
                    if self._halted():
                        kept.extend(pairs[index + 1 :])
                        stopped = True
                        break
                    continue
                kept.append(pair)
                continue
            mx = (pair.fx + pair.hx) / 2.0
            my = (pair.fy + pair.hy) / 2.0
            vx = mx - pair.fx
            vy = my - pair.fy
            dist = math.hypot(vx, vy)
            step = float(fh_cfg["approach_speed"]) * dt
            if dist <= step or dist < 1e-9:
                pair.fx, pair.fy = mx, my
                pair.hx, pair.hy = mx, my
                kcfg = kinds.get(pair.kind, kinds.get("hf", {}))
                pair.fuse = float(kcfg.get("fuse_time", 0.5))
            else:
                ux, uy = vx / dist, vy / dist
                pair.fx += ux * step
                pair.fy += uy * step
                pair.hx = 2.0 * mx - pair.fx
                pair.hy = 2.0 * my - pair.fy
                if math.hypot(pair.hx - pair.fx, pair.hy - pair.fy) <= 0.05:
                    pair.fx, pair.fy = mx, my
                    pair.hx, pair.hy = mx, my
                    kcfg = kinds.get(pair.kind, kinds.get("hf", {}))
                    pair.fuse = float(kcfg.get("fuse_time", 0.5))
            kept.append(pair)
        self.fh_pairs = kept
        if stopped or self._halted():
            return
        if self.fh_spawn_timer > 0:
            self.fh_spawn_timer = max(0.0, self.fh_spawn_timer - dt)
        elif len(self.fh_pairs) < int(fh_cfg["max_pairs"]):
            self._spawn_fh_pair()

    def _resolve_pair(self, pair: FhPair) -> None:
        """引信烧完：爆炸类触发爆炸，产气类生成气体云。"""
        fh_cfg = self.cfg["fh"]
        kinds = fh_cfg["kinds"]
        kind = pair.kind if pair.kind in kinds else "hf"
        kcfg = kinds[kind]
        cx = (pair.fx + pair.hx) / 2.0
        cy = (pair.fy + pair.hy) / 2.0
        if kcfg.get("mode") == "gas":
            gas = str(kcfg.get("gas", "cl2"))
            radius = float(kcfg.get("cloud_radius", 3.5))
            ttl = float(kcfg.get("cloud_ttl", 3.0))
            vx = self.rng.uniform(-0.3, 0.3)
            vy = self.rng.uniform(-0.2, 0.2)
            self.clouds.append(GasCloud(gas, cx, cy, radius, ttl, ttl, vx, vy))
            self.events.append(
                {
                    "kind": "gas",
                    "gas": gas,
                    "x": cx,
                    "y": cy,
                    "radius": radius,
                    "ttl": ttl,
                }
            )
        else:
            self._explode_pair(pair, kcfg, cx, cy)
        self.fh_spawn_timer = max(self.fh_spawn_timer, float(fh_cfg["respawn_delay"]))

    def _explode_pair(
        self,
        pair: FhPair,
        kcfg: dict[str, Any] | None = None,
        cx: float | None = None,
        cy: float | None = None,
    ) -> None:
        if kcfg is None:
            kinds = self.cfg["fh"]["kinds"]
            kcfg = kinds.get(pair.kind, kinds["hf"])
            cx = (pair.fx + pair.hx) / 2.0
            cy = (pair.fy + pair.hy) / 2.0
        assert cx is not None and cy is not None
        radius = float(kcfg.get("blast_radius", 3.0))
        tier = int(kcfg.get("tier", 1))
        lo = kcfg.get("tier1_min_frac") if tier == 1 else None
        hi = kcfg.get("tier1_max_frac") if tier == 1 else None
        self._blast(cx, cy, radius, source=pair.kind, tier=tier, lo=lo, hi=hi)

    def _blast(
        self,
        cx: float,
        cy: float,
        radius: float,
        source: str,
        tier: int = 1,
        fx_time: float | None = None,
        lo: float | None = None,
        hi: float | None = None,
        temp_delta: float = 0.0,
        chained: bool = False,
        scale: bool = True,
    ) -> None:
        """通用爆燃结算：特效、蛇头命中（失败/护盾）、蛇身命中（分级截断）、升温、连锁引爆。"""
        if scale:
            radius = radius * self.blast_scale
        if self._head_in_cloud("inert"):
            radius *= float(self.cfg.get("inert", {}).get("blast_radius_mult", 0.8))
        if fx_time is None:
            fx_time = float(self.cfg["fh"]["explosion_fx_time"])
        self.explosions.append(ExplosionFx(cx, cy, radius, fx_time, fx_time, source))
        self.events.append(
            {
                "kind": "explode",
                "x": cx,
                "y": cy,
                "radius": radius,
                "source": source,
                "tier": tier,
            }
        )
        self._clear_obstacles_in_blast(cx, cy, radius)
        if chained:
            self._add_chain_score(cx, cy)
        if temp_delta and any(
            self._in_blast(s.x, s.y, cx, cy, radius) for s in self.segments
        ):
            temp_cfg = self.cfg["temperature"]
            self.temp = _clamp(
                self.temp + self._scaled_explosion_temp(temp_delta),
                float(temp_cfg["min"]),
                float(temp_cfg["max"]),
            )
        head = self.segments[0]
        if self._in_blast(head.x, head.y, cx, cy, radius):
            if self.shield:
                self.shield = False
                self.events.append({"kind": "shield_block"})
            else:
                self._game_over("explosion")
                return
        elif any(self._in_blast(s.x, s.y, cx, cy, radius) for s in self.segments[1:]):
            self._apply_tier(tier, lo, hi)
            if self._halted():
                return
        if not self._halted():
            self._trigger_chain(cx, cy, radius)

    @staticmethod
    def _in_blast(x: float, y: float, cx: float, cy: float, radius: float) -> bool:
        return math.hypot(x - cx, y - cy) <= radius + 1e-9

    # ------------------------------------------------------------ 危险品与气体云

    def _add_fire(
        self, x: float, y: float, radius: float, ttl: float, source: str
    ) -> None:
        radius = radius * self.blast_scale
        self.fires.append(FireZone(x, y, radius, ttl, ttl))
        self.events.append(
            {
                "kind": "fire",
                "x": float(x),
                "y": float(y),
                "radius": float(radius),
                "ttl": float(ttl),
                "source": source,
            }
        )

    def _update_hazards(self, dt: float) -> None:
        hz_cfg = self.cfg["hazards"]
        self.fires = [
            FireZone(f.x, f.y, f.radius, f.ttl - dt, f.total)
            for f in self.fires
            if f.ttl - dt > 0
        ]
        head = self.segments[0]

        # 火焰区：蛇头在火区内 → 升温 + 按节拍掉尾
        fire_cfg = hz_cfg.get("fire", {})
        in_fire = any(
            self._in_blast(head.x, head.y, f.x, f.y, f.radius) for f in self.fires
        )
        if in_fire and not self._halted():
            if self.flammable_timer > 0.0 and self.burning_timer <= 0.0:
                self._ignite_player("fire")
            temp_cfg = self.cfg["temperature"]
            self.temp = _clamp(
                self.temp + float(fire_cfg.get("heat_per_sec", 6.0)) * dt,
                float(temp_cfg["min"]),
                float(temp_cfg["max"]),
            )
            self.fire_tick_acc += dt
            interval = max(1e-6, float(fire_cfg.get("tick_interval", 0.5)))
            while self.fire_tick_acc >= interval and not self._halted():
                self.fire_tick_acc -= interval
                batch = max(1, int(fire_cfg.get("tail_loss", 1)))
                removed = self._remove_tail(batch)
                self.events.append(
                    {"kind": "burn", "amount": removed, "x": head.x, "y": head.y}
                )
                if self._check_length_lost():
                    return
        else:
            self.fire_tick_acc = 0.0

        # 氯气云：蛇头在云内 → 进入消耗状态
        cl2_cfg = hz_cfg.get("cloud", {})
        for cloud in self.clouds:
            if cloud.kind == "cl2" and self._in_blast(
                head.x, head.y, cloud.x, cloud.y, cloud.radius
            ):
                if self.consuming_timer <= 0.0 and not self._halted():
                    self.consuming_timer = float(cl2_cfg.get("cl2_consume", 5.0))
                    self.consume_tick = 0.0
                    self.events.append({"kind": "consume_start", "source": "cl2"})
                break

        # 定时/触发型危险品倒计时
        ng_cfg = hz_cfg.get("ng", {})
        p4_cfg = hz_cfg.get("p4", {})
        for hazard in list(self.hazards):
            if hazard.kind not in TIMED_HAZARDS:
                continue
            if hazard.timer < 0.0:
                if hazard.kind == "ng":
                    dist = abs(head.x - hazard.x) + abs(head.y - hazard.y)
                    if dist <= int(ng_cfg.get("trigger_dist", 4)):
                        hazard.timer = float(ng_cfg.get("fuse", 0.35))
                continue
            if hazard.kind == "p4" and self.temp >= float(
                p4_cfg.get("ignite_temp", 40.0)
            ):
                hazard.timer = 0.0
            hazard.timer -= dt
            if hazard.timer <= 0.0:
                self._trigger_hazard(hazard)
                if self._halted():
                    return

        # 危险品补货
        if self._halted():
            return
        if self.hazard_spawn_timer > 0:
            self.hazard_spawn_timer = max(0.0, self.hazard_spawn_timer - dt)
        elif len(self.hazards) < int(hz_cfg.get("max_active", 0)):
            if self._spawn_hazard():
                self.hazard_spawn_timer = float(hz_cfg.get("spawn_interval", 7.0))

    def _trigger_hazard(self, hazard: HazardItem) -> None:
        """定时/触发型危险品到时：执行对应化学效果并移除。"""
        hz_cfg = self.cfg["hazards"]
        kind = hazard.kind
        x, y = hazard.x, hazard.y
        if hazard in self.hazards:
            self.hazards.remove(hazard)
        self.hazard_spawn_timer = max(
            self.hazard_spawn_timer, float(hz_cfg.get("spawn_interval", 7.0))
        )
        if kind == "alkali":
            cfg = hz_cfg["alkali"]
            self._blast(
                x,
                y,
                float(cfg["radius"]),
                source="alkali",
                tier=int(cfg.get("tier", 1)),
                temp_delta=float(cfg.get("temp", 0.0)),
            )
            if self._halted():
                return
            self._add_fire(
                x, y, float(cfg["fire_radius"]), float(cfg["fire_ttl"]), "alkali"
            )
        elif kind == "p4":
            cfg = hz_cfg["p4"]
            smoke_r = float(cfg["smoke_radius"])
            smoke_t = float(cfg["smoke_ttl"])
            self.clouds.append(GasCloud("smoke", x, y, smoke_r, smoke_t, smoke_t))
            self.events.append(
                {
                    "kind": "gas",
                    "gas": "smoke",
                    "x": float(x),
                    "y": float(y),
                    "radius": smoke_r,
                    "ttl": smoke_t,
                }
            )
            self._add_fire(
                x, y, float(cfg["fire_radius"]), float(cfg["fire_ttl"]), "p4"
            )
        elif kind == "mg":
            cfg = hz_cfg["mg"]
            radius = float(cfg["radius"]) * self.blast_scale
            self.events.append(
                {
                    "kind": "flash",
                    "x": float(x),
                    "y": float(y),
                    "radius": radius,
                    "ttl": float(cfg["flash_ttl"]),
                }
            )
            if any(self._in_blast(s.x, s.y, x, y, radius) for s in self.segments):
                temp_cfg = self.cfg["temperature"]
                self.temp = _clamp(
                    self.temp
                    + self._scaled_explosion_temp(float(cfg.get("temp", 8.0))),
                    float(temp_cfg["min"]),
                    float(temp_cfg["max"]),
                )
                loss = int(cfg.get("tail_loss", 1))
                # 镁光灼伤不致命：掉尾后长度仍须大于失败阈值
                lose_len = int(self.cfg["gameplay"]["lose_length"])
                loss = min(loss, max(0, len(self.segments) - (lose_len + 1)))
                if loss > 0:
                    removed = self._remove_tail(loss)
                    self.events.append(
                        {
                            "kind": "burn",
                            "amount": removed,
                            "x": x,
                            "y": y,
                            "source": "mg",
                        }
                    )
            # 镁光波及：引燃易燃蛇、引燃燃气云、促使干冰升华
            self._ignite_flammable_in_radius(float(x), float(y), radius, "mg")
            for cloud in list(self.clouds):
                if cloud.kind == "fuel" and self._circles_overlap(
                    cloud.x, cloud.y, cloud.radius, float(x), float(y), radius
                ):
                    self._schedule_fuel_ignite(cloud, chained=False)
            for hazard in list(self.hazards):
                if hazard.kind == "dryice" and self._in_blast(
                    hazard.x, hazard.y, float(x), float(y), radius
                ):
                    self.hazards.remove(hazard)
                    self._sublimate_dryice(float(hazard.x), float(hazard.y))
        elif kind == "na2o2":
            cfg = hz_cfg["na2o2"]
            radius = float(cfg["cloud_radius"])
            ttl = float(cfg["cloud_ttl"])
            vx = self.rng.uniform(-0.2, 0.2)
            vy = self.rng.uniform(-0.2, 0.2)
            self.clouds.append(GasCloud("o2", x, y, radius, ttl, ttl, vx, vy))
            self.events.append(
                {
                    "kind": "gas",
                    "gas": "o2",
                    "x": float(x),
                    "y": float(y),
                    "radius": radius,
                    "ttl": ttl,
                }
            )
        elif kind == "ng":
            cfg = hz_cfg["ng"]
            self._blast(
                x,
                y,
                float(cfg["radius"]),
                source="ng",
                tier=int(cfg.get("tier", 1)),
                temp_delta=float(cfg.get("temp", 0.0)),
            )
        elif kind == "he":
            # 高能结合：爆炸 + 明显升温；若此时催化生效则生成阻碍前进的杂质
            cfg = hz_cfg["he"]
            catalyst_active = self.catalyst_timer > 0.0
            self._blast(
                x,
                y,
                float(cfg["radius"]),
                source="he",
                tier=int(cfg.get("tier", 1)),
                temp_delta=float(cfg.get("temp", 10.0)),
            )
            if self._halted():
                return
            smoke_r = float(cfg.get("smoke_radius", 1.8))
            smoke_t = float(cfg.get("smoke_ttl", 1.5))
            self.clouds.append(GasCloud("smoke", x, y, smoke_r, smoke_t, smoke_t))
            self.events.append(
                {
                    "kind": "gas",
                    "gas": "smoke",
                    "x": float(x),
                    "y": float(y),
                    "radius": smoke_r,
                    "ttl": smoke_t,
                }
            )
            if catalyst_active:
                count = self._spawn_impurities(
                    float(x),
                    float(y),
                    int(cfg.get("impurity_count", 3)),
                    float(cfg.get("impurity_ttl", 6.0)),
                )
                self.events.append(
                    {
                        "kind": "impurity",
                        "x": float(x),
                        "y": float(y),
                        "count": count,
                    }
                )
        elif kind == "dryice":
            self._sublimate_dryice(float(x), float(y))
        elif kind == "br2":
            cfg = hz_cfg["br2"]
            start_r = float(cfg.get("pool_start_radius", 0.8)) * self.blast_scale
            max_r = float(cfg.get("pool_radius", 1.8)) * self.blast_scale
            ttl = float(cfg.get("pool_ttl", 8.0))
            self.pools.append(LiquidPool(float(x), float(y), start_r, ttl, ttl, max_r))
            self.events.append(
                {
                    "kind": "pool",
                    "x": float(x),
                    "y": float(y),
                    "radius": max_r,
                    "ttl": ttl,
                }
            )
        elif kind == "fuel":
            cfg = hz_cfg["fuel"]
            radius = float(cfg.get("cloud_radius", 2.2)) * self.blast_scale
            ttl = float(cfg.get("cloud_ttl", 4.0))
            drift = float(cfg.get("drift", 0.25))
            vx = self.rng.uniform(-drift, drift)
            vy = self.rng.uniform(-drift, drift)
            self.clouds.append(
                GasCloud("fuel", float(x), float(y), radius, ttl, ttl, vx, vy)
            )
            self.events.append(
                {
                    "kind": "gas",
                    "gas": "fuel",
                    "x": float(x),
                    "y": float(y),
                    "radius": radius,
                    "ttl": ttl,
                }
            )
        elif kind == "toxic":
            cfg = hz_cfg["toxic"]
            gas = str(hazard.type_id).lower() if hazard.type_id else "so2"
            radius = float(cfg.get("cloud_radius", 2.2)) * self.blast_scale
            ttl = float(cfg.get("cloud_ttl", 3.2))
            drift = float(cfg.get("drift", 0.25))
            vx = self.rng.uniform(-drift, drift)
            vy = self.rng.uniform(-drift, drift)
            self.clouds.append(
                GasCloud(gas, float(x), float(y), radius, ttl, ttl, vx, vy)
            )
            self.events.append(
                {
                    "kind": "gas",
                    "gas": gas,
                    "x": float(x),
                    "y": float(y),
                    "radius": radius,
                    "ttl": ttl,
                }
            )

    # ------------------------------------------------------------ 三态相变

    @staticmethod
    def _circles_overlap(
        x1: float, y1: float, r1: float, x2: float, y2: float, r2: float
    ) -> bool:
        return math.hypot(x1 - x2, y1 - y2) <= r1 + r2 + 1e-9

    def _sublimate_dryice(self, x: float, y: float) -> None:
        """干冰升华：生成 CO₂ 冷雾（无毒、减速、灭火、熄灭燃烧）。"""
        cfg = self.cfg["hazards"]["dryice"]
        self.events.append({"kind": "sublimate", "x": float(x), "y": float(y)})
        radius = float(cfg.get("cloud_radius", 2.0)) * self.blast_scale
        ttl = float(cfg.get("cloud_ttl", 2.5))
        vx = self.rng.uniform(-0.15, 0.15)
        vy = self.rng.uniform(-0.15, 0.15)
        self.clouds.append(
            GasCloud("co2", float(x), float(y), radius, ttl, ttl, vx, vy)
        )
        self.events.append(
            {
                "kind": "gas",
                "gas": "co2",
                "x": float(x),
                "y": float(y),
                "radius": radius,
                "ttl": ttl,
            }
        )
        ext = float(cfg.get("extinguish_radius", 2.5)) * self.blast_scale
        self.fires = [
            f
            for f in self.fires
            if not self._in_blast(f.x, f.y, float(x), float(y), ext)
        ]
        head = self.segments[0]
        if self.burning_timer > 0.0 and self._in_blast(
            head.x, head.y, float(x), float(y), ext
        ):
            self._extinguish("co2")

    def _evaporate_pool(self, pool: LiquidPool, cause: str) -> None:
        """液溴池蒸发：移除池子并生成溴蒸气有毒云。"""
        removed = False
        for index, other in enumerate(self.pools):
            if other is pool:
                self.pools.pop(index)
                removed = True
                break
        if not removed:
            return
        cfg = self.cfg["hazards"]["br2"]
        radius = float(cfg.get("vapor_radius", 2.2)) * self.blast_scale
        ttl = float(cfg.get("vapor_ttl", 2.8))
        drift = float(cfg.get("drift", 0.25))
        vx = self.rng.uniform(-drift, drift)
        vy = self.rng.uniform(-drift, drift)
        self.clouds.append(
            GasCloud("br2", float(pool.x), float(pool.y), radius, ttl, ttl, vx, vy)
        )
        self.events.append(
            {
                "kind": "gas",
                "gas": "br2",
                "x": float(pool.x),
                "y": float(pool.y),
                "radius": radius,
                "ttl": ttl,
                "cause": cause,
            }
        )

    def _ignite_fuel_cloud(self, cloud: GasCloud, chained: bool = False) -> None:
        """燃气云爆燃：半径 = 云半径 × blast_factor，一级截断、升温、留火区。"""
        if self._halted():
            return
        cfg = self.cfg["hazards"]["fuel"]
        if chained:
            self._add_chain_score(cloud.x, cloud.y)
        radius = max(0.5, cloud.radius * float(cfg.get("blast_factor", 0.9)))
        self._blast(
            cloud.x,
            cloud.y,
            radius,
            source="fuel",
            tier=int(cfg.get("tier", 1)),
            temp_delta=float(cfg.get("temp", 6.0)),
            scale=False,
        )
        if self._halted():
            return
        self._ignite_flammable_in_radius(cloud.x, cloud.y, radius, "fuel")
        self._add_fire(
            cloud.x,
            cloud.y,
            float(cfg["fire_radius"]),
            float(cfg["fire_ttl"]),
            "fuel",
        )

    def _spawn_crystal(self) -> bool:
        free = self._free_cells()
        if not free:
            return False
        x, y = self.rng.choice(free)
        self.crystals.append(SaltCrystal(x, y))
        self.events.append({"kind": "crystal", "x": x, "y": y})
        return True

    def _update_phase(self, dt: float) -> None:
        """三态相变与结晶：液溴池扩散/腐蚀/蒸发、干冰受热升华、燃气云遇火、过饱和析晶/回溶。"""
        hz_cfg = self.cfg["hazards"]
        phase = self.cfg["phase"]
        br2_cfg = hz_cfg["br2"]
        spread = max(1e-6, float(br2_cfg.get("pool_spread_time", 1.5)))
        start_r = float(br2_cfg.get("pool_start_radius", 0.8)) * self.blast_scale
        kept: list[LiquidPool] = []
        for pool in self.pools:
            pool.ttl -= dt
            if pool.ttl <= 0.0:
                continue
            rate = max(0.0, (pool.max_radius - start_r) / spread)
            pool.radius = min(pool.max_radius, pool.radius + rate * dt)
            kept.append(pool)
        self.pools = kept
        # 液溴受热或遇火 → 蒸发为溴蒸气
        for pool in list(self.pools):
            hot = self.temp >= float(br2_cfg.get("vapor_temp", 50.0))
            if not hot:
                hot = any(
                    self._circles_overlap(
                        pool.x, pool.y, pool.radius, f.x, f.y, f.radius
                    )
                    for f in self.fires
                )
            if hot:
                self._evaporate_pool(pool, "heat")
        # 池内腐蚀：蛇头在池内每 corrode_interval 秒掉尾（中毒由 _update_toxicity 叠加）
        if self._head_in_pool() and not self._halted():
            self.pool_tick += dt
            interval = max(1e-6, float(br2_cfg.get("corrode_interval", 0.5)))
            while self.pool_tick >= interval and not self._halted():
                self.pool_tick -= interval
                removed = self._remove_tail(int(br2_cfg.get("tail_loss", 1)))
                head = self.segments[0]
                self.events.append(
                    {
                        "kind": "corrode",
                        "amount": removed,
                        "x": head.x,
                        "y": head.y,
                    }
                )
                if self._check_length_lost():
                    return
        else:
            self.pool_tick = 0.0
        # 干冰：温度 ≥ melt_temp 或处于火区内 → 升华
        dry_cfg = hz_cfg["dryice"]
        for hazard in list(self.hazards):
            if hazard.kind != "dryice":
                continue
            hot = self.temp >= float(dry_cfg.get("melt_temp", 60.0))
            if not hot:
                hot = any(
                    self._in_blast(hazard.x, hazard.y, f.x, f.y, f.radius)
                    for f in self.fires
                )
            if hot:
                self.hazards.remove(hazard)
                self._sublimate_dryice(float(hazard.x), float(hazard.y))
                if self._halted():
                    return
        # 燃气云：被火区或燃烧中的蛇头触及 → 0.3 秒后爆燃
        head = self.segments[0]
        for cloud in list(self.clouds):
            if cloud.kind != "fuel":
                continue
            touching_fire = any(
                self._circles_overlap(
                    cloud.x, cloud.y, cloud.radius, f.x, f.y, f.radius
                )
                for f in self.fires
            )
            touching_burn = self.burning_timer > 0.0 and self._in_blast(
                head.x, head.y, cloud.x, cloud.y, cloud.radius
            )
            if touching_fire or touching_burn:
                self._schedule_fuel_ignite(cloud, chained=False)
        # 浓度自然衰减 + 过饱和析晶 / 回溶
        self.conc = max(0.0, self.conc - float(phase["decay_per_sec"]) * dt)
        limit = self.saturation_limit
        if self.supersaturated:
            self._crystal_spawn_timer -= dt
            if self._crystal_spawn_timer <= 0.0:
                if len(self.crystals) < int(phase["crystal_max"]) and (
                    self._spawn_crystal()
                ):
                    self._crystal_spawn_timer = float(phase["crystal_interval"])
                else:
                    self._crystal_spawn_timer = 0.0
        elif self.conc + float(phase["dissolve_margin"]) < limit and self.crystals:
            count = len(self.crystals)
            crystal = self.crystals[-1]
            self.crystals.clear()
            self._crystal_spawn_timer = 0.0
            self.events.append(
                {
                    "kind": "dissolve",
                    "x": crystal.x,
                    "y": crystal.y,
                    "count": count,
                }
            )

    def _spawn_impurities(self, cx: float, cy: float, count: int, ttl: float) -> int:
        """在高能结合爆点周围生成 count 个杂质区，最多保留 MAX_IMPURITIES 个。"""
        cfg = self.cfg["hazards"]["he"]
        radius = float(cfg.get("impurity_radius", 0.95))
        spread = float(cfg.get("impurity_spread", 2.4))
        created = 0
        for _ in range(max(0, count)):
            angle = self.rng.uniform(0.0, math.tau)
            dist = self.rng.uniform(0.6, spread)
            ix = _clamp(cx + math.cos(angle) * dist, 0.5, self.cols - 1.5)
            iy = _clamp(cy + math.sin(angle) * dist, 0.5, self.rows - 1.5)
            self.impurities.append(Impurity(ix, iy, radius, ttl, ttl))
            created += 1
        while len(self.impurities) > MAX_IMPURITIES:
            self.impurities.pop(0)
        return created

    def _update_impurities(self, dt: float) -> None:
        kept: list[Impurity] = []
        for impurity in self.impurities:
            ttl = impurity.ttl - dt
            if ttl > 0.0:
                impurity.ttl = ttl
                kept.append(impurity)
        self.impurities = kept
        inside = self.in_impurity
        if inside:
            if not self._was_in_impurity:
                head = self.segments[0]
                self.events.append({"kind": "impurity_slow", "x": head.x, "y": head.y})
            if self.catalyst_timer > 0.0:
                self.catalyst_timer = 0.0
                self.events.append({"kind": "catalyst_blocked"})
        self._was_in_impurity = inside

    def _update_drops(self, dt: float) -> None:
        """推进易爆掉落的引信；到时引爆并移除。"""
        kept: list[DropItem] = []
        pending = self.drops
        for index, drop in enumerate(pending):
            if drop.fuse >= 0.0:
                drop.fuse -= dt
                if drop.fuse <= 0.0:
                    self._explode_volatile_drop(drop)
                    if self._halted():
                        kept.extend(pending[index + 1 :])
                        break
                    continue
            kept.append(drop)
        self.drops = kept

    def _explode_volatile_drop(self, drop: DropItem, chained: bool = False) -> None:
        """易爆掉落引信烧完：小范围爆炸 + 升温，MnO₄⁻ 留白烟、Cr₂O₇²⁻ 留火焰。"""
        cfg = self.cfg["opponent"].get("drop", {})
        radius = float(cfg.get("volatile_radius", 1.3))
        tier = int(cfg.get("volatile_tier", 1))
        temp_delta = float(cfg.get("volatile_temp", 4.0))
        self._blast(
            drop.x,
            drop.y,
            radius,
            source="volatile",
            tier=tier,
            temp_delta=temp_delta,
            chained=chained,
        )
        if self._halted():
            return
        if drop.ion == "Cr2O7":
            self._add_fire(
                float(drop.x),
                float(drop.y),
                float(cfg.get("volatile_fire_radius", 1.1)),
                float(cfg.get("volatile_fire_ttl", 1.4)),
                "volatile",
            )
        else:
            smoke_r = float(cfg.get("volatile_smoke_radius", 1.6))
            smoke_t = float(cfg.get("volatile_smoke_ttl", 1.4))
            self.clouds.append(
                GasCloud(
                    "smoke", float(drop.x), float(drop.y), smoke_r, smoke_t, smoke_t
                )
            )
            self.events.append(
                {
                    "kind": "gas",
                    "gas": "smoke",
                    "x": float(drop.x),
                    "y": float(drop.y),
                    "radius": smoke_r,
                    "ttl": smoke_t,
                }
            )

    def _pop_contact_hazard(self, x: int, y: int) -> HazardItem | None:
        for index, hazard in enumerate(self.hazards):
            if hazard.kind in CONTACT_HAZARDS and hazard.x == x and hazard.y == y:
                return self.hazards.pop(index)
        return None

    def _trigger_contact_hazard(self, hazard: HazardItem) -> None:
        """接触型危险品：干冰一级截断后立即升华；Mn₂O₇ 爆燃 + 消耗；
        CrO₃ 二级截断 + 热应力上升。"""
        hz_cfg = self.cfg["hazards"]
        self.hazard_spawn_timer = max(
            self.hazard_spawn_timer, float(hz_cfg.get("spawn_interval", 7.0))
        )
        if hazard.kind == "dryice":
            self._apply_tier(1)
            if not self._halted():
                self._sublimate_dryice(float(hazard.x), float(hazard.y))
            return
        if hazard.kind == "mn2o7":
            cfg = hz_cfg["mn2o7"]
            radius = float(cfg["radius"]) * self.blast_scale
            tier = int(cfg.get("tier", 1))
            fx_time = float(self.cfg["fh"]["explosion_fx_time"])
            self.explosions.append(
                ExplosionFx(
                    float(hazard.x), float(hazard.y), radius, fx_time, fx_time, "mn2o7"
                )
            )
            self.events.append(
                {
                    "kind": "explode",
                    "x": float(hazard.x),
                    "y": float(hazard.y),
                    "radius": radius,
                    "source": "mn2o7",
                    "tier": tier,
                }
            )
            self._apply_tier(tier)
            if not self._halted():
                self.consuming_timer = float(cfg.get("consume", 5.0))
                self.consume_tick = 0.0
                self.events.append({"kind": "consume_start", "source": "mn2o7"})
                self._trigger_chain(float(hazard.x), float(hazard.y), radius)
        elif hazard.kind == "cro3":
            cfg = hz_cfg["cro3"]
            self._apply_tier(int(cfg.get("tier", 2)))
            if not self._halted():
                pressure_cfg = self.cfg["pressure"]
                self.pressure = min(
                    float(pressure_cfg["max"]),
                    self.pressure + float(cfg.get("pressure", 15.0)),
                )

    # ------------------------------------------------------------ 对手蛇（无机离子蛇）

    def _update_opponents(self, dt: float) -> None:
        op_cfg = self.cfg["opponent"]
        count = int(op_cfg["count"])
        if len(self.opponents) < count:
            self.opponent_respawn_timer -= dt
            if self.opponent_respawn_timer <= 0.0:
                if self._spawn_opponent():
                    self.opponent_respawn_timer = float(op_cfg["respawn_delay"])
                else:
                    self.opponent_respawn_timer = 0.5
        else:
            self.opponent_respawn_timer = 0.0
        interval = self.opponent_interval
        grow_interval = max(1e-6, float(op_cfg.get("grow_interval", 7.0)))
        max_len = int(op_cfg.get("max_length", 14))
        for opponent in list(self.opponents):
            if self._halted():
                return
            if opponent not in self.opponents:
                continue
            self._tick_opponent_vol(opponent, dt)
            if self._halted():
                return
            if opponent not in self.opponents:
                continue
            self._tick_opponent_regrow(opponent, dt)
            if opponent not in self.opponents:
                continue
            opponent.move_acc += dt
            guard = 0
            while opponent.move_acc >= interval and not self._halted() and guard < 64:
                opponent.move_acc -= interval
                self._opponent_step(opponent)
                opponent.grow_acc += interval
                if opponent.grow_acc >= grow_interval and len(opponent.cells) < max_len:
                    opponent.grow_acc -= grow_interval
                    opponent.growing += 1
                guard += 1

    def _safe_ion(self) -> str:
        """从稳定旁观离子池随机取一个（非强离子、非活性离子）。"""
        pool = ("Na", "K", "Cl", "NO3", "SO4")
        return pool[self.rng.randrange(len(pool))]

    def _active_pool(self) -> list[str]:
        cfg = self.cfg.get("endless", {})
        pool = list(cfg.get("active_oxidizers", [])) + list(
            cfg.get("active_reducers", [])
        )
        return [ion for ion in pool if ion in OPPONENT_IONS] or ["act_MnO4"]

    def _random_active_ion(self) -> str:
        pool = self._active_pool()
        return pool[self.rng.randrange(len(pool))]

    @staticmethod
    def _is_strong_ion(ion: str) -> bool:
        return bool(OPPONENT_IONS.get(ion, {}).get("strong"))

    def _medium_enabled(self) -> bool:
        # 联机对局不启用单机的三态环境（不刷晶体障碍/答题墙/微粒/迷雾）
        if self.online_role is not None:
            return False
        return bool(self.cfg.get("medium", {}).get("enabled", True))

    def _make_ions(self, length: int) -> list[str]:
        """按离子循环顺序生成长度为 length 的离子序列。

        达标模式与旧版一致：非头部至少一个强离子。
        无尽模式按阶数控制弱键强离子保留数量，并让部分节段变为活性离子。
        液/气相（且介质开启）时中段替换为一节挥发性微粒 VOL。
        """
        order = OPPONENT_ION_ORDER
        offset = self.rng.randrange(len(order))
        ions = [order[(offset + i) % len(order)] for i in range(length)]
        if self.mode != "endless":
            if length >= 2 and not any(
                self._is_strong_ion(ions[i]) for i in range(1, length)
            ):
                ions[min(2, length - 1)] = "MnO4"
        else:
            keep = self._weak_bond_keep()
            strong_pos = [i for i in range(1, length) if self._is_strong_ion(ions[i])]
            # 超出保留数的强离子改为稳定旁观离子（从尾部先降级）
            for i in reversed(strong_pos[keep:]):
                ions[i] = self._safe_ion()
            # 不足保留数时从靠前位置补上强离子
            idx = 2
            while (
                len([i for i in range(1, length) if self._is_strong_ion(ions[i])])
                < keep
                and idx < length
            ):
                if not self._is_strong_ion(ions[idx]):
                    ions[idx] = "MnO4"
                idx += 1
            ratio = self.active_ratio
            if ratio > 0.0 and length >= 2:
                target = min(length - 1, int(round((length - 1) * ratio)))
                candidates = [
                    i for i in range(1, length) if not self._is_strong_ion(ions[i])
                ]
                self.rng.shuffle(candidates)
                for i in candidates[:target]:
                    ions[i] = self._random_active_ion()
        if (
            length >= 2
            and self._medium_enabled()
            and self.medium_stage in ("liquid", "gas")
        ):
            ions[min(length // 2, length - 1)] = "VOL"
        return ions

    def _sync_opponent_activity(self, opponent: OpponentSnake) -> None:
        """升阶后调整场上对手蛇：削减多余弱键强离子，补足活性离子比例。"""
        if self.mode != "endless":
            return
        n = len(opponent.ions)
        if n < 2:
            return
        keep = self._weak_bond_keep()
        strong_pos = [
            i
            for i in range(1, n)
            if self._is_strong_ion(opponent.ions[i]) and opponent.ions[i] != "VOL"
        ]
        for i in reversed(strong_pos[keep:]):
            opponent.ions[i] = self._safe_ion()
        ratio = self.active_ratio
        target = min(n - 1, int(round((n - 1) * ratio)))
        active_pos = [
            i
            for i in range(1, n)
            if OPPONENT_IONS.get(opponent.ions[i], {}).get("active")
        ]
        deficit = target - len(active_pos)
        if deficit > 0:
            candidates = [
                i
                for i in range(1, n)
                if not OPPONENT_IONS.get(opponent.ions[i], {}).get("active")
                and not self._is_strong_ion(opponent.ions[i])
            ]
            self.rng.shuffle(candidates)
            for i in candidates[:deficit]:
                opponent.ions[i] = self._random_active_ion()

    def _new_ion(self) -> str:
        ratio = self.active_ratio
        if ratio > 0.0 and self.rng.random() < ratio:
            return self._random_active_ion()
        return OPPONENT_ION_ORDER[self.rng.randrange(len(OPPONENT_ION_ORDER))]

    def _spawn_opponent(self) -> bool:
        op_cfg = self.cfg["opponent"]
        base = int(op_cfg["length"])
        jitter = int(op_cfg.get("length_jitter", 0))
        lo = max(2, base - jitter)
        hi = max(lo, base + jitter)
        length = self.rng.randint(lo, hi)
        occupied = self._occupied_cells()
        free = self._free_cells()
        head = self.segments[0]
        min_dist = int(op_cfg.get("spawn_distance", 8))
        if self.online_role is not None:
            # 联机里敌人蛇更快，出生点要比单机更远，否则一进场就贴脸
            online_cfg = self.cfg.get("online", {})
            min_dist = max(min_dist, int(online_cfg.get("opponent_spawn_distance", 12)))
        far = [c for c in free if abs(c[0] - head.x) + abs(c[1] - head.y) >= min_dist]
        rival = self.rival
        if self.online_role is not None and rival is not None:
            # 对手蛇也在跑：敌人蛇同样要离它远一点，否则它一进场就撞死
            rhead = rival.head
            far = [
                c for c in far if abs(c[0] - rhead.x) + abs(c[1] - rhead.y) >= min_dist
            ]
        far = far or free
        if not far:
            return False
        for _ in range(60):
            sx, sy = self.rng.choice(far)
            dirs = list(DIRECTIONS)
            self.rng.shuffle(dirs)
            for direction in dirs:
                cells = [
                    (sx - direction[0] * i, sy - direction[1] * i)
                    for i in range(length)
                ]
                if not all(0 <= x < self.cols and 0 <= y < self.rows for x, y in cells):
                    continue
                if set(cells) & occupied:
                    continue
                ions = self._make_ions(length)
                self.opponents.append(
                    OpponentSnake(
                        cells=cells,
                        ions=ions,
                        direction=direction,
                        vol_timers=self._new_vol_timers(ions),
                    )
                )
                self.events.append({"kind": "opponent_spawn", "x": sx, "y": sy})
                return True
        return False

    def _opponent_step(self, opponent: OpponentSnake) -> None:
        if not opponent.cells:
            return
        head = opponent.cells[0]
        body = set(opponent.cells[:-1])
        blocked: set[tuple[int, int]] = set()
        for other in self.opponents:
            if other is not opponent:
                blocked.update(other.cells)
        blocked.update((s.x, s.y) for s in self.segments)
        if self.rival is not None:
            blocked.update(self.rival.cells)
        # 固相障碍与未解答题墙（实心墙端 + 门格）都不可穿过
        for obstacle in self.obstacles:
            blocked.add((obstacle.x, obstacle.y))
        for wall in self.gate_walls:
            blocked.update(wall.ends)
            blocked.update(wall.gates)
        direction = opponent.direction
        perpendicular = [(-direction[1], direction[0]), (direction[1], -direction[0])]

        def valid(d: tuple[int, int]) -> bool:
            nx, ny = head[0] + d[0], head[1] + d[1]
            return (
                0 <= nx < self.cols
                and 0 <= ny < self.rows
                and (nx, ny) not in body
                and (nx, ny) not in blocked
            )

        candidates = [d for d in (direction, *perpendicular) if valid(d)]
        if not candidates:
            return
        straight_ok = valid(direction)
        inertia = max(0, int(self.cfg["opponent"].get("turn_inertia", 0)))
        if opponent.turn_straight > 0 and straight_ok:
            # 转向惯性：刚转弯后的若干步只能直行
            chosen = direction
        else:
            if opponent.turn_straight > 0:
                # 直行被挡：紧急转向，随后重新累计惯性
                opponent.turn_straight = 0
            level = int(self.cfg["opponent"].get("ai_level", 0))
            if level <= 0:
                chosen = self._legacy_opponent_choice(
                    direction, candidates, straight_ok
                )
            else:
                chosen = self._smart_opponent_choice(
                    head,
                    body,
                    blocked,
                    direction,
                    candidates,
                    straight_ok,
                    level,
                    inertia=inertia,
                )
        old_tail = opponent.cells.pop()
        nx, ny = head[0] + chosen[0], head[1] + chosen[1]
        opponent.cells.insert(0, (nx, ny))
        particle = self._pop_item_at(self.particles, nx, ny)
        if particle is not None:
            opponent.growing += 1
            opponent.vol_grows += 1
            self.events.append({"kind": "opponent_eat_particle", "x": nx, "y": ny})
        if opponent.growing > 0:
            opponent.growing -= 1
            opponent.cells.append(old_tail)
            self._ensure_vol_timers(opponent)
            if opponent.vol_grows > 0:
                opponent.vol_grows -= 1
                opponent.ions.append("VOL")
                opponent.vol_timers.append(self._vol_fuse_for_stage())
            else:
                opponent.ions.append(self._new_ion())
                opponent.vol_timers.append(0.0)
        if chosen == direction:
            if opponent.turn_straight > 0:
                opponent.turn_straight -= 1
        else:
            opponent.turn_straight = inertia
        opponent.direction = chosen

    def _legacy_opponent_choice(
        self,
        direction: tuple[int, int],
        candidates: list[tuple[int, int]],
        straight_ok: bool,
    ) -> tuple[int, int]:
        if straight_ok and self.rng.random() < 0.65:
            return direction
        return self.rng.choice(candidates)

    def _cell_danger(
        self, x: float, y: float, zones: list[tuple[float, float, float]]
    ) -> int:
        hits = 0
        for cx, cy, radius in zones:
            if self._in_blast(x, y, cx, cy, radius):
                hits += 1
        return hits

    def _opponent_danger_zones(
        self, margin: float = 0.0, horizon: float = 0.0
    ) -> list[tuple[float, float, float]]:
        """对手蛇需要回避的危险圆列表 (cx, cy, radius)。

        horizon > 0 时按引信/倒计时剩余时间预判：只保留在 horizon 秒内
        会进入爆炸或已点燃的反应对与爆炸区；horizon <= 0 时只看当前已点燃的。
        """
        zones: list[tuple[float, float, float]] = []
        for fire in self.fires:
            zones.append((fire.x, fire.y, fire.radius + margin))
        toxic_kinds = set(self.cfg["toxicity"].get("toxic_gases", []))
        fuel_factor = float(self.cfg["hazards"]["fuel"].get("blast_factor", 0.9))
        for cloud in self.clouds:
            if cloud.kind in toxic_kinds:
                zones.append((cloud.x, cloud.y, cloud.radius + margin))
            elif cloud.kind == "fuel":
                zones.append((cloud.x, cloud.y, cloud.radius * fuel_factor + margin))
        for pool in self.pools:
            zones.append((pool.x, pool.y, pool.radius + margin))
        hz = self.cfg["hazards"]
        for hazard in self.hazards:
            if hazard.kind == "alkali":
                radius = float(hz["alkali"]["radius"]) * self.blast_scale
            elif hazard.kind == "mg":
                radius = float(hz["mg"]["radius"]) * self.blast_scale
            elif hazard.kind == "p4":
                radius = float(hz["p4"]["fire_radius"]) * self.blast_scale
            elif hazard.kind == "ng":
                radius = float(hz["ng"]["radius"]) * self.blast_scale
            elif hazard.kind == "mn2o7":
                radius = float(hz["mn2o7"]["radius"]) * self.blast_scale
            elif hazard.kind == "he":
                radius = float(hz["he"]["radius"]) * self.blast_scale
            elif hazard.kind == "cro3":
                radius = 1.5
            elif hazard.kind == "dryice":
                radius = 1.0
            elif hazard.kind == "br2":
                radius = float(hz["br2"]["pool_radius"]) * self.blast_scale
            elif hazard.kind == "fuel":
                radius = (
                    float(hz["fuel"]["cloud_radius"]) * self.blast_scale * fuel_factor
                )
            elif hazard.kind == "toxic":
                radius = float(hz["toxic"]["cloud_radius"]) * self.blast_scale
            else:
                continue
            zones.append((float(hazard.x), float(hazard.y), radius + margin))
        # 杂质区与易爆掉落物
        for impurity in self.impurities:
            zones.append((impurity.x, impurity.y, impurity.radius + margin))
        drop_cfg = self.cfg["opponent"].get("drop", {})
        volatile_radius = float(drop_cfg.get("volatile_radius", 1.3)) * self.blast_scale
        for drop in self.drops:
            if drop.fuse < 0.0:
                continue
            if horizon > 0.0 and drop.fuse > horizon:
                continue
            zones.append((float(drop.x), float(drop.y), volatile_radius + margin))
        # 连锁引爆队列（0.3 秒后结算的二次爆燃）
        for burst in self.pending_bursts:
            if burst.kind == "drop":
                burst_radius = volatile_radius
            elif burst.kind == "ng":
                burst_radius = float(hz["ng"]["radius"]) * self.blast_scale
            elif burst.kind == "fuel":
                burst_radius = (
                    float(hz["fuel"]["cloud_radius"]) * self.blast_scale * fuel_factor
                )
            else:
                continue
            zones.append((burst.x, burst.y, burst_radius + margin))
        fh_cfg = self.cfg["fh"]
        kinds = fh_cfg.get("kinds", {})
        approach = max(1e-6, float(fh_cfg.get("approach_speed", 0.4)))
        for pair in self.fh_pairs:
            kcfg = kinds.get(pair.kind, {})
            mode = kcfg.get("mode", "explosion")
            if mode == "gas":
                radius = float(kcfg.get("cloud_radius", 3.0))
            else:
                radius = float(kcfg.get("blast_radius", 2.0)) * self.blast_scale
            if pair.fuse >= 0.0:
                if horizon > 0.0 and pair.fuse > horizon:
                    continue
            else:
                if horizon <= 0.0:
                    continue
                dist = math.hypot(pair.hx - pair.fx, pair.hy - pair.fy)
                eta = dist / (2.0 * approach) + float(kcfg.get("fuse_time", 0.5))
                if eta > horizon:
                    continue
            cx = (pair.fx + pair.hx) / 2.0
            cy = (pair.fy + pair.hy) / 2.0
            zones.append((cx, cy, radius + margin))
        return zones

    def _smart_opponent_choice(
        self,
        head: tuple[int, int],
        body: set[tuple[int, int]],
        blocked: set[tuple[int, int]],
        direction: tuple[int, int],
        candidates: list[tuple[int, int]],
        straight_ok: bool,
        level: int,
        inertia: int = 0,
    ) -> tuple[int, int]:
        if level <= 1:
            # 轻松级：避开一步内明显危险，仍有小概率失误
            if self.rng.random() < 0.15:
                return self._legacy_opponent_choice(direction, candidates, straight_ok)
            margin, horizon = 0.0, 0.0
        elif level == 2:
            margin, horizon = 0.6, 1.5
        else:
            # 挑战级（Lv.3）：更大危险余量与更远前瞻，三步搜索并避开死角
            margin, horizon = 1.0, 2.5
        zones = self._opponent_danger_zones(margin, horizon)
        player_head = self.segments[0]
        eyes = (
            player_head.x + self.direction[0],
            player_head.y + self.direction[1],
        )
        eyes2 = (
            player_head.x + 2 * self.direction[0],
            player_head.y + 2 * self.direction[1],
        )

        def free_cell(x: int, y: int) -> bool:
            return (
                0 <= x < self.cols
                and 0 <= y < self.rows
                and (x, y) not in body
                and (x, y) not in blocked
            )

        def l3_paths(
            x: int, y: int, d: tuple[int, int], forced: int
        ) -> tuple[list[int], list[int], int]:
            """Lv.3 前瞻：返回（第 2、3 步可达格的危险度列表，第二层可达格数）。"""
            layer2: list[tuple[int, int, tuple[int, int], int]] = []
            layer2_danger: list[int] = []
            for nd in ((d,) if forced > 0 else (d, (-d[1], d[0]), (d[1], -d[0]))):
                x2, y2 = x + nd[0], y + nd[1]
                if not free_cell(x2, y2):
                    continue
                if forced > 0:
                    f2 = forced - 1
                else:
                    f2 = inertia if nd != d else 0
                layer2.append((x2, y2, nd, f2))
                layer2_danger.append(self._cell_danger(x2, y2, zones))
            layer2_cells = {(x2, y2) for x2, y2, _, _ in layer2}
            layer3_danger: list[int] = []
            seen3: set[tuple[int, int]] = set()
            for x2, y2, d2, f2 in layer2:
                for nd in ((d2,) if f2 > 0 else (d2, (-d2[1], d2[0]), (d2[1], -d2[0]))):
                    x3, y3 = x2 + nd[0], y2 + nd[1]
                    if not free_cell(x3, y3):
                        continue
                    if (x3, y3) not in seen3:
                        seen3.add((x3, y3))
                        layer3_danger.append(self._cell_danger(x3, y3, zones))
            return layer2_danger, layer3_danger, len(layer2_cells)

        def score(d: tuple[int, int]) -> float:
            nx, ny = head[0] + d[0], head[1] + d[1]
            value = 10.0 * self._cell_danger(nx, ny, zones)
            if level == 2:
                follow: list[int] = []
                if inertia > 0 and d != direction:
                    # 转向后下一步仍须直行（转向惯性）
                    x2, y2 = nx + d[0], ny + d[1]
                    if (
                        0 <= x2 < self.cols
                        and 0 <= y2 < self.rows
                        and (x2, y2) not in body
                        and (x2, y2) not in blocked
                    ):
                        follow.append(self._cell_danger(x2, y2, zones))
                else:
                    for d2 in DIRECTIONS:
                        if _is_opposite(d2, d):
                            continue
                        x2, y2 = nx + d2[0], ny + d2[1]
                        if not (0 <= x2 < self.cols and 0 <= y2 < self.rows):
                            continue
                        if (x2, y2) in body or (x2, y2) in blocked:
                            continue
                        follow.append(self._cell_danger(x2, y2, zones))
                value += 4.0 * (min(follow) if follow else 0)
                dist = abs(nx - player_head.x) + abs(ny - player_head.y)
                if (nx, ny) == eyes:
                    value += 8.0
                value += max(0, 6 - dist) * 0.4
            elif level >= 3:
                forced = inertia if (inertia > 0 and d != direction) else 0
                layer2, layer3, mobility = l3_paths(nx, ny, d, forced)
                if not layer2:
                    value += 40.0
                else:
                    value += 5.0 * min(layer2)
                if not layer3:
                    value += 12.0
                else:
                    value += 3.0 * min(layer3)
                if forced == 0 and mobility == 1:
                    value += 4.0
                dist = abs(nx - player_head.x) + abs(ny - player_head.y)
                if (nx, ny) == eyes:
                    value += 10.0
                elif (nx, ny) == eyes2:
                    value += 8.0
                value += max(0, 8 - dist) * 0.6
            return value

        scored = [(score(d), d) for d in candidates]
        best_score = min(s for s, _ in scored)
        best = [d for s, d in scored if s <= best_score + 1e-9]
        if direction in best and self.rng.random() < 0.65:
            return direction
        return self.rng.choice(best)

    def _check_opponent_collision(self) -> None:
        """蛇头撞上对手蛇：命中强离子前的“弱键”则剪断并夺取尾段；命中活性离子触发
        氧化还原反噬（或护盾吞噬）；命中微粒段（VOL）直接受一级截断并使其解体
        （不可剪断、不可被护盾吞噬）；否则玩家受一级截断，对手蛇解体为可吃离子掉落。"""
        if self.state != "running" or self.hit_cooldown > 0.0:
            return
        head = (self.segments[0].x, self.segments[0].y)
        for opponent in list(self.opponents):
            if head not in opponent.cells:
                continue
            idx = opponent.cells.index(head)
            ion = opponent.ions[idx] if idx < len(opponent.ions) else ""
            info = OPPONENT_IONS.get(ion, {})
            role = redox_role(ion)
            rank = redox_rank(ion)
            if idx >= 1 and info.get("active"):
                if role is not None and self._redox_shield_swallows(role, rank):
                    self._swallow(ion, role, rank, head[0], head[1], "opponent")
                    self._remove_opponent_segment(opponent, idx)
                else:
                    self._redox_backlash(ion, head[0], head[1])
                return
            if info.get("volatile"):
                self.hit_cooldown = float(self.cfg["opponent"]["hit_cooldown"])
                self.events.append({"kind": "opponent_hit", "x": head[0], "y": head[1]})
                self._apply_tier(1)
                # 仅复活答题冻结期间跳过解体；没有复活时沿用旧行为（阵亡也解体对手）
                if self.revive_quiz is not None:
                    return
                self._shatter_opponent(opponent, skip=head)
                return
            if idx >= 1 and info.get("strong"):
                if role is not None and self._redox_shield_swallows(role, rank):
                    self._swallow(ion, role, rank, head[0], head[1], "opponent")
                    self._remove_opponent_segment(opponent, idx)
                    return
                self._cleave_opponent(opponent, idx)
                return
            self.hit_cooldown = float(self.cfg["opponent"]["hit_cooldown"])
            self.events.append({"kind": "opponent_hit", "x": head[0], "y": head[1]})
            self._apply_tier(1)
            if self.revive_quiz is not None:
                return
            self._shatter_opponent(opponent, skip=head)
            return

    def _remove_opponent_segment(self, opponent: OpponentSnake, idx: int) -> None:
        """护盾吞噬对手某一节段：只移除该格离子，其余部分保留。"""
        self._ensure_vol_timers(opponent)
        if 0 <= idx < len(opponent.cells):
            opponent.cells.pop(idx)
            if idx < len(opponent.ions):
                opponent.ions.pop(idx)
            if idx < len(opponent.vol_timers):
                opponent.vol_timers.pop(idx)
        if len(opponent.cells) < 2:
            if opponent in self.opponents:
                self.opponents.remove(opponent)
            if self.opponent_respawn_timer <= 0.0:
                self.opponent_respawn_timer = float(
                    self.cfg["opponent"]["respawn_delay"]
                )

    def _drop_position(self, x: int, y: int) -> tuple[int, int] | None:
        """为掉落离子寻找落点：优先原地，被占用时就近移到空格。"""
        occupied = {(f.x, f.y) for f in self.foods}
        occupied |= {(s.x, s.y) for s in self.strongs}
        occupied |= {(h.x, h.y) for h in self.hazards}
        occupied |= {(d.x, d.y) for d in self.drops}
        occupied |= {(c.x, c.y) for c in self.crystals}
        occupied |= {(o.x, o.y) for o in self.obstacles}
        occupied |= {(p.x, p.y) for p in self.particles}
        occupied |= {(c.x, c.y) for c in self.element_chips}
        for wall in self.gate_walls:
            occupied.update(wall.gates)
        occupied |= {(s.x, s.y) for s in self.segments}
        if self.node is not None:
            occupied.add((self.node.x, self.node.y))
        if (x, y) not in occupied:
            return (x, y)
        free = [c for c in self._free_cells() if c not in occupied]
        if not free:
            return None
        return min(free, key=lambda c: abs(c[0] - x) + abs(c[1] - y))

    def _shatter_opponent(
        self, opponent: OpponentSnake, skip: tuple[int, int] | None = None
    ) -> None:
        """对手蛇解体：每个节段化为掉落离子，安全离子可吃、强离子带引信会爆。"""
        cfg = self.cfg["opponent"].get("drop", {})
        safe_score = int(cfg.get("safe_score", 1))
        safe_grow = int(cfg.get("safe_grow", 1))
        volatile_score = int(cfg.get("volatile_score", 2))
        volatile_grow = int(cfg.get("volatile_grow", 1))
        volatile_fuse = max(0.05, float(cfg.get("volatile_fuse", 1.8)))
        created = 0
        volatile = 0
        for (x, y), ion in zip(opponent.cells, opponent.ions, strict=False):
            if skip is not None and (x, y) == skip:
                continue
            pos = self._drop_position(x, y)
            if pos is None:
                continue
            if OPPONENT_IONS.get(ion, {}).get("strong"):
                drop = DropItem(
                    ion,
                    pos[0],
                    pos[1],
                    volatile_score,
                    volatile_grow,
                    volatile_fuse,
                    volatile_fuse,
                )
                volatile += 1
            else:
                drop = DropItem(ion, pos[0], pos[1], safe_score, safe_grow)
            self.drops.append(drop)
            created += 1
        if opponent in self.opponents:
            self.opponents.remove(opponent)
        self._add_medium_bonus("kill")
        if self.opponent_respawn_timer <= 0.0:
            self.opponent_respawn_timer = float(self.cfg["opponent"]["respawn_delay"])
        self.events.append(
            {
                "kind": "shatter",
                "x": skip[0] if skip is not None else opponent.cells[0][0],
                "y": skip[1] if skip is not None else opponent.cells[0][1],
                "count": created,
                "volatile": volatile,
                "safe": created - volatile,
            }
        )

    def _cleave_opponent(self, opponent: OpponentSnake, idx: int) -> None:
        """在弱键处剪断对手：其 idx 及之后的尾段全部接到玩家链尾并计分。"""
        stolen = len(opponent.cells) - idx
        if stolen <= 0:
            return
        tail = self.segments[-1]
        for _ in range(stolen):
            self.segments.append(Segment(tail.x, tail.y))
        self._note_medium_growth(stolen)
        self._ensure_vol_timers(opponent)
        opponent.cells = opponent.cells[:idx]
        opponent.ions = opponent.ions[:idx]
        opponent.vol_timers = opponent.vol_timers[:idx]
        mult = (
            int(self.cfg["catalyst"]["score_multiplier"])
            if self.catalyst_timer > 0
            else 1
        )
        gain = self._add_score(
            stolen * int(self.cfg["opponent"].get("cleave_score", 1)) * mult
        )
        self.stats["cleaves"] += 1
        self.events.append(
            {
                "kind": "cleave",
                "amount": stolen,
                "score": gain,
                "x": tail.x,
                "y": tail.y,
            }
        )
        self._add_medium_bonus("cut")
        if len(opponent.cells) < 2:
            if opponent in self.opponents:
                self.opponents.remove(opponent)
            self._add_medium_bonus("kill")
            if self.opponent_respawn_timer <= 0.0:
                self.opponent_respawn_timer = float(
                    self.cfg["opponent"]["respawn_delay"]
                )

    # ------------------------------------------------------ 氧化还原护盾（第四批）

    def _grant_redox_shield(self, role: str, rank: int, label: str) -> None:
        """吃下强基团截断后授予（或刷新）对应角色的氧化还原护盾。"""
        duration = float(self.cfg.get("redox_shield", {}).get("duration", 8.0))
        self.redox_shield = {
            "role": role,
            "rank": int(rank),
            "label": label,
            "timer": duration,
            "duration": duration,
        }
        self.events.append(
            {
                "kind": "redox_shield_start",
                "role": role,
                "rank": int(rank),
                "label": label,
                "duration": duration,
            }
        )

    def _redox_shield_swallows(self, role: str | None, rank: int) -> bool:
        """护盾是否可吞噬该离子：同角色且护盾活性等级更高。"""
        shield = self.redox_shield
        if shield is None or role is None:
            return False
        if float(shield.get("timer", 0.0)) <= 0.0:
            return False
        if shield.get("role") != role:
            return False
        return int(shield.get("rank", 0)) > int(rank)

    def _swallow(
        self, ion_id: str, role: str, rank: int, x: int, y: int, source: str
    ) -> int:
        """护盾吞噬：不截断反而增长并加分；来源格（场地强基团/对手节段）已被移除。"""
        cfg = self.cfg.get("redox_shield", {})
        grow = max(0, int(cfg.get("swallow_grow", 1)))
        tail = self.segments[-1]
        for _ in range(grow):
            self.segments.append(Segment(tail.x, tail.y))
        self._note_medium_growth(grow)
        gain = self._add_score(int(cfg.get("swallow_score", 2)))
        self.stats["swallows"] += 1
        self.stats["max_length"] = max(
            int(self.stats["max_length"]), len(self.segments)
        )
        self.events.append(
            {
                "kind": "swallow",
                "ion": redox_label(ion_id),
                "ion_id": ion_id,
                "role": role,
                "rank": int(rank),
                "score": gain,
                "grow": grow,
                "x": int(x),
                "y": int(y),
                "source": source,
            }
        )
        return gain

    def _redox_backlash(self, ion_id: str, x: int, y: int) -> None:
        """撞上无法吞噬的活性离子：掉尾、升温、增毒，可能引燃易燃状态；
        长度不足直接以 reason="redox" 判负。"""
        cfg = self.cfg.get("endless", {})
        stage = self.endless_stage if self.mode == "endless" else 1
        base_loss = int(cfg.get("backlash_loss_base", 2)) + stage // 2
        damage_mult = 1.0
        if self.level >= 5:
            damage_mult = float(
                self.cfg.get("levels", {})
                .get("lv5", {})
                .get("backlash_damage_mult", 1.0)
            )
        loss_target = max(1, int(math.ceil(base_loss * damage_mult)))
        removed = self._remove_tail(loss_target)
        self.stats["redox_backlashes"] += 1
        tox_delta = (
            (
                float(cfg.get("backlash_toxicity", 10.0))
                + float(cfg.get("backlash_toxicity_per_stage", 1.0)) * (stage - 1)
            )
            * damage_mult
            * self._toxicity_gain_mult()
        )
        temp_cfg = self.cfg["temperature"]
        self.temp = _clamp(
            self.temp + float(cfg.get("backlash_temp", 4.0)),
            float(temp_cfg["min"]),
            float(temp_cfg["max"]),
        )
        self.events.append(
            {
                "kind": "redox_backlash",
                "ion": redox_label(ion_id),
                "ion_id": ion_id,
                "role": redox_role(ion_id),
                "loss": removed,
                "toxicity": tox_delta,
                "temp": self.temp,
                "stage": stage,
                "x": int(x),
                "y": int(y),
            }
        )
        if self.flammable_timer > 0.0 and self.burning_timer <= 0.0:
            self._ignite_player("redox")
        if len(self.segments) <= int(self.cfg["gameplay"]["lose_length"]):
            self._game_over("redox")
            return
        self._change_toxicity(tox_delta, pre_scaled=True)

    # ------------------------------------------------------ 方程式 / 等阶 / 无尽活性

    def _record_equation(self, eq_id: str, eq: dict[str, Any], via: str) -> int:
        """记录一次方程式完成：次数、学分、冷却、图鉴与统计；返回获得学分。"""
        self.equation_counts[eq_id] = self.equation_counts.get(eq_id, 0) + 1
        self.stats["equations"] += 1
        quality = str(eq.get("quality", "basic"))
        if quality in ("advanced", "precise"):
            self.stats["equations_advanced"] += 1
        if quality == "precise":
            self.stats["equations_precise"] += 1
        if via == "assembly":
            self.stats["equations_assembly"] += 1
            cooldown = float(self.cfg.get("assembly", {}).get("equation_cooldown", 6.0))
            self._equation_cooldown[eq_id] = self.time + cooldown
        credits_cfg = self.cfg.get("assembly", {}).get("equation_credits", {})
        credits = eq.get("credits")
        if credits is None:
            credits = credits_cfg.get(quality, 0)
        credits = int(credits)
        self.credits += credits
        state = self.achievement_state
        if isinstance(state, dict):
            codex = state.setdefault("codex", {})
            codex[eq_id] = int(codex.get(eq_id, 0)) + 1
        return credits

    def _apply_equation_effects(self, effects: dict[str, Any]) -> int:
        """结算方程式附带效果（护盾/浓度/温度/压力/易燃/毒性），返回护盾加成分数。"""
        bonus = 0
        if effects.get("shield"):
            if self.shield:
                bonus += int(effects.get("shield_bonus", 0))
            else:
                self.shield = True
                self.events.append({"kind": "shield"})
        if effects.get("conc"):
            self._add_conc(float(effects["conc"]))
        if effects.get("temp"):
            temp_cfg = self.cfg["temperature"]
            self.temp = _clamp(
                self.temp + float(effects["temp"]),
                float(temp_cfg["min"]),
                float(temp_cfg["max"]),
            )
        if effects.get("pressure"):
            pressure_cfg = self.cfg["pressure"]
            self.pressure = _clamp(
                self.pressure + float(effects["pressure"]),
                float(pressure_cfg["min"]),
                float(pressure_cfg["max"]),
            )
            self.inert_pressure = min(self.inert_pressure, self.pressure)
        if effects.get("flammable"):
            self.flammable_timer = max(
                self.flammable_timer, float(effects["flammable"])
            )
        if effects.get("toxicity"):
            self._change_toxicity(float(effects["toxicity"]))
        return bonus

    def _update_stage(self) -> None:
        """无尽模式按分数推进活性梯度阶数（第 1 阶无活性离子）。"""
        if self.mode != "endless" or self.state != "running":
            return
        cfg = self.cfg.get("endless", {})
        stage_score = max(1, int(cfg.get("stage_score", 25)))
        max_stage = max(1, int(cfg.get("max_stage", 6)))
        stage = min(max_stage, 1 + int(self.score) // stage_score)
        if stage <= self.endless_stage:
            return
        self.endless_stage = stage
        self.stats["endless_max_stage"] = max(
            int(self.stats["endless_max_stage"]), stage
        )
        head = self.segments[0]
        self.events.append(
            {
                "kind": "stage_up",
                "stage": stage,
                "active_ratio": self.active_ratio,
                "speed_mult": self._stage_speed_mult(),
                "x": head.x,
                "y": head.y,
            }
        )
        for opponent in self.opponents:
            self._sync_opponent_activity(opponent)

    def _refresh_level(self) -> None:
        """按当前长度与方程式完成数晋升工程师等阶（本局有效，逐级判定）。"""
        levels = self.cfg.get("levels", {})
        while self.level < 5:
            req = levels.get(f"lv{self.level + 1}")
            if not isinstance(req, dict):
                break
            if len(self.segments) < int(req.get("min_length", 0)):
                break
            if self.stats["equations"] < int(req.get("min_equations", 0)):
                break
            if self.stats["equations_advanced"] < int(req.get("min_advanced", 0)):
                break
            self.level += 1
            self.stats["level"] = self.level
            head = self.segments[0]
            self.events.append(
                {
                    "kind": "level_up",
                    "level": self.level,
                    "x": head.x,
                    "y": head.y,
                }
            )
            self.pending_upgrades.append(self.level)
            grant = int(req.get("shield_grant", 0))
            if grant > 0 and not self.shield:
                self.shield = True
                self.events.append({"kind": "shield"})

    def _refresh_progress(self) -> None:
        stats = self.stats
        if len(self.segments) > int(stats["max_length"]):
            stats["max_length"] = len(self.segments)
        if self.state != "running":
            return
        self._update_stage()
        self._refresh_level()
        self._check_achievements()
        self._check_history_event()

    def _check_achievements(self) -> None:
        state = self.achievement_state
        if state is None:
            return
        ready = achievements.evaluate(state, self.run_stats())
        if not ready:
            return
        new_ids = achievements.unlock(state, ready)
        if not new_ids:
            return
        head = self.segments[0]
        for aid in new_ids:
            self.events.append(
                {"kind": "achievement", "id": aid, "x": head.x, "y": head.y}
            )

    def run_stats(self) -> dict[str, Any]:
        """本局统计快照（供成就判定、累计记录与结算展示）。"""
        stats: dict[str, Any] = dict(self.stats)
        stats["score"] = int(self.score)
        stats["length"] = len(self.segments)
        stats["max_length"] = max(int(stats.get("max_length", 0)), len(self.segments))
        stats["mode"] = self.mode
        stats["won"] = bool(self.won)
        stats["credits"] = int(self.credits)
        stats["survival_time"] = float(self.time)
        stats["level"] = int(self.level)
        stats["endless_max_stage"] = int(self.stats.get("endless_max_stage", 1))
        return stats

    # ------------------------------------------------------ 粒子自组装（第四批）

    def _evaluate_assembly(self) -> None:
        if self.state != "running":
            return
        self._evaluate_carbon_chain()
        if self.state != "running":
            return
        self._evaluate_free_equation()

    def _carbon_chain_runs(self) -> list[tuple[int, float, int]]:
        """扫描蛇身连续有机基团段：返回 (碳原子数, 稳定度, 段长) 列表。"""
        asm = self.cfg.get("assembly", {})
        carbon_atoms = asm.get("carbon_atoms", {})
        bulky = set(asm.get("bulky_groups", []))
        nitrogen = set(asm.get("nitrogen_groups", []))
        unsat = set(asm.get("unsaturation_groups", []))
        members = set(carbon_atoms) | bulky | nitrogen
        runs: list[tuple[int, float, int]] = []
        current: list[str] = []

        def flush() -> None:
            nonlocal current
            if current:
                carbons = sum(int(carbon_atoms.get(g, 0)) for g in current)
                if carbons > 0:
                    penalty = 0.0
                    for index, group in enumerate(current):
                        if group in bulky:
                            penalty += float(asm.get("bulky_penalty", 0.10))
                            if index > 0 and current[index - 1] in bulky:
                                penalty += float(
                                    asm.get("bulky_adjacent_penalty", 0.15)
                                )
                        if group in unsat:
                            penalty += float(asm.get("unsaturation_penalty", 0.06))
                        if group in nitrogen:
                            penalty += float(asm.get("nitrogen_penalty", 0.05))
                    stability = max(0.0, 1.0 - penalty)
                    runs.append((carbons, stability, len(current)))
            current = []

        for segment in self.segments:
            group = segment.group
            if group in members:
                current.append(group)
            else:
                flush()
        flush()
        return runs

    def _evaluate_carbon_chain(self) -> None:
        """稳定碳链：达到 C4/C6/C8 且稳定度达标时给予一次性奖励。"""
        asm = self.cfg.get("assembly", {})
        runs = self._carbon_chain_runs()
        if not runs:
            return
        threshold = float(asm.get("stability_threshold", 0.6))
        stats = self.stats
        stable_carbons = 0
        best_stability = 0.0
        for carbons, stability, _length in runs:
            stats["max_chain_stability"] = max(
                float(stats["max_chain_stability"]), stability
            )
            if stability >= threshold - 1e-9 and carbons > stable_carbons:
                stable_carbons = carbons
                best_stability = stability
        if stable_carbons > 0:
            stats["max_carbon_chain"] = max(
                int(stats["max_carbon_chain"]), stable_carbons
            )
        tiers = sorted(int(t) for t in asm.get("chain_tiers", []))
        rewards = asm.get("rewards", {})
        head = self.segments[0]
        for tier in tiers:
            if tier > stable_carbons or tier in self._chain_rewards:
                continue
            self._chain_rewards.add(tier)
            reward = rewards.get(str(tier), {})
            base_score = int(reward.get("score", 0))
            gain = self._add_score(base_score) if base_score > 0 else 0
            grow = max(0, int(reward.get("grow", 0)))
            tail = self.segments[-1]
            for _ in range(grow):
                self.segments.append(Segment(tail.x, tail.y))
            if grow > 0:
                stats["max_length"] = max(int(stats["max_length"]), len(self.segments))
                self._note_medium_growth(grow)
            self._add_medium_bonus("reaction")
            shield = bool(reward.get("shield", False))
            if shield and not self.shield:
                self.shield = True
                self.events.append({"kind": "shield"})
            credits = int(reward.get("credits", 0))
            self.credits += credits
            self.events.append(
                {
                    "kind": "assembly_chain",
                    "tier": tier,
                    "carbons": tier,
                    "stability": round(best_stability, 2),
                    "score": gain,
                    "grow": grow,
                    "shield": shield,
                    "credits": credits,
                    "x": head.x,
                    "y": head.y,
                }
            )

    def _particle_inventory(self) -> dict[str, int]:
        """游离粒子库存：蛇身节段标记 + 场地食物 + 强基团 + 掉落离子。"""
        inventory: dict[str, int] = {}
        for segment in self.segments:
            token = self._segment_token(segment)
            if token:
                inventory[token] = inventory.get(token, 0) + 1
        for item in self.foods:
            inventory[item.type_id] = inventory.get(item.type_id, 0) + 1
        for item in self.strongs:
            inventory[item.type_id] = inventory.get(item.type_id, 0) + 1
        for drop in self.drops:
            inventory[drop.ion] = inventory.get(drop.ion, 0) + 1
        return inventory

    def _consume_field_particles(self, reactants: dict[str, Any]) -> int:
        """从场地移除匹配的游离粒子（食物/强基团/掉落物）；蛇身节段只登记不消耗。"""
        consumed = 0
        for token, coeff in reactants.items():
            need = max(0, int(coeff))
            for items in (self.foods, self.strongs):
                index = len(items) - 1
                while need > 0 and index >= 0:
                    if items[index].type_id == token:
                        items.pop(index)
                        need -= 1
                        consumed += 1
                    index -= 1
            index = len(self.drops) - 1
            while need > 0 and index >= 0:
                if self.drops[index].ion == token:
                    self.drops.pop(index)
                    need -= 1
                    consumed += 1
                index -= 1
        return consumed

    def _evaluate_free_equation(self) -> None:
        """游离粒子自组装：匹配 reactants ⊆ 库存的复合方程式（assembly=True），
        按品质优先、分数次之取一条触发，随后按需消耗场地粒子。"""
        asm = self.cfg.get("assembly", {})
        if not asm:
            return
        quality_order = {"precise": 3, "advanced": 2, "basic": 1}
        inventory = self._particle_inventory()
        candidates: list[dict[str, Any]] = []
        for eq in self.equations:
            if not eq.get("assembly"):
                continue
            eq_id = str(eq.get("id"))
            if self.time < float(self._equation_cooldown.get(eq_id, -1.0)) - 1e-9:
                continue
            reactants = eq.get("reactants", {})
            if not reactants:
                continue
            if all(
                inventory.get(str(tok), 0) >= int(coeff)
                for tok, coeff in reactants.items()
            ):
                candidates.append(eq)
        if not candidates:
            return
        candidates.sort(
            key=lambda e: (
                quality_order.get(str(e.get("quality", "basic")), 0),
                int(e.get("score", 0)),
            ),
            reverse=True,
        )
        eq = candidates[0]
        eq_id = str(eq.get("id"))
        consumed = self._consume_field_particles(eq.get("reactants", {}))
        credits = self._record_equation(eq_id, eq, "assembly")
        self._add_medium_bonus("reaction")
        effects = eq.get("effects") or {}
        bonus = self._apply_equation_effects(effects)
        gain = self._add_score(int(eq.get("score", 0)) + bonus, reaction=True)
        head = self.segments[0]
        self.events.append(
            {
                "kind": "assembly",
                "id": eq_id,
                "text": str(eq.get("text", "")),
                "x": head.x,
                "y": head.y,
                "score": gain,
                "credits": credits,
                "consumed": consumed,
                "quality": str(eq.get("quality", "basic")),
                "via": "assembly",
            }
        )

    # ------------------------------------------------------ 三态环境（第五批）

    def _advance_medium_clock(self, dt: float) -> None:
        """把环境加速折算成额外的相变进程（高温/高压让相变更快）。"""
        if not self._medium_enabled():
            return
        cap = self.medium_progress_cap
        if cap <= 0.0:
            return
        extra = self.medium_time_scale - 1.0
        if extra <= 0.0:
            return
        self._medium_extra = _clamp(self._medium_extra + max(0.0, dt) * extra, 0.0, cap)

    def _update_medium(self, dt: float) -> None:
        """按对局时间检测介质阶段变化，并依次执行跨阶段过渡。"""
        if not self._medium_enabled():
            return
        stage = self.medium_stage
        if stage == self._medium_last:
            return
        start = MEDIUM_STAGES.index(self._medium_last)
        target = MEDIUM_STAGES.index(stage)
        for idx in range(start + 1, target + 1):
            previous = MEDIUM_STAGES[idx - 1]
            current = MEDIUM_STAGES[idx]
            self._medium_last = current
            self._enter_medium_stage(current, previous)

    def _add_medium_progress(self, amount: float) -> float:
        """事件加速相变进程，返回实际增加的进度（气相封顶后为 0）。"""
        if not self._medium_enabled() or self.state != "running" or amount <= 0.0:
            return 0.0
        cap = self.medium_progress_cap
        before = _clamp(self.time + self._medium_extra + self.medium_bonus, 0.0, cap)
        self.medium_bonus = min(cap, self.medium_bonus + float(amount))
        after = _clamp(self.time + self._medium_extra + self.medium_bonus, 0.0, cap)
        return max(0.0, after - before)

    def _add_medium_bonus(self, kind: str) -> float:
        """按事件类型推进相变进程：cut / kill / reaction。"""
        mcfg = self.cfg.get("medium", {})
        spec = {
            "cut": ("progress_cut_bonus", 2.0),
            "kill": ("progress_kill_bonus", 4.0),
            "reaction": ("progress_reaction_bonus", 2.0),
        }.get(kind)
        if spec is None:
            return 0.0
        key, default = spec
        try:
            amount = float(mcfg.get(key, default))
        except (TypeError, ValueError):
            amount = default
        return self._add_medium_progress(max(0.0, amount))

    def _note_medium_growth(self, count: int) -> float:
        """蛇身每增长 N 节（默认 4 节）加一份相变进程（默认 +1.5）。"""
        try:
            grown = int(count)
        except (TypeError, ValueError):
            return 0.0
        if grown <= 0 or not self._medium_enabled() or self.state != "running":
            return 0.0
        mcfg = self.cfg.get("medium", {})
        try:
            every = max(1, int(mcfg.get("progress_grow_every", 4)))
            per = max(0.0, float(mcfg.get("progress_grow_bonus", 1.5)))
        except (TypeError, ValueError):
            return 0.0
        if per <= 0.0:
            return 0.0
        self._medium_growth_credit += grown
        gained = 0.0
        while self._medium_growth_credit >= every:
            self._medium_growth_credit -= every
            gained += self._add_medium_progress(per)
        return gained

    def _enter_medium_stage(self, stage: str, previous: str) -> None:
        self.events.append({"kind": "medium_change", "from": previous, "to": stage})
        if stage == "liquid":
            self._dissolve_solid_phase()
        elif stage == "gas":
            self.particles.clear()
            fuse = self._vol_fuse_for_stage()
            for opponent in self.opponents:
                self._ensure_vol_timers(opponent)
                for i, ion in enumerate(opponent.ions):
                    if ion == "VOL" and (
                        opponent.vol_timers[i] > fuse or opponent.vol_timers[i] <= 0.0
                    ):
                        opponent.vol_timers[i] = fuse

    def _dissolve_solid_phase(self) -> None:
        """固相 → 液相：答题墙与障碍全部溶解，对手蛇中段转为微粒，补充微粒。"""
        for wall in list(self.gate_walls):
            if wall.gates:
                gx, gy = wall.gates[len(wall.gates) // 2]
            elif wall.ends:
                gx, gy = wall.ends[0]
            else:
                gx, gy = 0, 0
            self._destroy_gate_wall(wall, gx, gy)
        count = len(self.obstacles)
        self.obstacles.clear()
        if count > 0:
            self.events.append({"kind": "obstacle_dissolve", "count": count})
        fuse = self._vol_fuse_for_stage()
        for opponent in self.opponents:
            n = len(opponent.cells)
            if n >= 4:
                self._convert_opponent_to_vol(opponent, n // 2)
            self._ensure_vol_timers(opponent)
            for i, ion in enumerate(opponent.ions):
                if ion == "VOL" and opponent.vol_timers[i] <= 0.0:
                    opponent.vol_timers[i] = fuse
        self._refill_particles()

    # ------------------------------------------------------ 液相微粒

    def _update_particles(self, dt: float) -> None:
        if not self._medium_enabled() or self.medium_stage != "liquid":
            return
        self._refill_particles()

    def _refill_particles(self) -> int:
        if not self._medium_enabled():
            return 0
        target = self._scaled_count(
            self.cfg.get("medium", {}).get("particle_target", 10)
        )
        added = 0
        while len(self.particles) < target and added < target + 4:
            if not self._spawn_particle():
                break
            added += 1
        return added

    def _spawn_particle(self) -> bool:
        free = self._free_cells()
        if not free:
            return False
        x, y = self.rng.choice(free)
        self.particles.append(FieldItem("micro", "MICRO", x, y))
        return True

    # ------------------------------------------------------ 固相障碍与答题墙

    def _obstacle_at(self, x: int, y: int) -> Obstacle | None:
        for obstacle in self.obstacles:
            if obstacle.x == x and obstacle.y == y:
                return obstacle
        return None

    def _solid_block_cells(self) -> set[tuple[int, int]]:
        cells = {(o.x, o.y) for o in self.obstacles}
        for wall in self.gate_walls:
            cells.update(wall.gates)
            cells.update(wall.ends)
        return cells

    def _spawn_initial_obstacles(self) -> None:
        if not self._medium_enabled():
            return
        mcfg = self.cfg.get("medium", {})
        count = self._scaled_count(mcfg.get("obstacle_count", 12))
        min_dist = int(mcfg.get("obstacle_min_distance", 4))
        spacing = max(1, int(mcfg.get("obstacle_spacing", 2)))
        for _ in range(count):
            self._spawn_obstacle(min_dist, spacing)

    def _spawn_obstacle(self, min_dist: int, spacing: int) -> bool:
        free = self._free_cells()
        head = self.segments[0]
        candidates = [
            c
            for c in free
            if abs(c[0] - head.x) + abs(c[1] - head.y) >= min_dist
            and all(
                max(abs(c[0] - o.x), abs(c[1] - o.y)) >= spacing for o in self.obstacles
            )
        ]
        if not candidates:
            return False
        x, y = self.rng.choice(candidates)
        self.obstacles.append(Obstacle(x, y, self.rng.randrange(3)))
        return True

    def _spawn_gate_walls(self) -> int:
        if not self._medium_enabled():
            return 0
        mcfg = self.cfg.get("medium", {})
        count = max(0, int(mcfg.get("gate_count", 1)))
        if count <= 0:
            return 0
        if not self._quiz_bank:
            self._quiz_bank = quiz.build_bank(self.cfg, self.rng)
        spawned = 0
        for _ in range(count):
            if not self._spawn_gate_wall():
                break
            spawned += 1
        return spawned

    def _spawn_gate_wall(self) -> bool:
        mcfg = self.cfg.get("medium", {})
        length = max(3, int(mcfg.get("gate_length", 5)))
        min_dist = int(mcfg.get("gate_min_distance", 8))
        if self.cols < length + 5 or self.rows < length + 5:
            return False
        occupied = self._occupied_cells()
        head = self.segments[0]
        for _ in range(200):
            axis = self.rng.choice(("h", "v"))
            if axis == "h":
                x0 = self.rng.randint(2, self.cols - 2 - length)
                y0 = self.rng.randint(2, self.rows - 3)
                cells = [(x0 + i, y0) for i in range(length)]
            else:
                x0 = self.rng.randint(2, self.cols - 3)
                y0 = self.rng.randint(2, self.rows - 2 - length)
                cells = [(x0, y0 + i) for i in range(length)]
            if any(c in occupied for c in cells):
                continue
            if any(abs(c[0] - head.x) + abs(c[1] - head.y) < min_dist for c in cells):
                continue
            if any(
                max(abs(c[0] - o.x), abs(c[1] - o.y)) < 2
                for c in cells
                for o in self.obstacles
            ):
                continue
            question = quiz.pick_question(self._quiz_bank, self._quiz_used, self.rng)
            if question is None:
                return False
            penalty = "hazard" if self.rng.random() < 0.5 else "opponent"
            variant = self.rng.randrange(3)
            ends = [cells[0], cells[-1]]
            gates = cells[1:-1]
            for ex, ey in ends:
                self.obstacles.append(Obstacle(ex, ey, variant))
            self.gate_walls.append(
                GateWall(
                    ends=ends,
                    gates=gates,
                    question=question,
                    penalty=penalty,
                    axis=axis,
                )
            )
            return True
        return False

    def _gate_wall_at(self, x: int, y: int) -> GateWall | None:
        """蛇头撞上的是答题墙的实心墙端。"""
        for wall in self.gate_walls:
            if (x, y) in wall.ends:
                return wall
        return None

    def _destroy_gate_wall(self, wall: GateWall, x: int, y: int) -> None:
        """整面答题墙碎裂：移除墙端障碍与墙记录，门格恢复为普通地面。"""
        if wall in self.gate_walls:
            self.gate_walls.remove(wall)
        wall.state = "done"
        if self.active_gate is wall:
            self.active_gate = None
            self.quiz_timer = 0.0
        end_set = set(wall.ends)
        self.obstacles = [o for o in self.obstacles if (o.x, o.y) not in end_set]
        self.events.append({"kind": "gate_destroyed", "x": int(x), "y": int(y)})

    def _hit_obstacle(self, nx: int, ny: int) -> bool:
        """蛇头撞上固相障碍：障碍击碎（若属答题墙则整墙碎裂）+ 一级截断。"""
        obstacle = self._obstacle_at(nx, ny)
        wall = self._gate_wall_at(nx, ny)
        if obstacle is None and wall is None:
            return False
        if obstacle is not None:
            self.obstacles.remove(obstacle)
        self.events.append({"kind": "obstacle_hit", "x": nx, "y": ny})
        if wall is not None:
            self._destroy_gate_wall(wall, nx, ny)
        self._apply_tier(1)
        return True

    def _clear_obstacles_in_blast(self, cx: float, cy: float, radius: float) -> int:
        """爆炸清除范围内的障碍；波及答题墙任意一格则整墙静默碎裂。"""
        removed = 0
        kept: list[Obstacle] = []
        for obstacle in self.obstacles:
            if self._in_blast(obstacle.x, obstacle.y, cx, cy, radius):
                removed += 1
            else:
                kept.append(obstacle)
        if removed:
            self.obstacles = kept
        for wall in list(self.gate_walls):
            hit = any(
                self._in_blast(c[0], c[1], cx, cy, radius)
                for c in (*wall.ends, *wall.gates)
            )
            if not hit:
                continue
            if wall.gates:
                gx, gy = wall.gates[len(wall.gates) // 2]
            elif wall.ends:
                gx, gy = wall.ends[0]
            else:
                gx, gy = int(round(cx)), int(round(cy))
            self._destroy_gate_wall(wall, gx, gy)
        return removed

    def _update_gate_walls(self) -> None:
        """蛇头进入未触发答题墙的触发半径：开启答题弹窗并启动倒计时（同一时刻只开一题）。"""
        if self.active_gate is not None or not self.gate_walls:
            return
        radius = float(self.cfg.get("medium", {}).get("gate_trigger_radius", 3.0))
        head = self.segments[0]
        for wall in self.gate_walls:
            if wall.state != "idle" or not wall.gates:
                continue
            nearest = min(
                wall.gates,
                key=lambda c: (c[0] - head.x) ** 2 + (c[1] - head.y) ** 2,
            )
            dist = math.hypot(nearest[0] - head.x, nearest[1] - head.y)
            if dist <= radius + 1e-9:
                wall.state = "active"
                self.active_gate = wall
                self.quiz_timer = self.quiz_time_limit
                self.events.append(
                    {"kind": "gate_prompt", "x": nearest[0], "y": nearest[1]}
                )
                return

    def answer_gate(self, gate_idx: int) -> bool:
        """作答当前答题墙：答对增长加分，答错按墙预设追加危险品或对手蛇；随后整墙碎裂。"""
        wall = self.active_gate
        if self.state != "running" or wall is None:
            return False
        if not 0 <= int(gate_idx) < len(wall.gates):
            return False
        gate_idx = int(gate_idx)
        nx, ny = wall.gates[gate_idx]
        question = wall.question
        correct = question is not None and gate_idx == int(question.answer)
        mcfg = self.cfg.get("medium", {})
        if correct:
            grow = max(0, int(mcfg.get("gate_reward_grow", 2)))
            self._grow_now(grow)
            gain = self._add_score(int(mcfg.get("gate_reward_score", 6)))
            self.events.append(
                {
                    "kind": "gate_correct",
                    "x": nx,
                    "y": ny,
                    "gate": gate_idx,
                    "grow": grow,
                    "score": gain,
                    "qid": question.id if question is not None else "",
                }
            )
        else:
            applied = "none"
            if wall.penalty == "hazard":
                if self._spawn_hazard():
                    applied = "hazard"
                elif self._spawn_opponent():
                    applied = "opponent"
            else:
                if self._spawn_opponent():
                    applied = "opponent"
                elif self._spawn_hazard():
                    applied = "hazard"
            self.events.append(
                {
                    "kind": "gate_wrong",
                    "x": nx,
                    "y": ny,
                    "gate": gate_idx,
                    "penalty": applied,
                }
            )
        self._destroy_gate_wall(wall, nx, ny)
        return True

    def skip_gate(self, reason: str = "skip") -> bool:
        """跳过或超时未答当前答题墙：链长 −1，不追加惩罚；随后整墙碎裂。"""
        wall = self.active_gate
        if self.state != "running" or wall is None:
            return False
        if wall.gates:
            gx, gy = wall.gates[len(wall.gates) // 2]
        else:
            gx, gy = self.segments[0].x, self.segments[0].y
        removed = self._remove_tail(1)
        self.events.append(
            {
                "kind": "gate_skipped",
                "x": gx,
                "y": gy,
                "reason": reason,
                "removed": removed,
            }
        )
        self._destroy_gate_wall(wall, gx, gy)
        self._check_length_lost()
        return True

    # ------------------------------------------------------ 敌方蛇微粒体系（VOL）

    def _vol_fuse_for_stage(self) -> float:
        mcfg = self.cfg.get("medium", {})
        if not self._medium_enabled():
            return 0.0
        stage = self.medium_stage
        if stage == "gas":
            return max(0.1, float(mcfg.get("micro_fuse_gas", 3.0)))
        if stage == "liquid":
            return max(0.1, float(mcfg.get("micro_fuse_liquid", 6.0)))
        return 0.0

    def _new_vol_timers(self, ions: list[str]) -> list[float]:
        fuse = self._vol_fuse_for_stage()
        return [fuse if ion == "VOL" else 0.0 for ion in ions]

    def _ensure_vol_timers(self, opponent: OpponentSnake) -> None:
        n = len(opponent.ions)
        if len(opponent.vol_timers) < n:
            opponent.vol_timers.extend([0.0] * (n - len(opponent.vol_timers)))
        elif len(opponent.vol_timers) > n:
            del opponent.vol_timers[n:]

    def _convert_opponent_to_vol(self, opponent: OpponentSnake, idx: int) -> bool:
        """把对手蛇 idx 处（非头部）的节段转为微粒段。"""
        if idx <= 0 or idx >= len(opponent.ions) or idx >= len(opponent.cells):
            return False
        self._ensure_vol_timers(opponent)
        if opponent.ions[idx] == "VOL":
            if opponent.vol_timers[idx] <= 0.0:
                opponent.vol_timers[idx] = self._vol_fuse_for_stage()
            return False
        opponent.ions[idx] = "VOL"
        opponent.vol_timers[idx] = self._vol_fuse_for_stage()
        return True

    def _tick_opponent_vol(self, opponent: OpponentSnake, dt: float) -> None:
        """液/气相：推进对手蛇微粒引信；到时引爆一格。固相休眠。"""
        if not self._medium_enabled() or self.medium_stage == "solid":
            return
        if not opponent.cells or not opponent.ions:
            return
        self._ensure_vol_timers(opponent)
        fuse = self._vol_fuse_for_stage()
        due: int | None = None
        for idx in range(min(len(opponent.cells), len(opponent.ions))):
            if opponent.ions[idx] != "VOL":
                continue
            timer = opponent.vol_timers[idx]
            if timer <= 0.0:
                timer = fuse
            timer -= dt
            opponent.vol_timers[idx] = timer
            if timer <= 0.0 and due is None:
                due = idx
        if due is not None:
            self._detonate_volatile_segment(opponent, due)

    def _detonate_volatile_segment(self, opponent: OpponentSnake, idx: int) -> None:
        """微粒段引信烧完：原地小范围爆燃，再炸断所在对手蛇。"""
        if not (0 <= idx < len(opponent.cells)):
            return
        x, y = opponent.cells[idx]
        mcfg = self.cfg.get("medium", {})
        radius = float(mcfg.get("micro_blast_radius", 1.6))
        tier = int(mcfg.get("micro_blast_tier", 1))
        temp_delta = float(mcfg.get("micro_blast_temp", 4.0))
        effective = radius * self.blast_scale
        if self._head_in_cloud("inert"):
            effective *= float(self.cfg.get("inert", {}).get("blast_radius_mult", 0.8))
        self._blast(
            float(x),
            float(y),
            radius,
            source="micro",
            tier=tier,
            temp_delta=temp_delta,
        )
        self.events.append(
            {"kind": "micro_detonate", "x": int(x), "y": int(y), "source": "fuse"}
        )
        self._cut_opponent_by_blast(opponent, float(x), float(y), effective)

    def _cut_opponent_by_blast(
        self, opponent: OpponentSnake, cx: float, cy: float, radius: float
    ) -> None:
        """按爆炸范围炸断对手蛇：头段保留并进入再生；尾段够长则分裂为额外对手蛇。"""
        if opponent not in self.opponents:
            return
        self._ensure_vol_timers(opponent)
        cells = opponent.cells
        ions = opponent.ions
        timers = opponent.vol_timers
        runs: list[list[int]] = []
        current: list[int] = []
        destroyed = 0
        for i, (x, y) in enumerate(cells):
            if self._in_blast(x, y, cx, cy, radius):
                destroyed += 1
                if current:
                    runs.append(current)
                    current = []
            else:
                current.append(i)
        if current:
            runs.append(current)
        if destroyed == 0:
            return
        mcfg = self.cfg.get("medium", {})
        op_cfg = self.cfg["opponent"]
        split_min = max(1, int(mcfg.get("split_min_length", 3)))
        max_extra = max(0, int(mcfg.get("split_max_extra", 3)))
        count = int(op_cfg["count"])
        head_run = runs[0] if runs and runs[0][0] == 0 else []
        removed_original = False
        if head_run:
            new_cells = [cells[i] for i in head_run]
            new_ions = [ions[i] for i in head_run]
            new_timers = [timers[i] for i in head_run]
            if len(new_cells) < 2:
                self.opponents.remove(opponent)
                removed_original = True
                if self.opponent_respawn_timer <= 0.0:
                    self.opponent_respawn_timer = float(op_cfg["respawn_delay"])
            else:
                opponent.cells = new_cells
                opponent.ions = new_ions
                opponent.vol_timers = new_timers
                opponent.regrow_remaining += destroyed
                opponent.regrow_timer = float(mcfg.get("regrow_delay", 4.0))
        else:
            if opponent in self.opponents:
                self.opponents.remove(opponent)
                removed_original = True
            if self.opponent_respawn_timer <= 0.0:
                self.opponent_respawn_timer = float(op_cfg["respawn_delay"])
        created = 0
        for run in runs:
            if run and run[0] == 0:
                continue
            if len(run) < split_min:
                continue
            if len(self.opponents) >= count + max_extra:
                break
            rc = [cells[i] for i in run]
            ri = [ions[i] for i in run]
            rt = [timers[i] for i in run]
            direction = opponent.direction
            if len(rc) >= 2:
                delta = (rc[0][0] - rc[1][0], rc[0][1] - rc[1][1])
                if delta in DIRECTIONS:
                    direction = delta
            self.opponents.append(
                OpponentSnake(cells=rc, ions=ri, direction=direction, vol_timers=rt)
            )
            created += 1
        if created > 0:
            self.events.append(
                {
                    "kind": "opponent_split",
                    "x": int(round(cx)),
                    "y": int(round(cy)),
                    "count": created,
                }
            )
        # 击毁对手推进进程；整条被消灭且未分裂出残段时再给击毁加成
        self._add_medium_bonus("cut")
        if removed_original and created == 0:
            self._add_medium_bonus("kill")

    def _tick_opponent_regrow(self, opponent: OpponentSnake, dt: float) -> None:
        """被炸断后再生：每 regrow_interval 秒长回一节（受 max_length 限制）。"""
        if opponent.regrow_remaining <= 0:
            return
        mcfg = self.cfg.get("medium", {})
        interval = max(0.05, float(mcfg.get("regrow_interval", 1.0)))
        max_len = int(self.cfg["opponent"].get("max_length", 14))
        opponent.regrow_timer -= dt
        guard = 0
        while (
            opponent.regrow_timer <= 0.0
            and opponent.regrow_remaining > 0
            and guard < 16
        ):
            guard += 1
            if len(opponent.cells) + opponent.growing >= max_len:
                opponent.regrow_remaining = 0
                break
            opponent.regrow_timer += interval
            opponent.regrow_remaining -= 1
            opponent.growing += 1
            if opponent.cells:
                tx, ty = opponent.cells[-1]
            else:
                tx, ty = 0, 0
            self.events.append(
                {
                    "kind": "opponent_regrow",
                    "x": tx,
                    "y": ty,
                    "remaining": opponent.regrow_remaining,
                }
            )

    # ------------------------------------------------------ 升级三选一（第五批）

    def upgrade_option_available(self, choice: str) -> bool:
        ucfg = self.cfg.get("upgrades", {})
        if choice == "grow":
            return True
        if choice == "speed":
            return self.upgrade_speed_stacks < int(ucfg.get("speed_max_stacks", 3))
        if choice == "slow":
            return self.upgrade_slow_stacks < int(ucfg.get("slow_max_stacks", 2))
        return False

    def apply_upgrade(self, choice: str) -> bool:
        """应用升级三选一（变长 / 提速 / 缓速），消费队首待选升级并发出事件。"""
        if self.state == "game_over" or not self.upgrade_option_available(choice):
            return False
        ucfg = self.cfg.get("upgrades", {})
        event: dict[str, Any] = {"kind": "upgrade_chosen", "choice": choice}
        if choice == "grow":
            event["grow"] = self._grow_now(int(ucfg.get("grow_segments", 2)))
        elif choice == "speed":
            self.upgrade_speed_stacks += 1
            event["stacks"] = self.upgrade_speed_stacks
        else:
            self.upgrade_slow_stacks += 1
            event["stacks"] = self.upgrade_slow_stacks
        if self.pending_upgrades:
            self.pending_upgrades.pop(0)
        head = self.segments[0]
        event["x"] = head.x
        event["y"] = head.y
        self.events.append(event)
        self._refresh_progress()
        return True

    def _grow_now(self, count: int) -> int:
        added = 0
        for _ in range(max(0, int(count))):
            if not self.segments:
                break
            tail = self.segments[-1]
            self.segments.append(Segment(tail.x, tail.y))
            added += 1
        if added:
            self.stats["max_length"] = max(
                int(self.stats["max_length"]), len(self.segments)
            )
            self._note_medium_growth(added)
        return added

    # ------------------------------------------------------------------ 场地与生成

    def _scaled_count(self, raw: float, hard_max: int | None = None) -> int:
        """按地图面积比例放大场上目标数量（同屏密度与旧 36×22 棋盘一致）。"""
        value = int(round(max(0.0, float(raw)) * self.density))
        return value if hard_max is None else min(value, int(hard_max))

    def _update_element_chips(self, dt: float) -> None:
        ccfg = self.cfg.get("collection", {})
        if not bool(ccfg.get("element_crystals", False)):
            return
        max_active = self._scaled_count(ccfg.get("element_max_active", 2))
        if len(self.element_chips) >= max_active:
            return
        self._element_spawn_timer -= dt
        if self._element_spawn_timer > 0.0:
            return
        interval = max(0.5, float(ccfg.get("element_spawn_interval", 10.0)))
        self._element_spawn_timer = interval
        self._spawn_element_chip()

    def _pick_element_chip_z(self) -> int | None:
        lit: set[int] = set()
        state = self.achievement_state
        if isinstance(state, dict):
            coll = state.get("collection")
            if isinstance(coll, dict) and isinstance(coll.get("elements"), dict):
                for key in coll["elements"]:
                    try:
                        lit.add(int(key))
                    except (TypeError, ValueError):
                        continue
        pool: list[int] = []
        weights: list[float] = []
        for z in science.CORE_ELEMENTS:
            pool.append(int(z))
            weights.append(1.0 if int(z) in lit else 3.0)
        evt = self.current_event
        if evt is not None:
            for z in evt.elements:
                z = int(z)
                if z in science.CORE_SET or z in pool:
                    continue
                pool.append(z)
                weights.append(0.3 if z in lit else 3.0)
        if not pool:
            return None
        return int(self._science_rng.choices(pool, weights=weights, k=1)[0])

    def _spawn_element_chip(self, z: int | None = None) -> bool:
        free = self._free_cells()
        if not free:
            return False
        if z is None:
            z = self._pick_element_chip_z()
        if z is None:
            return False
        head = self.segments[0]
        far = [c for c in free if abs(c[0] - head.x) + abs(c[1] - head.y) >= 4] or free
        x, y = self._science_rng.choice(far)
        self.element_chips.append(FieldItem("element", str(int(z)), x, y))
        return True

    def _collect_element(self, z: int, x: int, y: int) -> None:
        if not 1 <= int(z) <= 118:
            return
        item = science.element(int(z))
        symbol = item.symbol if item is not None else str(int(z))
        gain = self._add_score(
            int(self.cfg.get("collection", {}).get("element_score", 1))
        )
        self.run_elements.add(int(z))
        self.stats["elements_collected"] = (
            int(self.stats.get("elements_collected", 0)) + 1
        )
        new = False
        state = self.achievement_state
        if isinstance(state, dict):
            new = achievements.record_element(state, int(z))
        self.events.append(
            {
                "kind": "element_collect",
                "z": int(z),
                "symbol": symbol,
                "x": x,
                "y": y,
                "score": gain,
                "new": bool(new),
            }
        )
        self._check_history_event()

    def _pick_history_event(self) -> None:
        self.current_event = None
        self.history_triggered = False
        if not bool(self.cfg.get("collection", {}).get("history_enabled", False)):
            return
        if not science.HISTORY_EVENTS:
            return
        seen: set[str] = set()
        state = self.achievement_state
        if isinstance(state, dict):
            coll = state.get("collection")
            if isinstance(coll, dict) and isinstance(coll.get("events"), dict):
                seen = {str(k) for k in coll["events"]}
        unseen = [e for e in science.HISTORY_EVENTS if e.id not in seen]
        pool = unseen or list(science.HISTORY_EVENTS)
        self.current_event = self._science_rng.choice(pool)

    def _check_history_event(self) -> None:
        evt = self.current_event
        if evt is None or self.history_triggered or self._halted():
            return
        if (
            self.time < evt.min_time
            or self.score < evt.min_score
            or self.level < evt.min_level
        ):
            return
        hits = len(self.run_elements.intersection(evt.elements))
        if hits < int(evt.required_hits):
            return
        self.history_triggered = True
        state = self.achievement_state
        lit: set[int] = set()
        if isinstance(state, dict):
            coll = state.get("collection")
            if isinstance(coll, dict) and isinstance(coll.get("elements"), dict):
                for key in coll["elements"]:
                    try:
                        lit.add(int(key))
                    except (TypeError, ValueError):
                        continue
        noncore = [
            z for z in evt.elements if z not in science.CORE_SET and z not in lit
        ]
        core = [z for z in evt.elements if z in science.CORE_SET and z not in lit]
        reward: int | None = None
        if noncore:
            reward = int(self._science_rng.choice(noncore))
        elif core:
            reward = int(self._science_rng.choice(core))
        reward_new = False
        if reward is not None:
            if isinstance(state, dict):
                reward_new = achievements.record_element(state, reward)
                if not reward_new:
                    reward = None
            else:
                reward_new = True
            if reward is not None:
                self.run_elements.add(reward)
        new_event = True
        if isinstance(state, dict):
            new_event = achievements.record_event(state, evt.id)
        head = self.segments[0] if self.segments else None
        self.events.append(
            {
                "kind": "history_event",
                "event": evt.id,
                "year": evt.year,
                "reward": reward,
                "reward_new": bool(reward_new),
                "new": bool(new_event),
                "x": head.x if head is not None else 0,
                "y": head.y if head is not None else 0,
            }
        )

    def _occupied_cells(self) -> set[tuple[int, int]]:
        occupied = {(s.x, s.y) for s in self.segments}
        if self.rival is not None:
            occupied.update(self.rival.cells)
        occupied |= {(f.x, f.y) for f in self.foods}
        occupied |= {(s.x, s.y) for s in self.strongs}
        occupied |= {(h.x, h.y) for h in self.hazards}
        occupied |= {(d.x, d.y) for d in self.drops}
        occupied |= {(c.x, c.y) for c in self.crystals}
        occupied |= {(o.x, o.y) for o in self.obstacles}
        occupied |= {(p.x, p.y) for p in self.particles}
        occupied |= {(c.x, c.y) for c in self.element_chips}
        for wall in self.gate_walls:
            occupied.update(wall.gates)
            occupied.update(wall.ends)
        if self.node is not None:
            occupied.add((self.node.x, self.node.y))
        for opponent in self.opponents:
            occupied.update(opponent.cells)
        for pair in self.fh_pairs:
            occupied.add((int(round(pair.fx)), int(round(pair.fy))))
            occupied.add((int(round(pair.hx)), int(round(pair.hy))))
        return occupied

    def _free_cells(self) -> list[tuple[int, int]]:
        occupied = self._occupied_cells()
        return [
            (x, y)
            for y in range(self.rows)
            for x in range(self.cols)
            if (x, y) not in occupied
        ]

    def _weighted_choice(self, weights: dict[str, Any]) -> str | None:
        items = [
            (key, float(weight)) for key, weight in weights.items() if float(weight) > 0
        ]
        if not items:
            return None
        keys = [key for key, _ in items]
        values = [weight for _, weight in items]
        return self.rng.choices(keys, weights=values, k=1)[0]

    def _spawn_food(self) -> bool:
        free = self._free_cells()
        if not free:
            return False
        min_dist = int(self.cfg["spawn"]["min_food_distance"])
        head = self.segments[0]
        far = [c for c in free if abs(c[0] - head.x) + abs(c[1] - head.y) >= min_dist]
        weights = (
            self._online_food_weights()
            if self.online_role is not None
            else self.cfg["spawn"]["food_weights"]
        )
        type_id = self._weighted_choice(weights)
        if type_id is None or type_id not in self.cfg["groups"]:
            return False
        x, y = self.rng.choice(far or free)
        self.foods.append(FieldItem("food", type_id, x, y))
        return True

    def _spawn_strong(self) -> bool:
        free = self._free_cells()
        if not free:
            return False
        type_id = self._weighted_choice(self.cfg["spawn"]["strong_weights"])
        if type_id is None or type_id not in self.cfg["strongs"]:
            return False
        x, y = self.rng.choice(free)
        self.strongs.append(FieldItem("strong", type_id, x, y))
        return True

    def _spawn_node(self) -> bool:
        free = self._free_cells()
        if not free:
            return False
        x, y = self.rng.choice(free)
        self.node = NodeState(x, y)
        return True

    def _spawn_fh_pair(self) -> bool:
        fh_cfg = self.cfg["fh"]
        kinds = fh_cfg.get("kinds", {})
        kind = self._weighted_choice(fh_cfg.get("spawn_weights") or {"hf": 1}) or "hf"
        if kind not in kinds:
            kind = next(iter(kinds), "hf")
        min_d = float(fh_cfg["min_distance"])
        max_d = float(fh_cfg["max_distance"])
        forbidden = self._solid_block_cells()
        for _ in range(40):
            mx = self.rng.uniform(3.0, self.cols - 4.0)
            my = self.rng.uniform(3.0, self.rows - 4.0)
            angle = self.rng.uniform(0.0, math.tau)
            half = self.rng.uniform(min_d, max_d) / 2.0
            dx = math.cos(angle) * half
            dy = math.sin(angle) * half
            fx = _clamp(mx - dx, 0.5, self.cols - 1.5)
            fy = _clamp(my - dy, 0.5, self.rows - 1.5)
            hx = _clamp(mx + dx, 0.5, self.cols - 1.5)
            hy = _clamp(my + dy, 0.5, self.rows - 1.5)
            dist = math.hypot(hx - fx, hy - fy)
            if dist < min_d - 1e-9 or dist > max_d + 1e-9:
                continue
            if (int(round(fx)), int(round(fy))) in forbidden or (
                int(round(hx)),
                int(round(hy)),
            ) in forbidden:
                continue
            self.fh_pairs.append(FhPair(fx, fy, hx, hy, -1.0, kind))
            return True
        return False

    def _spawn_hazard(self) -> bool:
        hz_cfg = self.cfg["hazards"]
        kind = self._weighted_choice(hz_cfg.get("weights", {}))
        if kind is None or kind not in HAZARD_TYPES:
            return False
        free = self._free_cells()
        if not free:
            return False
        head = self.segments[0]
        far = [c for c in free if abs(c[0] - head.x) + abs(c[1] - head.y) >= 5] or free
        x, y = self.rng.choice(far)
        type_id = self.rng.choice(HAZARD_TYPES[kind])
        timer = -1.0
        if kind == "alkali":
            timer = float(hz_cfg["alkali"]["warning"])
        elif kind == "mg":
            timer = float(hz_cfg["mg"]["warning"])
        elif kind == "p4":
            timer = float(hz_cfg["p4"]["fuse"])
        elif kind == "na2o2":
            timer = float(hz_cfg["na2o2"]["warning"])
        elif kind == "he":
            timer = float(hz_cfg["he"]["warning"])
        elif kind == "dryice":
            timer = float(hz_cfg["dryice"]["life"])
        elif kind == "br2":
            timer = float(hz_cfg["br2"]["warning"])
        elif kind == "fuel":
            timer = float(hz_cfg["fuel"]["warning"])
        elif kind == "toxic":
            timer = float(hz_cfg["toxic"]["warning"])
        self.hazards.append(HazardItem(kind, type_id, x, y, timer))
        return True

    def _spawn_initial_objects(self) -> None:
        self._pick_history_event()
        self._spawn_gate_walls()
        self._spawn_initial_obstacles()
        for _ in range(self._scaled_count(self.cfg["spawn"]["food_target"])):
            if not self._spawn_food():
                break
        for _ in range(self._scaled_count(self.cfg["spawn"]["strong_target"])):
            if not self._spawn_strong():
                break
        for _ in range(int(self.cfg["fh"]["initial_pairs"])):
            self._spawn_fh_pair()
        self.fh_spawn_timer = float(self.cfg["fh"]["respawn_delay"])
        if int(self.cfg["node"]["initial"]) > 0:
            self._spawn_node()
        else:
            self.node_cooldown = float(self.cfg["node"]["cooldown"])
        for _ in range(int(self.cfg["opponent"]["count"])):
            if not self._spawn_opponent():
                break
        self.opponent_respawn_timer = 0.0
        for _ in range(int(self.cfg["hazards"].get("initial", 0))):
            if not self._spawn_hazard():
                break
        self.hazard_spawn_timer = float(self.cfg["hazards"].get("spawn_delay", 4.0))

    # ------------------------------------------------------------ 联机对战（online）

    def _online_food_weights(self) -> dict[str, Any]:
        """联机只保留能加分加长的普通基：剔除成长<=0 或带特殊效果的基团。"""
        groups = self.cfg["groups"]
        out: dict[str, Any] = {}
        for gid, weight in self.cfg["spawn"]["food_weights"].items():
            gdef = groups.get(gid)
            if not isinstance(gdef, dict):
                continue
            if int(gdef.get("grow", 1)) <= 0:
                continue
            if gdef.get("effect") not in (None, "", "inert"):
                continue
            out[gid] = weight
        return out

    def _init_online(self) -> None:
        """联机初始化：清掉单机专属对象，镜像摆好两条同长蛇、障碍、基团与接触危险品。"""
        self._episodes_enabled = False
        self.episode_kind = None
        self.history_triggered = True
        self.current_event = None
        self.gate_walls = []
        self.fh_pairs = []
        self.node = None
        self.opponents = []
        self.drops = []
        self.crystals = []
        self.particles = []
        self.element_chips = []
        self.pools = []
        self.impurities = []
        self.explosions = []
        self.clouds = []
        self.fires = []
        self.hazards = []
        self.obstacles = []
        self.pending_bursts = []
        head = self.segments[0]
        rx = self.cols - 1 - head.x
        # 对手蛇不要和我在同一水平线上头对头：两人开局都不操作时会在两三秒内
        # 撞在一起，玩家还没反应过来就进复活考核。放到镜像的另一行，留出反应时间。
        ry = self.rows - 1 - head.y
        if ry == head.y:
            ry = head.y + 4 if head.y + 4 < self.rows else max(0, head.y - 4)
        rival_segs = [Segment(rx + i, ry) for i in range(self.length)]
        self.rival = RivalSnake(segments=rival_segs, direction=DIR_LEFT)
        mcfg = self.cfg.get("medium", {})
        count = self._scaled_count(mcfg.get("obstacle_count", 12))
        # 联机蛇一进场就在走，障碍离蛇头至少 6 格，别一开局就撞
        min_dist = max(6, int(mcfg.get("obstacle_min_distance", 4)))
        spacing = max(1, int(mcfg.get("obstacle_spacing", 2)))
        for _ in range(count):
            self._spawn_online_obstacle(min_dist, spacing)
        for _ in range(self._scaled_count(self.cfg["spawn"]["food_target"])):
            if not self._spawn_food():
                break
        for _ in range(self._scaled_count(self.cfg["spawn"]["strong_target"])):
            if not self._spawn_strong():
                break
        hz_cfg = self.cfg["hazards"]
        for _ in range(max(0, int(hz_cfg.get("initial", 0)))):
            if not self._spawn_contact_hazard():
                break
        self.hazard_spawn_timer = float(hz_cfg.get("spawn_delay", 4.0))
        op_cfg = self.cfg.get("online", {})
        if self.online_role == "host":
            # 敌人蛇由房主模拟并同步；加入者端完全依赖快照
            for _ in range(max(0, int(op_cfg.get("opponent_count", 2)))):
                if not self._spawn_opponent():
                    break

    @staticmethod
    def _ahead_of(
        origin: tuple[int, int], direction: tuple[int, int], cell: tuple[int, int]
    ) -> bool:
        """cell 是否落在 origin 正前方 8 格、横向 ±2 的开局走廊里。"""
        dx, dy = direction
        rx = cell[0] - origin[0]
        ry = cell[1] - origin[1]
        span = 8
        if dx > 0:
            return 0 < rx <= span and abs(ry) <= 2
        if dx < 0:
            return -span <= rx < 0 and abs(ry) <= 2
        if dy > 0:
            return 0 < ry <= span and abs(rx) <= 2
        if dy < 0:
            return -span <= ry < 0 and abs(rx) <= 2
        return False

    def _spawn_online_obstacle(self, min_dist: int, spacing: int) -> bool:
        """联机障碍：与两条蛇的蛇头保持 min_dist，且不挡开局直行走廊。

        蛇一进对局就自动前进，障碍只按曼哈顿距离约束时会正好落在 4 格外，
        零点几秒后直接撞死，玩家连方向键都来不及按。
        """
        free = self._free_cells()
        head = self.segments[0]
        head_cell = (head.x, head.y)
        rival = self.rival
        rival_cell = (rival.head.x, rival.head.y) if rival is not None else None
        candidates: list[tuple[int, int]] = []
        for c in free:
            if abs(c[0] - head.x) + abs(c[1] - head.y) < min_dist:
                continue
            if rival_cell is not None and (
                abs(c[0] - rival_cell[0]) + abs(c[1] - rival_cell[1]) < min_dist
            ):
                continue
            if self._ahead_of(head_cell, self.direction, c):
                continue
            if rival is not None and self._ahead_of(
                rival_cell, rival.direction, c  # type: ignore[arg-type]
            ):
                continue
            if any(
                max(abs(c[0] - o.x), abs(c[1] - o.y)) < spacing for o in self.obstacles
            ):
                continue
            candidates.append(c)
        if not candidates:
            return False
        x, y = self.rng.choice(candidates)
        self.obstacles.append(Obstacle(x, y, self.rng.randrange(3)))
        return True

    def _spawn_contact_hazard(self) -> bool:
        """联机危险品：只刷接触型（Mn2O7 / CrO3 / 干冰），远离两条蛇的蛇头。"""
        free = self._free_cells()
        if not free:
            return False
        head = self.segments[0]
        rhead = self.rival.head if self.rival is not None else None
        far = []
        for c in free:
            if abs(c[0] - head.x) + abs(c[1] - head.y) < ONLINE_MIN_HAZARD_DIST:
                continue
            if rhead is not None and (
                abs(c[0] - rhead.x) + abs(c[1] - rhead.y) < ONLINE_MIN_HAZARD_DIST
            ):
                continue
            far.append(c)
        if not far:
            return False
        kind = self.rng.choice(ONLINE_CONTACT_HAZARDS)
        type_id = self.rng.choice(HAZARD_TYPES[kind])
        x, y = self.rng.choice(far)
        self.hazards.append(HazardItem(kind, type_id, x, y, -1.0))
        return True

    def _online_speed(self, eaten: int) -> float:
        """联机速度阶梯：双方各按已吃数量提速，规则同单机基础速度。

        双方共用同一对局时钟，因此时间提速对两边完全对等（不加 AI 蛇）。
        """
        gameplay = self.cfg["gameplay"]
        base = float(gameplay["base_speed"]) + (
            int(eaten) // int(gameplay["speed_step_every"])
        ) * float(gameplay["speed_step"])
        return min(base, float(gameplay["max_speed"])) * self._speed_ramp_mult()

    def queue_rival_direction(self, dx: int, dy: int) -> bool:
        """主机端缓存加入者的转向输入（规则同 queue_direction）。"""
        if self.rival is None:
            return False
        direction = (int(dx), int(dy))
        if direction not in DIRECTIONS:
            return False
        rival = self.rival
        if len(rival.pending_dirs) >= 2:
            return False
        last = rival.pending_dirs[-1] if rival.pending_dirs else rival.direction
        if direction == last or _is_opposite(direction, last):
            return False
        rival.pending_dirs.append(direction)
        return True

    @staticmethod
    def _online_take_dir(
        pending: deque[tuple[int, int]], current: tuple[int, int]
    ) -> tuple[int, int]:
        while pending:
            direction = pending.popleft()
            if direction != current and not _is_opposite(direction, current):
                return direction
        return current

    def _update_online(self, dt: float) -> None:
        """联机推进：只有房主端跑规则（加入者端由快照驱动，这里直接返回）。"""
        if self.online_role != "host":
            return
        rival = self.rival
        if rival is None:
            return
        if self.revive_quiz is not None:
            # 联机复活考核期间冻结双方推进，只扣答题倒计时
            self.quiz_timer = max(0.0, self.quiz_timer - dt)
            if self.quiz_timer <= 0.0:
                self.skip_quiz("timeout")
            return
        self.time += dt
        if self.start_grace_remaining > 0.0:
            # 开局准备：两条蛇先站定，玩家看清场地、手指放好再起跑
            self.start_grace_remaining = max(0.0, self.start_grace_remaining - dt)
            self.move_acc = 0.0
            rival.move_acc = 0.0
            return
        hz_cfg = self.cfg["hazards"]
        max_active = max(0, int(hz_cfg.get("max_active", 2)))
        interval = float(hz_cfg.get("spawn_interval", 7.0))
        if len(self.hazards) < max_active:
            self.hazard_spawn_timer -= dt
            if self.hazard_spawn_timer <= 0.0:
                if self._spawn_contact_hazard():
                    self.hazard_spawn_timer = interval
                else:
                    self.hazard_spawn_timer = 0.5
        else:
            self.hazard_spawn_timer = interval
        self._update_online_opponents(dt)
        self.move_acc += dt * self._online_speed(self.eaten_count)
        rival.move_acc += dt * self._online_speed(rival.eaten_count)
        guard = 0
        while guard < 64:
            guard += 1
            host_ready = self.move_acc >= 1.0
            rival_ready = rival.move_acc >= 1.0
            if not host_ready and not rival_ready:
                break
            crashed: dict[str, str] = {}
            if host_ready:
                self.move_acc -= 1.0
                reason = self._online_step_player()
                if reason is not None:
                    crashed["host"] = reason
            if rival_ready:
                rival.move_acc -= 1.0
                reason = self._online_step_rival()
                if reason is not None:
                    crashed["guest"] = reason
            if crashed:
                self._handle_online_crash(crashed)
                break

    def _update_online_opponents(self, dt: float) -> None:
        """联机敌人蛇：房主端按单机同一套 AI 推进，数量由 online 配置决定。"""
        cfg = self.cfg.get("online", {})
        target = max(0, int(cfg.get("opponent_count", 2)))
        if len(self.opponents) < target:
            self.opponent_respawn_timer -= dt
            if self.opponent_respawn_timer <= 0.0:
                delay = 0.8 if self._spawn_opponent() else 0.5
                self.opponent_respawn_timer = delay
        # 开局宽限：敌人蛇移动间隔只有 0.15 秒，比玩家快得多；一进场就扑上来
        # 会让玩家来不及做任何操作就被判定撞对手。宽限期内它们原地不动。
        grace = float(cfg.get("opponent_grace_seconds", 2.5))
        if self.time < grace:
            return
        interval = self.opponent_interval
        op_cfg = self.cfg["opponent"]
        grow_interval = max(1e-6, float(op_cfg.get("grow_interval", 7.0)))
        max_len = int(op_cfg.get("max_length", 14))
        for opponent in list(self.opponents):
            opponent.move_acc += dt
            guard = 0
            while opponent.move_acc >= interval and guard < 64:
                opponent.move_acc -= interval
                self._opponent_step(opponent)
                opponent.grow_acc += interval
                if opponent.grow_acc >= grow_interval and len(opponent.cells) < max_len:
                    opponent.grow_acc -= grow_interval
                    opponent.growing += 1
                guard += 1

    def _online_opponent_cells(self) -> set[tuple[int, int]]:
        """联机敌人蛇占据的所有格子（撞上按出局处理）。"""
        cells: set[tuple[int, int]] = set()
        for opponent in self.opponents:
            cells.update(opponent.cells)
        return cells

    def _online_step_player(self) -> str | None:
        """房主蛇走一格；撞墙/自撞/撞对方/障碍/危险品返回原因，正常返回 None。"""
        rival = self.rival
        if rival is None:
            return None
        self.direction = self._online_take_dir(self.pending_dirs, self.direction)
        head = self.segments[0]
        nx = head.x + self.direction[0]
        ny = head.y + self.direction[1]
        if nx < 0 or ny < 0 or nx >= self.cols or ny >= self.rows:
            return "wall"
        body = {(s.x, s.y) for s in self.segments[:-1]}
        if (nx, ny) in body:
            return "self"
        if (nx, ny) in set(rival.cells):
            return "rival"
        if (nx, ny) in self._online_opponent_cells():
            return "opponent"
        if self._obstacle_at(nx, ny) is not None:
            return "obstacle"
        hazard = self._pop_contact_hazard(nx, ny)
        if hazard is not None:
            self.events.append(
                {
                    "kind": "online_hazard",
                    "who": "host",
                    "hazard": hazard.kind,
                    "type": hazard.type_id,
                    "x": nx,
                    "y": ny,
                }
            )
            return "hazard"
        tail = self.segments.pop()
        self.segments.insert(0, Segment(nx, ny))
        food = self._pop_item_at(self.foods, nx, ny)
        if food is not None:
            self._online_eat_food("host", food, nx, ny, tail)
        else:
            strong = self._pop_item_at(self.strongs, nx, ny)
            if strong is not None:
                self._online_eat_strong("host", strong, nx, ny, tail)
        return None

    def _online_step_rival(self) -> str | None:
        """加入者蛇走一格（房主端模拟）；出局返回原因，正常返回 None。"""
        rival = self.rival
        if rival is None:
            return None
        rival.direction = self._online_take_dir(rival.pending_dirs, rival.direction)
        head = rival.segments[0]
        nx = head.x + rival.direction[0]
        ny = head.y + rival.direction[1]
        if nx < 0 or ny < 0 or nx >= self.cols or ny >= self.rows:
            return "wall"
        own = {(s.x, s.y) for s in rival.segments[:-1]}
        if (nx, ny) in own:
            return "self"
        if (nx, ny) in {(s.x, s.y) for s in self.segments}:
            return "rival"
        if (nx, ny) in self._online_opponent_cells():
            return "opponent"
        if self._obstacle_at(nx, ny) is not None:
            return "obstacle"
        hazard = self._pop_contact_hazard(nx, ny)
        if hazard is not None:
            self.events.append(
                {
                    "kind": "online_hazard",
                    "who": "guest",
                    "hazard": hazard.kind,
                    "type": hazard.type_id,
                    "x": nx,
                    "y": ny,
                }
            )
            return "hazard"
        tail = rival.segments.pop()
        rival.segments.insert(0, Segment(nx, ny))
        food = self._pop_item_at(self.foods, nx, ny)
        if food is not None:
            self._online_eat_food("guest", food, nx, ny, tail)
        else:
            strong = self._pop_item_at(self.strongs, nx, ny)
            if strong is not None:
                self._online_eat_strong("guest", strong, nx, ny, tail)
        return None

    def _online_eat_food(
        self, who: str, food: FieldItem, nx: int, ny: int, tail: Segment
    ) -> None:
        gdef = self.cfg["groups"].get(food.type_id, {})
        score = int(gdef.get("score", 1))
        grow = max(1, int(gdef.get("grow", 1)))
        tag = food.type_id if gdef.get("attach") in ("main", "side") else None
        target = self.segments
        if who == "guest":
            if self.rival is None:
                return
            target = self.rival.segments
        for index in range(grow):
            target.append(Segment(tail.x, tail.y, tag if index == 0 else None, None))
        if who == "host":
            self.score += score
            self.eaten_count += 1
        elif self.rival is not None:
            self.rival.score += score
            self.rival.eaten_count += 1
        self.stats["food_eaten"] = int(self.stats.get("food_eaten", 0)) + 1
        self.events.append(
            {
                "kind": "online_eat",
                "who": who,
                "group": food.type_id,
                "x": nx,
                "y": ny,
                "score": score,
                "grow": grow,
            }
        )
        self._spawn_food()

    def _online_eat_strong(
        self, who: str, strong: FieldItem, nx: int, ny: int, tail: Segment
    ) -> None:
        sdef = self.cfg["strongs"].get(strong.type_id, {})
        tier = max(1, int(sdef.get("tier", 1)))
        gain = 2 * tier + 1
        grow = tier
        target = self.segments
        if who == "guest":
            if self.rival is None:
                return
            target = self.rival.segments
        for _ in range(grow):
            target.append(Segment(tail.x, tail.y))
        if who == "host":
            self.score += gain
            self.eaten_count += 1
        elif self.rival is not None:
            self.rival.score += gain
            self.rival.eaten_count += 1
        self.stats["strong_eaten"] = int(self.stats.get("strong_eaten", 0)) + 1
        self.events.append(
            {
                "kind": "online_strong",
                "who": who,
                "type": strong.type_id,
                "x": nx,
                "y": ny,
                "score": gain,
                "grow": grow,
            }
        )
        self._spawn_strong()

    def _resolve_online_crash(self, crashed: dict[str, str]) -> None:
        """结算出局：一方出局另一方胜；同拍同时出局按分数判胜，同分平局。"""
        if self.state != "running" or self.online_role != "host":
            return
        rival = self.rival
        self.online_dead = set(crashed)
        if "host" in crashed and "guest" in crashed:
            host_score = int(self.score)
            guest_score = int(rival.score) if rival is not None else 0
            if host_score > guest_score:
                winner, reason = "host", crashed["guest"]
            elif guest_score > host_score:
                winner, reason = "guest", crashed["host"]
            else:
                winner, reason = "draw", "draw"
        elif "host" in crashed:
            winner, reason = "guest", crashed["host"]
        else:
            winner, reason = "host", crashed["guest"]
        self.online_winner = winner
        self.online_reason = reason
        self.state = "game_over"
        self.won = winner == "host"
        self.game_over_reason = reason
        if rival is not None:
            rival.alive = "guest" not in self.online_dead
        self.events.append({"kind": "online_over", "winner": winner, "reason": reason})

    # ------------------------------------------------------ 联机复活考核（R1）

    def _online_revive_limit(self) -> int:
        quiz_cfg = self.cfg.get("quiz", {})
        if not bool(quiz_cfg.get("revive_enabled", False)):
            return 0
        return max(0, int(quiz_cfg.get("revive_max_per_run", 1)))

    def _online_can_revive(self, who: str) -> bool:
        limit = self._online_revive_limit()
        if limit <= 0:
            return False
        if who == "host":
            return self.revive_used < limit
        rival = self.rival
        return rival is not None and int(rival.revive_used) < limit

    def _handle_online_crash(self, crashed: dict[str, str]) -> None:
        """联机出局处理：还有复活机会的玩家先进入答题复活，其余直接判出局。

        撞墙/自撞/撞对方蛇身/障碍/危险品/敌人蛇全部走同一套判定，联机不再有任何
        「直接判负」的截断式出局；答题失败（或已用完机会）才真正出局。
        """
        if self.state != "running" or self.online_role != "host" or not crashed:
            return
        self.online_crash_pending = dict(crashed)
        queue = [
            who
            for who in ("host", "guest")
            if who in crashed and self._online_can_revive(who)
        ]
        self.online_dead_now = {
            who: reason for who, reason in crashed.items() if who not in queue
        }
        if not queue:
            self._online_settle_crash()
            return
        who = queue.pop(0)
        self.online_revive_queue = queue
        self._begin_online_revive(who, crashed[who])

    def _begin_online_revive(self, who: str, reason: str) -> None:
        quiz_cfg = self.cfg.get("quiz", {})
        if not self._quiz_bank:
            self._quiz_bank = quiz.build_bank(self.cfg, self._science_rng)
        total = max(1, int(quiz_cfg.get("revive_total", 3)))
        needed = min(total, max(1, int(quiz_cfg.get("revive_needed", 2))))
        seconds = max(1.0, float(quiz_cfg.get("revive_time_seconds", 12.0)))
        questions = quiz.pick_many(
            self._quiz_bank, self._quiz_used, self._science_rng, total
        )
        if not questions:
            self.online_dead_now[who] = reason
            self.online_revive_queue = []
            self._online_settle_crash()
            return
        if who == "host":
            self.revive_used += 1
        elif self.rival is not None:
            self.rival.revive_used += 1
        self.revive_quiz = {
            "questions": questions,
            "index": 0,
            "correct": 0,
            "wrong": 0,
            "needed": needed,
            "total": len(questions),
            "time_seconds": seconds,
            "reason": reason,
            "who": who,
            "online": True,
        }
        self.quiz_time_limit = seconds
        self.quiz_timer = seconds
        head = self._online_head(who)
        self.events.append(
            {
                "kind": "revive_prompt",
                "who": who,
                "reason": reason,
                "total": len(questions),
                "needed": needed,
                "seconds": seconds,
                "x": head[0] if head is not None else 0,
                "y": head[1] if head is not None else 0,
            }
        )

    def _continue_online_revive(self, origin: str) -> None:
        """一次复活成功后：继续处理同拍出局的另一方，或结束本轮判定。"""
        if self.online_revive_queue:
            nxt = self.online_revive_queue.pop(0)
            reason = self.online_crash_pending.get(nxt, origin)
            self._begin_online_revive(nxt, reason)
            return
        self._online_settle_crash()

    def _online_settle_crash(self) -> None:
        """本轮复活结算：仍有玩家确认出局则按原有联机规则判定胜负。"""
        dead = dict(self.online_dead_now)
        self.online_dead_now = {}
        self.online_revive_queue = []
        self.online_crash_pending = {}
        if not dead:
            return
        self._resolve_online_crash(dead)

    def _restore_online_revive(self, who: str) -> None:
        """联机复活：把该玩家的蛇放回安全格，恢复保底长度并留出保护时间。"""
        quiz_cfg = self.cfg.get("quiz", {})
        min_length = max(1, int(quiz_cfg.get("revive_min_length", 6)))
        target = max(min_length, int(getattr(self, "_initial_length", min_length)))
        target = min(target, max(1, self.cols - 2))
        blocked = self._revive_blocked_cells()
        if self.rival is not None:
            blocked.update(self.rival.cells)
        blocked.update((s.x, s.y) for s in self.segments)
        candidates: list[tuple[int, int]] = []
        for y in range(self.rows):
            for x0 in range(target - 1, self.cols):
                cells = [(x0 - i, y) for i in range(target)]
                if any(c in blocked for c in cells):
                    continue
                candidates.append((x0, y))
        if not candidates:
            return
        x0, y0 = self._science_rng.choice(candidates)
        segments = [Segment(x0 - i, y0) for i in range(target)]
        if who == "host":
            self.segments = segments
            self.direction = DIR_RIGHT
            self.pending_dirs.clear()
            self.move_acc = 0.0
            self.forced_straight = 0
        elif self.rival is not None:
            self.rival.segments = segments
            self.rival.direction = DIR_RIGHT
            self.rival.pending_dirs.clear()
            self.rival.move_acc = 0.0
        self.revive_grace_timer = max(
            0.0, float(quiz_cfg.get("revive_grace_seconds", 3.0))
        )

    def online_forfeit(self) -> None:
        """房主主动认输：判加入者胜（原因 forfeit）。"""
        if self.online_role != "host" or self.state != "running":
            return
        self._resolve_online_crash({"host": "forfeit"})

    def online_forfeit_guest(self) -> None:
        """加入者认输或掉线（仅房主端有效）：判房主胜。"""
        if self.online_role != "host" or self.state != "running":
            return
        self._resolve_online_crash({"guest": "forfeit"})

    def snapshot(self) -> dict[str, Any]:
        """房主端生成广播快照：蛇身、食物、强化基、危险品、障碍、分数与状态。"""
        rival = self.rival
        host_view = {
            "segs": [[s.x, s.y, s.group] for s in self.segments],
            "dir": [self.direction[0], self.direction[1]],
            "score": int(self.score),
            "eaten": int(self.eaten_count),
            "alive": "host" not in self.online_dead,
        }
        if rival is not None:
            guest_view = {
                "segs": [[s.x, s.y, s.group] for s in rival.segments],
                "dir": [rival.direction[0], rival.direction[1]],
                "score": int(rival.score),
                "eaten": int(rival.eaten_count),
                "alive": bool(rival.alive),
            }
        else:
            guest_view = {
                "segs": [],
                "dir": [1, 0],
                "score": 0,
                "eaten": 0,
                "alive": False,
            }
        return {
            "time": round(float(self.time), 3),
            "state": self.state,
            "winner": self.online_winner,
            "reason": self.online_reason,
            "host": host_view,
            "guest": guest_view,
            "foods": [[f.type_id, f.x, f.y] for f in self.foods],
            "strongs": [[s.type_id, s.x, s.y] for s in self.strongs],
            "hazards": [[h.kind, h.type_id, h.x, h.y] for h in self.hazards],
            "obstacles": [[o.x, o.y, o.variant] for o in self.obstacles],
            "opponents": [
                [[[c[0], c[1]] for c in op.cells], list(op.ions)]
                for op in self.opponents
            ],
            "env": self.environment,
            "quiz": self._online_quiz_payload(),
        }

    @staticmethod
    def _online_opponents_from_snapshot(raw: Any) -> list[OpponentSnake]:
        """从快照重建敌人蛇：[[[x,y]…], [ion…]] 形式，方向由头两节推出。"""
        result: list[OpponentSnake] = []
        for item in raw if isinstance(raw, list) else []:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            cells_raw = item[0]
            cells: list[tuple[int, int]] = []
            for c in cells_raw if isinstance(cells_raw, (list, tuple)) else []:
                if isinstance(c, (list, tuple)) and len(c) >= 2:
                    cells.append((int(c[0]), int(c[1])))
            if not cells:
                continue
            ions_raw = item[1]
            ions = (
                [str(i) for i in ions_raw]
                if isinstance(ions_raw, (list, tuple))
                else []
            )
            if len(ions) != len(cells):
                ions = [OPPONENT_ION_ORDER[0]] * len(cells)
            if len(cells) >= 2:
                dx = cells[0][0] - cells[1][0]
                dy = cells[0][1] - cells[1][1]
                direction = (dx, dy) if (dx, dy) in DIRECTIONS else DIR_RIGHT
            else:
                direction = DIR_RIGHT
            result.append(OpponentSnake(cells=cells, ions=ions, direction=direction))
        return result

    def _online_quiz_payload(self) -> dict[str, Any] | None:
        """把联机复活考核状态打包进快照，供加入者渲染同一套答题弹窗。"""
        rq = self.revive_quiz
        if not isinstance(rq, dict) or not bool(rq.get("online")):
            return None
        packed: list[list[Any]] = []
        for q in rq.get("questions") or []:
            packed.append(
                [
                    q.id,
                    bool(q.is_equation),
                    q.text,
                    list(q.options),
                    int(q.answer),
                ]
            )
        return {
            "who": rq.get("who"),
            "index": int(rq.get("index", 0)),
            "correct": int(rq.get("correct", 0)),
            "wrong": int(rq.get("wrong", 0)),
            "needed": int(rq.get("needed", 2)),
            "total": int(rq.get("total", len(packed))),
            "time_seconds": float(rq.get("time_seconds", 12.0)),
            "reason": rq.get("reason"),
            "timer": round(float(self.quiz_timer), 3),
            "questions": packed,
        }

    def _apply_online_quiz(self, raw: Any) -> None:
        """加入者端用快照里的题目重建本地的复活考核状态。"""
        if self.online_role != "guest":
            return
        if not isinstance(raw, dict):
            self.revive_quiz = None
            return
        questions: list[quiz.Question] = []
        for item in raw.get("questions") or []:
            if not isinstance(item, (list, tuple)) or len(item) < 5:
                continue
            options = item[3]
            if not isinstance(options, (list, tuple)) or len(options) < 3:
                continue
            questions.append(
                quiz.Question(
                    id=str(item[0]),
                    is_equation=bool(item[1]),
                    text=str(item[2]),
                    options=(str(options[0]), str(options[1]), str(options[2])),
                    answer=int(item[4]),
                )
            )
        if not questions:
            self.revive_quiz = None
            return
        self.revive_quiz = {
            "questions": questions,
            "index": int(raw.get("index", 0)),
            "correct": int(raw.get("correct", 0)),
            "wrong": int(raw.get("wrong", 0)),
            "needed": int(raw.get("needed", 2)),
            "total": int(raw.get("total", len(questions))),
            "time_seconds": float(raw.get("time_seconds", 12.0)),
            "reason": raw.get("reason"),
            "who": raw.get("who"),
            "online": True,
        }
        self.quiz_timer = max(0.0, float(raw.get("timer", 0.0)))
        self.quiz_time_limit = max(1.0, float(raw.get("time_seconds", 12.0)))

    def apply_snapshot(self, data: dict[str, Any]) -> None:
        """加入者端应用房主快照：快照里的 guest 当本机蛇、host 当对手蛇（视角交换）。"""
        if self.online_role != "guest" or not isinstance(data, dict):
            return
        me = data.get("guest")
        other = data.get("host")
        if not isinstance(me, dict) or not isinstance(other, dict):
            return

        def _segs(raw: Any) -> list[Segment]:
            out: list[Segment] = []
            for item in raw or []:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    group = item[2] if len(item) > 2 else None
                    out.append(Segment(int(item[0]), int(item[1]), group, None))
            return out

        def _dir(raw: Any, fallback: tuple[int, int]) -> tuple[int, int]:
            if isinstance(raw, (list, tuple)) and len(raw) >= 2:
                cand = (int(raw[0]), int(raw[1]))
                if cand in DIRECTIONS:
                    return cand
            return fallback

        self.time = float(data.get("time", self.time))
        my_segs = _segs(me.get("segs"))
        if my_segs:
            self.segments = my_segs
        self.direction = _dir(me.get("dir"), self.direction)
        self.score = int(me.get("score", 0))
        self.eaten_count = int(me.get("eaten", 0))
        self.pending_dirs.clear()
        self.move_acc = 0.0
        other_segs = _segs(other.get("segs"))
        if other_segs:
            self.rival = RivalSnake(
                segments=other_segs,
                direction=_dir(other.get("dir"), DIR_LEFT),
                score=int(other.get("score", 0)),
                eaten_count=int(other.get("eaten", 0)),
                alive=bool(other.get("alive", True)),
            )
        elif self.rival is not None:
            self.rival.score = int(other.get("score", 0))
            self.rival.eaten_count = int(other.get("eaten", 0))
            self.rival.alive = bool(other.get("alive", True))
        self.foods = [
            FieldItem("food", str(f[0]), int(f[1]), int(f[2]))
            for f in data.get("foods") or []
            if isinstance(f, (list, tuple)) and len(f) >= 3
        ]
        self.strongs = [
            FieldItem("strong", str(s[0]), int(s[1]), int(s[2]))
            for s in data.get("strongs") or []
            if isinstance(s, (list, tuple)) and len(s) >= 3
        ]
        self.hazards = [
            HazardItem(str(h[0]), str(h[1]), int(h[2]), int(h[3]), -1.0)
            for h in data.get("hazards") or []
            if isinstance(h, (list, tuple)) and len(h) >= 4
        ]
        self.obstacles = [
            Obstacle(int(o[0]), int(o[1]), int(o[2]) if len(o) > 2 else 0)
            for o in data.get("obstacles") or []
            if isinstance(o, (list, tuple)) and len(o) >= 2
        ]
        self.opponents = self._online_opponents_from_snapshot(
            data.get("opponents") or []
        )
        env = data.get("env")
        if isinstance(env, str):
            self.environment = get_environment(env).id
        self._apply_online_quiz(data.get("quiz"))
        dead: set[str] = set()
        if not bool(me.get("alive", True)):
            dead.add("guest")
        if not bool(other.get("alive", True)):
            dead.add("host")
        self.online_dead = dead
        self.online_winner = data.get("winner")
        self.online_reason = data.get("reason")
        if data.get("state") == "game_over" and self.state == "running":
            self.state = "game_over"
            self.game_over_reason = self.online_reason
            self.won = self.online_winner == "guest"
            self.events.append(
                {
                    "kind": "online_over",
                    "winner": self.online_winner,
                    "reason": self.online_reason,
                }
            )
