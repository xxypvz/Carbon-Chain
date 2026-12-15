# 《碳链》开发文档

> 对应版本：V1.1.0（2026-12-14），工作区另含未发布的「第三批」（组合反应 / 中毒 / 延迟引信与连锁引爆 / 易燃与燃烧 / 三态相变与析晶） · 需求文档见 [requirement.md](requirement.md)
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
    GM -->|temp / saturation_fraction| A2[App.bg_temp / App.bg_sat]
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
    App.render():   background.render(screen, temp=bg_temp, saturation=bg_sat) + scene.render(screen)
    pygame.display.flip()
```

- `GameScene.update` 在 `running` 状态下：先处理暂停/结算覆盖层 → 按 `control_mode` 轮询对应输入（仅鼠标方案读取鼠标位置、任何方案都可读取手柄左摇杆）→ `model.update(dt)` → 消费事件（含 `win` / `milestone`）→ 同步 `app.bg_temp = model.temp` 与 `app.bg_sat = model.saturation_fraction`（过饱和浑浊程度）；`pause`/`game_over`/`win_pending` 及 `on_enter` 把 `app.bg_sat` 清零。
- `win_pending` 状态（仅达标模式达标后）模拟冻结（不推进 `model.update`），显示约 0.9 s 的「碳链达标！」横幅且忽略转向/确认按键，`_finish_timer` 归零后自动 `settle_game` 按胜利结算。
- `game_over` 状态下播放约 `result_delay=0.65s` 的震动/浮动文字后调用 `app.settle_game(model)` 切到结算场景。
- 无尽模式越过达标线只触发一次 `milestone` 事件：显示 2.2 s 的金色提示条「达标里程碑达成！」并播放胜利音效，`model.state` 保持 `running`。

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
| 应用调度 | `src/modules/app.py` | 初始化 pygame、加载配置/偏好/各模式最高分、构建 5 个场景、主循环、全局快捷键、结算按模式写分 | `App(data_dir, settings, profile)`、`switch(name, **kw)`、`start_game(initial_length=None, injected_group=None, mode=None, control_mode=None, difficulty=None, custom=None)`、`settle_game(model, save=True)`、`handle_event(e)`、`step(dt)`、`run(max_frames=None)`、`close()`、`toggle_language()`、`toggle_mute()`；属性 `highscores: dict[str, int]` |
| 规则引擎 | `src/modules/core/game_model.py` | 全部玩法规则（纯 Python，无 pygame）：移动、吃食物、截断、消耗、5 种成对反应（卤化氢爆炸 / 制氯气）、12 类危险品（含高能结合 HE 与杂质区、干冰 CO₂、液溴、燃气、SO₂/H₂S/CO 有毒气体）与火焰/气体云/液池/盐晶、开局离子对手蛇（剪断强键夺尾 / 撞击解体掉落可吃离子与易爆掉落，3 档 AI 躲避 + 转向惯性）、难度预设与自定义参数合并、爆炸幅度缩放、节点、温度/压力、位阻、催化/护盾、达标/无尽模式胜负；第三批：组合反应（4 s 时间窗 + 链尾相邻双触发）、中毒（0–100 毒性、两级减速/扣尾、`poison` 失败）、延迟引信（PEROX/AZIDO 随身引信）与链式引爆（`PendingBurst` 0.3 s 延迟 + 连锁加分）、易燃/燃烧（乙醇助燃、蛇身着火扣尾）、三态相变（干冰升华产 CO₂ 云、液溴铺展/蒸发、有毒气体泄漏）与析晶（浓度/温度饱和度、盐晶生成与溶解） | `GameModel(settings, rng=None, initial_length=None, injected_group=None, mode="goal", difficulty="normal", custom=None)`；属性 `mode`（`goal`/`endless`）、`difficulty`（`easy`/`normal`/`hard`/`custom`）、`custom`（自定义参数或 `None`）、`blast_scale`、`state`（`running`/`win_pending`/`game_over`）、`head/length/won/crowded/in_impurity/current_speed/consume_remaining`、`toxicity/poison_tick/fuse_kind/fuse_timer/flammable_timer/burning_timer/conc`、`toxicity_level/supersaturated/saturation_limit/saturation_fraction`；方法 `queue_direction`、`update(dt)`、`pop_events()` |
| 配置与存档 | `src/modules/config_store.py` | 默认配置 `DEFAULT_SETTINGS`/`DEFAULT_PROFILE`/`DEFAULT_RECIPE`、常量 `MODES`/`CONTROL_MODES`/`DIFFICULTIES`/`DIFFICULTY_CHOICES`、`difficulties` 三档难度预设（危险品权重含第三批 `dryice/br2/fuel/toxic`）、自定义难度旋钮 `CUSTOM_DEFAULTS`/`CUSTOM_RANGES` 与 `sanitize_custom`/`custom_overrides`；第三批默认值 `reactions`/`toxicity`/`delayed`/`flammable`/`phase`、危险品 `dryice/br2/fuel/toxic` 参数、22 种基团（新增 `PEROX/AZIDO`）；JSON 读写、深度合并、损坏备份 `.bak`、偏好夹取（含 V1.0 配方迁移、模式/难度/操控方式/自定义参数校验）、分模式最高分与旧版单一最高分迁移 | `load_settings`、`save_settings`、`load_profile`、`save_profile`、`load_highscores`、`save_highscore(score, data_dir, mode="goal")`、`deep_merge`、`sanitize_custom(raw)`、`custom_overrides(custom, base)`、`settings_path`/`profile_path`/`highscore_path` |
| 化学数据与配色 | `src/modules/chemistry.py` | 14 套皮肤 `SKINS`、12 种药剂 `REAGENTS`、7 种对手离子 `OPPONENT_IONS`（含强离子）与序列 `OPPONENT_ION_ORDER`、危险品与云/池配色 `HAZARD_COLORS`（含 HE、CO₂、Br₂、燃气、SO₂、H₂S、CO）、溶液混色、温度偏移、颜色工具 | `mix_solution_color(recipe)`、`shift_color_for_temperature(...)`、`lerp_color`、`lighten`、`darken`、`cold_factor`、`heat_factor`、`hex_to_rgb` |
| 多语言 | `src/modules/i18n.py` | `TEXTS` 中英词条字典；`Translator` 查找、`{name}` 格式化、切换 | `Translator(lang="zh")`：`t(key, **kwargs)`、`toggle()`、`set_language(lang)`、`has(key)` |
| 通用 UI | `src/modules/ui.py` | 字体缓存、富文本（上下标降级）、面板、进度条、按钮 | `get_font`、`draw_text`、`text_width`、`draw_panel`、`draw_bar`、`Button`、`clear_font_cache` |
| 矢量小图 | `src/modules/sprites.py` | 14 套空间填充分子蛇头（带朝向小眼睛）、带高光的球棍原子球/键、侧链 3D 球簇、苯环；表面缓存 | `draw_molecule_head(...)`、`draw_sphere(...)`、`draw_bond(...)`、`draw_group_branch(...)`、`draw_snake_head(...)`、`draw_benzene(...)`、`sphere_surface(...)`、`clear_caches()`；`MOLECULE_HEADS`、`GROUP_BRANCHES` |
| 音效 | `src/modules/audio.py` | 加载 `assets/sounds/*.ogg`，静音/音量，失败静默降级 | `AudioManager(volume, muted, sound_dir)`：`play(name)`、`toggle_muted()`、`set_muted`、`set_volume`；`SOUND_FILES` |
| 溶液背景 | `src/modules/background.py` | 底色 = 12 种药剂加权混色 + 温度连续偏移；分层渐变 + 柔光光斑 + 晶面短划；反光颗粒漂浮/回绕；闪烁四芒星；玻璃棒搅拌；持续升腾的雾气与气泡（`Vapor`，纯视觉装饰，仅在 `update` 中生成，最多 `VAPOR_MAX=28` 个，每 `VAPOR_INTERVAL=0.22 s` 补 1 个）；过饱和泛白浑浊薄雾与悬浮晶核闪光（`saturation` 0–1 加深，随 `App.bg_sat` 传入） | `Background(settings, profile, width, height, seed)`：`apply_profile`、`set_recipe`、`set_particles`、`set_stars`、`update(dt)`、`stir(cx, cy, dx, dy)`、`base_color(temp=None)`、`render(surface, temp=None, saturation=0.0)`；`Vapor`、`VAPOR_MAX`、`VAPOR_INTERVAL` |
| 场景基类 | `src/modules/scenes/base.py` | 场景接口：`on_enter` / `handle_event` / `update` / `render` | `Scene` |
| 开始菜单 | `src/modules/scenes/menu.py` | 渐变发光标题、玻璃拟态面板、双模式最高分金色徽章（`达标最高 X · 无尽最高 Y`，长度不足自动缩字号）、5 个玻璃质感按钮、主视觉碳链（匹配偏好皮肤）与 3D 球棍苯环/药剂色气泡装饰、键鼠导航 | `MenuScene` |
| 蛇头选择 | `src/modules/scenes/skin_select.py` | 14 张空间填充模型皮肤卡（名称顶部居中、长名自动缩字号）、科学依据说明、初始长度 3–8、预注入基团、两行选择器（第一行：模式 达标/无尽 + 难度 轻松/标准/挑战/自定义；第二行：操作 方向键/WASD/鼠标 + 当前难度一句说明）、自定义难度弹窗（12 旋钮 `−`/`+` 步进、重置默认、完成，打开时屏蔽底层控件，`Esc`/`Enter` 关闭）、出发写偏好 | `SkinSelectScene`、`INJECT_OPTIONS`、`CUSTOM_ORDER` |
| 溶液调配 | `src/modules/scenes/mixing.py` | 12 种药剂用量 0–5、颗粒密度 0–80、星星数量 0–80、配方即时预览、玻璃棒拖动搅拌、保存/重置/返回回滚 | `MixingScene` |
| 游戏场景 | `src/modules/scenes/game_scene.py` | 场地与 HUD 绘制（右侧温度/热应力/毒性三行仪表 `label_x=832, bar_x=908, bar_w=236`；状态胶囊单行排于最高分右侧、最多画到 x=824：催化/护盾/消耗/位阻/保护/杂质/引信/燃烧或易燃/轻度·重度中毒/析晶中）、一体化球棍碳链与分子蛇头动画、食物/强基团类别角标、离子掉落物与杂质区绘制、危险品/火焰/气体云/闪光/液溴液池/盐晶/干冰/引信倒计时弧/燃烧火焰/爆闪绘制、暂停/达标横幅/里程碑提示条覆盖层、分方案输入处理、事件 → 音效/浮字/震动（含第三批组合反应、暴沸、中毒、引信、连锁、燃烧、升华、液池、析晶等事件文案），同步 `app.bg_sat` | `GameScene` |
| 结算场景 | `src/modules/scenes/result.py` | 按模式区分徽章（达标金 / 无尽挑战蓝 / 失败灰蓝）、得分/新纪录、对应模式最高分、最终长度、结束原因、重开/返回 | `ResultScene` |

## 4. 数据结构设计

### 4.1 `GameModel` 内部数据

| 结构 | 字段 | 含义 / 取值 |
| --- | --- | --- |
| `Segment` | `x, y: int`；`group: str \| None` | 节段所在格；该节附着基团 ID（主链 `CH3/C2H5/C3H7`，侧链 `OH/C6H5/NH2/...`，或效果食物标签），空为 `None`。`segments[0]` 为蛇头（初始端），`segments[-1]` 为尾端 |
| `FieldItem` | `kind, type_id, x, y` | `kind="food"`（`type_id` 为 `groups` 键）或 `kind="strong"`（`type_id` 为 `strongs` 键） |
| `FhPair` | `fx, fy, hx, hy: float`；`fuse: float`；`kind: str` | 成对反应物两点的浮点格坐标；`fuse < 0` 表示靠拢中，否则为剩余引信秒数；`kind` ∈ `hf/hcl/hbr/hi/cl2` |
| `ExplosionFx` | `x, y, radius: float`；`ttl, total: float`；`source: str` | 仅渲染用的爆炸/闪光环（向外扩张并淡出），`source` 标记爆炸来源 |
| `GasCloud` | `kind, x, y, radius, ttl, total`；`vx, vy: float` | 气体云：`cl2`（氯气，蛇头进入触发消耗）、`smoke`（P₂O₅ 白烟，纯视觉）、`o2`（氧气，云内减速无伤害；燃烧时加速掉尾）、`co2`（干冰升华，云内减速 ×0.8、无毒、灭火并熄灭蛇身燃烧）、`fuel`（燃气云，被火/爆炸/镁闪/燃烧蛇头接触 0.3 s 后爆燃）、`br2`（溴蒸气，有毒气体）、`so2/h2s/co`（有毒气体，入云累积毒性并减速）；带漂移速度 |
| `FireZone` | `x, y, radius: float`；`ttl, total: float` | 燃烧区：蛇头在范围内每秒升温并每 0.5 s 灼掉 1 节尾 |
| `HazardItem` | `kind, type_id: str`；`x, y: int`；`timer: float` | 危险品：`timer > 0` 为倒计时（预警/引信），`timer < 0` 等待接触或靠近触发；`kind` 含 `alkali/mg/p4/na2o2/ng/mn2o7/cro3/he` 及第三批 `dryice`（固体干冰，初始 `timer=life` 18 s 自然升华）、`br2`（液溴，预警 1 s 后铺展为 `LiquidPool`）、`fuel`（燃气，预警 1 s 后放出 `fuel` 漂移云）、`toxic`（SO₂/H₂S/CO 有毒气体，预警 1 s 后放出同名漂移云） |
| `NodeState` | `x, y: int` | 降温减压节点所在格 |
| `OpponentSnake` | `cells: list[tuple[int,int]]`；`ions: list[str]`；`direction`；`move_acc, grow_acc: float`；`growing: int`；`turn_straight: int` | 无机离子蛇：`cells[0]` 为头，`ions` 与 `cells` 等长记录每节离子类型；`growing` 为待增长节数；`turn_straight` 为转向惯性剩余强制直行步数（转弯后置为 `turn_inertia`，直行一步减 1） |
| `DropItem` | `ion: str`；`x, y: int`；`score, grow: int`；`fuse, total: float` | 对手蛇解体后的可吃离子掉落：`fuse < 0` 为安全掉落（普通离子，默认 `score=1, grow=1`）；`fuse >= 0` 为带引信的易爆掉落（强离子，默认 `score=2, grow=1, fuse=total=1.8`），吃掉即拆除引信，引信归零后在原地爆炸 |
| `Impurity` | `x, y, radius, ttl, total: float` | 高能结合在催化期间引爆产生的杂质区（圆形，浮点格坐标）；`ttl` 随时间递减归零移除；蛇头在任一杂质区内即 `in_impurity=True`（减速且终止催化），最多保留 `MAX_IMPURITIES=12` 个（超出移除最早的） |
| `LiquidPool` | `x, y, radius, max_radius, ttl, total: float` | 液溴液池（`model.pools`）：由 `br2` 危险品预警结束后生成，半径从 `pool_start_radius=0.8` 在 `pool_spread_time=1.5 s` 内线性扩展到 `pool_radius=1.8`（均乘 `blast_scale`），`ttl=8.0 s`；蛇头在池内每 `corrode_interval=0.5 s` 扣 `tail_loss=1` 节并每秒累积 `toxicity_per_sec=8` 毒性；温度 ≥ `vapor_temp=50` 或被火焰/爆炸接触时蒸发为 `br2` 毒云（`vapor_radius=2.2, vapor_ttl=2.8`）并移除液池 |
| `SaltCrystal` | `x, y: int` | 过饱和析出的可食盐晶（`model.crystals`，最多 `phase.crystal_max=4` 个）：占用格子；吃下 `+crystal_score=3` 分、增长 `crystal_grow=1` 节、浓度 `−crystal_conc=8`；当 `conc + dissolve_margin(8) < saturation_limit` 时全部溶解消失 |
| `PendingBurst` | `kind, x, y: float`；`timer, total: float`；`chained: bool`；`target: Any` | 连锁引爆队列（`model.pending_bursts`）：`kind` ∈ `drop/ng/fuel/dryice`；由爆炸波及易爆掉落、NG 危险品、燃气云或干冰时以 `chain_delay=0.3 s` 延迟入队（入队瞬间源头即被移除/蒸发，干冰立即升华、液池立即蒸发）；`timer` 归零后执行二次爆燃，`chained=True` 时额外 `+chain_score(2)` 分并发 `explode`/`chain` 事件 |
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
| `explode` | `x, y, radius, source, tier` | 浮动对应来源文案（氢氟/氯化氢/溴化氢/碘化氢/碱金属/硝化甘油/七氧化二锰/高能结合/易爆离子/**过氧基/叠氮基/燃气**），爆炸音效，震动 0.45，爆炸环（`EXPLODE_TEXT`/`EXPLOSION_COLORS` 含 `peroxide/azide/fuel`） |
| `gas` | `gas, x, y, radius, ttl`（溴蒸气蒸发可带 `cause`：`heat`/`blast`） | 氯气 / 氧气 / 白烟 / **CO₂ 冷雾 / 燃气 / 溴蒸气 / 二氧化硫 / 硫化氢 / 一氧化碳** 提示与音效（`GAS_TEXT`/`CLOUD_STYLES` 含 `co2/fuel/br2/so2/h2s/co`），震动 0.10 |
| `fire` | `x, y, radius, ttl, source` | 浮动“起火！”，音效与轻微震动 |
| `flash` | `x, y, radius, ttl` | 镁条爆闪：全屏白光覆盖 `ttl` 秒 + 提示“镁光爆闪！”，爆炸音效，震动 0.30 |
| `burn` | `amount, x, y`（可带 `source`：`burning` 蛇身着火 / `mg` 镁光灼伤） | 灼伤掉尾提示与音效，震动 0.14 |
| `combo` | `id, x, y, score, via`（`via` ∈ `window`/`chain`） | 组合反应成功：金色浮动反应式（`combo.<id>` 词条，如 `C₆H₅ + NO₂ → 硝基苯 +4`），特殊进食音效，震动 0.10；`nitrobenzene` 另在其上方追加淡紫“苦杏仁味……”（`ev.bitter_almond`） |
| `boil` | `x, y, amount` | 中和反应时温度已 ≥ 60 → 暴沸：浮动“暴沸！蒸汽灼伤 -N”，截断音效，震动 0.22 |
| `redox` | `x, y` | 氧化还原反应：浮动“MnO₄⁻ 褪色！”，催化音效 |
| `poison` | `level, x, y`（`level` 1=轻度 / 2=重度） | 毒性跨过阈值：浮动“轻度中毒！减速”（绿）或“重度中毒！”（紫），截断音效，震动 0.08 / 0.16；HUD 轻度/重度中毒胶囊、右上毒雾覆盖由 `model.toxicity_level` 驱动 |
| `poison_tick` | `amount, x, y` | 重度中毒每 2 s 扣尾：浮动“中毒 -N 节”，截断音效，震动 0.12 |
| `fuse_start` | `fuse, seconds, x, y`（`fuse` ∈ `peroxide`/`azide`） | 吃到过氧化物/叠氮化物：浮动“过氧基引信启动 x.xs！”/“叠氮基引信启动 x.xs！”，特殊进食音效；HUD“不稳定引信 x.xs”胶囊 + 蛇头倒计时弧 |
| `fuse_disarm` | `reason, x, y`（`reason` ∈ `buffer`/`node`） | 缓冲剂或节点拆弹：浮动“引信已拆除！”，护盾音效 |
| `chain` | `x, y, score` | 连锁引爆加分：浮动“连锁引爆 +2”（金色） |
| `ignite` | `source, x, y`（`source` ∈ `fire`/`mg`/`fuel`） | 易燃蛇头被点燃：浮动“引燃！”，爆炸音效，震动 0.24；HUD“燃烧 x.xs”胶囊（有燃烧时不再显示“易燃”） |
| `extinguish` | `reason, x, y`（`reason` ∈ `co2`/`cool`/`node`/`timeout`） | 火焰熄灭：浮动“火焰熄灭”（淡蓝） |
| `sublimate` | `x, y` | 干冰升华：浮动“干冰升华！”，点击音效；随后 `gas(co2)` |
| `pool` | `x, y, radius, ttl` | 液溴铺展成池（`radius` 为最终半径）：浮动“液溴泄漏！”，截断音效，震动 0.16 |
| `corrode` | `amount, x, y` | 液溴池腐蚀掉尾（每 0.5 s）：浮动“液溴腐蚀 -N”，截断音效，震动 0.12 |
| `crystal` | `x, y` | 过饱和析出盐晶：浮动“盐晶析出！”，催化音效 |
| `dissolve` | `x, y, count` | 盐晶回溶：浮动“晶体回溶 ×N” |
| `eat_crystal` | `x, y, score, mult` | 吃下盐晶：浮动“盐晶 +N”，特殊进食音效 |
| `cleave` | `amount, score, x, y` | 剪断对手蛇成功：浮动“剪断 +N 节 +分数”，特殊进食音效，震动 0.16 |
| `opponent_hit` | `x, y` | 撞到弱键或对手头部被反噬截断提示 |
| `eat_drop` | `ion, score, x, y, mult, volatile` | 吃掉对手掉落的离子：浮动“吸收 {符号} +分数”（颜色取该离子配色，易爆掉落混橙红），易爆或 ≥2 分播放特殊进食音效 |
| `shatter` | `x, y, count, volatile, safe` | 对手蛇解体：浮动“离子蛇解体！掉落 N 个离子”，若含易爆掉落追加“其中 M 个易爆！”，截断音效 |
| `impurity` | `x, y, count` | 高能结合催化引爆生成杂质区：浮动“杂质生成！”，截断音效，震动 0.20 |
| `impurity_slow` | `x, y` | 蛇头进入杂质区：浮动“杂质阻碍！减速” |
| `catalyst_blocked` | — | 杂质区终止催化：浮动“催化被杂质终止！”，截断音效 |
| `steric` | `amount` | 位阻张力满扣尾提示，震动 |
| `opponent_spawn` | `x, y` | 对手蛇出现提示 |
| `win` | — | 达标模式达标：播放胜利音效并显示约 0.9 s 的「碳链达标！」横幅，随后自动结算 |
| `milestone` | — | 无尽模式首次越过达标线：播放胜利音效、金色浮动文字「里程碑达成！」与 2.2 s 顶部提示条，对局继续 |
| `game_over` | `reason` | 失败震动与原因，延迟后进入结算；`win_pending` 自动结算不发 `game_over` |

> `game_over.reason` 取值：`wall`（撞墙）、`self`（撞自身）、`length`（长度 ≤ 2）、`explosion`（蛇头在爆炸半径内）、`poison`（毒性达到 100）；主动结束（`E`）为 `None`，达标模式自动结算时 `reason=None`、`won=True`，结算原因文案取 `result.reason_goal`。

### 4.3 规则数值（`DEFAULT_SETTINGS`，运行时由 `data/settings.json` 覆盖）

| 分组 | 关键字段（默认值） |
| --- | --- |
| `display` | `width=1280, height=800, fps=60, cell=32, cols=36, rows=22, hud_height=64, field_x=64, field_y=80` |
| `difficulties` | 三档难度预设，按难度覆盖 `gameplay / opponent / hazards / fh` 的对应字段（未列出的字段沿用顶层）；顶层数值即「无预设时的基准」，`normal` 预设与顶层默认值保持一致。`easy`：`base_speed=5.2, max_speed=12.0, speed_step_every=6`；`opponent.count=2, move_interval=0.26, ai_level=0, turn_inertia=2`；`hazards.max_active=1, initial=0, spawn_delay=5.0, spawn_interval=10.0, weights={alkali:10, mg:8, p4:5, na2o2:8, ng:2, mn2o7:2, cro3:2, he:3, dryice:3, br2:2, fuel:3, toxic:2}`；`fh.max_pairs=1, initial_pairs=0, respawn_delay=6.0, spawn_weights={hf:10, hcl:12, hbr:10, hi:8, cl2:14}`。`normal`：`base_speed=6.0, max_speed=14.0, speed_step_every=5`；`opponent.count=3, move_interval=0.19, ai_level=1, turn_inertia=2`；`hazards.max_active=2, initial=1, spawn_delay=4.0, spawn_interval=7.0`、权重同顶层（12 类，含 `he:5`）；`fh.max_pairs=2, initial_pairs=1, respawn_delay=4.0`、权重同顶层。`hard`：`base_speed=7.0, max_speed=15.0, speed_step_every=4`；`opponent.count=4, move_interval=0.14, ai_level=2, turn_inertia=2`；`hazards.max_active=3, initial=2, spawn_delay=2.0, spawn_interval=5.0, weights={alkali:12, mg:8, p4:8, na2o2:6, ng:8, mn2o7:6, cro3:6, he:8, dryice:5, br2:4, fuel:5, toxic:4}`；`fh.max_pairs=2, initial_pairs=2, respawn_delay=3.0, spawn_weights={hf:14, hcl:16, hbr:14, hi:10, cl2:8}`。三档 `speed_step=1.0`；难度只改这些数值与对手躲避偏好，不改碰撞/剪断/计分/截断规则。第四档「自定义」（`DIFFICULTY_CHOICES`，`difficulties` 里没有 `custom` 预设）不改 `settings.json`，而是由 `CUSTOM_DEFAULTS/CUSTOM_RANGES/sanitize_custom/custom_overrides` 在开局时用 `deep_merge(deep_merge(settings, difficulties["normal"]), custom_overrides(custom))` 生成 `cfg` |
| `gameplay` | `initial_length=4, min_initial_length=3, max_initial_length=8, lose_length=2, base_speed=6.0, speed_step=1.0, speed_step_every=5, max_speed=14.0, win_score=30, win_length=25, blast_scale=1.0, truncate_tier1_min_frac=0.3, truncate_tier1_max_frac=0.5, truncate_tier2_frac=0.5, consume_duration=5.0, consume_interval=0.5, consume_segments_per_tick=1`（`blast_scale` 缩放所有爆炸/火区/闪光半径、烟雾与 O₂ 云半径、杂质区半径及 AI 危险区半径，自定义难度可设 0.5–2.0） |
| `fh` | `max_pairs=2, initial_pairs=1, approach_speed=0.4, min_distance=6.0, max_distance=9.0, respawn_delay=4.0, explosion_fx_time=0.5, spawn_weights={hf:10, hcl:12, hbr:10, hi:8, cl2:8}`；`kinds`：`hf{a:F,b:H,fuse_time:0.60,mode:explosion,blast_radius:3.0,tier:2}`、`hcl{0.45,2.2,tier:1}`、`hbr{0.40,2.0,tier:1,tier1_min_frac:0.35,tier1_max_frac:0.50}`、`hi{0.30,1.6,tier:1,0.40–0.50}`、`cl2{a:MnO2,b:HCl,fuse_time:0.70,mode:gas,gas:cl2,cloud_radius:3.5,cloud_ttl:3.0}` |
| `opponent` | `count=3, length=7, length_jitter=1, max_length=14, move_interval=0.19, ai_level=0, turn_inertia=2, grow_interval=7.0, respawn_delay=4.0, hit_cooldown=1.5, spawn_distance=8, cleave_score=1`（顶层 `ai_level=0` 为无预设时的旧版游走回退；实际对局由难度预设覆盖为 0/1/2、`count` 2/3/4、`move_interval` 0.26/0.19/0.14；`turn_inertia` 为对手每次转向后必须直行的步数）；`drop={safe_score:1, safe_grow:1, volatile_score:2, volatile_grow:1, volatile_fuse:1.8, volatile_radius:1.3, volatile_tier:1, volatile_temp:4.0, volatile_smoke_radius:1.6, volatile_smoke_ttl:1.4, volatile_fire_radius:1.1, volatile_fire_ttl:1.4}`（解体掉落物：安全离子得分/增长与易爆强离子的得分/增长/引信/爆炸半径/截断等级/升温/产物） |
| `hazards` | `max_active=2, initial=1, spawn_delay=4.0, spawn_interval=7.0`；`weights={alkali:10, mg:8, p4:6, na2o2:6, ng:5, mn2o7:4, cro3:4, he:5, dryice:4, br2:3, fuel:4, toxic:3}`（12 类；`alkali` 随机取 Na/K/Na2O/K2O；`toxic` 随机取 SO₂/H₂S/CO）；`alkali{warning:0.9,radius:2.0,tier:1,temp:12.0,fire_radius:1.8,fire_ttl:2.0}`、`p4{fuse:3.0,ignite_temp:40.0,smoke_radius:2.5,smoke_ttl:2.5,fire_radius:1.5,fire_ttl:1.5}`、`mg{warning:0.8,flash_ttl:0.9,radius:1.5,temp:8.0,tail_loss:1}`、`na2o2{warning:1.0,cloud_radius:2.5,cloud_ttl:2.0}`、`ng{trigger_dist:4,fuse:0.35,radius:2.4,tier:1,temp:6.0}`、`mn2o7{radius:1.8,tier:1,consume:5.0}`、`cro3{tier:2,pressure:15.0}`、`he{warning:1.2,radius:2.0,tier:1,temp:10.0,impurity_count:3,impurity_ttl:6.0,impurity_radius:0.95,impurity_spread:2.4,impurity_slow:0.7,smoke_radius:1.8,smoke_ttl:1.5}`、`dryice{life:18.0,cloud_radius:2.0,cloud_ttl:2.5,extinguish_radius:2.5,melt_temp:60.0}`、`br2{warning:1.0,pool_start_radius:0.8,pool_radius:1.8,pool_spread_time:1.5,pool_ttl:8.0,corrode_interval:0.5,tail_loss:1,toxicity_per_sec:8.0,vapor_radius:2.2,vapor_ttl:2.8,vapor_temp:50.0,drift:0.25}`、`fuel{warning:1.0,cloud_radius:2.2,cloud_ttl:4.0,drift:0.25,ignite_delay:0.3,blast_factor:0.9,tier:1,temp:6.0,fire_radius:1.6,fire_ttl:1.8}`、`toxic{warning:1.0,cloud_radius:2.2,cloud_ttl:3.2,drift:0.25}`、`fire{heat_per_sec:6.0,tick_interval:0.5,tail_loss:1}`、`cloud{cl2_consume:5.0,o2_slow:0.75}` |
| `reactions` | 组合反应（第三批）：`window=4.0, max_recent=24`；`kinds`：`kcl{pairs:[[K,Cl]], score:5, shield:true, shield_bonus:3, conc:20.0}`、`nacl{pairs:[[Na,Cl]], score:3, shield:true, shield_bonus:2, conc:12.0}`、`neutralize{pairs:[[COOH,NH2],[SO3H,NH2],[PO3H2,NH2]], score:2, temp:4.0, pressure:-10.0, conc:10.0, boil_temp:60.0, boil_temp_extra:6.0, boil_tail_loss:1}`、`methanol{pairs:[[CH3,OH]], score:3, toxicity:20.0}`、`ethanol{pairs:[[C2H5,OH]], score:3, flammable:6.0}`、`nitrobenzene{pairs:[[C6H5,NO2]], score:4, toxicity:25.0}`、`redox{pairs:[[CHO,MnO4],[C2H3,MnO4],[SH,MnO4]], score:4, toxicity:-10.0}` |
| `toxicity` | 中毒系统（第三批）：`max=100.0, start=0.0, decay_per_sec=1.0, mild_threshold=40.0, mild_slow=0.85, severe_threshold=70.0, severe_interval=2.0, severe_tail_loss=1, cloud_per_sec=8.0, cloud_slow=0.85, buf_relief=30.0`；`group_deltas={CN:12.0, SH:10.0, NO2:8.0, C6H5:10.0}`；`toxic_gases=[cl2, so2, h2s, co, br2]` |
| `delayed` | 延迟引信与连锁引爆（第三批）：`peroxide{fuse:3.0,radius:2.0,temp:4.0,smoke_radius:1.6,smoke_ttl:1.4}`、`azide{fuse:2.2,radius:2.4,temp:6.0,smoke_radius:2.0,smoke_ttl:1.6}`、`chain_delay=0.3, chain_score=2` |
| `flammable` | 易燃与燃烧（第三批）：`speed_mult=1.1, burn_duration=5.0, burn_interval=1.0, burn_tail_loss=1, o2_burn_factor=0.5` |
| `phase` | 三态相变与析晶（第三批）：`conc_max=100.0, conc_start=0.0, decay_per_sec=0.4, limit_base=30.0, limit_per_temp=0.7, crystal_interval=3.0, crystal_max=4, crystal_score=3, crystal_grow=1, crystal_conc=8.0, dissolve_margin=8.0, drop_conc=5.0, co2_slow=0.8` |
| `node` | `initial=1, cool_amount=30.0, protect_time=3.0, cooldown=20.0` |
| `temperature` | `min=0, max=100, comfort_min=20, comfort_max=60, start=25, rise_per_sec=0.5` |
| `pressure` | `min=0, max=100, gain_per_sec=8, decay_per_sec=4, slow_threshold=50, slow_factor=0.8, drain_per_sec=1.0` |
| `steric` | `crowd_threshold=2, forced_straight=2, tension_max=3, tension_tail_loss=1` |
| `catalyst` | `duration=6.0, score_multiplier=2, speed_multiplier=1.25` |
| `shield` | `max_charges=1` |
| `spawn` | `food_target=8, strong_target=4, min_food_distance=4, food_weights`（22 种基团权重：OH18/CH3 18/C2H5 14/C6H5 8/COLD 8/HOT 6/CATALYST 3/BUFFER 3/C3H7 8/NH2 8/COOH 7/SO3H 3/NO2 5/CHO 5/CN 5/SH 5/C2H3 5/i-Pr 3/t-Bu 3/PO3H2 3/PEROX 3/AZIDO 2），`strong_weights={F:26, Cl:22, H:20, Br:14, I:10, OX:8}` |
| `groups` | 22 种可吃基团：`label/attach(main\|side\|effect)/score/grow/steric/temp/effect/color`；新增侧链基可带 `pressure`（NH2 −8、COOH −8、SO3H −12、PO3H2 −8）；NO2 `temp=+4`；第三批效果基 `PEROX`（label `O-O`, score 2, grow 0, `effect="peroxide"`）与 `AZIDO`（label `N3`, score 4, grow 0, `effect="azide"`） |
| `strongs` | 6 种不可吃强基团：`F/Cl/H/Br/I`（`tier=1`）与 `OX`（`tier=2`），各带 `label/color` |
| `audio` | `volume=0.6` |

**可吃基团表（V1.1 + 第三批共 22 种）**

| 类别 | 基团（得分 / 位阻 / 附加效果） |
| --- | --- |
| 主链（attach=main） | CH₃（1）、C₂H₅（1）、C₃H₇（1） |
| 侧链（attach=side） | OH（1/位阻1）、C₆H₅ Ph（3/4）、NH₂（1/1/压力−8）、COOH（2/1/压力−8）、SO₃H（3/3/压力−12）、NO₂（2/2/温度+4）、CHO（1/1）、CN（2/1）、SH（1/1）、C₂H₃（2/2）、i-Pr（2/3）、t-Bu（3/4）、PO₃H₂（2/3/压力−8） |
| 效果（attach=effect） | T− 降温（1/温度−8，增长）、T+ 升温（2/温度+8，增长）、Cat 催化剂（1/不增长/6 s 得分×2 且提速）、Buf 缓冲剂（1/不增长/1 层护盾，并拆引信、毒性 −30）、PEROX 过氧基（2/不增长/点燃 3.0 s 随身引信，再吃替换）、AZIDO 叠氮基（4/不增长/点燃 2.2 s 随身引信，再吃替换） |

### 4.4 JSON 存档

| 文件 | 结构 | 说明 |
| --- | --- | --- |
| `data/settings.json` | 与 `DEFAULT_SETTINGS` 同构（含 `difficulties` 三档预设、`opponent.ai_level` 回退、`opponent.turn_inertia/drop`、`hazards.he/dryice/br2/fuel/toxic`、`gameplay.blast_scale`、第三批 `reactions/toxicity/delayed/flammable/phase`） | 首次运行生成；读取时与默认值 `deep_merge`（缺项补默认，旧存档自动补齐 `difficulties` 并写回）；解析失败把损坏文件备份为 `settings.json.bak` 后重建。**注意**：V1.0 遗留的 `settings.json` 会覆盖 V1.1 新默认值中同名字段，升级后建议删除让默认值重新生成（旧 `difficulties.*.hazards.weights` 已存在时 `deep_merge` 不会补入第三批四类新危险品权重，同样建议删除重建） |
| `data/profile.json` | `{"language": "zh"\|"en", "muted": bool, "skin": skin_id, "mode": "goal"\|"endless", "difficulty": "easy"\|"normal"\|"hard"\|"custom", "control_mode": "arrows"\|"wasd"\|"mouse", "initial_length": 3..8, "injected_group": "none"\|OH\|CH3\|C2H5\|C6H5\|NH2\|COOH\|NO2\|SO3H\|SH, "custom": {"player_speed": 6.0, "opponent_interval": 0.19, "opponent_count": 3, "opponent_inertia": 2, "opponent_ai": 1, "blast_scale": 1.0, "hazard_max": 2, "hazard_initial": 1, "pair_max": 2, "pair_initial": 1, "food_target": 8, "strong_target": 4}, "background": {"recipe": {12 种药剂: 0..5}, "particles": 0..80, "stars": 0..80}}` | 读取时做类型与范围夹取；`mode`/`difficulty`/`control_mode` 非法或缺失回退 `goal`/`normal`/`arrows` 并写回（`difficulty` 接受四档 `DIFFICULTY_CHOICES`）；`custom` 经 `sanitize_custom` 收敛（逐项夹到 `CUSTOM_RANGES`、整型/一位/两位小数取整、`hazard_initial ≤ hazard_max`、`pair_initial ≤ pair_max`，缺失/非法用 `CUSTOM_DEFAULTS`）并写回；`stars` 缺省/非法时补 55 并写回；V1.0 的 6 种药剂配方会迁移为 V1.1 的 12 种键（旧值保留，新键补 0）；由 `App.toggle_language/toggle_mute`、蛇头选择「出发」、调配「保存」写入 |
| `data/highscore.json` | `{"goal": int, "endless": int}` | 分模式最高分，只增不减；结算（失败/主动结束/达标自动结算）时按 `model.mode` 写入对应键；暂停→返回菜单不写。旧版 `{"high_score": n}` 读取时同时迁入 `goal` 与 `endless`，下次写入变为新结构 |

## 5. 核心函数说明

### 5.1 `GameModel`（`src/modules/core/game_model.py`）

| 函数 | 入参 / 返回 | 逻辑要点 |
| --- | --- | --- |
| `__init__` | `settings, rng=None, initial_length=None, injected_group=None, mode="goal", difficulty="normal", custom=None` | `difficulty` 接受 `DIFFICULTY_CHOICES=("easy","normal","hard","custom")`，非法回退 `normal`。三档预设：从 `settings["difficulties"][difficulty]` 取预设并用 `deep_merge` 合并到 `self.cfg`（不修改传入的 settings；预设缺失或为空时直接用原 settings），`self.custom=None`。`custom`：以 `normal` 预设为基准：`base_cfg = deep_merge(settings, normal_preset)`，`override = deep_merge(normal_preset, custom_overrides(custom, base_cfg))`，`self.cfg = deep_merge(settings, override)`，`self.custom = sanitize_custom(custom)`（`custom_overrides` 覆写 `gameplay.base_speed/max_speed=max(基准, player_speed)/blast_scale`、`opponent.count/move_interval/turn_inertia/ai_level`、`hazards.max_active/initial`、`fh.max_pairs/initial_pairs`、`spawn.food_target/strong_target`）。随后 `self.blast_scale = max(0.05, gameplay.blast_scale)`（默认 1.0），后续所有规则读取 `self.cfg`；`mode` 仅接受 `MODES=("goal","endless")`，非法回退 `goal`；初始长度夹到 3–8；蛇头起点 `(cols//4, rows//2)` 朝右，身体向左延伸；生成初始食物 `spawn.food_target` / 强基团 `spawn.strong_target` / FH 配对 `fh.initial_pairs` / 节点 / 对手蛇（`opponent.count` 条）/危险品（`hazards.initial` 个）；`injected_group` 写到初始链尾节 `segments[-1].group` 并计入初始得分；初始化 `drops=[]`、`impurities=[]`、`_was_in_impurity=False`；第三批另初始化 `pools=[]`、`crystals=[]`、`pending_bursts=[]`、`recent_eaten=deque()`、`toxicity=toxicity.start(0)`、`poison_tick=0`、`conc=phase.conc_start(0)`、`pool_tick=0`、`flammable_timer=0`、`burning_timer=0`、`burning_tick=0`、`fuse_kind=None/fuse_timer=0/fuse_total=0`、`_crystal_spawn_timer=0` |
| `queue_direction(dx, dy)` | → `bool` | 缓存最多 2 个转向；忽略与“最后一个待执行方向”相同或相反的方向 |
| `update(dt)` | — | 仅在 `running` 且 `dt>0` 时推进：爆炸特效衰减 → 气体云漂移/衰减 → 连锁引爆队列（`_update_pending_bursts`）→ 危险品与火焰（`_update_hazards`）→ 三态相变与析晶（`_update_phase`）→ 易爆掉落引信（`_update_drops`）→ 随身引信（`_update_fuse`）→ 易燃/燃烧（`_update_status`）→ 毒性（`_update_toxicity`）→ 杂质区（`_update_impurities`）→ 温度/压力 → 计时器 → 成对反应（`_update_fh`）→ 对手蛇（`_update_opponents`）→ 在 `move_acc += dt * current_speed` 中循环 `step()`（单帧最多 64 步防卡死）；每一阶段后若状态不再是 `running` 立即返回 |
| `step()` | — | 位阻判决（见下）→ 取下一个方向 → 越界判定 `wall` → 排除尾格作为可撞身体 → `_advance_head(nx, ny)` |
| 位阻判决（`step` 内） | — | 若 `crowded` 为假 → 清零张力与锁定；否则：存在待转方向且未锁定 → 转向成功并设 `forced_straight=2`；锁定期内强行转向 → 转向照常生效，`forced_straight` 重置为 2，`tension += 1`，达到 `tension_max(3)` → 扣 `tension_tail_loss(1)` 节并清零张力与锁定（事件 `steric`）；未转向且 `forced_straight>0` → 递减，归零时张力清零 |
| `_advance_head(nx, ny)` | — | 去尾并记下被弹出尾节的基团标签 `prev_tail_token`，插头；检查食物（`_pop_item_at` → `_on_eat`，主链/侧链基团记到新增尾节）；检查掉落离子（`_pop_drop_at` → `_on_eat_drop`，返回增长节数累加到 `grow` 并令 `token=drop.ion`）；检查盐晶（`_pop_crystal_at` → `_on_eat_crystal`）；按 `grow` 决定是否追加尾节；有新吃入标签（食物或掉落离子）且仍存活时调用 `_try_combo(token, nx, ny, grew=grow>0, prev_tail=prev_tail_token)`（组合反应，见 5.1 第三批）；检查强基团触发（`_apply_tier`）；检查接触型危险品（`_pop_contact_hazard` → `_trigger_contact_hazard`，含干冰）；检查节点；检查对手蛇碰撞（`_check_opponent_collision`）；最后 `_check_win()` |
| `_on_eat(item)` | — | 得分 × 催化倍率；`eaten_count += 1`，每 `speed_step_every` 个触发 `speed_up`；取消消耗状态（发 `consume_end`）；按 `groups[type_id]`：`temp` 夹取后加减温度、`pressure`（负值减压基团）夹取后加减压力；`grow=1` 时新增尾节并带 `group=type_id`，`grow=0` 不增长；`effect` 为 `catalyst`（计时 6 s）、`shield`（`shield=True`，上限 1 层，并发 `_disarm_fuse("buffer")`）、`peroxide`/`azide`（`_start_fuse(effect)` 点燃或替换随身引信）；第三批附加：按 `toxicity.group_deltas` 累积毒性（CN +12、SH +10、NO₂ +8、C₆H₅ +10）；吃 Buf 时若 `toxicity>0` 再 `−buf_relief(30)`；燃烧中吃到 COLD 或任意降温基团（`temp_delta<0`）→ `_extinguish("cool")`；最后补刷新食物至 `food_target`；吃入的 `type_id` 作为 `token` 由 `_advance_head` 交给 `_try_combo` 参与组合反应 |
| `_pop_drop_at(x, y)` | → `DropItem\|None` | 在 `self.drops` 中查找并弹出该格掉落离子 |
| `_on_eat_drop(drop, x, y)` | → `int`（增长节数） | 得分 `max(1, drop.score) × 催化倍率`；`eaten_count += 1`，每满 `speed_step_every` 发 `speed_up`；若处于消耗状态则取消并发 `consume_end`；浓度 `+phase.drop_conc(5)`；发 `eat_drop{ion, score, x, y, mult, volatile=drop.fuse>=0}`；返回 `max(0, drop.grow)`（吃下即解除该掉落物，易爆离子被吃后不会再爆；吃入的离子符号作为 `token` 参与组合反应，如 MnO₄⁻ 对应 `MnO4`） |
| `_on_eat_crystal(crystal, x, y)` | → `int`（增长节数） | 盐晶：得分 `crystal_score(3) × 催化倍率`；`eaten_count += 1`；取消消耗状态（发 `consume_end`）；浓度 `−crystal_conc(8)`；发 `eat_crystal{x, y, score, mult}`；返回 `crystal_grow(1)` |
| `_update_drops(dt)` | — | 只处理 `fuse>=0` 的易爆掉落：`fuse -= dt`，≤0 时调 `_explode_volatile_drop` 并移除（若已 game_over 则保留其余掉落） |
| `_explode_volatile_drop(drop)` | — | 取 `opponent.drop` 配置：`_blast(volatile_radius 1.3, source="volatile", tier=volatile_tier 1, temp_delta=volatile_temp 4.0)`（半径乘 `blast_scale`）；仍存活时 Cr₂O₇²⁻ → `_add_fire(volatile_fire_radius 1.1, volatile_fire_ttl 1.4, source="volatile")`，其余（MnO₄⁻）→ 生成 `smoke` 云（`volatile_smoke_radius 1.6` / `volatile_smoke_ttl 1.4`）并发 `gas` |
| `_apply_tier(tier, lo_frac=None, hi_frac=None)` | `tier: 1\|2` | 有护盾 → 消耗护盾并发 `shield_block` 直接返回。一级：默认 `rng.uniform(0.3, 0.5)`（或调用方指定 `lo_frac/hi_frac`，如 HBr 0.35–0.50、HI 0.40–0.50）比例向下取整，至少 1 节且至少保留 1 节；二级：`ceil(n*0.5)` 同样至少切 1 节、保留 1 节，并设置 `consuming_timer=5.0`、`consume_tick=0`，发 `consume_start`。之后发 `truncate` 并 `_check_length_lost()` |
| `_update_temperature(dt)` | — | `temp += rise_per_sec*dt` 夹到 0–100；`protect_timer>0` 时不累积压力；否则在适宜区间内压力 `−decay_per_sec*dt`（夹 0）且清零 `pressure_drain_acc`，区间外压力 `+gain_per_sec*dt`（夹 100）；压力达到上限时按 `drain_per_sec*dt` 累积，每满 1.0 扣 1 节（不可被护盾抵消）并检查长度失败 |
| `_update_timers(dt)` | — | 催化 / 对手碰撞冷却 `hit_cooldown` / 保护倒计时；消耗状态：`consuming_timer -= dt`，每满 `consume_interval(0.5)` 扣 `consume_segments_per_tick` 节并发 `consume_tick`，到期发 `consume_end`；节点不存在时冷却递减，归零 `_spawn_node()` |
| `_trigger_node()` | — | 温度公式：`t = min(t, comfort_max); t = max(t - 30, comfort_min); t = min(t, comfort_max)`；压力清零、`pressure_drain_acc=0`、`protect_timer=3.0`；节点置空并开始 20 s 冷却；第三批附加：毒性清零（`toxicity=0, poison_tick=0`）、`_disarm_fuse("node")`、`_extinguish("node")`；降温也会提升饱和度上限、促成过饱和析晶 |
| `_update_fh(dt)` | — | 对每组配对：`fuse>=0` 的先把引信减 `dt`，归零调用 `_resolve_pair` 并移除（若已 game_over 则保留剩余配对并停止）；`fuse<0` 的两点各以 `approach_speed*dt` 等量向中点靠拢（保持对称），间隙 ≤ 0.05 时吸附到中点并点燃引信 `fuse=fuse_time`（本帧不扣引信）。全部靠拢/计时结束后处理重生计时（>0 递减）与不足 `max_pairs` 时按 `spawn_weights` 生成新配对 |
| `_resolve_pair(pair)` | — | 取 `fh.kinds[pair.kind]`：`mode=="gas"`（Cl₂）→ 在中点生成 `GasCloud("cl2", 半径 3.5, ttl 3.0, 随机微漂移)` 并发 `gas`；否则 `_explode_pair` |
| `_explode_pair(pair, kcfg, cx, cy)` | — | 按 `kcfg` 的 `blast_radius / tier / tier1_min_frac / tier1_max_frac` 调 `_blast(cx, cy, radius, source=pair.kind, tier, lo, hi)`；配对在调用方被移除 |
| `_blast(cx, cy, radius, source, tier=1, fx_time=None, lo=None, hi=None, temp_delta=0.0, chained=False, scale=True)` | — | `scale=True` 时先把 `radius ×= blast_scale`（燃气云爆燃半径已是缩放后的云半径派生值，传 `scale=False`）；追加 `ExplosionFx(..., source)` 与 `explode` 事件；`chained=True` 时先 `_add_chain_score`（+2 并发 `chain`）；若 `temp_delta` 且任一蛇身在半径内则升温；蛇头在半径内 → 护盾可挡（`shield_block`）否则 `_game_over("explosion")`；否则任一身体节段在半径内 → `_apply_tier(tier, lo, hi)`；仍存活时调用 `_trigger_chain(cx, cy, radius)` 把波及的易爆掉落/NG/干冰/燃气云排入 0.3 s 连锁队列并立即蒸发液溴池 |
| `_update_hazards(dt)` | — | ① 火焰区衰减；蛇头在某火区内 → 若易燃且未燃烧先 `_ignite_player("fire")`，每秒升温 `heat_per_sec(6)`，每 `tick_interval(0.5)` 灼掉 `tail_loss(1)` 节并发 `burn`（离开火区清零节拍计）；② 蛇头在 `cl2` 云内且不在消耗状态 → 设 `consuming_timer=5.0` 并发 `consume_start(source="cl2")`；③ 定时型危险品（`TIMED_HAZARDS=("alkali","mg","p4","na2o2","ng","he","dryice","br2","fuel","toxic")`）：`timer<0` 的仅 NG 在蛇头曼哈顿距离 ≤ `trigger_dist(4)` 时点燃 `fuse(0.35)`，其余（干冰 `life=18`、液溴/燃气/有毒气体 `warning=1.0`、HE 等）生成时已带初始倒计时；`timer>0` 的每帧减 `dt`，P₄ 在 `temp ≥ ignite_temp(40)` 时立即置 0，归零调 `_trigger_hazard`；④ 补货：`hazard_spawn_timer>0` 递减，归零的下一帧若 `len(hazards) < max_active(2)` 则 `_spawn_hazard()` 并把计时设为 `spawn_interval(7.0)` |
| `_spawn_hazard()` | → `bool` | 按 `hazards.weights` 抽类别（`{alkali, mg, p4, na2o2, ng, mn2o7, cro3, he, dryice, br2, fuel, toxic}`），`alkali` 从 `HAZARD_TYPES["alkali"]`（Na/K/Na2O/K2O）随机取实际类型，`toxic` 从 `("SO2","H2S","CO")` 随机取；在空位中挑选距蛇头曼哈顿距离 ≥ 5 的格；初始 `timer`：alkali 0.9、mg 0.8、p4 3.0、na2o2 1.0、he 1.2、dryice 18.0、br2/fuel/toxic 1.0，其余为 −1（接触触发） |
| `_trigger_hazard(hazard)` | — | 移除危险品并重置补货计时：`alkali` → `_blast(2.0, tier1, temp_delta=12)`（若仍存活）再 `_add_fire(1.8, 2.0)`；`p4` → 生成 `smoke` 云（2.5 / 2.5 s）+ `_add_fire(1.5, 1.5)`；`mg` → 发 `flash(radius = 1.5×blast_scale, ttl 0.9)`，若任一蛇身在范围内则升温 +8 并灼掉 1 节尾（最多扣到长度仍 > 2，不致命），并波及易燃烧蛇头（`_ignite_flammable_in_radius(..., "mg")`）、引燃与闪光圈重叠的 `fuel` 云（`_schedule_fuel_ignite`，0.3 s 延迟）、升华闪光圈内的干冰；`na2o2` → 生成 `o2` 云（2.5 / 2.0 s）；`ng` → `_blast(2.4, tier1, temp_delta=6)`；`he`（高能结合）→ 先记录 `catalyst_active = catalyst_timer > 0`，`_blast(2.0, source="he", tier1, temp_delta=10.0)`（半径乘 `blast_scale`），若已结束则返回，生成 `smoke` 云（`smoke_radius 1.8` / `smoke_ttl 1.5`）并发 `gas`；若 `catalyst_active` → `_spawn_impurities(x, y, impurity_count 3, impurity_ttl 6.0)` 并发 `impurity{x, y, count}`；`dryice` → `_sublimate_dryice(x, y)`；`br2` → 追加 `LiquidPool(x, y, start_r=0.8×scale, ttl=8.0, total=8.0, max_r=1.8×scale)` 并发 `pool{radius=max_r, ttl}`；`fuel` → 生成 `fuel` 漂移云（半径 `2.2×scale`、ttl 4.0、`drift ±0.25`）并发 `gas(fuel)`；`toxic` → 生成同名毒云 `so2/h2s/co`（半径 `2.2×scale`、ttl 3.2、`drift ±0.25`）并发 `gas` |
| `_spawn_impurities(cx, cy, count, ttl)` | → `int`（生成数） | 在爆点周围随机角度、距离 `uniform(0.6, impurity_spread 2.4)` 生成 `Impurity(x, y, impurity_radius 0.95, ttl, ttl)`，坐标夹到 `[0.5, cols-1.5] × [0.5, rows-1.5]`；总数超过 `MAX_IMPURITIES(12)` 时丢弃最早的 |
| `_update_impurities(dt)` | — | 各杂质 `ttl -= dt`，≤0 移除；`in_impurity` 由假变真时发 `impurity_slow{x, y}`；在杂质内且 `catalyst_timer > 0` → 催化清零并发 `catalyst_blocked`；记录 `_was_in_impurity` |
| `_trigger_contact_hazard(hazard)` | — | 重置补货计时；`dryice`（第三批）→ `_apply_tier(1)`（护盾可挡并发 `shield_block{tier:1}`），若仍存活则 `_sublimate_dryice(x, y)` 立即升华为 `co2` 云；`mn2o7` → 追加 `ExplosionFx(1.8×blast_scale)` 与 `explode(source="mn2o7", tier=1)`，执行 `_apply_tier(1)`（护盾可挡），若仍存活则进入 5 s 消耗并发 `consume_start(source="mn2o7")`，随后 `_trigger_chain(x, y, radius)`；`cro3` → `_apply_tier(2)`，若仍存活则压力 +15 |
| `_update_opponents(dt)` | — | 若 `len(opponents) < count` 则按 `opponent_respawn_timer` 倒计时重生（成功置 `respawn_delay(4.0)`，失败 0.5 s 后重试）；每条对手累加 `move_acc`，每满 `move_interval`（来自难度预设：轻松 0.26 / 标准 0.19 / 挑战 0.14，或自定义 0.10–0.40）走一步并累加 `grow_acc`，每满 `grow_interval(7.0)` 且长度 < `max_length(14)` 时 `growing += 1`（下一步补长 1 节） |
| `_make_ions(length)` | → `list[str]` | 从 `OPPONENT_ION_ORDER`（Na,Cl,MnO4,NO3,SO4,Cr2O7,K,Cl）随机起点循环取 `length` 个；若 `length≥2` 且 `ions[1:]` 无强离子，则把 `ions[min(2, length-1)]` 置为 `MnO4`，保证存在可剪断点 |
| `_spawn_opponent()` | → `bool` | 长度 `length±length_jitter`（6–8）；在空位中挑距玩家蛇头曼哈顿距离 ≥ `spawn_distance(8)` 的格，随机方向尝试 60 次，要求整条蛇都在界内且不与占用格重叠；成功后发 `opponent_spawn(x, y)` |
| `_opponent_step(opponent)` | — | 候选方向为当前方向与两个垂直方向（排除越界、自身除尾外身体、其他对手全身、玩家全身）；转向惯性 `inertia = opponent.turn_inertia(2)`：若 `opponent.turn_straight > 0` 且当前方向仍可行 → 强制直行（不调 AI）；若直行被挡 → 紧急转向并把 `turn_straight` 清零后照常选择；否则按 `self.cfg["opponent"]["ai_level"]` 选择：0 级走 `_legacy_opponent_choice`，1/2 级走 `_smart_opponent_choice(..., inertia=inertia)`；去尾插头，`growing>0` 时保留旧尾并追加随机新离子（蛇变长 1 节）；直行时 `turn_straight` 减 1，转向时重置为 `inertia`。对手仍不承受爆炸/火焰伤害 |
| `_legacy_opponent_choice(direction, candidates, straight_ok)` | → 方向 | 0 级与旧版完全一致：当前方向可行时 65% 概率直行，否则 `rng.choice(candidates)`；不感知任何危险 |
| `_opponent_danger_zones(margin=0.0, horizon=0.0)` | → `list[(cx, cy, radius)]` | 汇总对手需回避的圆形危险区：火焰区、Cl₂ 气体云、危险品（alkali/mg/ng/mn2o7/he 用各自 `radius`、p4 用 `fire_radius`、cro3 固定 1.5；Na₂O₂/O₂ 云无害不计）与成对反应（爆炸类 `blast_radius`、cl2 `cloud_radius`，圆心为中点）；除 cro3 外所有半径均乘 `blast_scale`。另含杂质区（`impurity.radius`）与已点燃的易爆掉落（`volatile_radius×blast_scale`；`horizon>0` 时跳过 `fuse > horizon` 的）。`horizon<=0` 只含已点燃（`fuse>=0`）的配对；`horizon>0` 按引信/倒计时/靠拢速度预判 `horizon` 秒内会引爆的配对（`eta = dist/(2*approach_speed) + fuse_time`） |
| `_smart_opponent_choice(head, body, blocked, direction, candidates, straight_ok, level, inertia=0)` | → 方向 | 1 级（标准）：先掷 15% 概率沿用旧游走（保留少量失误），否则按下一格命中的危险区数量（×10）打分取最低，同分且当前方向在最优内时 65% 保持直行，否则随机取最优。2 级（挑战）：`margin=0.6, horizon=1.5`；除下一格外再两步前瞻（`inertia>0` 且该步为转向时，第二步只能沿同方向直行，只评估该格；否则评估下一格可走的三个方向中的最小危险数 ×4），并对玩家蛇头施加距离惩罚（距蛇头越近扣分越多、踏入玩家正前方一格 `head + direction` 额外 +8），无失误概率；只选方向不改任何碰撞/剪断规则，也不改规则数值 |
| `_check_opponent_collision()` | — | `hit_cooldown>0` 时忽略；玩家蛇头落在某对手 `cells` 中：若 `idx≥1` 且该格离子 `strong=True` → `_cleave_opponent(opponent, idx)`（弱键剪断，规则不变）；否则（撞头或撞安全离子）置 `hit_cooldown=1.5`、发 `opponent_hit`、`_apply_tier(1)`（护盾可挡），并调用 `_shatter_opponent(opponent, skip=head)` 让该对手解体 |
| `_shatter_opponent(opponent, skip=None)` | — | 遍历 `opponent.cells/ions`（`skip` 格即碰撞发生格不生成掉落）：每个节段经 `_drop_position` 定落点后生成 `DropItem`；强离子（`OPPONENT_IONS[ion]["strong"]`，即 MnO₄⁻/Cr₂O₇²⁻）→ 易爆 `score=volatile_score(2), grow=volatile_grow(1), fuse=total=volatile_fuse(1.8)`；其余 → 安全 `score=safe_score(1), grow=safe_grow(1), fuse=-1`。将对手移出 `opponents`（若 `opponent_respawn_timer<=0` 设为 `respawn_delay(4.0)`），发 `shatter{x, y, count, volatile, safe}` |
| `_drop_position(x, y)` | → `(x, y)\|None` | 掉落落点：若原格未被食物/强基团/危险品/掉落/玩家蛇身/节点占用则原地；否则在 `_free_cells()` 中去掉已占用格后取曼哈顿距离最近者，没有空格返回 `None`（该离子不生成） |
| `_cleave_opponent(opponent, idx)` | — | `stolen = len(cells) - idx`；在玩家当前链尾格追加 `stolen` 个无标记节段；对手截短为 `cells[:idx]` 与 `ions[:idx]`；得分 `stolen × cleave_score(1) × 催化倍率`；发 `cleave(amount, score, x=链尾, y=链尾)`；若对手剩余 < 2 节则移除并设置 `opponent_respawn_timer=respawn_delay` |
| `_add_fire(x, y, radius, ttl, source)` | — | 追加 `FireZone` 并发 `fire` 事件 |
| `crowded`（property） | → `bool` | 相邻两节都带 `attach=="side"` 基团且位阻系数之和 ≥ `crowd_threshold(2)`。OH/NH₂/COOH/CHO/CN/SH=1，NO₂/C₂H₃=2，SO₃H/i-Pr/PO₃H₂=3，Ph/t-Bu=4；因此任意两个侧链相邻（1+1）即触发 |
| `current_speed`（property） | → `float` | `min(base_speed + (eaten_count // speed_step_every) * speed_step, max_speed)`（三项来自难度预设或自定义：轻松 5.2 / 每 6 个 +1 / 上限 12；标准 6.0 / 每 5 个 +1 / 上限 14；挑战 7.0 / 每 4 个 +1 / 上限 15；自定义 `base_speed=player_speed`、`max_speed=max(14, player_speed)`），再依次乘催化 `1.25`、压力 ≥ 50 时 `0.8`、蛇头在杂质区内（`in_impurity`）时乘 `hazards.he.impurity_slow(0.7)`、蛇头在 O₂ 云内时乘 `0.75`、蛇头在 CO₂ 冷雾内时乘 `phase.co2_slow(0.8)`、毒性 ≥ `mild_threshold(40)` 时乘 `toxicity.mild_slow(0.85)`、易燃倒计时 `flammable_timer>0` 时乘 `flammable.speed_mult(1.1)`、蛇头在任一毒气云（`toxic_gases`: cl2/so2/h2s/co/br2）内时乘 `toxicity.cloud_slow(0.85)`（与液溴池共存时同样按毒气暴露处理） |
| `_check_win()` | — | 仅当 `state=="running"` 且 `score >= win_score(30)` 或 `len(segments) >= win_length(25)` 时触发：**达标模式**且 `not won` → `won=True`、`state="win_pending"`、事件 `win`（每局一次）；**无尽模式**且 `not won` → `won=True`、事件 `milestone`，状态保持 `running`（每局一次） |
| 生成器 | — | `_occupied_cells` 汇总蛇身、食物、强基团、节点、FH 格与路径、对手蛇、危险品、掉落离子与盐晶；`_weighted_choice` 按权重抽食物/强基团/配对类型/危险品类别；食物距蛇头曼哈顿距离 ≥ `min_food_distance(4)`，数量补到 `spawn.food_target`；`_spawn_fh_pair` 尝试 40 次：中点在 `[3, cols-4]×[3, rows-4]`，随机角度，半距 `[min_distance, max_distance]/2`，夹到场地后要求实际距离 6–9 格，`kind` 由 `fh.spawn_weights` 抽取 |

**第三批（`GameModel` 新增/改动的内部函数）**

| 函数 | 入参 / 返回 | 逻辑要点 |
| --- | --- | --- |
| `_try_combo(token, x, y, grew=True, prev_tail=None)` | — | 组合反应双触发：先 `_prune_recent()` 清理超过 `window(4.0)` 的 `recent_eaten` 记录；① 时间窗：从最近到最旧扫描 `recent_eaten`，找到能与 `token` 配对的搭档就将其从记录中移除并 `_apply_reaction(rid, x, y, "window")`；② 链尾相邻：仅当本步确实长出尾节（`grew=True`）时检查 `(segments[-2], segments[-1])` 与新尾节 / `(prev_tail, token)` 被顶替的上一尾节两组，要求第二项恰为 `token`，命中后把搭档标签从 `recent_eaten` 移除（`_remove_recent_token`）并 `_apply_reaction(rid, x, y, "chain")`；同一口同时满足两种触发也只结算一次（时间窗优先返回）；未触发时把 `(token, time)` 存入 `recent_eaten`（上限 `max_recent=24`） |
| `_apply_reaction(rid, x, y, via)` | — | 读取 `reactions.kinds[rid]`：基础得分 × 催化倍率；`shield=true` 时无护盾则获盾并发 `shield`，已有护盾则改加 `shield_bonus`；按配置增减 `conc`/`temp`/`pressure`/`flammable`/`toxicity`；发 `combo{id, x, y, score, via}`；`redox` 追加发 `redox`；`neutralize` 在反应前温度 `temp_before ≥ boil_temp(60)` 时追加暴沸：温度再 +`boil_temp_extra(6)`，扣 `boil_tail_loss(1)` 节（不致命，至少保留 `lose_length+1` 节）并发 `boil{amount}` |
| `_change_toxicity(delta)` | — | 毒性夹到 `[0, max(100)]`；跨过 `mild_threshold(40)`/`severe_threshold(70)` 向上时发 `poison{level}`；达到 `max` 且仍 `running` → `_game_over("poison")` |
| `_update_toxicity(dt)` | — | 蛇头在任一 `toxic_gases`（cl2/so2/h2s/co/br2）云内或液溴池内 → 毒性 `+cloud_per_sec(8)×dt`；否则 `−decay_per_sec(1)×dt`；毒性 ≥ `severe_threshold(70)` 时 `poison_tick` 累加，每满 `severe_interval(2.0)` 扣 `severe_tail_loss(1)` 节并发 `poison_tick` 并检查长度失败（轻度中毒只由 `current_speed ×0.85` 体现） |
| `_start_fuse(kind)` / `_disarm_fuse(reason)` | — | 点燃（或替换）随身引信：`fuse_kind=kind`、`fuse_timer=fuse_total=delayed[kind].fuse`（peroxide 3.0 / azide 2.2），发 `fuse_start{fuse, seconds, x, y}`；拆除：发 `fuse_disarm{reason, x, y}` 并清零（由吃 Buf 的 `"buffer"` 或节点的 `"node"` 触发） |
| `_update_fuse(dt)` / `_detonate_charge()` | — | 随身引信倒计时，≤0 时引爆：以蛇头为圆心 `ExplosionFx` + `explode{source: kind, tier: 1}`，升温 `temp`（+4/+6），半径内任一节段含头部的对手蛇 `_shatter_opponent(opponent, skip=None)` 全部解体，对玩家 `_apply_tier(1)`（护盾可挡，不直接判负，截断后可因长度 ≤2 判 `length`），存活时生成 `smoke` 云（peroxide 1.6/1.4，azide 2.0/1.6）并发 `gas`，最后 `_trigger_chain(cx, cy, radius)` |
| `_trigger_chain(cx, cy, radius)` | — | 连锁引爆扫描：半径内（含 `_in_blast`）的易爆掉落 `drops(fuse>=0)` 移除并入队 `PendingBurst("drop", ..., chain_delay)`；`ng` 与 `dryice` 危险品移除入队；与 `fuel` 云圆心距 ≤ `radius + cloud.radius` 时 `_schedule_fuel_ignite(cloud, chained=True)`（立即移除云再入队）；与液溴池圆心距 ≤ `radius + pool.radius` 时立即 `_evaporate_pool(pool, "blast")` |
| `_schedule_fuel_ignite(cloud, chained)` | — | 从 `clouds` 移除该云并追加 `PendingBurst("fuel", cloud.x, cloud.y, ignite_delay(0.3), ignite_delay, chained, cloud)` |
| `_update_pending_bursts(dt)` / `_resolve_burst(burst)` | — | 队列计时递减，到期的按 `kind` 结算：`drop` → `_explode_volatile_drop(drop, chained=burst.chained)`；`ng` → `_blast(radius 2.4, source="ng", tier 1, temp_delta 6, chained=...)`；`fuel` → `_ignite_fuel_cloud(cloud, chained=...)`；`dryice` → `chained` 时 `_add_chain_score` 再 `_sublimate_dryice`；任何 `chained=True` 的二次爆燃 `+chain_score(2)` 并发 `chain` |
| `_add_chain_score(x, y)` | — | `score += chain_score(2)`，发 `chain{x, y, score}` |
| `_ignite_flammable_in_radius(cx, cy, radius, source)` / `_ignite_player(source)` | — | 蛇头在范围内且 `flammable_timer>0`、尚未燃烧 → 设 `burning_timer=burn_duration(5.0)`、`burning_tick=0`、清零 `flammable_timer`，发 `ignite{source, x, y}`（火区/镁闪/燃气爆燃调用） |
| `_extinguish(reason)` | — | 燃烧中则清零 `burning_timer/burning_tick`，发 `extinguish{reason, x, y}`（`co2`/`cool`/`node`/`timeout`） |
| `_update_status(dt)` | — | 易燃倒计时递减；燃烧中：在 CO₂ 云内先 `_extinguish("co2")` 直接返回；`burning_timer -= dt`，归零发 `extinguish("timeout")`；`burning_tick += dt`，在 O₂ 云内节拍间隔 ×`o2_burn_factor(0.5)`，每满 `burn_interval(1.0)` 扣 `burn_tail_loss(1)` 节并发 `burn{source:"burning"}`，并检查长度失败（燃烧可致死） |
| `_sublimate_dryice(x, y)` | — | 干冰升华：发 `sublimate{x, y}`，生成 `co2` 云（半径 `cloud_radius(2.0)×scale`、ttl 2.5、漂移 ±0.15）并发 `gas(co2)`；移除与爆点距离 ≤ `extinguish_radius(2.5)×scale` 的火焰区；熄灭该范围内燃烧中的蛇头（`_extinguish("co2")`） |
| `_evaporate_pool(pool, cause)` | — | 移除该液溴池（按对象身份），生成 `br2` 毒云（半径 `vapor_radius(2.2)×scale`、ttl 2.8、漂移 ±0.25）并发 `gas(gas="br2", cause)` |
| `_ignite_fuel_cloud(cloud, chained=False)` | — | 燃气云爆燃：`chained` 时先 `_add_chain_score`；爆燃半径 `max(0.5, cloud.radius × blast_factor(0.9))`（不再二次乘 `blast_scale`，`scale=False`），`_blast(source="fuel", tier=1, temp_delta=6.0)`；存活时 `_ignite_flammable_in_radius(..., "fuel")` 并留下火焰区（`fire_radius(1.6)×scale`、`fire_ttl(1.8)`） |
| `_update_phase(dt)` | — | ① 液溴池：ttl 递减并移除过期；半径按 `(max_radius − start_r)/pool_spread_time(1.5)` 线性扩张到 `max_radius`；温度 ≥ `vapor_temp(50)` 或与任一火焰区相交 → `_evaporate_pool(pool, "heat")`；蛇头在池内时 `pool_tick` 累加，每满 `corrode_interval(0.5)` 扣 `tail_loss(1)` 节并发 `corrode` 并检查长度失败，离开则清零 `pool_tick`；② 干冰：温度 ≥ `melt_temp(60)` 或处于火区内（`_in_blast`）→ 移除并 `_sublimate_dryice`；③ 燃气云：与火区相交（`_circles_overlap`）或燃烧蛇头位于云内 → `_schedule_fuel_ignite(cloud, chained=False)`；④ 浓度：每帧 `−decay_per_sec(0.4)×dt`（夹 0）；若 `supersaturated`：`_crystal_spawn_timer` 递减，≤0 且盐晶未满 `crystal_max(4)` 时 `_spawn_crystal()` 成功则重置为 `crystal_interval(3.0)`（无可放格则下一帧重试）；否则若 `conc + dissolve_margin(8) < saturation_limit` 且存在盐晶 → 清空全部盐晶并发一次 `dissolve{x, y, count}` |
| `_spawn_crystal()` | → `bool` | 从 `_free_cells()` 均匀随机取一个空格生成 `SaltCrystal(x, y)` 并发 `crystal{x, y}`；无空格返回 `False` |
| `toxicity_level`（property） | → `int` | `toxicity ≥ severe_threshold(70)` → 2；`≥ mild_threshold(40)` → 1；否则 0 |
| `saturation_limit`（property） | → `float` | `clamp(limit_base(30) + limit_per_temp(0.7) × temp, 0, conc_max(100))` |
| `supersaturated`（property） | → `bool` | `conc > saturation_limit + 1e-9` |
| `saturation_fraction`（property） | → `float` | 未过饱和返回 0；否则 `clamp((conc − limit)/(conc_max − limit), 0, 1)`，供 `GameScene` 写入 `app.bg_sat` 加深背景浑浊薄雾 |
| `_opponent_danger_zones`（扩展） | → `list[(cx, cy, radius)]` | 第三批另含：`so2/h2s/co/br2` 毒气云（`cloud.radius`）、`fuel` 燃气云（`radius×blast_factor(0.9)`）、液溴池（`pool.radius`）；危险品 `dryice`（固定 1.0）、`br2`（`pool_radius×scale`）、`fuel`（`cloud_radius×scale×0.9`）、`toxic`（`cloud_radius×scale`）；`PendingBurst` 待爆点（`drop` 按 `volatile_radius`、`ng` 按爆炸半径、`fuel` 按 `cloud_radius×scale×0.9`，`dryice` 无害不计）；`o2/smoke/co2` 云不在 `toxic_gases` 中、不计 |

### 5.2 `App`（`src/modules/app.py`）

| 函数 | 说明 |
| --- | --- |
| `__init__(data_dir=None, settings=None, profile=None)` | 加载/覆盖 settings、profile、各模式最高分 `self.highscores = load_highscores(...)`；初始化 `Translator`、pygame、窗口、`AudioManager`、`Background`、5 个场景，默认进入 `menu`。`pygame.init()` 后调用 `ui.clear_font_cache()` |
| `switch(name, **kwargs)` | 切场景并 `on_enter(**kwargs)`；进入 `menu/skins/mixing` 时重置 `bg_temp=None`、`bg_sat=0.0`（背景按常温配方色渲染，无过饱和浑浊） |
| `start_game(initial_length=None, injected_group=None, mode=None, control_mode=None, difficulty=None, custom=None)` | 切到 `game`，透传长度/注入基团/模式/操控方式/难度/自定义参数；缺省项由 `GameScene.on_enter` 从 `profile` 读取（`difficulty=="custom"` 时 `custom` 缺省用 `profile["custom"]`） |
| `settle_game(model, save=True)` | `mode = model.mode`（非法回退 `goal`）；`best_before = highscores[mode]`；`save` 时 `save_highscore(score, data_dir, mode=mode)` 并计算 `new_record = score > best_before and score > 0`；`summary = {score, length, won, mode, reason, new_record, best}` 并切到 `result` |
| `handle_event(event)` | 全局：`L` 切语言并保存、`M` 切静音并保存；其余转发当前场景 |
| `step(dt)` | 无事件推进一帧：`update + render + display.flip`（无头测试/截图脚本用） |
| `run(max_frames=None)` | 真实主循环：`clock.tick(fps)` 得到 dt 并夹到 ≤ 0.05s；处理 `QUIT`；`close()` 清字体缓存后 `pygame.quit()` |

### 5.3 `GameScene` 关键实现（`src/modules/scenes/game_scene.py`）

- **输入**：`control_mode` 在 `on_enter` 中由 `kwargs["control_mode"]` 或 `profile["control_mode"]` 解析（非法回退 `arrows`），`mode`（回退 `goal`）与 `difficulty`（按 `DIFFICULTY_CHOICES` 校验，回退 `normal`，可为 `custom`）同理；`custom = kwargs.get("custom") or profile.get("custom")` 经 `sanitize_custom` 存入 `self.custom`，随后 `GameModel(..., mode=self.mode, difficulty=self.difficulty, custom=self.custom if self.difficulty == "custom" else None)`；暂停面板「重新开始」显式透传当前 `mode/control_mode/difficulty/custom=dict(self.custom)`，结算页 `R` 走 `app.start_game()` 从档案读取（「出发」时已保存）。转向键按方案查表：`KEY_DIRECTION_SCHEMES = {"arrows": {↑↓←→}, "wasd": {W S A D}}`，键盘方案下 `KEYDOWN` 只响应该表内按键，鼠标移动被完全忽略；`mouse` 方案下方向键/WASD 均不响应，`MOUSEMOTION` 且 `rel != (0, 0)` 时置 `_mouse_active = 1.0`（常驻不过期），`_poll_continuous_input()` 仅在 `control_mode == "mouse" and _mouse_active > 0` 时读取鼠标位置，以蛇头像素中心为原点取绝对值更大的轴（>16px 才生效）入队方向；暂停切换时 `_mouse_active = 0.0`，继续后需再次移动鼠标才激活。`Space` / `P` / `Esc` 在任何方案下都触发暂停切换；`win_pending` 状态下忽略所有转向键。手柄存在时（任何方案）读取 0 号手柄左摇杆 `get_axis(0/1)`（分量绝对值 >0.5 才入队方向），异常已捕获。
- **暂停覆盖层**：`paused=True` 时 `update` 直接返回；按键 Space/P/Esc 继续、R 重开、E 结束并结算；4 个按钮：继续游戏、重新开始、结束并结算、返回菜单（不保存最高分）；按钮下方分两行显示「模式 · 难度」（`pause.mode_*` · `pause.diff_*`）与「操作」（`pause.control_*`），面板高 372。
- **达标横幅（仅达标模式）**：`model.state == "win_pending"` 时冻结模拟、忽略键盘输入，绘制金色「碳链达标！」紧凑面板（标题 + 分数/长度 + 副标题 `win.sub`），`_finish_timer` 由 `win_delay(0.9)` 倒计时，归零后自动 `app.settle_game(model)`（`summary.won=True`、`mode="goal"`）。
- **里程碑提示条（仅无尽模式）**：`milestone` 事件播放胜利音效、发金色浮动文字并在场地顶部绘制金色胶囊提示条（`_render_milestone_toast`，内容 `toast.milestone` 含当前得分与长度），`_milestone_timer = 2.2` 秒，暂停时同样衰减；对局不中断。
- **场地绘制顺序**（`_render_field`）：网格线 → 火焰区 `_draw_fires` → 节点 → 强基团 `_draw_strongs`（统一红色 “!” 角标）→ 食物 `_draw_foods` → 离子掉落 `_draw_drops` → 成对反应物 `_draw_fh_pairs`（虚线 + 点标记 + 引信闪烁圈）→ 危险品 `_draw_hazards`（徽标 + 倒计时弧 / 警戒圈）→ 对手蛇 `_draw_opponents` → 杂质区 `_draw_impurities` → 玩家碳链 `_draw_snake` → 气体云 `_draw_clouds` → 爆炸/闪光环 `_draw_explosions`。屏幕层再按 震动偏移 → 镁光全屏白闪 `flash` → 浮动文字 → HUD → 暂停/达标覆盖层 叠加。
- **吃的区分度（类别角标 `_draw_badge`）**：圆底小角标，`plus` 绿色圆 + 白色 “+”（纯增长基团、安全掉落）；`down` 蓝色圆 + 向下箭头（减压基团 NH₂/COOH/SO₃H/PO₃H₂、降温 T−）；`up` 橙色圆 + 向上箭头（升温 NO₂、T+）；`alert` 红色圆 + “!”（强基团、易爆掉落）。普通基团按 `pressure<0 → down`、`temp>0 → up`、`temp<0 → down`、否则 `plus` 选择；调节型基团（down/up）外层另画随时间脉动的彩色外环（蓝 / 橙），纯增长基团无外环；效果型基团（菱形 T−/T+/Cat/Buf）不加角标。
- **离子掉落绘制（`_draw_drops`）**：安全离子 → 旋转的绿色虚线环 + `plus` 角标；易爆掉落（`fuse>=0`）→ 红色脉动光晕 + 红/黄脉动外环 + 按 `fuse / volatile_fuse` 递减的倒计时弧 + `alert` 角标；中心均按 `OPPONENT_IONS` 配色绘发光球体与离子符号。
- **杂质区绘制（`_draw_impurities`）**：紫灰色半透明污渍圆（半径 `impurity.radius × cell`）+ 5 个随 `fx_time` 环绕起伏的冒泡小圆 + 淡紫描边，透明度随剩余 `ttl / (total×0.35)` 淡出。
- **危险品绘制**：`_draw_hazards` 中倒计时型（含 HE，`_hazard_cycle` 取 `warning` 1.2 s）在徽标外画剩余时间弧与橙红外圈，HE 徽标为 `HAZARD_COLORS["HE"]=(255,204,96)` 暖金色 + 标签 “HE”。
- **一体化碳链绘制**（`_draw_snake`）：
  - 插值锚点：`t = clamp(model.move_acc, 0, 1)`，各节自尾向前朝前一节位置插值；`_snake_points(model)` 输出每节像素中心。蛇头插值方向带提前量：`running` 且 `pending_dirs` 非空时取 `pending_dirs[0]`（下一次 `step()` 将执行的方向），否则取 `direction`，因此按下转向键蛇头立即朝目标格弯折，到达格点时与逻辑位置重合、不再“跳头”；连续排队的第二个转向只预览第一个。若目标越界、非 `running` 或 `game_over` 则蛇头停在当前格中心。
  - 投影：绘制原子/键之前，先在每节原子球与蛇头下方偏移约 0.13/0.18 格处画两层低透明度深色椭圆（`(6,10,24,26/44)`），让 3D 球体有落地感。
  - 球棍键：由颈到尾逐段绘制圆头粗键（`sprites.draw_bond`），颜色由皮肤色向高光白混合并按尾端比例压暗，宽度 `max(6, round(cell*(0.34-0.10*ratio)))`（约 11→8 px，随尾变细）。
  - 身体原子球：尾→颈用 `sprites.draw_sphere` 绘制带左上高光与右下暗部的 3D 球，半径 `_atom_radius = cell*0.43*(1-0.24*ratio)` 自头向尾逐级收细（直径约 27.5→20.9 px）；消耗状态时球色与键色向红色 `(255,100,74)` 插值并按 `sin(fx_time*10)` 脉动。
  - 主链基团：在对应原子球外画基团色描边圈并叠加基团短标签（8–10 px，随球色自动取对比色），不额外增大球体。
  - 侧链基团：沿链切线求法线，按节索引奇偶交替伸向链两侧；在 `base_r + group_r*0.72` 处用短键（`draw_bond`，4 px）连接一个 `sprites.draw_group_branch` 3D 球簇（`group_r≈0.21*cell`，球簇贴靠主链原子而非外飞；OH 为单球 + H，其余按 `GROUP_BRANCHES` 组合多球，`C6H5` 特殊绘制六元环）；若该节属于拥挤对，球簇按 `pulse` 在基团色与警示红之间闪烁。
  - 蛇头：`head_size = cell * 1.50`（48 px，约为颈部原子直径的 1.7 倍，避免头重脚轻），`sprites.draw_molecule_head` 按皮肤绘制空间填充分子（含旋转：按 `direction` 把分子坐标系旋转到前进方向并带轻微呼吸动画、小眼睛指示方向）；护盾时头外有绿色光环；催化时金色脉动描边，消耗时红色描边。`sprites.draw_molecule_head` 的内部柔光随 `size` 等比缩放。
- **主菜单绘制**（`MenuScene`）：静态图层按需缓存——`_title_layers` 生成标题的柔光/纵向渐变（冷白→淡紫→冰蓝）/投影，`_glass_panel` 生成外发光 + 深蓝渐变玻璃面板（520×404，圆角 28），`_button_surface` 生成主/次按钮的渐变底、描边、高光与主按钮柔光边（选中/悬停两态），`_footer_shade` 为底部文字提供暗色渐变底衬；每帧绘制 3D 球棍苯环（`_draw_ring`，缓慢旋转、交替双键内侧短键 + 球棍原子）、漂浮药剂色气泡（`_make_bubble` 预渲染）、主视觉碳链（`_draw_hero_chain`：9 节球棍链，头部分子模型取 `app.profile["skin"]`，OH 侧链球簇朝上、C₆H₅ 侧链球簇朝下、CH₃ 主链标签，随 `time` 正弦起伏）、双模式最高分金色徽章（`app.highscores` 的 `goal` / `endless`，文字超宽时自动缩小字号）与 5 个按钮。按钮仍由 `ui.Button` 负责悬停与点击。
- **对手蛇绘制**（`_draw_opponents`）：按 `move_acc/move_interval` 逐节插值；灰色球棍骨架；每个强离子（`MnO4/Cr2O7`）前方那根键画成橙金高亮粗线并带脉动圈（弱键高亮）；离子球按 `OPPONENT_IONS` 配色绘成发光球体，强离子额外加亮色外圈与离子符号，头部最大并画小眼睛。
- **危险品/火焰/气体云/爆炸绘制**：`_draw_hazards` 画圆形徽标（`HAZARD_COLORS` 配色 + 化学式标签），倒计时型外圈画剩余时间弧与红圈，NG 未引燃时画红色警戒圈，P₄/Mn₂O₇/CrO₃ 画脉动提示圈；`_draw_fires` 画半透明橙红脉动火区；`_draw_clouds` 按类型画黄绿氯气云 / 白烟 / 半透明蓝白 O₂ 气泡；`_draw_explosions` 画向外扩张淡出的光环。
- **HUD**：左侧得分（24px 金色）、长度、对应模式最高分 `max(app.highscores[mode], model.score)`（达标模式显示 `hud.best_goal`，无尽模式显示 `hud.best_endless`）；中部状态标签（催化倒计时、缓冲护盾、消耗中、位阻张力 n/3、保护倒计时、`model.in_impurity` 时的紫色「杂质阻碍」`hud.impurity`），超出 x=800 自动截断；右侧温度条（含适宜区间底色与当前刻度线）与压力条（≥50 变黄、=100 变红）。
- **事件映射**：`_handle_events(events)` 把规则事件转为 `floats`（浮动文字，默认寿命 1.2s，最后 0.45s 淡出并上浮）、`audio.play(...)`、`shake`（屏幕震动，按 `sin` 抖动场地贴图偏移）与 `flash`（镁条爆闪全屏白幕）。新增：`eat_drop`（“吸收 {符号} +分数”，颜色取离子色、易爆混橙红，易爆或 ≥2 分播 `eat_special`）、`shatter`（“离子蛇解体！掉落 N 个离子”，含易爆时追加“其中 M 个易爆！”，播 `truncate`）、`impurity`（“杂质生成！”，`truncate` + 震动 0.20）、`impurity_slow`（“杂质阻碍！减速”）、`catalyst_blocked`（“催化被杂质终止！”，`truncate`）；`explode` 文案表 `EXPLODE_TEXT` 增加 `he`（“高能结合爆炸！”，暖金）与 `volatile`（“易爆离子爆炸！”，橙红），均播 `explode` + 震动 0.45。

### 5.4 其他核心函数

| 函数 | 说明 |
| --- | --- |
| `ui.draw_text(...)` | 普通文字走 `font.render`；若含 Unicode 上下标字符（`₀-₉₊₋`、`⁰-⁹⁺⁻`，中文字体缺字形），`_render_scripted` 按 run 切分：正文正常字号，上下标映射为普通字符并用 `0.64×` 小字号、基线上/下偏移（下移 `0.24em`、上移 `0.42em`）排版；`shadow=True` 时用 `BLEND_RGBA_MULT` 生成黑色 140 alpha 阴影层，再按 `anchor` 贴到目标表面 |
| `ui.text_width(text, size, bold=False)` | 与 `draw_text` 同口径测量像素宽度（含上下标降级），供调配界面配方换行使用 |
| `Background.base_color(temp=None)` | `mix_solution_color(recipe)`：以蒸馏水为基准（`WATER_COLOR`、`WATER_UNITS=6.0`），按 12 种药剂各自 `(用量, color)` 加权平均；给定 `temp` 时再经 `shift_color_for_temperature` 连续偏移（偏冷向 `COLD_TINT`、偏热向 `HOT_TINT` 插值） |
| `Background.set_particles(n)` / `set_stars(n)` | 夹取到 0–80 并重建/复用列表：已有对象优先保留前 n 个（`set_stars` 复用前 n 颗星），不足时随机补足；`Star` 含 `x, y, radius(1.0–2.6), alpha, phase, speed, sparkle, color`，约 42% 的星 `sparkle=True`，在 `render` 中额外画四芒星射线 |
| `Background.update(dt)` / `_new_vapor()` | — | `dt<=0` 直接返回；推进 `time`、颗粒位移回绕；雾气/气泡 `Vapor`：`age += dt`，寿尽（`age >= life`）移除，`x/y += vx/vy·dt`，气泡额外按 `sin(time·1.8 + phase)·12·dt` 左右摇摆，横向越出 `±(radius·2+8)` 回绕到另一侧，向上飘出顶边则移除；`_vapor_spawn_acc += dt`，每满 `VAPOR_INTERVAL(0.22)` 秒在数量 `< VAPOR_MAX(28)` 时追加一个新雾气（满员则丢弃本次累计），`__init__` 时 vapors 为空、`_vapor_spawn_acc=VAPOR_INTERVAL`（首帧无雾气，纯渲染保持确定性）。`_new_vapor`：68% 为 `mist`（半径 26–66、寿命 5–9 s、vy −6..−16、vx ±10、alpha 0.10–0.20），32% 为 `bubble`（半径 4–11、寿命 4–7.5 s、vy −26..−52、vx ±6、alpha 0.45–0.85）；颜色取 `mix_solution_color(recipe)` 提亮 38% 后与五种冷/暖色板插值 50% |
| `Background.render(surface, temp=None)` | — | 以 `base_color(temp)` 推导上/中/下三色做纵向分层渐变（缓存于 `_grad_surface`，键为三色+尺寸）→ 8 团柔光径向光斑（冷色混紫 `(156,116,246)`、暖色混粉 `(240,146,222)`，叠加混合）→ 低透明度晶面短划线 `facet` → 反光颗粒（半径 2.0–4.4，带高光点）→ 雾气/气泡（画在最底层柔光之上、星点之下：`k = 淡入(前 0.8 s) × 淡出(最后 35% 寿命)`；mist 画三层同心半透明圆，bubble 随年龄略放大并画半透明填充 + 亮环 + 左上高光点）→ 闪烁星星（`sin(phase + time*speed)` 调亮度，sparkle 星画十字星芒） |
| `Background.stir(cx, cy, dx, dy, radius=170)` | 对半径内颗粒按 `weight = 1 - dist/radius` 旋转（转角 `±0.10*(0.35+weight)`，方向由位移叉积决定）并沿拖动方向平移 `0.45*weight*dx/dy`；返回权重和作为“搅拌强度”，用于触发搅拌音效节流（0.28s） |
| `sprites.draw_sphere(surface, center, radius, color)` | 从缓存 `sphere_surface(px_radius, color)` 取带高光/暗部的 3D 球表面并贴到目标表面；`draw_bond(surface, a, b, color, width)` 画两点间的圆头粗键（同点不画） |
| `sprites.draw_molecule_head(surface, center, size, skin_id, color, direction=(1,0), outline=None, time=0.0)` | 按 `MOLECULE_HEADS[skin_id]` 的原子列表（相对坐标 `ax, ay`、半径比例 `ar`、颜色）用 `_rotate_xy` 旋转到 `direction` 后逐球 `draw_sphere`（带柔光底晕），表面按 `(skin_id, color, size, direction)` 缓存；再沿朝向画带高光的双眼；`outline` 为脉动描边环（催化金色 / 消耗红色）；未知皮肤回退到 `graphite` 原子表 |
| `sprites.draw_group_branch(surface, center, outward, radius, group_id, color, crowded=False, pulse=0.0)` | 按 `GROUP_BRANCHES[group_id]` 的球簇定义（外伸距离、切向距离、半径比例、颜色）沿 `outward` 画短键 + 3D 小球并画中心球；`C6H5` 特殊分支画六边形苯环 + 6 个顶点球 + 中心球；`crowded=True` 时在球簇外画按 `pulse` 变大的警示红圈；零向量方向兜底朝上 |
| `sprites.clear_caches()` | 清空球体/蛇头表面缓存（`ui.clear_font_cache` 类似，测试与重建 App 时使用） |
| `config_store.load_profile(data_dir)` | 深度合并默认偏好；配方清洗为 `DEFAULT_RECIPE` 的 12 个键（旧 6 键存档自动迁移，非法/越界夹到 0–5 或 0）；`particles` 与 `stars` 夹到 0–80，缺省/非法 `stars` 取 55 并写回；`language` 非 `zh/en` 回退 `zh`，`muted` 转 `bool`；`mode` 非 `MODES` 回退 `goal`、`control_mode` 非 `CONTROL_MODES` 回退 `arrows`、`difficulty` 非 `DIFFICULTY_CHOICES`（easy/normal/hard/custom）回退 `normal`；`custom` 经 `sanitize_custom` 收敛后写回；与默认值有差异或文件缺失时写回 |
| `config_store.load_highscores(data_dir)` | 返回 `{"goal": int, "endless": int}`；缺文件/损坏返回全 0；旧版 `{"high_score": n}` 同时迁入两个模式；单项非法回退 0，其余保留 |
| `config_store.save_highscore(score, data_dir, mode="goal")` | 只增不减地更新指定模式（非法 `mode` 回退 `goal`）并写盘，返回写入后的完整字典 |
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
│   ├── test_game_model.py      # 规则引擎单测（217）
│   ├── test_app_flow.py        # 无头集成测试：场景流转/交互/存档（30）
│   ├── test_ui.py              # 富文本/面板/进度条/按钮/精灵与分子模型（12）
│   ├── test_background.py      # 背景混色/颗粒/星星/搅拌/渲染/过饱和泛白（16）
│   ├── test_audio.py           # 音效加载/静音/降级（4）
│   ├── test_config_store.py    # 配置/偏好迁移/最高分读写/第三批默认值（17）
│   ├── test_chemistry.py       # 颜色工具与数据表（8）
│   └── test_i18n.py            # 词条完整性与翻译器（6）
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
- 从 V1.0/旧版升级时若已有 `data/settings.json`，其中的旧数值会覆盖同名的 V1.1 默认值（例如旧的 `fh` 字段）；`deep_merge` 只补不覆盖，因此新增的 `difficulties` 难度预设、`opponent.ai_level`（缺省 0）、`opponent.turn_inertia`、`opponent.drop`、`hazards.he`、`gameplay.blast_scale` 会自动补齐；第三批新增的 `reactions/toxicity/delayed/flammable/phase`、`hazards.dryice/br2/fuel/toxic`、`groups.PEROX/AZIDO`、`spawn.food_weights` 新键同样会自动补齐（但旧 `difficulties.*.hazards.weights` 若已存在则不会自动加入四类新危险品权重，建议删除 `data/settings.json` 重新生成）。删除该文件即可按最新默认值重新生成，`profile.json` 自动迁移（缺 `difficulty` 补 `normal`、缺 `custom` 补默认 12 旋钮并写回），`highscore.json` 保留。
- Linux/macOS 同样可运行（需系统含中文字体，或在游戏内按 `L` 切到英文界面）。

## 8. 配置说明

### 8.1 可修改参数位置

| 想改什么 | 改哪里 |
| --- | --- |
| 任何玩法数值（速度、温度、截断比例、危险品半径、对手蛇数量…） | 运行一次后编辑 `data/settings.json`（或直接改 `src/modules/config_store.py` 的 `DEFAULT_SETTINGS`；删除 `data/settings.json` 会按默认值重新生成） |
| 成对反应种类 / 引信 / 半径 / 截断等级 / 产气参数 | `DEFAULT_SETTINGS["fh"]["kinds"]` 与 `spawn_weights`（键 `hf/hcl/hbr/hi/cl2`）；`GameModel._resolve_pair` 按 `mode="gas"` 或爆炸分支处理 |
| 危险品频率、上限与效果参数 | `DEFAULT_SETTINGS["hazards"]`：`weights / max_active / spawn_delay / spawn_interval` 与各子项 `alkali/p4/mg/na2o2/ng/mn2o7/cro3/he/dryice/br2/fuel/toxic/fire/cloud`（`he` 含 `warning/radius/tier/temp/impurity_count/impurity_ttl/impurity_radius/impurity_spread/impurity_slow/smoke_radius/smoke_ttl`；`dryice` 干冰寿命/CO₂ 云/灭火半径/熔化温度；`br2` 液溴预警/池扩散/腐蚀/毒性与蒸发；`fuel` 燃气预警/云/引燃延迟/爆燃系数/火焰；`toxic` 毒气预警/云/漂移） |
| 组合反应 / 中毒 / 延爆与连锁 / 易燃燃烧 / 相变与析晶 | `DEFAULT_SETTINGS` 的 `reactions`（`window/max_recent/kinds`：7 种组合的配对、得分、护盾、浓度、温压、暴沸、毒性、易燃参数）、`toxicity`（阈值、减速、衰减、毒气云列表、基团毒性增量、Buf 解毒量）、`delayed`（`peroxide/azide` 引信与半径/升温/烟、`chain_delay/chain_score`）、`flammable`（易燃倍率、燃烧时长/节拍/掉尾、O₂ 加速因子）、`phase`（浓度上限/衰减、溶解度公式、析晶间隔/上限/得分/降浓、回溶余量、离子补浓、CO₂ 减速）；难度预设的 `hazards.weights` 同步含 `dryice/br2/fuel/toxic` |
| 难度选择器（三档预设 + 自定义） | `DEFAULT_SETTINGS["difficulties"]` 或 `data/settings.json` 的 `difficulties.easy / normal / hard`：每档覆盖 `gameplay`（`base_speed / max_speed / speed_step / speed_step_every`）、`opponent`（`count / move_interval / ai_level / turn_inertia`）、`hazards`（`max_active / initial / spawn_delay / spawn_interval / weights`）、`fh`（`max_pairs / initial_pairs / respawn_delay / spawn_weights`）；当前所选难度存 `profile.json` 的 `difficulty`（默认 `normal`，可为 `custom`）；顶层的同名数值作为无预设时的回退，`opponent.ai_level` 顶层默认 0（旧随机游走）。第四档「自定义」不改 `difficulties`，而是在 `config_store.py` 的 `CUSTOM_DEFAULTS / CUSTOM_RANGES` 定义 12 个旋钮（`player_speed / opponent_interval / opponent_count / opponent_inertia / opponent_ai / blast_scale / hazard_max / hazard_initial / pair_max / pair_initial / food_target / strong_target`），值存 `profile.json["custom"]`，`custom_overrides` 负责映射到各配置分组 |
| 对手蛇数量、长度、速度、成长、转向惯性与剪断得分 | `DEFAULT_SETTINGS["opponent"]`（`count`、`ai_level` 0=随机游走 / 1=避让眼前危险 / 2=两步前瞻并远离玩家、`turn_inertia` 转向后强制直行步数、`drop` 解体掉落物得分/增长/易爆引信/爆炸/产物参数）；难度预设中的 `opponent.count/move_interval/turn_inertia/ai_level` 会按档覆盖；离子种类与强弱在 `chemistry.OPPONENT_IONS` 与 `OPPONENT_ION_ORDER` |
| 默认配方 / 默认粒子数 / 默认星星数 / 默认偏好 | `config_store.py` 的 `DEFAULT_RECIPE`、`DEFAULT_PROFILE` |
| 新增/调整可吃基团（得分、主/侧链、位阻、温度、压力、效果、颜色） | `DEFAULT_SETTINGS["groups"]` 与 `spawn.food_weights`（第三批新增效果基 `PEROX`/`AZIDO`，由 `effect="peroxide"/"azide"` 走 `_start_fuse`）；同步在 `i18n.py` 的 `g.<ID>` 词条、`sprites.GROUP_BRANCHES`（侧链 3D 球簇形态）中补充 |
| 新增强基团（一级/二级） | `DEFAULT_SETTINGS["strongs"]`：`label/tier/color` 与 `spawn.strong_weights`；`tier=2` 即二级截断 |
| 新增皮肤 | `chemistry.SKINS` 增加 `{id, color}` 条目、`sprites.MOLECULE_HEADS` 增加 `id -> {"atoms": [(x, y, r, color), ...]}` 分子模型，并在 `i18n.py` 添加 `skin.<id>.name` 与 `skin.<id>.desc`（`test_i18n`/`test_ui` 会校验齐全） |
| 新增药剂 | `chemistry.REAGENTS` 与 `DEFAULT_RECIPE` 增加同 id 条目，并在 `i18n.py` 添加 `reagent.<id>.name` |
| 音效映射 | `audio.SOUND_FILES`（事件名 → `assets/sounds/` 下文件名；`test_audio` 断言 12 个） |
| 界面文案 | `i18n.TEXTS`（每个 key 必须同时提供 `zh` 与 `en`） |
| 默认音量 | `settings.json` 的 `audio.volume`（0.0–1.0） |

### 8.2 屏幕与窗口

- 默认 1280×800。界面按 1280×800 固定坐标布局；修改 `display.width/height` 仅窗口变化，不推荐随意改（布局未做自适应）。

## 9. 测试方案

### 9.1 自动化测试（`python -m pytest -q`，当前 310 passed）

| 测试文件 | 数量 | 覆盖内容 |
| --- | --- | --- |
| `test_game_model.py` | 217 | 移动/转向缓冲/禁止反向、撞墙/撞自身/允许进尾格、吃各类食物与主侧链标记、22 种基团表与新基团得分/附着/压力/温度效果、催化×2 与加速、护盾抵消、一级随机截断上下界与 HBr/HI 自定义比例、二级截断+消耗逐跳扣尾与吃食物解除、节点降温公式/保护/冷却重生、温度夹取与压力累积/回落/减速/满载扣尾、5 种成对反应（靠拢/吸附/引信/爆炸半径与等级/Cl₂ 气体云/重生）、开局对手蛇按难度 2/3/4 条生成/离子序列保证强离子/移动/成长到上限/剪断强离子夺尾并计分/转向惯性（转向后强制直行 2 步、直行被挡紧急转向重置惯性）/AI 0/1/2 级与两步前瞻/撞击非剪断时玩家一级截断+冷却+护盾+对手解体掉落（每节一个 `DropItem`、碰撞格不掉、安全离子 +1/+1、强离子易爆 +2/+1 引信 1.8 s）/掉落落点被占时就近搬迁或无可选格跳过/易爆掉落引信归零引爆（半径 1.3、一级、升温 +4、MnO₄⁻ 白烟 / Cr₂O₇²⁻ 火焰）/吃掉落计分增长与吃下即拆除引信/对手重生、8 类危险品（碱金属爆燃+火焰区、Mg 爆闪不致命、P₄ 引信与高温自燃、Na₂O₂ 氧气云减速无伤、NG 近炸引信、Mn₂O₇ 接触小爆+消耗、CrO₃ 接触二级+压力、HE 高能结合预警 1.2 s 爆炸半径 2.0 升温 +10 白烟；催化期间引爆生成 3 个杂质区半径 0.95 ttl 6 s 散布 0.6–2.4、杂质区减速 0.7 并终止催化与 `catalyst_blocked`、重复生成上限 12 丢最早、未催化不生成）、AI 危险区含杂质区与已点燃易爆掉落（horizon 内引信才计入）且半径随 `blast_scale` 缩放、火焰/气体云/爆炸特效衰减、位阻拥挤判定/锁定/张力/扣尾/解除、达标模式分数/长度达标进入 `win_pending` 且 `win` 只发一次、无尽模式越过达标线仅发一次 `milestone` 并保持 `running`、非法模式回退 `goal`、预注入基团、事件队列、随机生成约束、难度预设合并（normal / easy / hard 四维度、非法难度回退 normal）、自定义难度（`custom` 12 旋钮覆盖玩家速度/对手数量移速惯性 AI/危险品与成对反应数量/食物与强基团目标数、非法值与超界夹取、initial ≤ max、`blast_scale` 同时缩放爆炸/火区/闪光/烟雾/杂质与 AI 危险区、`difficulty="custom"` 无 custom 时用默认旋钮）、对手蛇 AI 0 级无视危险 / 1 级避让眼前火焰·已点燃成对反应的爆炸圈·CrO₃ / 1 级 15% 失误回退 / 2 级两步前瞻与远离玩家头部与预测身位（含惯性下第二步只能直行的评估）、危险区集合覆盖（含 Cl₂ 云、接近中的成对反应仅挑战档计入）；第三批：组合反应双触发（4 s 时间窗、链尾相邻含被顶替尾节、同一口只触发一次）与 7 种反应效果（KCl/NaCl 护盾与已有护盾加成、中和温压浓度、高温暴沸额外升温与掉尾且不致命、甲醇/硝基苯加毒、乙醇易燃、氧化还原解毒）、毒性累积（基团增量、Buf −30、节点清零）与衰减/两级阈值解缓/毒气云与液溴池 +8/s/重度中毒每 2 s 扣尾可致长度失败/毒性满 100 判 `poison`、PEROX/AZIDE 随身引信（点燃·再吃替换·Buf 与节点拆弹·到时以蛇头为中心一级截断且护盾可挡·震碎范围内对手·留烟并升温）、连锁引爆（爆炸波及易爆掉落/NG/干冰/燃气云入队 0.3 s 后二次爆燃、液溴池立即蒸发、每次连锁 +2 分与 `chain` 事件、干冰连锁不爆只升华）、易燃与燃烧（乙醇 6 s 易燃提速 ×1.1、火区/镁闪/燃气爆燃点燃蛇头、燃烧 5 s 每 1 s 掉 1 节并可长度失败、O₂ 云内节拍减半、CO₂ 云/COLD 与降温食物/节点灭火、燃烧蛇头引燃燃气云）、三态相变（干冰接触一级截断+护盾+立即升华、18 s 自然升华、受热/火焰/镁闪升华并生成 CO₂ 冷雾减速无毒且灭火、液溴预警铺展 0.5 s 腐蚀掉尾可致失败、受热或遇火蒸发为溴蒸气云、燃气云漂移遇火 0.3 s 爆燃半径 ×0.9 并留火、SO₂/H₂S/CO 命名毒云）、析晶（浓度夹取/自然衰减/上限 `30+0.7×temp`、过饱和每 3 s 析出盐晶且不占蛇身/盐晶占格/最多 4 个、吃盐晶 +3 分 +1 节 −8 浓度、浓度回落 >8 全部回溶并发 `dissolve`、降温促成过饱和与加热回溶）、AI 危险区含毒气云/燃气云（×0.9）/液溴池/干冰/新危险品/待爆队列、新危险品生成计时（dryice 18 s，br2/fuel/toxic 1 s）、自定义 `blast_scale` 缩放新液池/云/引信/燃气爆燃半径 |
| `test_app_flow.py` | 30 | 无头驱动 `App`：启动入菜单、5 场景渲染冒烟、菜单键鼠导航与退出、语言/静音切换并跨重启持久化、蛇头选择（选卡/长度夹取/注入/模式·操控方式·难度选择及 Esc 回滚/出发写偏好并开局/所选难度传入模型与暂停重开沿用）、自定义难度弹窗（打开时拦截底层按钮、12 旋钮加减与边界夹取、`hazard_initial ≤ hazard_max`、`pair_initial ≤ pair_max`、重置、Esc/Enter 关闭、Esc 回滚不保存、中英渲染）、自定义难度开局/暂停/重开/持久化（模型与 cfg 各字段、初始对手 4/食物 9/强基团 3/成对反应 1/危险品 2、profile 保存 `difficulty="custom"` 与 `custom`、返回蛇头选择页保留 custom、`start_game(difficulty="custom")` 复用档案、切回 easy 时 `custom=None`）、新机制渲染冒烟（类别角标、安全/易爆掉落、杂质区与 HUD「杂质阻碍」、HE 危险品、he/volatile 爆炸环、火焰、烟雾）与新事件飘字/震动（eat_drop/shatter/impurity/impurity_slow/catalyst_blocked/explode he/explode volatile）及中英渲染、背景雾气在 `background.update(1.0)` 后生成并可渲染、溶液调配（实时预览/返回回滚/保存/重置/药剂夹取/星星数量夹取与保存/配方换行）、暂停/继续/结束/重开按钮与快捷键、失败结算按模式写最高分与新纪录、结算重开/返回、达标模式横幅期间忽略按键并自动按胜利结算、无尽模式里程碑提示条随后继续对局与结算、暂停返回不保存、各操控方案互斥（方向键/WASD 忽略其他输入、鼠标需移动激活且常驻、暂停重置后再移动激活）、全局快捷键、蛇头转向提前插值（单转向/连续两转向/贴墙与结束保护）、难度来自档案与参数（非法难度回退 normal、暂停面板中英渲染、旧档案缺少 `difficulty` 补齐写回）、第三批新机制渲染与事件冒烟（干冰/液溴/燃气/有毒危险品、液溴池、盐晶、待爆队列、CO₂/燃气/溴蒸气/SO₂ 云、peroxide/azide/fuel 爆炸环、引信胶囊与蛇头倒计时弧、易燃/燃烧/轻度·重度中毒/析晶中胶囊、HUD 毒性条、`app.bg_sat` 过饱和背景同步；`combo` 硝基苯与“苦杏仁味……”飘字；boil/redox/poison/poison_tick/fuse_start/fuse_disarm/explode 三个新来源/chain/ignite/extinguish/sublimate/pool/corrode/crystal/dissolve/eat_crystal/新 gas 共 23 条事件文案与震动；燃烧+轻度中毒状态与中英切换；`game_over("poison")` 进入结算且原因文案中英正确） |
| `test_ui.py` | 12 | 上下标 run 切分与宽度测量、富文本锚点与像素输出、阴影/锚点、面板/进度条比例与夹取、按钮悬停/点击/禁用/自定义文本、字体缓存清理、蛇头与苯环绘制、球体表面缓存与球棍绘制、14 套分子蛇头全皮肤全方向覆盖与未知皮肤兜底、全部侧链基团分支球簇绘制与零向量兜底 |
| `test_background.py` | 16 | 默认配方/粒子数/星星数、异常偏好容错、颗粒与星星夹取复用、配方清洗、混色与温度偏移一致、粒子漂移回绕、搅拌仅影响半径内颗粒、渲染渐变与温差色调、闪烁四芒星像素影响、不修改入参；雾气/气泡：初始为空、仅 `update` 生成（按 0.22 s 间隔，1.0 s 生成 5 个）、寿命到期移除、横向越界回绕、上浮移动、数量封顶 `VAPOR_MAX=28`、渲染（雾气提亮中心、气泡高光点）、生成与将尽时淡入淡出不崩；过饱和泛白与晶核闪光：`saturation` 0.0/0.9/1.0 渲染像素不同、负值归零、超界夹取、`None` 等同 0.0 |
| `test_audio.py` | 4 | 资源文件齐全、加载 12 个音效与静音/音量夹取、目录缺失降级、混音器不可用降级（monkeypatch） |
| `test_config_store.py` | 17 | 默认文件生成（含 V1.1 新默认值、`mode`/`control_mode`、`difficulties` 三档预设齐全与顶层 `ai_level=0` / normal `ai_level=1`、对手 `turn_inertia=2` 与 `drop` 配置、`hazards.he` 含杂质参数与默认权重 `he=5`、`gameplay.blast_scale=1.0`）、第三批五系统默认值（危险品权重 `dryice=4/br2=3/fuel=4/toxic=3` 与 `dryice/br2/fuel/toxic` 参数、`reactions` 窗口 4.0/上限 24/7 种组合的配对与数值、`toxicity` 阈值·衰减·基团毒性与 `toxic_gases`、`delayed` 引信与连锁参数、`flammable`、`phase` 析晶参数、22 种基团含 PEROX/AZIDO 效果·得分·不增长、`food_weights` 含 PEROX 3/AZIDO 2、三档难度 `hazards.weights` 键集合与顶层一致）、难度预设覆盖四维度且随档位单调变化（玩家速度、对手数量 2/3/4 与移速 0.26/0.19/0.14 与 AI 0/1/2、危险品与成对反应数量/间隔、高危权重与温和/爆炸类偏向、`he` 权重 3/5/8）、部分字段合并、损坏备份 `.bak` 重建、保存重载、偏好夹取（星星 0–80）、V1.0 旧配方迁移与 `stars` 补齐、`mode`/`control_mode`/`difficulty` 非法回退、`difficulty="custom"` 合法保留、旧档案缺 `difficulty`/`custom` 迁移写回、`CUSTOM_DEFAULTS`/`CUSTOM_RANGES` 一致性、`sanitize_custom` 夹取取整与 initial ≤ max、`custom_overrides` 各字段映射（含 `max_speed=max(基准, player_speed)`、`blast_scale`）、偏好往返（含难度与 custom）、分模式最高分只增不减、旧版单一 `high_score` 迁入双模式与单项损坏回退、`deep_merge` 不修改入参 |
| `test_chemistry.py` | 8 | 颜色换算/夹取/插值/明暗、数据表完整性（14 皮肤、12 药剂、7 对手离子、2 强离子、危险品与云/池配色含 HE 及 CO₂/Br₂/燃气/SO₂/H₂S/CO 且均为合法 RGB）、混色（纯水/加药偏移/忽略非法值）、冷热因子区间、温度偏移方向 |
| `test_i18n.py` | 6 | 所有 key 同时含非空 zh/en、除符号外 zh≠en、查找与格式化、切换与未知语言回退、配置中的皮肤/药剂/基团均有词条、自定义难度（`DIFFICULTY_CHOICES` 含 custom、12 个 `custom.*` 旋钮词条、弹窗/新事件/新 HUD 词条齐全）、第三批五系统词条（HUD 毒性/轻度·重度中毒/易燃/燃烧/引信/析晶中、`reason.poison`、7 条 `combo.*` 及 `{score}` 占位、全部 `ev.*` 新事件与 `{sec}/{amount}/{score}/{count}` 占位、`crystal.label`、`fuse.peroxide/azide`、`g.PEROX/AZIDO`） |

测试约定：

- `tests/conftest.py` 在导入 pygame 前设置 `SDL_VIDEODRIVER=dummy`、`SDL_AUDIODRIVER=dummy`、`PYGAME_HIDE_SUPPORT_PROMPT=1`，所以 `pytest` 不会弹窗、不占用声卡。
- `test_app_flow.py` 每个用例用 `tmp_path` 作为 `data_dir`，互不污染；不写入仓库 `data/`。
- 无头截图/冒烟脚本（不作为仓库文件提交）同样设置 dummy 驱动，用 `App.step(dt)` + `pygame.image.save` 导出各场景画面用于目视检查。

### 9.2 手动试玩清单（对应需求）

| 步骤 | 操作 | 预期 |
| --- | --- | --- |
| 启动 | 双击 `start_game.bat` 或 `python -m src.main` | 出现 1280×800 窗口，背景为偏紫的分层晶体溶液色、柔光光斑、晶面短划、漂浮反光颗粒与闪烁四芒星，并持续有半透明雾气与带高光的气泡缓慢上升、左右摇摆、淡入淡出；主菜单显示渐变发光标题、副标题装饰线、主视觉碳链（匹配所选蛇头皮肤，带 OH/CH₃/C₆H₅ 基团）、两侧旋转的 3D 球棍苯环、漂浮药剂色气泡、玻璃拟态面板与双模式最高分金色徽章（`达标最高 X · 无尽最高 Y`）、主/次玻璃按钮及底部提示 |
| 菜单 | 点击各按钮 / ↑↓ + Enter（可按 L 切英文检查排版） | 鼠标悬停或键盘选中时按钮高亮（主按钮柔光呼吸、次按钮左侧金色指示条）；开始游戏→蛇头选择；溶液调配→调配界面；语言/音效切换并即时反映在按钮文字；中英文标题/按钮/标语/双最高分徽章均完整不溢出；退出关闭窗口 |
| 蛇头选择 | 浏览 14 张卡片（点击切换）、+/− 调长度 3–8、选注入基团、第一行「模式」选 达标/无尽、「难度」选 轻松/标准/挑战/自定义，第二行「操作」选 方向键/WASD/鼠标（右侧实时显示当前难度说明）、点「出发」或 Enter；点「自定义」打开 12 旋钮弹窗：玩家速度、对手间隔、对手数量、对手转向惯性、对手 AI、爆炸/危险区缩放、危险品上限/初始、成对反应上限/初始、食物目标、强基团目标，用 −/+ 调整、「重置」恢复默认、「完成」或 Enter 关闭、Esc 关闭 | 卡片名居中显示且中英文均不溢出相邻卡片；选中卡片右下角有金色圆点、下方显示对应分子说明；所选模式、难度与操作方式蓝底金框高亮（中英文标签与按钮均不重叠）；打开自定义弹窗时底层按钮不可点，数值显示格式为速度 `6.0`、间隔 `0.19`、缩放 `×1.0`、其余整数，达到上下限时按钮置灰；危险品/成对反应初始数自动不超过上限；「重置」回到默认 6.0/0.19/3/2/1/×1.0/2+1/2+1/8+4；Esc 关闭弹窗保留已调数值并回到蛇头选择（difficulty 仍为 custom），再按 Esc 返回菜单不保存；「完成」后「出发」把 `difficulty="custom"` 与 `custom` 写入 `profile.json` 并开局；重开沿用自定义；可随时切回预设档 |
| 难度 | 蛇头选择页切换 轻松 / 标准 / 挑战（及 自定义）后出发，中文/英文各看一遍，并对比暂停面板与实战手感 | 轻松：玩家基础速度 5.2 格/s（上限 12，每 6 个提速 1）、对手 2 条 0.26 s/格、AI 0 级（纯随机游走，不躲危险，可能自己走进火/爆炸圈）、危险品最多 1 个且开局无（延迟 5 s 后每 10 s 补，偏温和 Na₂O₂/Mg/碱金属、NG 等减半，HE 权重 3）、成对反应最多 1 对且开局无（偏产氯气 cl2）；标准：基础 6.0（上限 14，每 5 个提速 1）、对手 3 条 0.19 s/格、AI 1 级（约 85% 避让眼前一步内的火焰/已点燃成对反应爆炸圈/NG 警示圈/Mn₂O₇·CrO₃·P₄ 邻近/HE 圈/杂质区/已点燃易爆掉落/Cl₂ 云，仍有 15% 失误与少量随机）、危险品最多 2 个且开局 1 个（每 7 s 补，原版权重 + HE 5）、成对反应最多 2 对且开局 1 对（每 4 s 补，原版权重）；挑战：基础 7.0（上限 15，每 4 个提速 1）、对手 4 条 0.14 s/格、AI 2 级（无失误，对下一步与再下一步做危险前瞻，并按引信/倒计时推算即将点燃的成对反应，远离玩家头部与玩家正前方一格，几乎不失误）、危险品最多 3 个且开局 2 个（延迟 2 s、每 5 s 补，NG/Mn₂O₇/CrO₃/HE 等高危权重 +50%）、成对反应最多 2 对且开局 2 对（延迟 3 s，偏爆炸类 HCl/HF/HBr/HI）；三档对手每次转向后都必须再直行 2 格（转向惯性 `turn_inertia=2`），因此不再“贴脸乱拐”，蛇身呈长直段折线；难度只改数值与对手躲避偏好，不改碰撞、剪断、计分、截断与对手不受爆炸伤害规则；说明文案随选择即时更新且中英文均完整显示 |
| 溶液调配 | 点 +/− 改 12 种药剂用量、颗粒密度与星星数量；按住鼠标拖动搅拌；「保存并返回」/「重置」/「返回」 | 背景底色、颗粒与星星实时变化（偏紫调和）；拖动处颗粒被带动并播放搅拌音效；保存后回菜单保持新配方/星星数；直接返回则回滚 |
| 移动与一体化碳链 | 按所选操作方案操作：方向键 / WASD / 鼠标（移动鼠标），或手柄左摇杆 | 仅所选方案生效：方向键方案下 WASD 与鼠标无效；WASD 方案下方向键与鼠标无效；鼠标方案下方向键/WASD 无效，且需移动鼠标激活、之后持续按指针方向转向（无超时），暂停后需再移动鼠标；蛇头按方向前进，支持最多 2 次转向缓冲，不可 180° 掉头；按下转向键时蛇头立即朝转弯后的格子弯折、无跳头；球棍原子链平滑滑动、原子饱满、键更粗、侧链球簇贴靠主链，转弯处自然弯折、尾端渐细；分子蛇头（48 px）带柔和投影，始终随方向旋转且眼睛朝前 |
| 吃食物 | 依次吃主链基/侧链基/效果基（含 NH₂、COOH、NO₂、SO₃H、i-Pr、t-Bu 等） | 得分/长度/温度/压力按表变化；食物右上角有类别角标：纯增长基团为绿色 “+”，减压（NH₂/COOH/SO₃H/PO₃H₂）与降温 T− 为蓝色向下箭头 + 蓝色脉动外环，升温 NO₂ 与 T+ 为橙色向上箭头 + 橙色脉动外环；强基团统一红色 “!”；效果基（菱形）不加角标；侧链基以 3D 小球簇从链侧交替伸出（Ph 为六元环球簇）；Cat 金色描边+倒计时、得分翻倍；Buf 绿色护盾环 |
| 强基团 | 撞 F/Cl/H/Br/I 与红色 Ox | 普通强基团随机切掉 30%–50% 尾节；Ox 切 50% 并出现“消耗中”倒计时且整条碳链泛红脉动，5 秒内每 0.5 秒少 1 节，吃任一食物/掉落解除；有护盾时只消耗护盾 |
| 成对反应 | 观察虚线连接的两点靠拢；靠近后停留或让身体在圈内；留意不同标签（H···F、H···Cl、H···Br、H···I、MnO₂···HCl） | 靠拢吸附后点燃引信并闪烁警示圈；HF 0.60 s/半径 3.0/二级，HCl 0.45 s/2.2/一级，HBr 0.40 s/2.0/一级 35–50%，HI 0.30 s/1.6/一级 40–50%；MnO₂+HCl 不爆炸，在中心生成黄绿色 Cl₂ 云约 3 s，蛇头进入后进入 5 s 消耗状态；爆炸命中蛇头直接失败（护盾可挡一次），仅命中身体按等级截断；4 s 后补新配对 |
| 危险品 | 观察场上的圆形徽标（Na/K/Na₂O/K₂O、Mg、P₄、Na₂O₂、NG、Mn₂O₇、CrO₃、HE）及外圈倒计时弧/警示圈 | 碱金属/氧化物预警 0.9 s 后爆燃（半径 2.0、一级、升温 +12）并留下约 2 s 火焰区，站进火区持续升温且每 0.5 s 掉 1 节；Mg 0.8 s 后白屏爆闪（半径 1.5、升温 +8、灼掉 1 节但不致命）；P₄ 3 s 引信或温度 ≥ 40 °C 时自燃生成白烟与火焰；Na₂O₂ 1.0 s 后放出 O₂ 气泡云（云内减速无伤）；NG 靠近 4 格内点燃 0.35 s 引信后爆炸（2.4、一级、升温 +6）；Mn₂O₇ 撞上即小爆（1.8、一级）并进入 5 s 消耗；CrO₃ 撞上即二级截断且压力 +15；HE（高能结合，暖金色徽标 + 1.2 s 倒计时弧）到时爆炸（半径 2.0、一级、升温 +10）并留白烟；若爆炸瞬间催化仍在生效，爆点周围再生成 3 个紫色冒泡杂质区（半径 0.95、持续 6 s、最多同时 12 个），蛇头进入杂质区减速为 0.7×、HUD 亮起紫色「杂质阻碍」并立即终止催化（飘字“催化被杂质终止！”）；场上危险品数量按难度/自定义上限（默认最多 2 个，被消耗后约 7 s 补货） |
| 对手蛇 | 开局即观察多色球棍离子蛇（Na⁺/K⁺/Cl⁻/NO₃⁻/SO₄²⁻/MnO₄⁻/Cr₂O₇²⁻）；用蛇头撞向高亮键/强离子；也观察对手蛇互撞/被你的身体挡住后的解体掉落 | 按难度 2/3/4 条对手蛇，各 6–8 节、每 0.26/0.19/0.14 s 移动一格、每 7 s 长 1 节至 14 节；每次转向后强制直行 2 格再考虑下一次转向（直行被挡时紧急转向并重新计数）；AI 按难度 0/1/2 级躲避（轻松纯随机游走；标准避开眼前火焰/爆炸圈/危险品/HE/杂质/已点燃易爆掉落/Cl₂ 云但偶有失误；挑战两步前瞻、按引信推算并将远离玩家头部与正前方）；强离子前有橙金高亮键与脉动圈；撞上强离子格（非头部）即从该处剪断，后半段接到自己链尾并得分（规则不变）；撞到弱离子或对手头部时玩家被一级截断（护盾可挡、1.5 s 冷却），同时该对手蛇立即解体：除碰撞格外的每一节化为掉落离子——安全离子（Na⁺/K⁺/Cl⁻/NO₃⁻/SO₄²⁻）为绿色旋转虚线环 + 绿色 “+” 角标（吃到 +1 分并长 1 节），强离子（MnO₄⁻/Cr₂O₇²⁻）为红色脉动环 + 倒计时弧 + 红色 “!” 角标（引信 1.8 s，吃到 +2 分长 1 节并拆除引信；未吃则到时小范围爆炸半径 1.3、一级截断、升温 +4，MnO₄⁻ 留白烟、Cr₂O₇²⁻ 留约 1.4 s 火焰区）；掉落物落点被占时就近挪到空格；对手消失后 4 s 重生 |
| 杂质/雾气 | 催化生效时踩 HE 或站在爆炸范围内等 HE 引爆；在任意场景停留观察背景 | 紫色冒泡污渍 6 s 内淡出，蛇头在内速度 ×0.7 且催化被清除；背景不断有半透明白雾与高光气泡从下方缓慢上浮、气泡左右摇摆、到顶或寿尽消失，密度均匀不遮挡前景文字与场地（仅画在场景底层背景，最多 28 个） |
| 节点 | 穿过青色六边形向下箭头节点 | 温度按公式降到 20–60 区间、压力清零、出现“保护”标签 3 秒；节点消失 20 秒后重生 |
| 温度/压力 | 离开 20–60 区间停留 | 压力条上升；≥50 速度明显变慢；满 100 每秒掉 1 节；回到区间内压力回落、背景渐变回配方色；吃减压基团可快速降压 |
| 空间位阻 | 相邻两节都带有侧链（如连续吃两个 OH，或 Ph/i-Pr/t-Bu 相邻）后频繁转弯 | 相邻侧链球簇闪红预警；HUD 出现“位阻张力 n/3”；转向后需直行 2 格才解除；锁定期内强行转向张力 +1，达 3 时掉 1 节并解除 |
| 组合反应（第三批） | 4 秒内先后吃下可配对的两样（如 K⁺/Na⁺ 掉落离子后吃 Cl⁻、吃 COOH/SO₃H/PO₃H₂ 后吃 NH₂、吃 CH₃ 后吃 OH、吃 C₂H₅ 后吃 OH、吃 C₆H₅ 后吃 NO₂、吃 CHO/C₂H₃/SH 后吃 MnO₄⁻ 掉落离子）；或让带标签的新尾节紧邻链尾另一标签（如上一口留下的标签与新长出的尾节相邻） | 触发时飘金色反应式并 +分：K+Cl→KCl 食盐 +5（无盾获盾，已有盾改 +3，浓度 +20）；Na+Cl→NaCl +3（无盾获盾，已有盾 +2，浓度 +12）；酸+NH₂ 中和 +2（温度 +4、压力 −10、浓度 +10；反应前温度 ≥ 60 额外暴沸“暴沸！蒸汽灼伤 -1”并再升温 +6，不致命）；CH₃+OH→甲醇 +3（毒性 +20）；C₂H₅+OH→乙醇 +3（HUD 出现“易燃 6.0s”，移速 ×1.1）；C₆H₅+NO₂→硝基苯 +4（毒性 +25，另飘“苦杏仁味……”）；CHO/C₂H₃/SH+MnO₄⁻→氧化还原 +4（毒性 −10，飘“MnO₄⁻ 褪色！”）；同一口同时满足时间窗与链尾相邻只结算一次 |
| 中毒（第三批） | 连续吃 CN/NO₂/C₆H₅/SH，或吃甲醇/硝基苯组合，或在 Cl₂/SO₂/H₂S/CO/Br₂ 蒸气云、液溴池中停留；观察 HUD 右侧第三行「毒性」条 | 毒性 0–100 开局 0，离开毒源每秒 −1；吃 CN +12、SH +10、NO₂ +8、C₆H₅ +10；毒气云/液溴池内每秒 +8 且移速 ×0.85；≥40 轻度中毒：毒性条变绿、HUD 胶囊「轻度中毒」、飘“轻度中毒！减速”、移速 ×0.85；≥70 重度：条变紫、胶囊「重度中毒」、飘“重度中毒！”且每 2 秒掉 1 节（飘“中毒 -1 节”，可致长度失败）；满 100 直接失败，结算原因「中毒过深」；吃 Buf 清除毒性 −30（并拆引信），踩节点清零（并拆引信、灭火），氧化还原反应 −10 |
| 延迟引信与连锁引爆（第三批） | 吃橙色「O-O」过氧基或红色「N₃」叠氮基食物；观察蛇头外圈倒计时弧与 HUD「不稳定引信」胶囊；在引信归零前吃 Buf 或踩节点；引信期间让蛇头靠近对手蛇或附近易爆掉落/NG/干冰/燃气云/液溴池 | 过氧基 +2 分不增长、引信 3.0 s；叠氮基 +4 分不增长、引信 2.2 s；再吃一个会替换引信重新计时；Buf/节点拆除（飘“引信已拆除！”）；到时以蛇头为圆心爆炸（过氧 2.0 半径/升温 +4/白烟，叠氮 2.4/升温 +6/白烟）：自身一级截断（护盾可挡、不直接判负，但可因长度 ≤2 判长度失败），范围内任意一节对手蛇整条解体掉落，并震动飘“过氧基爆炸！”/“叠氮基爆炸！”；爆炸或其它引信爆炸波及易爆掉落、NG、干冰、燃气云、液溴池时 0.3 s 后二次爆燃（液溴池立即蒸发），每次连锁额外 +2 分并飘“连锁引爆 +2” |
| 易燃与燃烧（第三批） | 吃 C₂H₅ 后 4 秒内吃 OH 得到乙醇（HUD「易燃 6.0s」），随后在易燃倒计时内让蛇头进火区、被 Mg 闪光罩住、或被燃气爆燃命中；观察燃烧中的蛇头；尝试在 CO₂ 冷雾中停留、吃 COLD/T− 或穿过节点 | 易燃期间移速 ×1.1，蛇身泛橙提示；被点燃时飘“引燃！”、震动、HUD 变为「燃烧 5.0s」，蛇身泛火红脉动并冒火：每 1.0 s 掉 1 节尾（飘“灼伤 -1”，可致长度失败），在 O₂ 云内节拍间隔减半（每 0.5 s 掉 1 节）；在 CO₂ 冷雾内立即熄灭、吃任意降温基团（COLD/T− 等）熄灭、踩节点熄灭、5 s 到时自然熄灭，均飘“火焰熄灭”；易燃未燃烧时再次吃乙醇刷新计时 |
| 干冰 / 液溴 / 燃气 / 毒气（第三批） | 观察场上新增的四类圆形徽标：CO₂（淡蓝干冰）、Br₂（红棕液溴）、FUEL（橙色燃气）、SO₂/H₂S/CO（黄绿/灰有毒气体）；分别撞干冰、等液溴预警后观察扩散的液池、靠近或引燃燃气云、站在毒气云中；加热（吃 T+/HOT 或火区旁）干冰与液池 | 干冰：开局带 18 s 倒计时，自然倒计时归零/接触蛇头（一级截断，护盾可挡）/温度 ≥ 60 °C 或被火焰·爆炸·镁闪波及即升华，飘“干冰升华！”，生成半径 2.0、2.5 s 的 CO₂ 冷雾（无毒，云内移速 ×0.8，熄灭蛇身燃烧，并扑灭 2.5 格内火焰）；液溴：预警 1.0 s 后“液溴泄漏！”铺开为液池，1.5 s 内从半径 0.8 扩散到 1.8，持续 8 s，蛇头在内每 0.5 s 掉 1 节（“液溴腐蚀 -1”）且每秒 +8 毒性；温度 ≥ 50 °C 或被火焰/爆炸波及立即蒸发为半径 2.2、2.8 s 的 Br₂ 毒云；燃气：预警 1.0 s 后“燃气泄漏！”生成半径 2.2、4.0 s、缓慢漂移的燃气云，遇火、爆炸、镁闪或燃烧中的蛇头 0.3 s 后“燃气爆燃！”（半径约为云半径 ×0.9、一级截断、升温 +6、留 1.6 半径的火焰区 1.8 s，易燃蛇头在范围内会被点燃）；SO₂/H₂S/CO：预警 1.0 s 后放出半径 2.2、3.2 s 的对应毒云（飘“二氧化硫逸出！/硫化氢逸出！/一氧化碳逸出！”），入云每秒 +8 毒性并减速 |
| 三态相变与析晶（第三批） | 连续吃离子掉落物（+5 浓度）、KCl（+20）、NaCl（+12）或中和（+10），或降温（T−/COLD/节点）后观察背景与地面晶格；吃盐晶；再升温（T+/HOT/NO₂/火区）观察晶体回溶 | 浓度 0–100 开局 0、每秒自然 −0.4；溶解度上限 = 30 + 0.7×温度（夹取 0–100，例如 25 °C 为 47.5）；浓度 > 上限即过饱和：背景叠加随过饱和度加深的泛白浑浊薄雾与晶核闪光，HUD 出现「析晶中」胶囊，每 3 秒在空格析出一枚可食「盐晶」（最多同屏 4 枚，飘“盐晶析出！”）；吃盐晶 +3 分、长 1 节、浓度 −8；当浓度比上限低 8 以上时全部盐晶回溶消失（飘“晶体回溶 ×N”）；降温（吃 T−/COLD、踩节点）降低上限促成过饱和，升温（T+/HOT/NO₂ 或站火区）抬高上限让晶体回溶 |
| 达标（达标模式） | 以达标模式开局，得分 ≥ 30 或长度 ≥ 25 | 弹出金色「碳链达标！」横幅（显示分数与长度）约 0.9 s，期间按键无效，随后自动进入结算：徽章「已达标」、结束原因「碳链达标，稳定存在」，最高分写入 `highscore.json` 的 `goal` |
| 里程碑（无尽模式） | 以无尽模式开局，得分 ≥ 30 或长度 ≥ 25 | 首次越线时播放胜利音效，蛇头旁浮动「里程碑达成！」并在场地顶部显示约 2.2 s 金色提示条（得分/长度/无尽模式继续），对局继续不会自动结束；结算徽章「无尽挑战」，最高分写入 `endless` |
| 暂停/结算 | Space/P/Esc 暂停；R 重开；E 结算；返回菜单；失败后 R / Esc | 暂停冻结画面，面板底部两行显示当前「模式 · 难度」与操作方式（如「难度：挑战 · 操作方式：鼠标」）；结算显示分数/对应模式最高分/最终长度/结束原因/新纪录；失败、主动结束与达标自动结算更新对应模式最高分，暂停返回菜单不更新 |
| 双语/静音 | 任意场景按 L / M | 全部界面文字中英切换（含四档难度名称与说明、自定义弹窗 12 旋钮与提示、新事件飘字、`杂质阻碍` HUD 标签）；音效静音/恢复；重启后保持 |
| 存档 | 删除 `data/`，或只删除 `data/settings.json`，或写入损坏 JSON 后启动；旧版 `highscore.json`（`{"high_score": 26}`）与缺少 `mode`/`control_mode`/`difficulty`/`custom` 的 `profile.json`；旧版 `settings.json` 缺少 `difficulties` 节点 | 自动重建 V1.1 + 第三批默认配置（`deep_merge` 自动补齐 `difficulties` 三档预设、`opponent.turn_inertia/drop`、`hazards.he/dryice/br2/fuel/toxic`、`gameplay.blast_scale`、`reactions/toxicity/delayed/flammable/phase`、`groups.PEROX/AZIDO`、`spawn.food_weights` 新键）；损坏文件被备份为 `.bak`；V1.0 旧 `profile.json` 自动迁移并保留旧配方用量；旧偏好补齐 `mode="goal"`、`control_mode="arrows"`、`difficulty="normal"`、`custom` 默认 12 旋钮并写回；非法难度如 `"nightmare"` 回退 `normal`，`"custom"` 合法保留；自定义值越界/非法读取时收敛回范围；旧单一最高分在读取时同时作为达标与无尽最高分，下次结算写为新结构；游戏正常启动 |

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
| 从 V1.0 升级后没有新危险品/对手蛇，或数值仍是旧版 | 旧 `data/settings.json` 与默认值 `deep_merge` 时，旧字段覆盖了同名新默认值（如旧 `fh.fuse_time/blast_radius`、旧 `opponent.spawn_length/steal_*`）；旧 `difficulties.*.hazards.weights` 已存在时也不会自动加入第三批 `dryice/br2/fuel/toxic` 权重 | 删除 `data/settings.json` 后重启，即按 V1.1 + 第三批默认值重新生成；`profile.json`/`highscore.json` 不受影响 |
| `settings.json` 缺少 `difficulties` 节点，或手改难度预设不生效 | 旧版本生成的 `settings.json` 没有该节点；或改在了顶层同名数值上（顶层只在无预设时作为回退） | 无需手动补：下次启动 `deep_merge` 会自动补齐 `difficulties.easy/normal/hard`（含新的对手 `turn_inertia`、`drop`、`hazards.he`、`blast_scale`）并写回；要自定义请在 `data/settings.json` 的 `difficulties` 节点内改对应档位，改完重启；删掉 `data/settings.json` 可恢复三档默认预设；临时调整某一局请直接用蛇头选择页的「自定义」弹窗 |
| 旧版对手蛇随机游走，或想改回随机游走 | 难度预设会让对手蛇按档位避障（标准 1 级、挑战 2 级），且每次转向后强制直行 2 格 | 想完全随机可把对应难度或顶层 `opponent.ai_level` 设为 `0`、`opponent.turn_inertia` 设为 `0`；或在「自定义」弹窗把对手 AI 调到 0、转向惯性调到 0 |
| 自定义难度改了没生效 / 读取后数值变了 | 自定义参数只在 `difficulty="custom"` 时生效，且读取/开局会经 `sanitize_custom` 夹取并取整（间隔保留两位小数、其余一位或整数，初始数不超过上限） | 在蛇头选择页点「自定义」调整后点「完成」，再点「出发」保存；检查 `data/profile.json` 中 `difficulty` 是否为 `"custom"` |
| 想恢复默认设置/最高分 | — | 删除 `data/settings.json`（恢复默认参数）、`data/profile.json`（默认中文/石墨/石墨配方）、`data/highscore.json`（清零最高分） |
| `pytest` 报 `no display name and no $DISPLAY environment variable` 或弹窗 | 未设置 SDL dummy 驱动 | 直接运行 `python -m pytest -q`（`tests/conftest.py` 已自动设置）；自写脚本需在导入 pygame 前设置 `SDL_VIDEODRIVER=dummy`、`SDL_AUDIODRIVER=dummy` |
| 手柄无反应 | 系统未识别或手柄未连接 | 键盘/鼠标不受影响；确认 `pygame.joystick.init()` 可用（异常已捕获） |

## 11. 版本变更记录

| 版本 | 日期 | 改动内容 |
| --- | --- | --- |
| 未发布优化·第三批（待验收） | 2026-12-15 | 五系统化学玩法扩展：① **组合反应**（`reactions`，7 种，4.0 s 时间窗 + 链尾相邻双触发，同一口只结算一次）：K+Cl→KCl（+5，无盾获盾/有盾 +3，浓度 +20）、Na+Cl→NaCl（+3，无盾获盾/有盾 +2，浓度 +12）、酸（COOH/SO₃H/PO₃H₂）+NH₂→中和（+2、温度 +4、压力 −10、浓度 +10；反应前 ≥60 °C 暴沸再升温 +6 并掉 1 节不致命）、CH₃+OH→甲醇（+3、毒性 +20）、C₂H₅+OH→乙醇（+3、易燃 6 s、移速 ×1.1）、C₆H₅+NO₂→硝基苯（+4、毒性 +25、飘“苦杏仁味……”）、CHO/C₂H₃/SH+MnO₄⁻→氧化还原（+4、毒性 −10）；② **中毒系统**（`toxicity`，0–100）：CN +12/SH +10/NO₂ +8/C₆H₅ +10，离开毒源每秒 −1，毒气云（cl2/so2/h2s/co/br2）与液溴池每秒 +8 并减速 ×0.85；≥40 轻度（移速 ×0.85、HUD 胶囊与飘字），≥70 重度（每 2.0 s 掉 1 节，可致长度失败），满 100 判负 `poison`（结算原因「中毒过深」）；Buf −30、节点清零、氧化还原 −10；HUD 右侧新增第三行毒性条（低绿/轻绿/重紫）；③ **延迟引信与连锁引爆**（`delayed`）：新效果基 PEROX（O-O，+2、不增长、引信 3.0 s、半径 2.0、升温 +4、白烟 1.6/1.4）与 AZIDO（N₃，+4、不增长、引信 2.2 s、半径 2.4、升温 +6、白烟 2.0/1.6），吃入点燃/替换、Buf 或节点拆除，到时以蛇头为中心一级截断（护盾可挡、不直接判负、可因长度失败）并震碎范围内任意节段受击的对手蛇（`_shatter_opponent(skip=None)`），HUD「不稳定引信」胶囊 + 蛇头倒计时弧；任意爆炸波及易爆掉落/NG 危险品/干冰/燃气云（圆心距 ≤ 爆炸半径 + 云半径）以 0.3 s 延迟入队 `PendingBurst`，液溴池立即蒸发，每次连锁 +2 分并飘“连锁引爆 +2”；④ **易燃与燃烧**（`flammable`）：乙醇易燃 6 s 提速 ×1.1；燃烧中的易燃蛇头遇火区/Mg 闪光/燃气爆燃被点燃 → 燃烧 5.0 s，每 1.0 s 掉 1 节（O₂ 云内间隔减半），CO₂ 冷雾/COLD 或降温基团/节点/到时熄灭；火区、Mg 闪光、燃烧蛇头与爆炸可引燃燃气云；⑤ **三态相变与析晶**（`phase`）：新危险品干冰 CO₂（占格、18 s 自然升华、接触一级截断+护盾+立即升华、≥60 °C/火焰/爆炸/Mg 闪光升华，生成半径 2.0/2.5 s 无毒 CO₂ 冷雾：减速 ×0.8、熄灭燃烧、扑灭 2.5 格内火焰）、液溴 Br₂（预警 1.0 s → 液池半径 0.8→1.8/1.5 s/ttl 8 s，每 0.5 s 腐蚀掉 1 节 +8 毒性/s，≥50 °C 或遇火/爆炸蒸发为半径 2.2/2.8 s 溴蒸气毒云）、燃气 FUEL（预警 1.0 s → 半径 2.2/4.0 s 漂移云，遇火/爆炸/镁闪/燃烧蛇头 0.3 s 后爆燃半径 ×0.9、一级、升温 +6、留火区 1.6/1.8 s）、有毒气体 SO₂/H₂S/CO（预警 1.0 s → 半径 2.2/3.2 s 毒云）；三档权重新增 dryice 3/4/5、br2 2/3/4、fuel 3/4/5、toxic 2/3/4；析晶：浓度 0–100（掉落离子 +5、KCl +20、NaCl +12、中和 +10，每秒 −0.4），上限 = 30 + 0.7×温度（夹 0–100），过饱和时背景泛白浑浊薄雾与晶核闪光（`Background.render(..., saturation)`、`app.bg_sat`）、HUD「析晶中」，每 3 s 析出可食盐晶（+3 分、+1 节、−8 浓度，最多 4 个、占格），低于上限 8 以上全部回溶；降温（T−/COLD/节点）促析、升温（T+/HOT/NO₂/火）回溶；⑥ 所有新爆炸/火焰/云/池半径统一乘 `blast_scale`；`GameScene` 新增液池/盐晶/干冰/燃气/毒气/引信弧/燃烧/毒雾等渲染与 20+ 新事件飘字/震动；`i18n` 新增 ~60 词条（`combo.*`、`ev.*`、`hud.toxicity/poison_mild/poison_severe/flammable/burning/fuse/crystallizing`、`reason.poison`、`crystal.label`、`fuse.*`、`g.PEROX/AZIDO`）；README、开发文档同步；测试 236 → 310 passed |
| 未发布优化·第二批（待验收） | 2026-12-15 | 对手蛇/区分度/掉落/自定义/新危险/雾气：① 对手蛇更多更快但更不灵活——三档数量 2/3/4 条、移速 0.26/0.19/0.14 s/格、新增转向惯性 `opponent.turn_inertia=2`（每次转向后强制直行 2 格，直行被挡才紧急转向）；② 吃的区分度——基团类别角标（绿色 “+” 纯增长 / 蓝色 ↓ 减压或降温 + 蓝色脉动环 / 橙色 ↑ 升温 + 橙色脉动环 / 红色 “!” 强基团），调节型基团外加脉动外环；③ 对手蛇撞上我方蛇（非弱键剪断）时解体掉落——除碰撞格外每节化为 `DropItem`，安全离子（绿虚线环 + “+”，+1 分长 1 节），强离子 MnO₄⁻/Cr₂O₇²⁻ 变成带 1.8 s 引信与倒计时弧的易爆离子（红色脉动环 + “!”，+2 分长 1 节，吃下即拆除；到时小爆半径 1.3、一级、升温 +4，MnO₄⁻ 留白烟、Cr₂O₇²⁻ 留火焰），落点被占时就近搬迁；④ 第四档「自定义」难度弹窗——12 旋钮（玩家速度、对手间隔/数量/转向惯性/AI、爆炸与危险区缩放 `blast_scale`、危险品上限/初始、成对反应上限/初始、食物/强基团目标数）存 `profile.json["custom"]`，支持重置/完成/Esc，夹取范围且初始 ≤ 上限，开启时拦截底层按钮，持久化后返回蛇头选择仍保留 custom；⑤ 第 8 类危险品「高能结合 HE」——1.2 s 倒计时后爆炸（半径 2.0、一级、升温 +10）+ 白烟，催化期间引爆额外在爆点周围生成 3 个杂质区（半径 0.95、6 s、上限 12）：蛇头在内减速 0.7×、HUD「杂质阻碍」并终止催化（`catalyst_blocked`）；三档权重 3/5/8；⑥ 溶液背景新增雾气/气泡 `Vapor`（`VAPOR_MAX=28`、每 0.22 s 生成，淡入淡出、缓慢上浮、气泡摇摆，初始为空仅 `update` 生成）；`blast_scale` 统一缩放所有爆炸/火区/闪光/烟雾/杂质半径与 AI 危险区；新增事件 `eat_drop/shatter/impurity/impurity_slow/catalyst_blocked` 与 `explode` 来源 `he/volatile` 及对应飘字/音效/震动；i18n 新增 `custom.*` 等词条；README、开发文档同步；测试 236 passed |
| 未发布优化（待验收） | 2026-12-14 | 体验打磨、模式/操控拆分与难度选择器：① 达标模式与无尽模式独立选择——达标模式达标后弹出约 0.9 s「碳链达标！」横幅并自动按胜利结算（移除 Enter 继续/E 结算提示与 `continue_endless`），无尽模式首次越过达标线仅提示一次「里程碑达成！」（金色提示条 2.2 s + 胜利音效）并继续对局；② 蛇头选择页新增「模式」（达标/无尽）、「难度」（轻松/标准/挑战）与「操作」（方向键/WASD/鼠标）选择器（两行：模式+难度 / 操作+难度说明），写入 `profile.json`（默认 `goal` + `normal` + `arrows`，非法回退）；游戏内仅所选操控方案生效（鼠标方案移动激活后常驻、暂停重置），Space/P/Esc 暂停、L/M、手柄与界面按钮不受影响；③ 分模式最高分 `highscore.json {"goal": n, "endless": n}`（旧 `high_score` 同时迁入两模式），主菜单徽章显示「达标最高 X · 无尽最高 Y」，HUD、暂停面板与结算按模式/操控方式显示对应文案；④ 难度选择器：`settings.json` 新增 `difficulties.easy/normal/hard` 预设（覆盖 `gameplay/opponent/hazards/fh`），`GameModel` 以 `deep_merge` 叠加所选预设且不修改入参，normal 数值与原版一致；玩家速度轻松/标准/挑战 = 基础 5.2/6.0/7.0 格/s、上限 12/14/15、每 6/5/4 个提速 1；对手蛇移速 0.32/0.24/0.18 s/格；对手蛇 AI 三级：0 级随机游走不躲危险、1 级避让下一步内的火焰/已点燃成对反应爆炸圈/NG 警示圈/接触类危险品与 Cl₂ 云（15% 失误回退）、2 级无失误并做两步前瞻（按引信/倒计时推算临近点燃的成对反应）且远离玩家头部与正前方一格；危险品与成对反应按档控制数量/首发生成/补充间隔与权重（轻松温和稀疏，挑战密集且 NG/Mn₂O₇/CrO₃ 与爆炸类成对反应权重 +50% 左右）；难度只改数值与对手躲避偏好，不改碰撞/剪断/计分/截断规则，对手仍不受爆炸伤害；暂停面板底部改为两行（模式 · 难度 / 操作方式）；⑤ 蛇头卡片布局调整（名称顶部居中自动缩字号，修复英文长名溢出与 Control 标签重叠）；⑥ 蛇头插值提前采用下一转向、蛇身比例与投影、主菜单重做主视觉与背景；测试 206 passed |
| **v1.1.0** | 2026-12-14 | V1.1 内容与视觉升级：① 晶体/珠光质感溶液背景（分层渐变 + 柔光光斑 + 晶面短划 + 升级反光颗粒 + 闪烁四芒星），药剂扩至 12 种、新增星星数量调节（0–80，默认 55）与 V1.0 配方迁移，重绘开始菜单；② 一体化球棍碳链（平滑插值、弯折、尾端收细、消耗泛红、主链标签、侧链 3D 球簇左右交替且拥挤闪红）与 14 套空间填充分子蛇头（新增 P₄、CH₄、CO₂、NH₃、C₆₀、MnO₄⁻，眼睛指示方向）；③ 可吃基团扩至 20 种（新增主链 C₃H₇ 与侧链 NH₂/COOH/SO₃H/NO₂/CHO/CN/SH/C₂H₃/i-Pr/t-Bu/PO₃H₂，可带降压/升温效果）；④ 成对反应扩至 5 种（H+F/Cl/Br/I 各有不同引信/半径/截断等级，MnO₂+浓 HCl 产 Cl₂ 气体云致消耗）；⑤ 新增 7 类危险品与火焰区、气体云系统（Na/K/Na₂O/K₂O 爆燃+火焰、Mg 爆闪、P₄ 自燃白烟、Na₂O₂ 氧气云减速、NG 近炸、Mn₂O₇ 接触小爆+消耗、CrO₃ 接触二级+压力）；⑥ 对手蛇重做：开局 2 条 6–8 节无机离子蛇，成长至 14 节，强离子（MnO₄⁻/Cr₂O₇²⁻）前高亮弱键，命中即可剪断并夺取尾段计分，非剪断碰撞反噬玩家一级截断（1.5 s 冷却），4 s 重生，移除旧“偷尾”机制；⑦ 文档、测试（182 passed）与版本号更新至 1.1.0 |
| **v1.0.0** | 2026-12-14 | 首个正式版本：完成《碳链》全部 V1.0 功能——纯逻辑规则引擎（基团主/侧链连接、逐级加速、分级截断 + 消耗、FH 靠拢爆炸、无机离子对手蛇夺长、降温减压节点、温度/热应力、空间位阻精简版、催化/护盾、达标胜利与无尽模式）；5 个场景（开始菜单 / 蛇头选择 / 溶液调配 / 游戏进行+暂停/达标覆盖层 / 结算）；8 套显色皮肤与 6 种药剂调配背景（颗粒 + 玻璃棒搅拌 + 温度连续渐变）；中英双语、12 个 CC0 音效 + 静音；JSON 配置/偏好/最高分存档；125 条 pytest 自动化测试；black + ruff 全通过；需求文档与开发文档 |
| 计划 v1.2 | — | 双键刚性与顺反异构、熔融区/结晶与黄金雨事件、螯合夺长、裂解回收、局部精细位阻、焰色图鉴、PyInstaller 打包 exe（详见需求文档第 9 节） |
