# AutoLab Log

一个面向自动化专业学生的轻量级实验记录与故障排查知识库。

AutoLab Log 使用结构化 JSON 保存课程实验，通过 Python 命令行工具校验记录并生成静态网站。实验详情、故障现象和处理方法由同一份数据自动生成，适合课程复盘、经验沉淀和 GitHub Pages 展示。

## 功能

- 使用 JSON 统一记录实验目标、器材、步骤、现象、故障和结论
- 校验必填字段、日期格式、数组类型和重复记录
- 命令行创建、检查和列出实验记录
- 生成实验索引、详情页和故障排查索引
- 对展示文本进行 HTML 转义
- 构建失败时保留已有网站，不产生半成品
- 零第三方运行时依赖，使用 Python 标准库

## 快速开始

要求 Python 3.12 或更新版本。

```bash
python lablog.py check
python lablog.py list
python lablog.py build
```

本地预览：

```bash
python -m http.server -d dist 8000
```

打开 <http://127.0.0.1:8000>。

## 命令

```text
python lablog.py check
python lablog.py list
python lablog.py new
python lablog.py build
```

- `check`：校验 `records/` 中的全部记录
- `list`：按日期倒序列出记录
- `new`：交互式创建一条记录
- `build`：生成静态网站到 `dist/`

可以指定其他记录目录或输出目录：

```bash
python lablog.py check --records records
python lablog.py build --records records --out dist
```

## 数据格式

每条实验记录是一个 JSON 对象：

```json
{
  "title": "直流电机 PWM 调速实验",
  "date": "2026-12-08",
  "course": "电机与拖动",
  "objective": "观察占空比变化对电机转速的影响。",
  "equipment": ["直流电机", "驱动模块", "稳压电源"],
  "steps": ["完成接线检查。", "设置初始占空比。"],
  "observations": ["占空比提高后转速上升。"],
  "issues": [
    {
      "symptom": "电机不转",
      "cause": "使能端未接通",
      "solution": "检查使能接线并重新上电。"
    }
  ],
  "result": "完成不同占空比下的趋势记录。",
  "tags": ["电机", "PWM", "调试"]
}
```

必填字段为 `title`、`date`、`course`、`objective`、`equipment`、`steps`、`observations`、`issues`、`result` 和 `tags`。日期格式为 `YYYY-MM-DD`。

## 生成结果

```text
dist/
├── index.html
├── issues.html
├── style.css
└── records/
    ├── 2026-12-08-dc-motor-speed.html
    ├── 2026-12-09-sensor-calibration.html
    └── 2026-12-10-plc-sorting.html
```

## 测试

```bash
python -m unittest discover -s tests -v
```

测试覆盖记录校验、命令行退出码、交互输入、HTML 转义、页面生成和构建失败保护。

## GitHub Pages

仓库包含 `.github/workflows/pages.yml`。推送到 `main` 后，工作流会运行测试、构建 `dist/` 并部署到 GitHub Pages。部署前需要在仓库 Settings → Pages 中将 Source 设置为 GitHub Actions。

## 项目结构

```text
lablog.py           CLI、校验、页面生成
records/            结构化实验记录
tests/              标准库 unittest 测试
docs/               设计说明和实现计划
.github/workflows/  测试与 Pages 部署
```

## 设计取舍

项目刻意不引入数据库、后端服务和前端框架。当前数据规模适合直接读取 JSON，生成静态页面足以完成个人实验知识库的展示和检索。只有在记录数量、全文搜索或多人协作出现真实需求后，才考虑 SQLite、后端服务或更复杂的界面。

## 许可证

MIT License
