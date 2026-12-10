# AutoLab Log 设计说明

日期：2026-12-10

状态：待用户确认

## 1. 项目目标

AutoLab Log 是一个面向自动化专业学生的轻量级实验记录与故障排查知识库。它将课程实验整理为结构化 JSON 数据，生成可浏览的静态网站，并在同一套数据上提供故障现象、原因和解决方案的快速检索。

项目用于解决三个具体问题：

1. 实验记录分散在 Word、纸质报告和聊天记录中，难以持续复用。
2. 同一类接线、参数和仪器问题反复出现，排查经验没有沉淀。
3. 学生缺少一个能展示数据处理、命令行工具、前端生成和自动化测试能力的完整个人项目。

## 2. 成功标准

- 用户能通过命令行新建一条实验记录。
- 每条记录能表达实验目标、器材、步骤、现象、故障、结论和标签。
- 数据缺失或格式错误时，命令返回非零退出码并指出具体字段或文件。
- 一次构建可以生成实验索引、实验详情和故障排查页面。
- 生成的网页可以部署到 GitHub Pages，不依赖后端服务。
- 项目包含可重复运行的测试和 GitHub Actions 工作流。
- 新用户阅读 README 后能在五分钟内运行示例并生成页面。

## 3. 非目标

首版不包含以下功能：

- 用户登录、权限和多用户协作。
- 数据库、云同步和远程 API。
- AI 自动总结或自动生成实验内容。
- 复杂图表、文件上传和图片处理。
- 实验数据采集硬件的实时接入。

这些功能只有在出现明确使用需求后再评估。

## 4. 技术方案

采用 Python 标准库实现单文件核心模块 `lablog.py`，使用 JSON 保存记录，使用 `html.escape` 生成需要展示的内容，使用 `unittest` 测试核心逻辑。生成结果是一个可直接托管的静态网站。

选择该方案的原因：

- 零第三方运行时依赖，安装和演示成本低。
- 适合 GitHub Pages，不需要服务器或数据库。
- 代码规模可控，面试时可以完整讲清数据流和设计取舍。
- 后续可以独立替换存储、界面或部署方式，不需要重写核心逻辑。

## 5. 目录结构

```text
autolab-log/
├── .github/
│   └── workflows/
│       ├── test.yml
│       └── pages.yml
├── docs/
│   └── superpowers/
│       └── specs/
│           └── 2026-12-10-autolab-log-design.md
├── records/
│   ├── 2026-12-10-dc-motor-speed.json
│   ├── 2026-12-11-sensor-calibration.json
│   └── 2026-12-12-plc-sorting.json
├── tests/
│   └── test_lablog.py
├── .gitignore
├── LICENSE
├── README.md
└── lablog.py
```

生成目录：

```text
dist/
├── index.html
├── issues.html
├── style.css
└── records/
    ├── 2026-12-10-dc-motor-speed.html
    ├── 2026-12-11-sensor-calibration.html
    └── 2026-12-12-plc-sorting.html
```

## 6. 数据模型

每条实验记录是一个 JSON 对象。

```json
{
  "title": "直流电机调速实验",
  "date": "2026-12-10",
  "course": "电机与拖动",
  "objective": "观察占空比变化对电机转速的影响。",
  "equipment": ["直流电机", "驱动模块", "稳压电源", "转速表"],
  "steps": ["完成接线检查。", "设置初始占空比。"],
  "observations": ["占空比提高后，转速上升。"],
  "issues": [
    {
      "symptom": "电机不转",
      "cause": "驱动模块使能端未接通",
      "solution": "检查使能接线并重新上电。"
    }
  ],
  "result": "记录不同占空比下的转速，并完成趋势分析。",
  "tags": ["电机", "PWM", "调试"]
}
```

必填字段：

- `title`：非空字符串。
- `date`：合法的 `YYYY-MM-DD` 日期。
- `course`：非空字符串。
- `objective`：非空字符串。
- `equipment`：至少包含一个非空字符串的数组。
- `steps`：至少包含一个非空字符串的数组。
- `observations`：至少包含一个非空字符串的数组。
- `issues`：数组，可以为空；每项必须包含非空的 `symptom`、`cause` 和 `solution`。
- `result`：非空字符串。
- `tags`：字符串数组，可以为空。

未知字段忽略，不进入生成页面。字符串在展示前统一进行 HTML 转义。

## 7. 命令行接口

命令统一从仓库根目录运行：

```text
python lablog.py new
python lablog.py list
python lablog.py check
python lablog.py build
```

### `new`

交互式创建一条记录，默认写入 `records/`。至少要求输入标题、课程、实验目标和日期。生成文件名使用日期和标题的 slug，例如 `2026-12-10-dc-motor-speed.json`。

### `list`

读取所有 JSON 文件，按日期倒序输出日期、课程和标题。非法记录显示错误并返回非零退出码。

### `check`

校验所有记录的 JSON 语法、必填字段、字段类型、日期格式和文件唯一性。成功时输出记录数量。

### `build`

先执行与 `check` 相同的校验，再生成 `dist/`。构建开始前删除旧的 `dist/`，避免残留页面。生成以下页面：

- `index.html`：项目说明、记录数量和实验卡片。
- `records/<slug>.html`：单条实验详情。
- `issues.html`：所有故障记录汇总，展示现象、原因和解决方案。
- `style.css`：共享样式。

构建失败时不保留半成品目录。

## 8. 错误处理

- 文件不存在、JSON 解析失败、字段类型错误和日期错误均视为用户输入错误。
- 错误信息必须包含文件路径和字段名。
- 多个记录错误一次性收集并报告，避免用户逐条重跑。
- 构建采用临时目录，全部页面成功后替换正式输出。
- 生成页面中的用户文本必须经过 HTML 转义，避免脚本注入。

## 9. 测试策略

使用标准库 `unittest`，最低覆盖：

1. 合法记录通过校验。
2. 缺失必填字段时返回具体错误。
3. 非法日期和错误数组类型被拒绝。
4. 空故障记录合法，故障项字段缺失时非法。
5. `build` 生成索引、详情、故障页面和样式文件。
6. 标题、现象等文本中的 HTML 字符被正确转义。
7. 构建失败时不破坏已有 `dist/`。
8. CLI `check` 在合法和非法数据下返回正确的退出码。

测试使用临时目录，不写入仓库的真实记录。

## 10. CI 与发布

`.github/workflows/test.yml` 在 push 和 pull request 时运行：

```text
python -m unittest discover -s tests -v
```

`.github/workflows/pages.yml` 在 main 分支测试通过后执行 `python lablog.py build`，上传 `dist/` 并部署到 GitHub Pages。

首版不引入第三方 Action，只使用 GitHub 官方 checkout、setup-python、configure-pages、upload-pages-artifact 和 deploy-pages。

## 11. 实现顺序

1. 数据读取、校验和 slug 工具。
2. CLI `check`、`list` 和 `new`。
3. 页面生成、CSS 和示例记录。
4. `build` 的原子输出与失败保护。
5. 测试、CI、Pages 工作流和 README。
6. 本地运行示例并检查生成页面。
7. 创建远程 GitHub 仓库并推送。

## 12. 验收场景

- 在干净目录中运行 `python lablog.py check`，3 条示例记录全部通过。
- 运行 `python lablog.py build`，生成 1 个索引页、1 个故障页、3 个详情页和 1 个样式文件。
- 在一条记录中写入 `<script>alert(1)</script>`，生成页面只显示转义后的文本。
- 删除必填字段后运行 `python lablog.py check`，返回非零退出码并显示文件名和字段名。
- GitHub Actions 测试通过，Pages 构建成功。

## 13. 后续扩展

只有出现真实需求后再考虑：

- SQLite 存储和全文检索。
- 从 CSV 导入实验测量数据。
- SVG 趋势图和统计摘要。
- 图片附件与实验截图。
- 可选的 Flask 或桌面界面。
