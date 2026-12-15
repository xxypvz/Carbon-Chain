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
"""

from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass
from typing import Any

from ..chemistry import OPPONENT_ION_ORDER, OPPONENT_IONS
from ..config_store import (
    DIFFICULTIES,
    DIFFICULTY_CHOICES,
    custom_overrides,
    deep_merge,
    sanitize_custom,
)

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
MAX_IMPURITIES = 12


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
    """

    cells: list[tuple[int, int]]
    ions: list[str]
    direction: tuple[int, int]
    move_acc: float = 0.0
    grow_acc: float = 0.0
    growing: int = 0
    turn_straight: int = 0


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


class GameModel:
    """一局游戏的全部规则与状态。

    典型用法：
        model = GameModel(settings, mode="goal")
        model.queue_direction(*DIR_UP)
        model.update(dt)            # 每帧调用
        events = model.pop_events() # 取事件给界面层
    """

    MODES = ("goal", "endless")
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
        elif isinstance(preset, dict) and preset:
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
        self.mode = mode if mode in self.MODES else "goal"
        display = settings["display"]
        self.cols = int(display["cols"])
        self.rows = int(display["rows"])
        gameplay = settings["gameplay"]
        lo = int(gameplay["min_initial_length"])
        hi = int(gameplay["max_initial_length"])
        length = int(
            initial_length if initial_length is not None else gameplay["initial_length"]
        )
        length = int(_clamp(length, lo, hi))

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

        self.forced_straight = 0
        self.tension = 0

        self.state = "running"  # running | win_pending（仅达标模式）| game_over
        self.won = False
        self.game_over_reason: str | None = None
        self.time = 0.0
        self.events: list[dict[str, Any]] = []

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
        if self.pressure >= float(self.cfg["pressure"]["slow_threshold"]):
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
        return base * mult

    @property
    def consume_remaining(self) -> float:
        return max(0.0, self.consuming_timer)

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

    # ------------------------------------------------------------------ 主循环

    def update(self, dt: float) -> None:
        """推进一帧逻辑，dt 为秒。仅在 running 状态下模拟。"""
        if self.state != "running" or dt <= 0:
            return
        self.time += dt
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
        if self.state != "running":
            return
        self._update_hazards(dt)
        if self.state != "running":
            return
        self._update_phase(dt)
        if self.state != "running":
            return
        self._update_drops(dt)
        if self.state != "running":
            return
        self._update_fuse(dt)
        if self.state != "running":
            return
        self._update_status(dt)
        if self.state != "running":
            return
        self._update_toxicity(dt)
        if self.state != "running":
            return
        self._update_impurities(dt)
        self._update_temperature(dt)
        if self.state != "running":
            return
        self._update_timers(dt)
        if self.state != "running":
            return
        self._update_fh(dt)
        if self.state != "running":
            return
        self._update_opponents(dt)
        if self.state != "running":
            return
        self.move_acc += dt * self.current_speed
        guard = 0
        while self.move_acc >= 1.0 and self.state == "running" and guard < 64:
            self.move_acc -= 1.0
            self.step()
            guard += 1

    def step(self) -> None:
        """执行单步移动（update 按节拍调用；单元测试也可直接调用）。"""
        if self.state != "running":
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
            token = food.type_id
            if self.state != "running":
                return
        drop = self._pop_drop_at(nx, ny)
        if drop is not None:
            drop_grow = self._on_eat_drop(drop, nx, ny)
            grow += drop_grow
            if drop_grow > 0:
                ion = drop.ion
            token = drop.ion
            if self.state != "running":
                return
        crystal = self._pop_crystal_at(nx, ny)
        if crystal is not None:
            grow += self._on_eat_crystal(crystal, nx, ny)
            if self.state != "running":
                return
        if grow > 0:
            self.segments.append(Segment(tail.x, tail.y, tag, ion))
        if token is not None and self.state == "running":
            self._try_combo(token, nx, ny, grew=grow > 0, prev_tail=prev_tail_token)
            if self.state != "running":
                return

        strong = self._pop_item_at(self.strongs, nx, ny)
        if strong is not None:
            tier = int(self.cfg["strongs"][strong.type_id]["tier"])
            self._apply_tier(tier)
            if self.state != "running":
                return

        contact = self._pop_contact_hazard(nx, ny)
        if contact is not None:
            self._trigger_contact_hazard(contact)
            if self.state != "running":
                return

        if self.node is not None and (self.node.x, self.node.y) == (nx, ny):
            self._trigger_node()

        self._check_opponent_collision()
        if self.state != "running":
            return

        self._check_win()

    def _on_eat(self, type_id: str, x: int, y: int) -> None:
        group_def = self.cfg["groups"][type_id]
        mult = 1
        if self.catalyst_timer > 0:
            mult = int(self.cfg["catalyst"]["score_multiplier"])
        gain = int(group_def.get("score", 1)) * mult
        self.score += gain
        self.eaten_count += 1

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

        target = int(self.cfg["spawn"]["food_target"])
        while len(self.foods) < target:
            if not self._spawn_food():
                break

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
        gain = max(1, int(drop.score)) * mult
        self.score += gain
        self.eaten_count += 1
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
        gain = int(phase["crystal_score"]) * mult
        self.score += gain
        self.eaten_count += 1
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
        window = float(self.cfg["reactions"]["window"])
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
        window = float(reactions["window"])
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
        self.score += gain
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
        if rcfg.get("flammable"):
            self.flammable_timer = max(self.flammable_timer, float(rcfg["flammable"]))
        if rcfg.get("toxicity"):
            self._change_toxicity(float(rcfg["toxicity"]))
        self.events.append(
            {"kind": "combo", "id": rid, "x": x, "y": y, "score": gain, "via": via}
        )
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

    def _change_toxicity(self, delta: float) -> None:
        cfg = self.cfg["toxicity"]
        before = self.toxicity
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
        if self.toxicity >= float(cfg["max"]) - 1e-9 and self.state == "running":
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
        if self.state != "running":
            return
        if self.toxicity >= float(cfg["severe_threshold"]) - 1e-9:
            self.poison_tick += dt
            interval = max(1e-6, float(cfg["severe_interval"]))
            while self.poison_tick >= interval and self.state == "running":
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

    def _disarm_fuse(self, reason: str) -> None:
        if self.fuse_kind is None:
            return
        self.fuse_kind = None
        self.fuse_timer = 0.0
        self.fuse_total = 0.0
        head = self.segments[0]
        self.events.append(
            {"kind": "fuse_disarm", "reason": reason, "x": head.x, "y": head.y}
        )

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
            self.temp + float(cfg.get("temp", 0.0)),
            float(temp_cfg["min"]),
            float(temp_cfg["max"]),
        )
        for opponent in list(self.opponents):
            if any(self._in_blast(ox, oy, cx, cy, radius) for ox, oy in opponent.cells):
                self._shatter_opponent(opponent, skip=None)
        self._apply_tier(1)
        if self.state != "running":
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
        score = int(self.cfg["delayed"].get("chain_score", 2))
        self.score += score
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
            if self.state != "running":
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
            and self.state == "running"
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
        if len(self.segments) <= int(self.cfg["gameplay"]["lose_length"]):
            self._game_over("length")
            return True
        return False

    def _game_over(self, reason: str) -> None:
        if self.state == "game_over":
            return
        self.state = "game_over"
        self.game_over_reason = reason
        self.events.append({"kind": "game_over", "reason": reason})

    def _apply_tier(
        self,
        tier: int,
        lo_frac: float | None = None,
        hi_frac: float | None = None,
    ) -> None:
        """应用分级截断：一级随机切尾（默认 30%~50%）；二级切 50% 并进入消耗状态。"""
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
            removed = self._remove_tail(cut)
            self.events.append({"kind": "truncate", "tier": 1, "removed": removed})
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
        if self.pressure >= float(pressure_cfg["max"]) - 1e-9:
            self.pressure_drain_acc += dt * float(pressure_cfg["drain_per_sec"])
            while self.pressure_drain_acc >= 1.0 and self.state == "running":
                self.pressure_drain_acc -= 1.0
                self._remove_tail(1)
                self.events.append({"kind": "pressure_drain"})
                if self._check_length_lost():
                    return

    def _update_timers(self, dt: float) -> None:
        if self.catalyst_timer > 0:
            self.catalyst_timer = max(0.0, self.catalyst_timer - dt)
        if self.hit_cooldown > 0:
            self.hit_cooldown = max(0.0, self.hit_cooldown - dt)
        if self.protect_timer > 0:
            self.protect_timer = max(0.0, self.protect_timer - dt)

        if self.consuming_timer > 0:
            self.consuming_timer -= dt
            self.consume_tick += dt
            interval = float(self.cfg["gameplay"]["consume_interval"])
            while self.consume_tick >= interval and self.state == "running":
                self.consume_tick -= interval
                self._remove_tail(
                    int(self.cfg["gameplay"]["consume_segments_per_tick"])
                )
                self.events.append({"kind": "consume_tick"})
                if self._check_length_lost():
                    break
            if self.consuming_timer <= 0 and self.state == "running":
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
        self.pressure_drain_acc = 0.0
        self.protect_timer = float(node_cfg["protect_time"])
        self.events.append({"kind": "node"})
        self.node = None
        self.node_cooldown = float(node_cfg["cooldown"])
        # 节点同时解毒清零、拆除随身引信、熄灭燃烧（降温本身也会促成过饱和析晶）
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
                    if self.state != "running":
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
        if stopped or self.state != "running":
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
        if chained:
            self._add_chain_score(cx, cy)
        if temp_delta and any(
            self._in_blast(s.x, s.y, cx, cy, radius) for s in self.segments
        ):
            temp_cfg = self.cfg["temperature"]
            self.temp = _clamp(
                self.temp + temp_delta, float(temp_cfg["min"]), float(temp_cfg["max"])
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
            if self.state != "running":
                return
        if self.state == "running":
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
        if in_fire and self.state == "running":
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
            while self.fire_tick_acc >= interval and self.state == "running":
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
                if self.consuming_timer <= 0.0 and self.state == "running":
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
                if self.state != "running":
                    return

        # 危险品补货
        if self.state != "running":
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
            if self.state != "running":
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
                    self.temp + float(cfg.get("temp", 8.0)),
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
            if self.state != "running":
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
        if self.state != "running":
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
        if self.state != "running":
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
        if self._head_in_pool() and self.state == "running":
            self.pool_tick += dt
            interval = max(1e-6, float(br2_cfg.get("corrode_interval", 0.5)))
            while self.pool_tick >= interval and self.state == "running":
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
                if self.state != "running":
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
                    if self.state != "running":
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
        if self.state != "running":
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
            if self.state == "running":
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
            if self.state == "running":
                self.consuming_timer = float(cfg.get("consume", 5.0))
                self.consume_tick = 0.0
                self.events.append({"kind": "consume_start", "source": "mn2o7"})
                self._trigger_chain(float(hazard.x), float(hazard.y), radius)
        elif hazard.kind == "cro3":
            cfg = hz_cfg["cro3"]
            self._apply_tier(int(cfg.get("tier", 2)))
            if self.state == "running":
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
        interval = max(1e-6, float(op_cfg["move_interval"]))
        grow_interval = max(1e-6, float(op_cfg.get("grow_interval", 7.0)))
        max_len = int(op_cfg.get("max_length", 14))
        for opponent in list(self.opponents):
            if self.state != "running":
                return
            opponent.move_acc += dt
            guard = 0
            while (
                opponent.move_acc >= interval and self.state == "running" and guard < 64
            ):
                opponent.move_acc -= interval
                self._opponent_step(opponent)
                opponent.grow_acc += interval
                if opponent.grow_acc >= grow_interval and len(opponent.cells) < max_len:
                    opponent.grow_acc -= grow_interval
                    opponent.growing += 1
                guard += 1

    def _make_ions(self, length: int) -> list[str]:
        """按离子循环顺序生成长度为 length 的离子序列，保证非头部至少一个强离子。"""
        order = OPPONENT_ION_ORDER
        offset = self.rng.randrange(len(order))
        ions = [order[(offset + i) % len(order)] for i in range(length)]
        if length >= 2 and not any(
            OPPONENT_IONS.get(ions[i], {}).get("strong") for i in range(1, length)
        ):
            ions[min(2, length - 1)] = "MnO4"
        return ions

    def _new_ion(self) -> str:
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
        far = [c for c in free if abs(c[0] - head.x) + abs(c[1] - head.y) >= min_dist]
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
                    OpponentSnake(cells=cells, ions=ions, direction=direction)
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
        opponent.cells.insert(0, (head[0] + chosen[0], head[1] + chosen[1]))
        if opponent.growing > 0:
            opponent.growing -= 1
            opponent.cells.append(old_tail)
            opponent.ions.append(self._new_ion())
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
            # 标准级：避开一步内明显危险，仍有小概率失误
            if self.rng.random() < 0.15:
                return self._legacy_opponent_choice(direction, candidates, straight_ok)
            margin, horizon = 0.0, 0.0
        else:
            margin, horizon = 0.6, 1.5
        zones = self._opponent_danger_zones(margin, horizon)
        player_head = self.segments[0]
        eyes = (
            player_head.x + self.direction[0],
            player_head.y + self.direction[1],
        )

        def score(d: tuple[int, int]) -> float:
            nx, ny = head[0] + d[0], head[1] + d[1]
            value = 10.0 * self._cell_danger(nx, ny, zones)
            if level >= 2:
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
            return value

        scored = [(score(d), d) for d in candidates]
        best_score = min(s for s, _ in scored)
        best = [d for s, d in scored if s <= best_score + 1e-9]
        if direction in best and self.rng.random() < 0.65:
            return direction
        return self.rng.choice(best)

    def _check_opponent_collision(self) -> None:
        """蛇头撞上对手蛇：命中强离子前的“弱键”则剪断并夺取尾段；
        否则玩家受一级截断，对手蛇解体为可吃离子掉落（强离子掉落带引信的易爆物）。"""
        if self.state != "running" or self.hit_cooldown > 0.0:
            return
        head = (self.segments[0].x, self.segments[0].y)
        for opponent in list(self.opponents):
            if head not in opponent.cells:
                continue
            idx = opponent.cells.index(head)
            ion = opponent.ions[idx] if idx < len(opponent.ions) else ""
            if idx >= 1 and OPPONENT_IONS.get(ion, {}).get("strong"):
                self._cleave_opponent(opponent, idx)
                return
            self.hit_cooldown = float(self.cfg["opponent"]["hit_cooldown"])
            self.events.append({"kind": "opponent_hit", "x": head[0], "y": head[1]})
            self._apply_tier(1)
            self._shatter_opponent(opponent, skip=head)
            return

    def _drop_position(self, x: int, y: int) -> tuple[int, int] | None:
        """为掉落离子寻找落点：优先原地，被占用时就近移到空格。"""
        occupied = {(f.x, f.y) for f in self.foods}
        occupied |= {(s.x, s.y) for s in self.strongs}
        occupied |= {(h.x, h.y) for h in self.hazards}
        occupied |= {(d.x, d.y) for d in self.drops}
        occupied |= {(c.x, c.y) for c in self.crystals}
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
        opponent.cells = opponent.cells[:idx]
        opponent.ions = opponent.ions[:idx]
        mult = (
            int(self.cfg["catalyst"]["score_multiplier"])
            if self.catalyst_timer > 0
            else 1
        )
        gain = stolen * int(self.cfg["opponent"].get("cleave_score", 1)) * mult
        self.score += gain
        self.events.append(
            {
                "kind": "cleave",
                "amount": stolen,
                "score": gain,
                "x": tail.x,
                "y": tail.y,
            }
        )
        if len(opponent.cells) < 2:
            if opponent in self.opponents:
                self.opponents.remove(opponent)
            if self.opponent_respawn_timer <= 0.0:
                self.opponent_respawn_timer = float(
                    self.cfg["opponent"]["respawn_delay"]
                )

    # ------------------------------------------------------------------ 场地与生成

    def _occupied_cells(self) -> set[tuple[int, int]]:
        occupied = {(s.x, s.y) for s in self.segments}
        occupied |= {(f.x, f.y) for f in self.foods}
        occupied |= {(s.x, s.y) for s in self.strongs}
        occupied |= {(h.x, h.y) for h in self.hazards}
        occupied |= {(d.x, d.y) for d in self.drops}
        occupied |= {(c.x, c.y) for c in self.crystals}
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
        type_id = self._weighted_choice(self.cfg["spawn"]["food_weights"])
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
        for _ in range(int(self.cfg["spawn"]["food_target"])):
            if not self._spawn_food():
                break
        for _ in range(int(self.cfg["spawn"]["strong_target"])):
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
