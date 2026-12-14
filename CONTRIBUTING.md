# 贡献与仓库规范（CONTRIBUTING）

本项目《碳链》（CARBON CHAIN）是一个 Python + pygame-ce 实现的化学主题贪吃蛇桌面小游戏。以下规范用于保持提交历史清晰、代码风格统一，方便回溯、复盘与协作。

## 1. 分支规范

| 分支名 | 用途 | 规则 |
| --- | --- | --- |
| `main` | 稳定发布版本 | 禁止直接 push；只由 `dev` 测试稳定后合并，保证随时可运行 |
| `dev` | 开发集成分支 | 各功能分支完成后合并到这里，作为下一个版本的汇总 |
| `feat/xxx` | 新增功能 | 例：`feat/start-menu`、`feat/sound-effect` |
| `fix/xxx` | Bug 修复 | 例：`fix/self-collision`、`fix/highscore-save` |
| `refactor/xxx` | 重构（不改变功能） | 例：`refactor/split-render-logic` |
| `doc/xxx` | 只改文档 | 例：`doc/update-readme` |

流程：

```text
feat/fix 分支 → 自测 → 合并到 dev → 测试稳定 → 合并 main → 打版本标签（如 v1.0.0）
```

## 2. Commit 提交规范

格式：`<type>(<scope>): <description>`（scope 可省略，如 `doc: ...`）

| type | 含义 |
| --- | --- |
| `feat` | 新增功能 |
| `fix` | 修复 bug |
| `refactor` | 代码重构，无功能变更 |
| `style` | 格式调整（空格、换行、符合 PEP8，不改逻辑） |
| `doc` | 文档更新 |
| `test` | 新增/修改测试代码 |
| `chore` | 构建、依赖、配置、.gitignore 等杂项 |

示例：

```text
feat(game): 增加食物生成不与蛇身重叠的校验
feat(ui): 增加开始菜单与暂停界面
fix(input): 修复快速连按导致蛇反向穿身的问题
doc: 更新 README 运行说明
style: 使用 black 格式化 src 目录
test(core): 补充蛇移动与吃食物单元测试
chore: 添加 black / ruff / pytest 配置
```

## 3. Python 代码规范（PEP8 + 配套工具）

1. 命名
   - 变量、函数：`snake_case`，如 `read_high_score()`
   - 类名：`PascalCase`，如 `SnakeGame`
   - 常量：全大写，如 `GRID_SIZE = 20`
   - 私有提示：单下划线 `_internal_func()`，非必要不使用双下划线
   - 文件名：`snake_case.py`，不使用中文、空格

2. 缩进：4 个空格，禁止 tab

3. 导入顺序（从上到下，各组之间空一行）
   - 标准库（`import random`）
   - 第三方库（`import pygame`）
   - 本项目内部模块

4. 行长度：不超过 88 字符（black 默认）

5. 注释
   - 行注释：`# ` 后面带空格
   - 模块、类、函数必须写文档字符串 `"""说明功能、参数、返回值"""`

6. 工具（均已在 `pyproject.toml` 配置）
   - 格式化：`black .`
   - 静态检查：`ruff check .`
   - 类型提示（可选、推荐）：`mypy src`

## 4. 目录结构规范

```text
snake-game/
├── docs/                  # 文档目录
│   ├── requirement.md     # 需求文档
│   └── dev_doc.md         # 开发文档
├── src/                   # 源代码
│   ├── main.py            # 程序入口
│   └── modules/           # 游戏模块（核心逻辑、渲染、输入、音效、存档、界面）
├── assets/                # 静态资源（音效等，由脚本生成或为免版权素材）
├── tests/                 # 测试脚本（pytest）
├── .gitignore             # 忽略 __pycache__、.venv、存档、缓存等
├── pyproject.toml         # 依赖、black / ruff / pytest 配置
├── requirements.txt       # 运行依赖清单
├── README.md              # 项目简介、快速上手
├── LICENSE                # MIT 许可证
└── CONTRIBUTING.md        # 仓库规范（本文件）
```

约定：

- 核心游戏规则放在纯逻辑模块中，不直接调用 pygame，方便单元测试。
- 不提交：`__pycache__/`、`*.pyc`、`.venv/`、本地存档 `data/`、测试与 lint 缓存、IDE 配置。

## 5. 版本规范（语义化版本）

`主版本.次版本.补丁`，如 `v1.0.0`：

- 主版本：不兼容改动（操作方式、存档格式、配置项变更）
- 次版本：新增功能，向下兼容
- 补丁：bug 修复

版本标签只在 `main` 上打，并在 `docs/dev_doc.md` 的「版本变更记录」中登记。

## 6. 提交前自检清单

- [ ] `python -m pytest` 全部通过
- [ ] `ruff check .` 无报错
- [ ] `black --check .` 通过
- [ ] 游戏可正常启动并完整玩一局（自测）
- [ ] 文档、版本变更记录已同步（如有必要）
