"""《碳链》核心游戏逻辑（纯 Python，不依赖 pygame）。

坐标与尺寸：
- 场地为 cols × rows 的网格，格坐标 (x, y)，x 向右、y 向下。
- segments[0] 为蛇头（初始端），segments[-1] 为链尾。
- 事件通过 events 列表输出（kind 字段区分），由界面层读取后播放音效/提示。

V1.1 新增：多种成对反应（HF / HCl / HBr / HI / 制氯气）、气体云
（Cl₂ / P₂O₅ 白烟 / O₂）、火焰区、七类危险品、可被“剪断弱键”的无机离子对手蛇，
以及压力调节基团。
"""

from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass
from typing import Any

from ..chemistry import OPPONENT_ION_ORDER, OPPONENT_IONS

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
}
TIMED_HAZARDS = ("alkali", "mg", "p4", "na2o2", "ng")
CONTACT_HAZARDS = ("mn2o7", "cro3")


def _clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def _is_opposite(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] + b[0] == 0 and a[1] + b[1] == 0


@dataclass
class Segment:
    """碳链节段：网格坐标 + 可选基团标记（侧链或主链基团）。"""

    x: int
    y: int
    group: str | None = None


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
    """无机离子对手蛇：cells[0] 为头；ions 与 cells 等长，记录每个节段的离子类型。"""

    cells: list[tuple[int, int]]
    ions: list[str]
    direction: tuple[int, int]
    move_acc: float = 0.0
    grow_acc: float = 0.0
    growing: int = 0


class GameModel:
    """一局游戏的全部规则与状态。

    典型用法：
        model = GameModel(settings)
        model.queue_direction(*DIR_UP)
        model.update(dt)            # 每帧调用
        events = model.pop_events() # 取事件给界面层
        model.continue_endless()    # 达标提示后继续无尽
    """

    def __init__(
        self,
        settings: dict[str, Any],
        rng: random.Random | None = None,
        initial_length: int | None = None,
        injected_group: str | None = None,
    ) -> None:
        self.cfg = settings
        self.rng = rng or random.Random()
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

        temp_cfg = settings["temperature"]
        self.temp = float(temp_cfg["start"])
        self.pressure = float(settings["pressure"]["min"])
        self.pressure_drain_acc = 0.0
        self.protect_timer = 0.0
        self.catalyst_timer = 0.0
        self.shield = False
        self.consuming_timer = 0.0
        self.consume_tick = 0.0

        self.forced_straight = 0
        self.tension = 0

        self.state = "running"  # running | win_pending | game_over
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
    def current_speed(self) -> float:
        """当前移动速度（格/秒），已叠加逐级加速、催化、压力与氧气云减速。"""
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
        if self._head_in_cloud("o2"):
            mult *= float(self.cfg["hazards"]["cloud"]["o2_slow"])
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

    def continue_endless(self) -> None:
        """达标提示后选择继续无尽模式。"""
        if self.state == "win_pending":
            self.state = "running"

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
        self._update_hazards(dt)
        if self.state != "running":
            return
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
        self.segments.insert(0, Segment(nx, ny))

        grow = 0
        tag: str | None = None
        food = self._pop_item_at(self.foods, nx, ny)
        if food is not None:
            group_def = self.cfg["groups"][food.type_id]
            grow = int(group_def.get("grow", 1))
            if group_def.get("attach") in ("main", "side"):
                tag = food.type_id
            self._on_eat(food.type_id, nx, ny)
        if grow > 0:
            self.segments.append(Segment(tail.x, tail.y, tag))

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
        if self.won or self.state != "running":
            return
        gameplay = self.cfg["gameplay"]
        if self.score >= int(gameplay["win_score"]) or len(self.segments) >= int(
            gameplay["win_length"]
        ):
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
    ) -> None:
        """通用爆燃结算：特效、蛇头命中（失败/护盾）、蛇身命中（分级截断）、升温。"""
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
        if any(self._in_blast(s.x, s.y, cx, cy, radius) for s in self.segments[1:]):
            self._apply_tier(tier, lo, hi)

    @staticmethod
    def _in_blast(x: float, y: float, cx: float, cy: float, radius: float) -> bool:
        return math.hypot(x - cx, y - cy) <= radius + 1e-9

    # ------------------------------------------------------------ 危险品与气体云

    def _add_fire(
        self, x: float, y: float, radius: float, ttl: float, source: str
    ) -> None:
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
            radius = float(cfg["radius"])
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

    def _pop_contact_hazard(self, x: int, y: int) -> HazardItem | None:
        for index, hazard in enumerate(self.hazards):
            if hazard.kind in CONTACT_HAZARDS and hazard.x == x and hazard.y == y:
                return self.hazards.pop(index)
        return None

    def _trigger_contact_hazard(self, hazard: HazardItem) -> None:
        """接触型危险品：Mn₂O₇ 小范围爆燃 + 消耗；CrO₃ 二级截断 + 热应力上升。"""
        hz_cfg = self.cfg["hazards"]
        self.hazard_spawn_timer = max(
            self.hazard_spawn_timer, float(hz_cfg.get("spawn_interval", 7.0))
        )
        if hazard.kind == "mn2o7":
            cfg = hz_cfg["mn2o7"]
            radius = float(cfg["radius"])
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
        if valid(direction) and self.rng.random() < 0.65:
            chosen = direction
        else:
            chosen = self.rng.choice(candidates)
        old_tail = opponent.cells.pop()
        opponent.cells.insert(0, (head[0] + chosen[0], head[1] + chosen[1]))
        if opponent.growing > 0:
            opponent.growing -= 1
            opponent.cells.append(old_tail)
            opponent.ions.append(self._new_ion())
        opponent.direction = chosen

    def _check_opponent_collision(self) -> None:
        """蛇头撞上对手蛇：命中强离子前的“弱键”则剪断并夺取尾段，否则被一级截断。"""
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
            return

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
