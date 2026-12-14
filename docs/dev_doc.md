# 《碳链》开发文档

> 对应版本：V1.1.0（2026-12-14） · 需求文档见 [requirement.md](requirement.md)
>
> 一句话定位：写给开发者（未来的你），讲清楚《碳链》怎么实现、架构如何分层、怎么跑起来、怎么测、出问题怎么排。

## 1. 技术栈与环境说明

- **Python 版本**：≥ 3.10（开发与验证环境：Windows 11 + Python 3.14.7）
- **运行依赖**（`requirements.txt` / `pyproject.toml`）：
  - `pygame-ce>=2.5.8,<3`：实际导入名仍是 `import pygame`，与 pygame API 兼容。
    - 原因：官方 `pygame` 2.6.x 在 Python 3.14 上没有预编译轮子，`pip install pygame` 会尝试源码编译失败；`pygame-ce` 2.5.8 提供 cp314 轮子。
- **开发依赖**（`pip install -e ".[dev]"` 或单独安装）：`pytest>=8.0`、`black>=24.0`、`ruff>=0.6`
- **硬件 / 外部设备依赖**：
  - 无强制硬件依赖；键盘 + 鼠标即可完整游玩。
  - 手柄（可选）：通过 `pygame.joystick` 读取左摇杆/十字键，无手柄时不报错。
  - 声卡（可选）：混音器初始化失败自动静音降级。
- **外部素材**：`assets/sounds/*.ogg` 共 12 个 CC0 音效（OpenGameArt「100 CC0 SFX」，作者 rubberduck，见 `assets/sounds/CREDITS.md`）。
- **字体**：不携带字体文件，按 `microsoftyahei,msyh,simhei,simsun,notosanscjk,arial` 回退匹配系统中文字体。

## 2. 整体架构设计

### 2.1 分层原则

1. **纯逻辑核心与渲染解耦**：`src/modules/core/game_model.py` 不导入 pygame，只做规则计算；单元测试不需要显示器和声卡。
2. **事件驱动界面反馈**：`GameModel` 在规则触发时把事件追加到 `events` 列表，`GameScene` 每帧 `pop_events()` 后映射为音效、浮动文字、屏幕震动。
3. **场景化 UI**：`App` 持有全局资源（配置、偏好、翻译器、音效、背景）并调度 5 个场景；场景只负责自身输入与绘制。
4. **数据外置**：所有数值集中在 `data/settings.json`（默认值内置于 `config_store.py`）；偏好与最高分存 `data/profile.json`、`data/highscore.json`。

### 2.2 模块调用与数据流

```mermaid
flowchart TD
    M[src/main.py] --> A[App]
    A --> C[config_store: settings/profile/highscore]
    A --> T[i18n.Translator]
    A --> S[AudioManager]
    A --> B[Background]
    A --> SC[Scenes: menu / skins / mixing / game / result]

    SC -->|GameScene| GM[core.GameModel 纯逻辑]
    GM -->|events| GSR[GameScene: 音效/浮动文字/震动]
    GM -->|temp| A2[App.bg_temp]
    A2 --> B
    SC --> UI[ui: 文字/面板/进度条/按钮]
    SC --> SP[sprites: 分子蛇头/球棍原子与键/侧链球簇/苯环]
    SC --> CHEM[chemistry: 皮肤/药剂/配色/温度偏移]
    C --> CHEM
    B --> CHEM
    A -->|tick 帧循环| SC
```

### 2.3 帧循环

```text
App.run():
  while running:
    dt = min(clock.tick(fps) / 1000, 0.05)
    处理 pygame 事件 → App.handle_event()
      ├─ 全局：L 切换语言 / M 静音
      └─ 转发给当前场景 handle_event()
    App.update(dt): background.update(dt) + scene.update(dt)
    App.render():   background.render(screen, temp=bg_temp) + scene.render(screen)
    pygame.display.flip()
```

- `GameScene.update` 在 `running` 状态下：轮询鼠标/手柄 → `model.update(dt)` → 消费事件 → 同步 `app.bg_temp = model.temp`。
- `win_pending` 状态下模拟冻结（不推进 `model.update`），等待 Enter 继续无尽或 E 结算。
- `game_over` 状态下播放约 `result_delay=0.65s` 的震动/浮动文字后调用 `app.settle_game(model)` 切到结算场景。

### 2.4 坐标约定

| 概念 | 约定 |
| --- | --- |
| 网格 | `cols=36`、`rows=22`，格索引 `(gx, gy)`，`gx∈[0,35]`、`gy∈[0,21]` |
| 格 → 场地内像素 | `px = pad + (gx + 0.5) * cell`，`py = pad + (gy + 0.5) * cell`（`pad=12`，`cell=32`） |
| 场地贴图 | `field_surface` 尺寸 `(1152+24, 704+24)`，带 12px 留白用于描边与震动偏移，blit 到屏幕 `(field_x - pad + ox, field_y - pad + oy)` |
| 屏幕像素 | `field_x=64, field_y=80`；HUD 占顶部 64px 高 |

## 3. 模块详细设计

| 模块 | 文件 | 职责 | 主要对外接口 |
| --- | --- | --- | --- |
| 启动入口 | `src/main.py` | 把项目根加入 `sys.path`，创建 `App` 并运行，`finally` 关闭 | `main() -> int` |
| 应用调度 | `src/modules/app.py` | 初始化 pygame、加载配置/偏好/最高分、构建 5 个场景、主循环、全局快捷键、结算写分 | `App(data_dir, settings, profile)`、`switch(name, **kw)`、`start_game(...)`、`settle_game(model, save=True)`、`handle_event(e)`、`step(dt)`、`run(max_frames=None)`、`close()`、`toggle_language()`、`toggle_mute()` |
| 规则引擎 | `src/modules/core/game_model.py` | 全部玩法规则（纯 Python，无 pygame）：移动、吃食物、截断、消耗、5 种成对反应（卤化氢爆炸 / 制氯气）、7 类危险品与火焰/气体云、开局离子对手蛇（剪断强键夺尾）、节点、温度/压力、位阻、催化/护盾、胜负 | `GameModel(settings, rng=None, initial_length=None, injected_group=None)`；属性 `head/length/crowded/current_speed/consume_remaining`；方法 `queue_direction`、`update(dt)`、`pop_events()`、`continue_endless()` |
| 配置与存档 | `src/modules/config_store.py` | 默认配置 `DEFAULT_SETTINGS`/`DEFAULT_PROFILE`/`DEFAULT_RECIPE`；JSON 读写、深度合并、损坏备份 `.bak`、偏好夹取（含 V1.0 配方迁移） | `load_settings`、`save_settings`、`load_profile`、`save_profile`、`load_highscore`、`save_highscore`、`deep_merge`、`settings_path`/`profile_path`/`highscore_path` |
| 化学数据与配色 | `src/modules/chemistry.py` | 14 套皮肤 `SKINS`、12 种药剂 `REAGENTS`、7 种对手离子 `OPPONENT_IONS`（含强离子）与序列 `OPPONENT_ION_ORDER`、危险品配色 `HAZARD_COLORS`、溶液混色、温度偏移、颜色工具 | `mix_solution_color(recipe)`、`shift_color_for_temperature(...)`、`lerp_color`、`lighten`、`darken`、`cold_factor`、`heat_factor`、`hex_to_rgb` |
| 多语言 | `src/modules/i18n.py` | `TEXTS` 中英词条字典；`Translator` 查找、`{name}` 格式化、切换 | `Translator(lang="zh")`：`t(key, **kwargs)`、`toggle()`、`set_language(lang)`、`has(key)` |
| 通用 UI | `src/modules/ui.py` | 字体缓存、富文本（上下标降级）、面板、进度条、按钮 | `get_font`、`draw_text`、`text_width`、`draw_panel`、`draw_bar`、`Button`、`clear_font_cache` |
| 矢量小图 | `src/modules/sprites.py` | 14 套空间填充分子蛇头（带朝向小眼睛）、带高光的球棍原子球/键、侧链 3D 球簇、苯环；表面缓存 | `draw_molecule_head(...)`、`draw_sphere(...)`、`draw_bond(...)`、`draw_group_branch(...)`、`draw_snake_head(...)`、`draw_benzene(...)`、`sphere_surface(...)`、`clear_caches()`；`MOLECULE_HEADS`、`GROUP_BRANCHES` |
| 音效 | `src/modules/audio.py` | 加载 `assets/sounds/*.ogg`，静音/音量，失败静默降级 | `AudioManager(volume, muted, sound_dir)`：`play(name)`、`toggle_muted()`、`set_muted`、`set_volume`；`SOUND_FILES` |
| 溶液背景 | `src/modules/background.py` | 底色 = 12 种药剂加权混色 + 温度连续偏移；分层渐变 + 柔光光斑 + 晶面短划；反光颗粒漂浮/回绕；闪烁四芒星；玻璃棒搅拌 | `Background(settings, profile, width, height, seed)`：`apply_profile`、`set_recipe`、`set_particles`、`set_stars`、`update(dt)`、`stir(cx, cy, dx, dy)`、`base_color(temp=None)`、`render(surface, temp=None)` |
| 场景基类 | `src/modules/scenes/base.py` | 场景接口：`on_enter` / `handle_event` / `update` / `render` | `Scene` |
| 开始菜单 | `src/modules/scenes/menu.py` | 标题、最高分、5 个按钮、球棍碳链装饰动画、键鼠导航 | `MenuScene` |
| 蛇头选择 | `src/modules/scenes/skin_select.py` | 14 张空间填充模型皮肤卡、科学依据说明、初始长度 3–8、预注入基团、出发写偏好 | `SkinSelectScene`、`INJECT_OPTIONS` |
| 溶液调配 | `src/modules/scenes/mixing.py` | 12 种药剂用量 0–5、颗粒密度 0–80、星星数量 0–80、配方即时预览、玻璃棒拖动搅拌、保存/重置/返回回滚 | `MixingScene` |
| 游戏场景 | `src/modules/scenes/game_scene.py` | 场地与 HUD 绘制、一体化球棍碳链与分子蛇头动画、危险品/火焰/气体云/闪光绘制、暂停/达标覆盖层、输入轮询、事件 → 音效/浮字/震动 | `GameScene` |
| 结算场景 | `src/modules/scenes/result.py` | 达标徽章、得分/新纪录、最高分、最终长度、结束原因、重开/返回 | `ResultScene` |

## 4. 数据结构设计

### 4.1 `GameModel` 内部数据

| 结构 | 字段 | 含义 / 取值 |
| --- | --- | --- |
| `Segment` | `x, y: int`；`group: str \| None` | 节段所在格；该节附着基团 ID（主链 `CH3/C2H5/C3H7`，侧链 `OH/C6H5/NH2/...`，或效果食物标签），空为 `None`。`segments[0]` 为蛇头（初始端），`segments[-1]` 为尾端 |
| `FieldItem` | `kind, type_id, x, y` | `kind="food"`（`type_id` 为 `groups` 键）或 `kind="strong"`（`type_id` 为 `strongs` 键） |
| `FhPair` | `fx, fy, hx, hy: float`；`fuse: float`；`kind: str` | 成对反应物两点的浮点格坐标；`fuse < 0` 表示靠拢中，否则为剩余引信秒数；`kind` ∈ `hf/hcl/hbr/hi/cl2` |
| `ExplosionFx` | `x, y, radius: float`；`ttl, total: float`；`source: str` | 仅渲染用的爆炸/闪光环（向外扩张并淡出），`source` 标记爆炸来源 |
| `GasCloud` | `kind, x, y, radius, ttl, total`；`vx, vy: float` | 气体云：`cl2`（氯气，蛇头进入触发消耗）、`smoke`（P₂O₅ 白烟，纯视觉）、`o2`（氧气，云内减速无伤害）；带漂移速度 |
| `FireZone` | `x, y, radius: float`；`ttl, total: float` | 燃烧区：蛇头在范围内每秒升温并每 0.5 s 灼掉 1 节尾 |
| `HazardItem` | `kind, type_id: str`；`x, y: int`；`timer: float` | 危险品：`timer > 0` 为倒计时（预警/引信），`timer < 0` 等待接触或靠近触发 |
| `NodeState` | `x, y: int` | 降温减压节点所在格 |
| `OpponentSnake` | `cells: list[tuple[int,int]]`；`ions: list[str]`；`direction`；`move_acc, grow_acc: float`；`growing: int` | 无机离子蛇：`cells[0]` 为头，`ions` 与 `cells` 等长记录每节离子类型；`growing` 为待增长节数 |
| `events` | `list[dict]` | 规则事件队列，每项含 `kind` 及附加字段（见 4.2） |

### 4.2 事件类型（`GameModel.events` → `GameScene._handle_events`）

| kind | 附加字段 | 界面反馈 |
| --- | --- | --- |
| `eat` | `group, score, x, y, mult` | 浮动 `+分数`，普通/特殊进食音效 |
| `speed_up` | `speed` | 浮动“加速！”，提示音 |
| `truncate` | `tier, removed` | 浮动“−N 节”，屏幕震动（一级 0.18 / 二级 0.32），截断音效 |
| `consume_start` / `consume_end` | `consume_start` 可带 `source`（`cl2`） | 浮动提示（氯气来源显示绿色文案）；HUD 红色“消耗中 x.xs”标签 |
| `consume_tick` | `remaining` | 消耗每跳扣尾提示 |
| `pressure_drain` | `remaining` | 热应力满载扣尾提示 |
| `shield` / `shield_block` | （截断抵消时 `shield_block` 带 `tier`） | 获得护盾 / 护盾抵消提示 |
| `catalyst` | `duration` | 浮动“催化 x 秒”，催化音效 |
| `node` | — | 浮动“降温减压！”，节点音效 |
| `explode` | `x, y, radius, source, tier` | 浮动对应来源文案（氢氟/氯化氢/溴化氢/碘化氢/碱金属/硝化甘油/七氧化二锰爆炸），爆炸音效，震动 0.45，爆炸环 |
| `gas` | `gas, x, y, radius, ttl` | 氯气 / 氧气 / 白烟提示与音效，震动 0.10 |
| `fire` | `x, y, radius, ttl, source` | 浮动“起火！”，音效与轻微震动 |
| `flash` | `x, y, radius, ttl` | 镁条爆闪：全屏白光覆盖 `ttl` 秒 + 提示“镁光爆闪！”，爆炸音效，震动 0.30 |
| `burn` | `amount, x, y`（可带 `source`） | 灼伤掉尾提示与音效，震动 0.14 |
| `cleave` | `amount, score, x, y` | 剪断对手蛇成功：浮动“剪断 +N 节 +分数”，特殊进食音效，震动 0.16 |
| `opponent_hit` | `x, y` | 撞到弱键或对手头部被反噬截断提示 |
| `steric` | `amount` | 位阻张力满扣尾提示，震动 |
| `opponent_spawn` | `x, y` | 对手蛇出现提示 |
| `win` | — | 达标胜利提示层 |
| `game_over` | `reason` | 失败震动与原因，延迟后进入结算 |

> `game_over.reason` 取值：`wall`（撞墙）、`self`（撞自身）、`length`（长度 ≤ 2）、`explosion`（蛇头在爆炸半径内）；主动结束/达标结算时为 `None`。

### 4.3 规则数值（`DEFAULT_SETTINGS`，运行时由 `data/settings.json` 覆盖）

| 分组 | 关键字段（默认值） |
| --- | --- |
| `display` | `width=1280, height=800, fps=60, cell=32, cols=36, rows=22, hud_height=64, field_x=64, field_y=80` |
| `gameplay` | `initial_length=4, min_initial_length=3, max_initial_length=8, lose_length=2, base_speed=6.0, speed_step=1.0, speed_step_every=5, max_speed=14.0, win_score=30, win_length=25, truncate_tier1_min_frac=0.3, truncate_tier1_max_frac=0.5, truncate_tier2_frac=0.5, consume_duration=5.0, consume_interval=0.5, consume_segments_per_tick=1` |
| `fh` | `max_pairs=2, initial_pairs=1, approach_speed=0.4, min_distance=6.0, max_distance=9.0, respawn_delay=4.0, explosion_fx_time=0.5, spawn_weights={hf:10, hcl:12, hbr:10, hi:8, cl2:8}`；`kinds`：`hf{a:F,b:H,fuse_time:0.60,mode:explosion,blast_radius:3.0,tier:2}`、`hcl{0.45,2.2,tier:1}`、`hbr{0.40,2.0,tier:1,tier1_min_frac:0.35,tier1_max_frac:0.50}`、`hi{0.30,1.6,tier:1,0.40–0.50}`、`cl2{a:MnO2,b:HCl,fuse_time:0.70,mode:gas,gas:cl2,cloud_radius:3.5,cloud_ttl:3.0}` |
| `opponent` | `count=2, length=7, length_jitter=1, max_length=14, move_interval=0.24, grow_interval=7.0, respawn_delay=4.0, hit_cooldown=1.5, spawn_distance=8, cleave_score=1` |
| `hazards` | `max_active=2, initial=1, spawn_delay=4.0, spawn_interval=7.0`；`weights={alkali:10, mg:8, p4:6, na2o2:6, ng:5, mn2o7:4, cro3:4}`（`alkali` 随机取 Na/K/Na2O/K2O）；`alkali{warning:0.9,radius:2.0,tier:1,temp:12.0,fire_radius:1.8,fire_ttl:2.0}`、`p4{fuse:3.0,ignite_temp:40.0,smoke_radius:2.5,smoke_ttl:2.5,fire_radius:1.5,fire_ttl:1.5}`、`mg{warning:0.8,flash_ttl:0.9,radius:1.5,temp:8.0,tail_loss:1}`、`na2o2{warning:1.0,cloud_radius:2.5,cloud_ttl:2.0}`、`ng{trigger_dist:4,fuse:0.35,radius:2.4,tier:1,temp:6.0}`、`mn2o7{radius:1.8,tier:1,consume:5.0}`、`cro3{tier:2,pressure:15.0}`、`fire{heat_per_sec:6.0,tick_interval:0.5,tail_loss:1}`、`cloud{cl2_consume:5.0,o2_slow:0.75}` |
| `node` | `initial=1, cool_amount=30.0, protect_time=3.0, cooldown=20.0` |
| `temperature` | `min=0, max=100, comfort_min=20, comfort_max=60, start=25, rise_per_sec=0.5` |
| `pressure` | `min=0, max=100, gain_per_sec=8, decay_per_sec=4, slow_threshold=50, slow_factor=0.8, drain_per_sec=1.0` |
| `steric` | `crowd_threshold=2, forced_straight=2, tension_max=3, tension_tail_loss=1` |
| `catalyst` | `duration=6.0, score_multiplier=2, speed_multiplier=1.25` |
| `shield` | `max_charges=1` |
| `spawn` | `food_target=8, strong_target=4, min_food_distance=4, food_weights`（20 种基团权重：OH18/CH3 18/C2H5 14/C6H5 8/COLD 8/HOT 6/CATALYST 3/BUFFER 3/C3H7 8/NH2 8/COOH 7/SO3H 3/NO2 5/CHO 5/CN 5/SH 5/C2H3 5/i-Pr 3/t-Bu 3/PO3H2 3），`strong_weights={F:26, Cl:22, H:20, Br:14, I:10, OX:8}` |
| `groups` | 20 种可吃基团：`label/attach(main\|side\|effect)/score/grow/steric/temp/effect/color`；新增侧链基可带 `pressure`（NH2 −8、COOH −8、SO3H −12、PO3H2 −8）；NO2 `temp=+4` |
| `strongs` | 6 种不可吃强基团：`F/Cl/H/Br/I`（`tier=1`）与 `OX`（`tier=2`），各带 `label/color` |
| `audio` | `volume=0.6` |

**可吃基团表（V1.1 共 20 种）**

| 类别 | 基团（得分 / 位阻 / 附加效果） |
| --- | --- |
| 主链（attach=main） | CH₃（1）、C₂H₅（1）、C₃H₇（1） |
| 侧链（attach=side） | OH（1/位阻1）、C₆H₅ Ph（3/4）、NH₂（1/1/压力−8）、COOH（2/1/压力−8）、SO₃H（3/3/压力−12）、NO₂（2/2/温度+4）、CHO（1/1）、CN（2/1）、SH（1/1）、C₂H₃（2/2）、i-Pr（2/3）、t-Bu（3/4）、PO₃H₂（2/3/压力−8） |
| 效果（attach=effect） | T− 降温（1/温度−8，增长）、T+ 升温（2/温度+8，增长）、Cat 催化剂（1/不增长/6 s 得分×2 且提速）、Buf 缓冲剂（1/不增长/1 层护盾） |

### 4.4 JSON 存档

| 文件 | 结构 | 说明 |
| --- | --- | --- |
| `data/settings.json` | 与 `DEFAULT_SETTINGS` 同构 | 首次运行生成；读取时与默认值 `deep_merge`（缺项补默认）；解析失败把损坏文件备份为 `settings.json.bak` 后重建。**注意**：V1.0 遗留的 `settings.json` 会覆盖 V1.1 新默认值中同名字段，升级后建议删除让默认值重新生成 |
| `data/profile.json` | `{"language": "zh"\|"en", "muted": bool, "skin": skin_id, "initial_length": 3..8, "injected_group": "none"\|OH\|CH3\|C2H5\|C6H5, "background": {"recipe": {12 种药剂: 0..5}, "particles": 0..80, "stars": 0..80}}` | 读取时做类型与范围夹取；`stars` 缺省/非法时补 55 并写回；V1.0 的 6 种药剂配方会迁移为 V1.1 的 12 种键（旧值保留，新键补 0）；由 `App.toggle_language/toggle_mute`、蛇头选择「出发」、调配「保存」写入 |
| `data/highscore.json` | `{"high_score": int}` | 只增不减；结算（失败/主动结束/达标结算）时写入；暂停→返回菜单不写 |

## 5. 核心函数说明

### 5.1 `GameModel`（`src/modules/core/game_model.py`）

| 函数 | 入参 / 返回 | 逻辑要点 |
| --- | --- | --- |
| `__init__` | `settings, rng=None, initial_length=None, injected_group=None` | 初始长度夹到 3–8；蛇头起点 `(cols//4, rows//2)` 朝右，身体向左延伸；生成初始食物/强基团/FH 配对/节点/对手蛇（`opponent.count` 条）/危险品（`hazards.initial` 个）；`injected_group` 写到初始链尾节 `segments[-1].group` 并计入初始得分 |
| `queue_direction(dx, dy)` | → `bool` | 缓存最多 2 个转向；忽略与“最后一个待执行方向”相同或相反的方向 |
| `update(dt)` | — | 爆炸特效衰减 → 气体云漂移/衰减 → 危险品与火焰（`_update_hazards`）→ 温度/压力 → 计时器 → 成对反应（`_update_fh`）→ 对手蛇（`_update_opponents`）→ 在 `move_acc += dt * current_speed` 中循环 `step()`（单帧最多 64 步防卡死）；每一步后若状态不再是 `running` 立即返回 |
| `step()` | — | 位阻判决（见下）→ 取下一个方向 → 越界判定 `wall` → 排除尾格作为可撞身体 → `_advance_head(nx, ny)` |
| 位阻判决（`step` 内） | — | 若 `crowded` 为假 → 清零张力与锁定；否则：存在待转方向且未锁定 → 转向成功并设 `forced_straight=2`；锁定期内强行转向 → 转向照常生效，`forced_straight` 重置为 2，`tension += 1`，达到 `tension_max(3)` → 扣 `tension_tail_loss(1)` 节并清零张力与锁定（事件 `steric`）；未转向且 `forced_straight>0` → 递减，归零时张力清零 |
| `_advance_head(nx, ny)` | — | 去尾、插头、可撞自身检测；检查节点 / 食物 / 强基团触发；检查接触型危险品（`_pop_contact_hazard` → `_trigger_contact_hazard`）；检查对手蛇碰撞（`_check_opponent_collision`）；最后 `_check_win()` |
| `_on_eat(item)` | — | 得分 × 催化倍率；`eaten_count += 1`，每 `speed_step_every` 个触发 `speed_up`；取消消耗状态（发 `consume_end`）；按 `groups[type_id]`：`temp` 夹取后加减温度、`pressure`（负值减压基团）夹取后加减压力；`grow=1` 时新增尾节并带 `group=type_id`，`grow=0` 不增长；`effect` 为 `catalyst`（计时 6 s）或 `shield`（`shield=True`，上限 1 层）；补刷新食物 |
| `_apply_tier(tier, lo_frac=None, hi_frac=None)` | `tier: 1\|2` | 有护盾 → 消耗护盾并发 `shield_block` 直接返回。一级：默认 `rng.uniform(0.3, 0.5)`（或调用方指定 `lo_frac/hi_frac`，如 HBr 0.35–0.50、HI 0.40–0.50）比例向下取整，至少 1 节且至少保留 1 节；二级：`ceil(n*0.5)` 同样至少切 1 节、保留 1 节，并设置 `consuming_timer=5.0`、`consume_tick=0`，发 `consume_start`。之后发 `truncate` 并 `_check_length_lost()` |
| `_update_temperature(dt)` | — | `temp += rise_per_sec*dt` 夹到 0–100；`protect_timer>0` 时不累积压力；否则在适宜区间内压力 `−decay_per_sec*dt`（夹 0）且清零 `pressure_drain_acc`，区间外压力 `+gain_per_sec*dt`（夹 100）；压力达到上限时按 `drain_per_sec*dt` 累积，每满 1.0 扣 1 节（不可被护盾抵消）并检查长度失败 |
| `_update_timers(dt)` | — | 催化 / 对手碰撞冷却 `hit_cooldown` / 保护倒计时；消耗状态：`consuming_timer -= dt`，每满 `consume_interval(0.5)` 扣 `consume_segments_per_tick` 节并发 `consume_tick`，到期发 `consume_end`；节点不存在时冷却递减，归零 `_spawn_node()` |
| `_trigger_node()` | — | 温度公式：`t = min(t, comfort_max); t = max(t - 30, comfort_min); t = min(t, comfort_max)`；压力清零、`pressure_drain_acc=0`、`protect_timer=3.0`；节点置空并开始 20 s 冷却 |
| `_update_fh(dt)` | — | 对每组配对：`fuse>=0` 的先把引信减 `dt`，归零调用 `_resolve_pair` 并移除（若已 game_over 则保留剩余配对并停止）；`fuse<0` 的两点各以 `approach_speed*dt` 等量向中点靠拢（保持对称），间隙 ≤ 0.05 时吸附到中点并点燃引信 `fuse=fuse_time`（本帧不扣引信）。全部靠拢/计时结束后处理重生计时（>0 递减）与不足 `max_pairs` 时按 `spawn_weights` 生成新配对 |
| `_resolve_pair(pair)` | — | 取 `fh.kinds[pair.kind]`：`mode=="gas"`（Cl₂）→ 在中点生成 `GasCloud("cl2", 半径 3.5, ttl 3.0, 随机微漂移)` 并发 `gas`；否则 `_explode_pair` |
| `_explode_pair(pair, kcfg, cx, cy)` | — | 按 `kcfg` 的 `blast_radius / tier / tier1_min_frac / tier1_max_frac` 调 `_blast(cx, cy, radius, source=pair.kind, tier, lo, hi)`；配对在调用方被移除 |
| `_blast(cx, cy, radius, source, tier=1, fx_time=None, lo=None, hi=None, temp_delta=0.0)` | — | 追加 `ExplosionFx(..., source)` 与 `explode` 事件；若 `temp_delta` 且任一蛇身在半径内则升温；蛇头在半径内 → 护盾可挡（`shield_block`）否则 `_game_over("explosion")`；否则任一身体节段在半径内 → `_apply_tier(tier, lo, hi)` |
| `_update_hazards(dt)` | — | ① 火焰区衰减；蛇头在某火区内 → 每秒升温 `heat_per_sec(6)`，每 `tick_interval(0.5)` 灼掉 `tail_loss(1)` 节并发 `burn`（离开火区清零节拍计）；② 蛇头在 `cl2` 云内且不在消耗状态 → 设 `consuming_timer=5.0` 并发 `consume_start(source="cl2")`；③ 定时型危险品：`timer<0` 的仅 NG 在蛇头曼哈顿距离 ≤ `trigger_dist(4)` 时点燃 `fuse(0.35)`；`timer>0` 的每帧减 `dt`，P₄ 在 `temp ≥ ignite_temp(40)` 时立即置 0，归零调 `_trigger_hazard`；④ 补货：`hazard_spawn_timer>0` 递减，归零的下一帧若 `len(hazards) < max_active(2)` 则 `_spawn_hazard()` 并把计时设为 `spawn_interval(7.0)` |
| `_spawn_hazard()` | → `bool` | 按 `hazards.weights` 抽类别，`alkali` 再从 `HAZARD_TYPES["alkali"]`（Na/K/Na2O/K2O）随机取实际类型；在空位中挑选距蛇头曼哈顿距离 ≥ 5 的格；初始 `timer`：alkali 0.9、mg 0.8、p4 3.0、na2o2 1.0，其余为 −1（接触/靠近触发） |
| `_trigger_hazard(hazard)` | — | 移除危险品并重置补货计时：`alkali` → `_blast(2.0, tier1, temp_delta=12)`（若仍存活）再 `_add_fire(1.8, 2.0)`；`p4` → 生成 `smoke` 云（2.5 / 2.5 s）+ `_add_fire(1.5, 1.5)`；`mg` → 发 `flash(radius 1.5, ttl 0.9)`，若任一蛇身在 1.5 格内则升温 +8 并灼掉 1 节尾（最多扣到长度仍 > 2，不致命）；`na2o2` → 生成 `o2` 云（2.5 / 2.0 s）；`ng` → `_blast(2.4, tier1, temp_delta=6)` |
| `_trigger_contact_hazard(hazard)` | — | 重置补货计时；`mn2o7` → 追加 `ExplosionFx(1.8)` 与 `explode(source="mn2o7", tier=1)`，执行 `_apply_tier(1)`（护盾可挡），若仍存活则进入 5 s 消耗并发 `consume_start(source="mn2o7")`；`cro3` → `_apply_tier(2)`，若仍存活则压力 +15 |
| `_update_opponents(dt)` | — | 若 `len(opponents) < count(2)` 则按 `opponent_respawn_timer` 倒计时重生（成功置 `respawn_delay(4.0)`，失败 0.5 s 后重试）；每条对手累加 `move_acc`，每满 `move_interval(0.24)` 走一步并累加 `grow_acc`，每满 `grow_interval(7.0)` 且长度 < `max_length(14)` 时 `growing += 1`（下一步补长 1 节） |
| `_make_ions(length)` | → `list[str]` | 从 `OPPONENT_ION_ORDER`（Na,Cl,MnO4,NO3,SO4,Cr2O7,K,Cl）随机起点循环取 `length` 个；若 `length≥2` 且 `ions[1:]` 无强离子，则把 `ions[min(2, length-1)]` 置为 `MnO4`，保证存在可剪断点 |
| `_spawn_opponent()` | → `bool` | 长度 `length±length_jitter`（6–8）；在空位中挑距玩家蛇头曼哈顿距离 ≥ `spawn_distance(8)` 的格，随机方向尝试 60 次，要求整条蛇都在界内且不与占用格重叠；成功后发 `opponent_spawn(x, y)` |
| `_opponent_step(opponent)` | — | 候选方向为当前方向与两个垂直方向（排除越界、自身除尾外身体、其他对手全身、玩家全身）；当前方向可行时 65% 概率直行，否则随机选一个可行方向；去尾插头，`growing>0` 时保留旧尾并追加随机新离子（蛇变长 1 节） |
| `_check_opponent_collision()` | — | `hit_cooldown>0` 时忽略；玩家蛇头落在某对手 `cells` 中：若 `idx≥1` 且该格离子 `strong=True` → `_cleave_opponent(opponent, idx)`；否则置 `hit_cooldown=1.5`、发 `opponent_hit`、`_apply_tier(1)`（对手不受影响） |
| `_cleave_opponent(opponent, idx)` | — | `stolen = len(cells) - idx`；在玩家当前链尾格追加 `stolen` 个无标记节段；对手截短为 `cells[:idx]` 与 `ions[:idx]`；得分 `stolen × cleave_score(1) × 催化倍率`；发 `cleave(amount, score, x=链尾, y=链尾)`；若对手剩余 < 2 节则移除并设置 `opponent_respawn_timer=respawn_delay` |
| `_add_fire(x, y, radius, ttl, source)` | — | 追加 `FireZone` 并发 `fire` 事件 |
| `crowded`（property） | → `bool` | 相邻两节都带 `attach=="side"` 基团且位阻系数之和 ≥ `crowd_threshold(2)`。OH/NH₂/COOH/CHO/CN/SH=1，NO₂/C₂H₃=2，SO₃H/i-Pr/PO₃H₂=3，Ph/t-Bu=4；因此任意两个侧链相邻（1+1）即触发 |
| `current_speed`（property） | → `float` | `min(base_speed + (eaten_count // 5) * 1.0, max_speed)`，再乘催化 `1.25`、压力 ≥ 50 时乘 `0.8`、蛇头在 O₂ 云内时乘 `0.75` |
| `_check_win()` | — | 仅当 `not won and state=="running"`；`score >= 30` 或 `len(segments) >= 25` → `won=True`、`state="win_pending"`、事件 `win`（每局只触发一次） |
| `continue_endless()` | — | 仅在 `win_pending` 时把状态改回 `running`；`won` 保持 `True`，后续不再重复触发达标 |
| 生成器 | — | `_occupied_cells` 汇总蛇身、食物、强基团、节点、FH 格与路径、对手蛇、危险品；`_weighted_choice` 按权重抽食物/强基团/配对类型/危险品类别；食物距蛇头曼哈顿距离 ≥ `min_food_distance(4)`；`_spawn_fh_pair` 尝试 40 次：中点在 `[3, cols-4]×[3, rows-4]`，随机角度，半距 `[min_distance, max_distance]/2`，夹到场地后要求实际距离 6–9 格，`kind` 由 `fh.spawn_weights` 抽取 |

### 5.2 `App`（`src/modules/app.py`）

| 函数 | 说明 |
| --- | --- |
| `__init__(data_dir=None, settings=None, profile=None)` | 加载/覆盖 settings、profile、highscore；初始化 `Translator`、pygame、窗口、`AudioManager`、`Background`、5 个场景，默认进入 `menu`。`pygame.init()` 后调用 `ui.clear_font_cache()` |
| `switch(name, **kwargs)` | 切场景并 `on_enter(**kwargs)`；进入 `menu/skins/mixing` 时重置 `bg_temp=None`（背景按常温配方色渲染） |
| `start_game(initial_length=None, injected_group=None)` | 切到 `game`，透传长度/注入基团；缺省时由 `GameScene.on_enter` 从 `profile` 读取 |
| `settle_game(model, save=True)` | 计算 `new_record = score > best_before and score > 0`；`save` 时写最高分；`summary = {score,length,won,reason,new_record,best}` 并切到 `result` |
| `handle_event(event)` | 全局：`L` 切语言并保存、`M` 切静音并保存；其余转发当前场景 |
| `step(dt)` | 无事件推进一帧：`update + render + display.flip`（无头测试/截图脚本用） |
| `run(max_frames=None)` | 真实主循环：`clock.tick(fps)` 得到 dt 并夹到 ≤ 0.05s；处理 `QUIT`；`close()` 清字体缓存后 `pygame.quit()` |

### 5.3 `GameScene` 关键实现（`src/modules/scenes/game_scene.py`）

- **输入**：方向键/WASD → `model.queue_direction`；Space/P/Esc → 暂停切换；`running` 下 `MOUSEMOTION` 且 `rel != (0,0)` 时 `_mouse_active = 1.6s`，`_poll_continuous_input()` 在激活期内读取鼠标位置，以蛇头像素中心为原点取绝对值更大的轴（>16px 才生效）入队方向；手柄存在时读取 0 号手柄左摇杆 `get_axis(0/1)`（分量绝对值 >0.5 才入队方向），异常已捕获。
- **暂停覆盖层**：`paused=True` 时 `update` 直接返回；按键 Space/P/Esc 继续、R 重开、E 结束并结算；4 个按钮：继续游戏、重新开始、结束并结算、返回菜单（不保存最高分）。
- **达标覆盖层**：`model.state == "win_pending"` 时冻结模拟；Enter/Space 继续无尽、E 结算。
- **场地绘制顺序**（`_render_field`）：网格线 → 火焰区 `_draw_fires` → 节点 → 强基团 → 食物 → 成对反应物 `_draw_fh_pairs`（虚线 + 点标记 + 引信闪烁圈）→ 危险品 `_draw_hazards`（徽标 + 倒计时弧 / 警戒圈）→ 对手蛇 `_draw_opponents` → 玩家碳链 `_draw_snake` → 气体云 `_draw_clouds` → 爆炸/闪光环 `_draw_explosions`。屏幕层再按 震动偏移 → 镁光全屏白闪 `flash` → 浮动文字 → HUD → 暂停/达标覆盖层 叠加。
- **一体化碳链绘制**（`_draw_snake`）：
  - 插值锚点：`t = clamp(model.move_acc, 0, 1)`，各节自尾向前朝前一节位置插值；蛇头目标为 `head + direction`，若越界或 `game_over` 则停在原地；`_snake_points(model)` 输出每节像素中心。
  - 球棍键：由颈到尾逐段绘制圆头粗键（`sprites.draw_bond`），颜色由皮肤色向高光白混合并按尾端比例压暗，宽度 `cell*(0.28-0.09*ratio)`（约 9→6 px，随尾变细）。
  - 身体原子球：尾→颈用 `sprites.draw_sphere` 绘制带左上高光与右下暗部的 3D 球，半径 `_atom_radius` 自头向尾逐级收细（约 0.46→0.30 格）；消耗状态时球色与键色向红色 `(255,100,74)` 插值并按 `sin(fx_time*10)` 脉动。
  - 主链基团：在对应原子球外画基团色描边圈并叠加基团短标签（8–10 px，随球色自动取对比色），不额外增大球体。
  - 侧链基团：沿链切线求法线，按节索引奇偶交替伸向链两侧；在 `base_r + group_r + 2` 处用短键（`draw_bond`，4 px）连接一个 `sprites.draw_group_branch` 3D 球簇（`group_r≈0.24*cell`，OH 为单球 + H，其余按 `GROUP_BRANCHES` 组合多球，`C6H5` 特殊绘制六元环）；若该节属于拥挤对，球簇按 `pulse` 在基团色与警示红之间闪烁。
  - 蛇头：`head_size = cell * 1.75`，`sprites.draw_molecule_head` 按皮肤绘制空间填充分子（含旋转：按 `direction` 把分子坐标系旋转到前进方向并带轻微呼吸动画、小眼睛指示方向）；护盾时头外有绿色光环；催化时金色脉动描边，消耗时红色描边。
- **对手蛇绘制**（`_draw_opponents`）：按 `move_acc/move_interval` 逐节插值；灰色球棍骨架；每个强离子（`MnO4/Cr2O7`）前方那根键画成橙金高亮粗线并带脉动圈（弱键高亮）；离子球按 `OPPONENT_IONS` 配色绘成发光球体，强离子额外加亮色外圈与离子符号，头部最大并画小眼睛。
- **危险品/火焰/气体云/爆炸绘制**：`_draw_hazards` 画圆形徽标（`HAZARD_COLORS` 配色 + 化学式标签），倒计时型外圈画剩余时间弧与红圈，NG 未引燃时画红色警戒圈，P₄/Mn₂O₇/CrO₃ 画脉动提示圈；`_draw_fires` 画半透明橙红脉动火区；`_draw_clouds` 按类型画黄绿氯气云 / 白烟 / 半透明蓝白 O₂ 气泡；`_draw_explosions` 画向外扩张淡出的光环。
- **HUD**：左侧得分（24px 金色）、长度、最高分（`max(app.highscore, model.score)`）；中部状态标签（催化倒计时、缓冲护盾、消耗中、位阻张力 n/3、保护倒计时），超出 x=800 自动截断；右侧温度条（含适宜区间底色与当前刻度线）与压力条（≥50 变黄、=100 变红）。
- **事件映射**：`_handle_events(events)` 把规则事件转为 `floats`（浮动文字，默认寿命 1.2s，最后 0.45s 淡出并上浮）、`audio.play(...)`、`shake`（屏幕震动，按 `sin` 抖动场地贴图偏移）与 `flash`（镁条爆闪全屏白幕）。

### 5.4 其他核心函数

| 函数 | 说明 |
| --- | --- |
| `ui.draw_text(...)` | 普通文字走 `font.render`；若含 Unicode 上下标字符（`₀-₉₊₋`、`⁰-⁹⁺⁻`，中文字体缺字形），`_render_scripted` 按 run 切分：正文正常字号，上下标映射为普通字符并用 `0.64×` 小字号、基线上/下偏移（下移 `0.24em`、上移 `0.42em`）排版；`shadow=True` 时用 `BLEND_RGBA_MULT` 生成黑色 140 alpha 阴影层，再按 `anchor` 贴到目标表面 |
| `ui.text_width(text, size, bold=False)` | 与 `draw_text` 同口径测量像素宽度（含上下标降级），供调配界面配方换行使用 |
| `Background.base_color(temp=None)` | `mix_solution_color(recipe)`：以蒸馏水为基准（`WATER_COLOR`、`WATER_UNITS=6.0`），按 12 种药剂各自 `(用量, color)` 加权平均；给定 `temp` 时再经 `shift_color_for_temperature` 连续偏移（偏冷向 `COLD_TINT`、偏热向 `HOT_TINT` 插值） |
| `Background.set_particles(n)` / `set_stars(n)` | 夹取到 0–80 并重建/复用列表：已有对象优先保留前 n 个（`set_stars` 复用前 n 颗星），不足时随机补足；`Star` 含 `x, y, radius(1.0–2.6), alpha, phase, speed, sparkle, color`，约 42% 的星 `sparkle=True`，在 `render` 中额外画四芒星射线 |
| `Background.render(surface, temp=None)` | 以 `base_color(temp)` 推导上/中/下三色做纵向分层渐变（缓存于 `_grad_surface`，键为三色+尺寸）→ 8 团柔光径向光斑（冷色混紫 `(156,116,246)`、暖色混粉 `(240,146,222)`，叠加混合）→ 低透明度晶面短划线 `facet` → 反光颗粒（半径 2.0–4.4，带高光点）→ 闪烁星星（`sin(phase + time*speed)` 调亮度，sparkle 星画十字星芒） |
| `Background.stir(cx, cy, dx, dy, radius=170)` | 对半径内颗粒按 `weight = 1 - dist/radius` 旋转（转角 `±0.10*(0.35+weight)`，方向由位移叉积决定）并沿拖动方向平移 `0.45*weight*dx/dy`；返回权重和作为“搅拌强度”，用于触发搅拌音效节流（0.28s） |
| `sprites.draw_sphere(surface, center, radius, color)` | 从缓存 `sphere_surface(px_radius, color)` 取带高光/暗部的 3D 球表面并贴到目标表面；`draw_bond(surface, a, b, color, width)` 画两点间的圆头粗键（同点不画） |
| `sprites.draw_molecule_head(surface, center, size, skin_id, color, direction=(1,0), outline=None, time=0.0)` | 按 `MOLECULE_HEADS[skin_id]` 的原子列表（相对坐标 `ax, ay`、半径比例 `ar`、颜色）用 `_rotate_xy` 旋转到 `direction` 后逐球 `draw_sphere`（带柔光底晕），表面按 `(skin_id, color, size, direction)` 缓存；再沿朝向画带高光的双眼；`outline` 为脉动描边环（催化金色 / 消耗红色）；未知皮肤回退到 `graphite` 原子表 |
| `sprites.draw_group_branch(surface, center, outward, radius, group_id, color, crowded=False, pulse=0.0)` | 按 `GROUP_BRANCHES[group_id]` 的球簇定义（外伸距离、切向距离、半径比例、颜色）沿 `outward` 画短键 + 3D 小球并画中心球；`C6H5` 特殊分支画六边形苯环 + 6 个顶点球 + 中心球；`crowded=True` 时在球簇外画按 `pulse` 变大的警示红圈；零向量方向兜底朝上 |
| `sprites.clear_caches()` | 清空球体/蛇头表面缓存（`ui.clear_font_cache` 类似，测试与重建 App 时使用） |
| `config_store.load_profile(data_dir)` | 深度合并默认偏好；配方清洗为 `DEFAULT_RECIPE` 的 12 个键（旧 6 键存档自动迁移，非法/越界夹到 0–5 或 0）；`particles` 与 `stars` 夹到 0–80，缺省/非法 `stars` 取 55 并写回；`language` 非 `zh/en` 回退 `zh`，`muted` 转 `bool` |
| `config_store.deep_merge(base, override)` | 递归合并返回新字典，不修改入参 |
| `Translator.t(key, **kwargs)` | 查当前语言词条；未知 key 返回 key 本身；格式化失败返回原文，保证界面不崩 |

## 6. 项目目录说明

```text
snake-game/
├── assets/
│   └── sounds/                 # 12 个 CC0 音效（.ogg）与 CREDITS.md 来源登记
├── data/                       # 运行时生成（已 gitignore）：settings/profile/highscore.json
├── docs/
│   ├── requirement.md          # 需求文档（V1.0 完整确认版，F01–F21 + 附录）
│   └── dev_doc.md              # 本开发文档
├── src/
│   ├── __init__.py
│   ├── main.py                 # 启动入口
│   └── modules/
│       ├── __init__.py
│       ├── app.py              # App：资源、场景调度、主循环、全局快捷键
│       ├── config_store.py     # 默认配置 + JSON 读写
│       ├── chemistry.py        # 14 皮肤 / 12 药剂 / 对手离子 / 危险品配色、混色与温度偏移
│       ├── i18n.py             # 中英词条与 Translator
│       ├── ui.py               # 字体、富文本、面板、进度条、按钮
│       ├── sprites.py          # 分子蛇头、球棍原子/键、侧链球簇、苯环
│       ├── audio.py            # 音效管理
│       ├── background.py       # 晶体溶液背景、光斑/晶面、颗粒、星星、搅拌
│       ├── core/
│       │   ├── __init__.py
│       │   └── game_model.py   # 纯逻辑规则引擎（不依赖 pygame）
│       └── scenes/
│           ├── __init__.py
│           ├── base.py         # Scene 基类
│           ├── menu.py         # 开始菜单
│           ├── skin_select.py  # 蛇头选择
│           ├── mixing.py       # 溶液调配
│           ├── game_scene.py   # 游戏进行 + 暂停/达标覆盖层 + HUD
│           └── result.py       # 结算
├── tests/
│   ├── conftest.py             # 强制 SDL dummy 驱动，避免测试弹窗/占声卡
│   ├── test_game_model.py      # 规则引擎单测（114）
│   ├── test_app_flow.py        # 无头集成测试：场景流转/交互/存档（19）
│   ├── test_ui.py              # 富文本/面板/进度条/按钮/精灵与分子模型（12）
│   ├── test_background.py      # 背景混色/颗粒/星星/搅拌/渲染（11）
│   ├── test_audio.py           # 音效加载/静音/降级（4）
│   ├── test_config_store.py    # 配置/偏好迁移/最高分读写（10）
│   ├── test_chemistry.py       # 颜色工具与数据表（8）
│   └── test_i18n.py            # 词条完整性与翻译器（4）
├── start_game.bat              # Windows 双击启动脚本（优先 .venv\Scripts\pythonw.exe）
├── .gitignore
├── pyproject.toml              # 项目元数据 + black/ruff/pytest 配置
├── requirements.txt            # pygame-ce>=2.5.8,<3
├── README.md                   # 项目简介与上手说明
├── CONTRIBUTING.md             # 分支/Commit/代码规范
└── LICENSE                     # MIT
```

## 7. 部署、运行、编译步骤

Windows（Git Bash / PowerShell 均可）：

```bash
# 1. 创建并激活虚拟环境（项目已带 .venv 时可跳过）
python -m venv .venv
source .venv/Scripts/activate        # PowerShell: .venv\Scripts\Activate.ps1

# 2. 安装依赖（二选一）
pip install -r requirements.txt      # 仅运行
pip install -e ".[dev]"              # 运行 + 测试/格式化工具

# 3. 运行游戏（三选一，均在项目根目录执行）
python -m src.main
python src/main.py
# Windows 也可直接双击 start_game.bat（优先用 .venv\Scripts\pythonw.exe，无控制台窗口）

# 4. 测试与规范检查
python -m pytest -q
python -m black --check src tests
python -m ruff check src tests
```

- 本项目为纯 Python 脚本，无需编译；"打包 exe"（PyInstaller）列入后续计划。
- 首次启动会自动创建 `data/settings.json` 与 `data/profile.json`，结算后生成 `data/highscore.json`。
- 从 V1.0 升级时若已有 `data/settings.json`，其中的旧数值会覆盖同名的 V1.1 默认值（例如旧的 `fh` 字段）；删除该文件即可按 V1.1 默认值重新生成，`profile.json` 自动迁移，`highscore.json` 保留。
- Linux/macOS 同样可运行（需系统含中文字体，或在游戏内按 `L` 切到英文界面）。

## 8. 配置说明

### 8.1 可修改参数位置

| 想改什么 | 改哪里 |
| --- | --- |
| 任何玩法数值（速度、温度、截断比例、危险品半径、对手蛇数量…） | 运行一次后编辑 `data/settings.json`（或直接改 `src/modules/config_store.py` 的 `DEFAULT_SETTINGS`；删除 `data/settings.json` 会按默认值重新生成） |
| 成对反应种类 / 引信 / 半径 / 截断等级 / 产气参数 | `DEFAULT_SETTINGS["fh"]["kinds"]` 与 `spawn_weights`（键 `hf/hcl/hbr/hi/cl2`）；`GameModel._resolve_pair` 按 `mode="gas"` 或爆炸分支处理 |
| 危险品频率、上限与效果参数 | `DEFAULT_SETTINGS["hazards"]`：`weights / max_active / spawn_delay / spawn_interval` 与各子项 `alkali/p4/mg/na2o2/ng/mn2o7/cro3/fire/cloud` |
| 对手蛇数量、长度、速度、成长与剪断得分 | `DEFAULT_SETTINGS["opponent"]`；离子种类与强弱在 `chemistry.OPPONENT_IONS` 与 `OPPONENT_ION_ORDER` |
| 默认配方 / 默认粒子数 / 默认星星数 / 默认偏好 | `config_store.py` 的 `DEFAULT_RECIPE`、`DEFAULT_PROFILE` |
| 新增/调整可吃基团（得分、主/侧链、位阻、温度、压力、效果、颜色） | `DEFAULT_SETTINGS["groups"]` 与 `spawn.food_weights`；同步在 `i18n.py` 的 `g.<ID>` 词条、`sprites.GROUP_BRANCHES`（侧链 3D 球簇形态）中补充 |
| 新增强基团（一级/二级） | `DEFAULT_SETTINGS["strongs"]`：`label/tier/color` 与 `spawn.strong_weights`；`tier=2` 即二级截断 |
| 新增皮肤 | `chemistry.SKINS` 增加 `{id, color}` 条目、`sprites.MOLECULE_HEADS` 增加 `id -> {"atoms": [(x, y, r, color), ...]}` 分子模型，并在 `i18n.py` 添加 `skin.<id>.name` 与 `skin.<id>.desc`（`test_i18n`/`test_ui` 会校验齐全） |
| 新增药剂 | `chemistry.REAGENTS` 与 `DEFAULT_RECIPE` 增加同 id 条目，并在 `i18n.py` 添加 `reagent.<id>.name` |
| 音效映射 | `audio.SOUND_FILES`（事件名 → `assets/sounds/` 下文件名；`test_audio` 断言 12 个） |
| 界面文案 | `i18n.TEXTS`（每个 key 必须同时提供 `zh` 与 `en`） |
| 默认音量 | `settings.json` 的 `audio.volume`（0.0–1.0） |

### 8.2 屏幕与窗口

- 默认 1280×800。界面按 1280×800 固定坐标布局；修改 `display.width/height` 仅窗口变化，不推荐随意改（布局未做自适应）。

## 9. 测试方案

### 9.1 自动化测试（`python -m pytest -q`，当前 182 passed）

| 测试文件 | 数量 | 覆盖内容 |
| --- | --- | --- |
| `test_game_model.py` | 114 | 移动/转向缓冲/禁止反向、撞墙/撞自身/允许进尾格、吃各类食物与主侧链标记、20 种基团表与新基团得分/附着/压力/温度效果、催化×2 与加速、护盾抵消、一级随机截断上下界与 HBr/HI 自定义比例、二级截断+消耗逐跳扣尾与吃食物解除、节点降温公式/保护/冷却重生、温度夹取与压力累积/回落/减速/满载扣尾、5 种成对反应（靠拢/吸附/引信/爆炸半径与等级/Cl₂ 气体云/重生）、开局 2 条对手蛇生成/离子序列保证强离子/移动/成长到上限/剪断强离子夺尾并计分/撞弱键被反噬截断与冷却/护盾/重生、7 类危险品（碱金属爆燃+火焰区、Mg 爆闪不致命、P₄ 引信与高温自燃、Na₂O₂ 氧气云减速无伤、NG 近炸引信、Mn₂O₇ 接触小爆+消耗、CrO₃ 接触二级+压力）、火焰/气体云/爆炸特效衰减、位阻拥挤判定/锁定/张力/扣尾/解除、达标胜利（分数/长度）与继续无尽、预注入基团、事件队列、随机生成约束 |
| `test_app_flow.py` | 19 | 无头驱动 `App`：启动入菜单、5 场景渲染冒烟、菜单键鼠导航与退出、语言/静音切换并跨重启持久化、蛇头选择（选卡/长度夹取/注入/出发写偏好并开局）、溶液调配（实时预览/返回回滚/保存/重置/药剂夹取/星星数量夹取与保存/配方换行）、暂停/继续/结束/重开按钮与快捷键、失败结算写最高分与新纪录、结算重开/返回、达标提示 Enter 继续无尽 / E 结算、暂停返回不保存、方向键/全局快捷键、鼠标指向入队转向 |
| `test_ui.py` | 12 | 上下标 run 切分与宽度测量、富文本锚点与像素输出、阴影/锚点、面板/进度条比例与夹取、按钮悬停/点击/禁用/自定义文本、字体缓存清理、蛇头与苯环绘制、球体表面缓存与球棍绘制、14 套分子蛇头全皮肤全方向覆盖与未知皮肤兜底、全部侧链基团分支球簇绘制与零向量兜底 |
| `test_background.py` | 11 | 默认配方/粒子数/星星数、异常偏好容错、颗粒与星星夹取复用、配方清洗、混色与温度偏移一致、粒子漂移回绕、搅拌仅影响半径内颗粒、渲染渐变与温差色调、闪烁四芒星像素影响、不修改入参 |
| `test_audio.py` | 4 | 资源文件齐全、加载 12 个音效与静音/音量夹取、目录缺失降级、混音器不可用降级（monkeypatch） |
| `test_config_store.py` | 10 | 默认文件生成（含 V1.1 新默认值）、部分字段合并、损坏备份 `.bak` 重建、保存重载、偏好夹取（星星 0–80）、V1.0 旧配方迁移与 `stars` 补齐、偏好往返、最高分只增不减、`deep_merge` 不修改入参 |
| `test_chemistry.py` | 8 | 颜色换算/夹取/插值/明暗、数据表完整性（14 皮肤、12 药剂、7 对手离子、2 强离子、危险品配色）、混色（纯水/加药偏移/忽略非法值）、冷热因子区间、温度偏移方向 |
| `test_i18n.py` | 4 | 所有 key 同时含非空 zh/en、除符号外 zh≠en、查找与格式化、切换与未知语言回退、配置中的皮肤/药剂/基团均有词条 |

测试约定：

- `tests/conftest.py` 在导入 pygame 前设置 `SDL_VIDEODRIVER=dummy`、`SDL_AUDIODRIVER=dummy`、`PYGAME_HIDE_SUPPORT_PROMPT=1`，所以 `pytest` 不会弹窗、不占用声卡。
- `test_app_flow.py` 每个用例用 `tmp_path` 作为 `data_dir`，互不污染；不写入仓库 `data/`。
- 无头截图/冒烟脚本（不作为仓库文件提交）同样设置 dummy 驱动，用 `App.step(dt)` + `pygame.image.save` 导出各场景画面用于目视检查。

### 9.2 手动试玩清单（对应需求）

| 步骤 | 操作 | 预期 |
| --- | --- | --- |
| 启动 | 双击 `start_game.bat` 或 `python -m src.main` | 出现 1280×800 窗口，背景为偏紫的分层晶体溶液色、柔光光斑、晶面短划、漂浮反光颗粒与闪烁四芒星，菜单显示最高分与球棍碳链装饰 |
| 菜单 | 点击各按钮 / ↑↓ + Enter | 开始游戏→蛇头选择；溶液调配→调配界面；语言/音效切换并即时反映在按钮文字；退出关闭窗口 |
| 蛇头选择 | 浏览 14 张卡片（点击切换）、+/− 调长度 3–8、选注入基团、点「出发」或 Enter | 右侧预览为对应分子的空间填充模型（P₄ 四面体、CH₄、CO₂、NH₃、C₆₀、MnO₄⁻ 等）与说明；进入游戏后蛇头模型、碳链配色、长度、尾节注入基团与得分与选择一致；重开沿用该配置 |
| 溶液调配 | 点 +/− 改 12 种药剂用量、颗粒密度与星星数量；按住鼠标拖动搅拌；「保存并返回」/「重置」/「返回」 | 背景底色、颗粒与星星实时变化（偏紫调和）；拖动处颗粒被带动并播放搅拌音效；保存后回菜单保持新配方/星星数；直接返回则回滚 |
| 移动与一体化碳链 | 方向键/WASD、移动鼠标指向、手柄 | 蛇头按方向前进，支持最多 2 次转向缓冲，不可 180° 掉头；球棍原子链平滑滑动，转弯处键角弯折、尾端渐细；分子蛇头始终随方向旋转且眼睛朝前 |
| 吃食物 | 依次吃主链基/侧链基/效果基（含 NH₂、COOH、NO₂、SO₃H、i-Pr、t-Bu 等） | 得分/长度/温度/压力按表变化；侧链基以 3D 小球簇从链侧交替伸出（Ph 为六元环球簇）；NH₂/COOH/SO₃H/PO₃H₂ 降低压力条，NO₂ 升温；Cat 金色描边+倒计时、得分翻倍；Buf 绿色护盾环 |
| 强基团 | 撞 F/Cl/H/Br/I 与红色 Ox | 普通强基团随机切掉 30%–50% 尾节；Ox 切 50% 并出现“消耗中”倒计时且整条碳链泛红脉动，5 秒内每 0.5 秒少 1 节，吃任一食物解除；有护盾时只消耗护盾 |
| 成对反应 | 观察虚线连接的两点靠拢；靠近后停留或让身体在圈内；留意不同标签（H···F、H···Cl、H···Br、H···I、MnO₂···HCl） | 靠拢吸附后点燃引信并闪烁警示圈；HF 0.60 s/半径 3.0/二级，HCl 0.45 s/2.2/一级，HBr 0.40 s/2.0/一级 35–50%，HI 0.30 s/1.6/一级 40–50%；MnO₂+HCl 不爆炸，在中心生成黄绿色 Cl₂ 云约 3 s，蛇头进入后进入 5 s 消耗状态；爆炸命中蛇头直接失败（护盾可挡一次），仅命中身体按等级截断；4 s 后补新配对 |
| 危险品 | 观察场上的圆形徽标（Na/K/Na₂O/K₂O、Mg、P₄、Na₂O₂、NG、Mn₂O₇、CrO₃）及外圈倒计时弧/警示圈 | 碱金属/氧化物预警 0.9 s 后爆燃（半径 2.0、一级、升温 +12）并留下约 2 s 火焰区，站进火区持续升温且每 0.5 s 掉 1 节；Mg 0.8 s 后白屏爆闪（半径 1.5、升温 +8、灼掉 1 节但不致命）；P₄ 3 s 引信或温度 ≥ 40 °C 时自燃生成白烟与火焰；Na₂O₂ 1.0 s 后放出 O₂ 气泡云（云内减速无伤）；NG 靠近 4 格内点燃 0.35 s 引信后爆炸（2.4、一级、升温 +6）；Mn₂O₇ 撞上即小爆（1.8、一级）并进入 5 s 消耗；CrO₃ 撞上即二级截断且压力 +15；场上最多 2 个，被消耗后约 7 s 补货 |
| 对手蛇 | 开局即观察多色球棍离子蛇（Na⁺/K⁺/Cl⁻/NO₃⁻/SO₄²⁻/MnO₄⁻/Cr₂O₇²⁻）；用蛇头撞向高亮键/强离子 | 2 条对手蛇 6–8 节、每 0.24 s 移动一格、每 7 s 长 1 节至 14 节；强离子前有橙金高亮键与脉动圈；撞上强离子格（非头部）即从该处剪断，后半段接到自己链尾并得分；撞到弱离子或对手头部则自己被一级截断、对手不变且 1.5 s 内不再判定；护盾可挡反噬；对手被剪到 < 2 节则消失并在 4 s 后重生 |
| 节点 | 穿过青色六边形向下箭头节点 | 温度按公式降到 20–60 区间、压力清零、出现“保护”标签 3 秒；节点消失 20 秒后重生 |
| 温度/压力 | 离开 20–60 区间停留 | 压力条上升；≥50 速度明显变慢；满 100 每秒掉 1 节；回到区间内压力回落、背景渐变回配方色；吃减压基团可快速降压 |
| 空间位阻 | 相邻两节都带有侧链（如连续吃两个 OH，或 Ph/i-Pr/t-Bu 相邻）后频繁转弯 | 相邻侧链球簇闪红预警；HUD 出现“位阻张力 n/3”；转向后需直行 2 格才解除；锁定期内强行转向张力 +1，达 3 时掉 1 节并解除 |
| 达标 | 得分 ≥ 30 或长度 ≥ 25 | 弹出「碳链达标！」层；Enter 继续无尽（不再重复弹出），E 进入结算且徽章为「已达标」 |
| 暂停/结算 | Space/P/Esc 暂停；R 重开；E 结算；返回菜单；失败后 R / Esc | 暂停冻结画面；结算显示分数/最高分/最终长度/结束原因/新纪录；失败与结算更新最高分，暂停返回菜单不更新 |
| 双语/静音 | 任意场景按 L / M | 全部界面文字中英切换；音效静音/恢复；重启后保持 |
| 存档 | 删除 `data/`，或只删除 `data/settings.json`，或写入损坏 JSON 后启动 | 自动重建 V1.1 默认配置；损坏文件被备份为 `.bak`；V1.0 旧 `profile.json` 自动迁移并保留旧配方用量；游戏正常启动 |

## 10. 常见问题 & 排错表

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| `pip install pygame` 在 Python 3.14 编译失败 | 官方 pygame 暂无 cp314 轮子 | 使用 `pygame-ce>=2.5.8,<3`（`import pygame` 不变，本项目已配置） |
| `ModuleNotFoundError: No module named 'src'` | 未在项目根目录运行或直接运行了 `src/main.py` 之外的路径 | 在项目根目录执行 `python -m src.main` 或 `python src/main.py`（入口会把根目录加入 `sys.path`） |
| 启动无声音 | 无音频设备/混音器初始化失败，或按了 M 静音，或 `audio.volume=0` | 查看菜单“音效：开/关”；`AudioManager` 在不可用时自动静默降级，不会崩溃；确认 `assets/sounds/*.ogg` 存在 |
| 中文显示为方框 | 系统缺少中文字体（非中文 Windows / 精简系统） | 安装微软雅黑/黑体/SimSun 等中文字体；或按 `L` 切英文界面 |
| 化学式里的下标显示为方框 | 中文字体缺 Unicode 上下标字形（如 `₄`、`²⁺`） | 已由 `ui._render_scripted` 自动降级排版（缩小并偏移的普通数字），无需额外字体 |
| `pygame.error: Invalid font (font module quit since font created)` | `pygame.quit()` 后字体模块重置，但 `ui._font_cache` 仍持有旧字体（多见于二次创建 `App` 的测试） | `App.__init__` 与 `App.close` 已调用 `ui.clear_font_cache()`；自建 pygame 生命周期时同样在 `pygame.init()` 后清理字体缓存 |
| 窗口能开但画面卡顿 | 帧率过高/后台程序抢占；或 `display.fps` 被改得过大 | 使用默认 `fps=60`；`App.run` 用 `clock.tick(fps)` 限帧 |
| 配置或存档损坏导致数值异常 | JSON 被手动改坏 | 删除对应 `data/*.json` 重新生成；损坏文件会自动备份为 `*.bak`；`profile.json` 读取时会夹取范围 |
| 改了 `settings.json` 没生效 | 文件位于错误的 `data/` 目录，或 JSON 语法错误被当作损坏备份重建 | 确认是项目根的 `data/settings.json`；查看是否出现 `settings.json.bak`；重启游戏 |
| 从 V1.0 升级后没有新危险品/对手蛇，或数值仍是旧版 | 旧 `data/settings.json` 与默认值 `deep_merge` 时，旧字段覆盖了同名新默认值（如旧 `fh.fuse_time/blast_radius`、旧 `opponent.spawn_length/steal_*`） | 删除 `data/settings.json` 后重启，即按 V1.1 默认值重新生成；`profile.json`/`highscore.json` 不受影响 |
| 想恢复默认设置/最高分 | — | 删除 `data/settings.json`（恢复默认参数）、`data/profile.json`（默认中文/石墨/石墨配方）、`data/highscore.json`（清零最高分） |
| `pytest` 报 `no display name and no $DISPLAY environment variable` 或弹窗 | 未设置 SDL dummy 驱动 | 直接运行 `python -m pytest -q`（`tests/conftest.py` 已自动设置）；自写脚本需在导入 pygame 前设置 `SDL_VIDEODRIVER=dummy`、`SDL_AUDIODRIVER=dummy` |
| 手柄无反应 | 系统未识别或手柄未连接 | 键盘/鼠标不受影响；确认 `pygame.joystick.init()` 可用（异常已捕获） |

## 11. 版本变更记录

| 版本 | 日期 | 改动内容 |
| --- | --- | --- |
| **v1.1.0** | 2026-12-14 | V1.1 内容与视觉升级：① 晶体/珠光质感溶液背景（分层渐变 + 柔光光斑 + 晶面短划 + 升级反光颗粒 + 闪烁四芒星），药剂扩至 12 种、新增星星数量调节（0–80，默认 55）与 V1.0 配方迁移，重绘开始菜单；② 一体化球棍碳链（平滑插值、弯折、尾端收细、消耗泛红、主链标签、侧链 3D 球簇左右交替且拥挤闪红）与 14 套空间填充分子蛇头（新增 P₄、CH₄、CO₂、NH₃、C₆₀、MnO₄⁻，眼睛指示方向）；③ 可吃基团扩至 20 种（新增主链 C₃H₇ 与侧链 NH₂/COOH/SO₃H/NO₂/CHO/CN/SH/C₂H₃/i-Pr/t-Bu/PO₃H₂，可带降压/升温效果）；④ 成对反应扩至 5 种（H+F/Cl/Br/I 各有不同引信/半径/截断等级，MnO₂+浓 HCl 产 Cl₂ 气体云致消耗）；⑤ 新增 7 类危险品与火焰区、气体云系统（Na/K/Na₂O/K₂O 爆燃+火焰、Mg 爆闪、P₄ 自燃白烟、Na₂O₂ 氧气云减速、NG 近炸、Mn₂O₇ 接触小爆+消耗、CrO₃ 接触二级+压力）；⑥ 对手蛇重做：开局 2 条 6–8 节无机离子蛇，成长至 14 节，强离子（MnO₄⁻/Cr₂O₇²⁻）前高亮弱键，命中即可剪断并夺取尾段计分，非剪断碰撞反噬玩家一级截断（1.5 s 冷却），4 s 重生，移除旧“偷尾”机制；⑦ 文档、测试（182 passed）与版本号更新至 1.1.0 |
| **v1.0.0** | 2026-12-14 | 首个正式版本：完成《碳链》全部 V1.0 功能——纯逻辑规则引擎（基团主/侧链连接、逐级加速、分级截断 + 消耗、FH 靠拢爆炸、无机离子对手蛇夺长、降温减压节点、温度/热应力、空间位阻精简版、催化/护盾、达标胜利与无尽模式）；5 个场景（开始菜单 / 蛇头选择 / 溶液调配 / 游戏进行+暂停/达标覆盖层 / 结算）；8 套显色皮肤与 6 种药剂调配背景（颗粒 + 玻璃棒搅拌 + 温度连续渐变）；中英双语、12 个 CC0 音效 + 静音；JSON 配置/偏好/最高分存档；125 条 pytest 自动化测试；black + ruff 全通过；需求文档与开发文档 |
| 计划 v1.2 | — | 双键刚性与顺反异构、熔融区/结晶与黄金雨事件、螯合夺长、裂解回收、局部精细位阻、焰色图鉴、PyInstaller 打包 exe（详见需求文档第 9 节） |
