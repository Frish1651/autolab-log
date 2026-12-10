# AutoLab Log Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a zero-dependency Python CLI that validates automation lab records and generates a static experiment and troubleshooting website.

**Architecture:** A single `lablog.py` module owns validation, record loading, CLI commands and HTML generation. JSON records are the source of truth; `build` writes a temporary site and only replaces `dist/` after every page succeeds.

**Tech Stack:** Python 3.12 standard library, `unittest`, JSON, HTML/CSS, GitHub Actions, GitHub Pages.

**Spec:** `docs/superpowers/specs/2026-12-10-autolab-log-design.md`

## Global Constraints

- Python 3.12 or newer.
- No third-party runtime dependencies.
- All user-provided HTML text must pass through `html.escape`.
- `build` must not destroy an existing `dist/` when validation or generation fails.
- Use `unittest`; do not add pytest.
- Use standard GitHub Actions only.
- Work on a dedicated feature branch until the implementation is verified.

---

### Task 1: Record Validation and Loading

**Files:**
- Create: `lablog.py`
- Test: `tests/test_lablog.py`

**Interfaces:**
- Produces: `slugify(text: str) -> str`
- Produces: `validate_record(record: object, source: Path) -> list[str]`
- Produces: `load_record(path: Path) -> tuple[dict | None, list[str]]`
- Produces: `LoadedRecord(path: Path, slug: str, data: dict)`
- Produces: `load_records(records_dir: Path) -> tuple[list[LoadedRecord], list[str]]`

- [ ] **Step 1: Create the failing validation tests**

```python
import json
import tempfile
import unittest
from pathlib import Path

import lablog


VALID_RECORD = {
    "title": "直流电机调速实验",
    "date": "2026-12-10",
    "course": "电机与拖动",
    "objective": "观察占空比变化对转速的影响。",
    "equipment": ["直流电机", "驱动模块"],
    "steps": ["完成接线检查。"],
    "observations": ["占空比提高后转速上升。"],
    "issues": [
        {
            "symptom": "电机不转",
            "cause": "使能端未接通",
            "solution": "检查使能接线。",
        }
    ],
    "result": "完成趋势记录。",
    "tags": ["电机", "PWM"],
}


class ValidationTests(unittest.TestCase):
    def test_valid_record_has_no_errors(self):
        self.assertEqual(lablog.validate_record(VALID_RECORD, Path("record.json")), [])

    def test_missing_required_string_reports_field(self):
        record = dict(VALID_RECORD)
        record.pop("objective")
        errors = lablog.validate_record(record, Path("record.json"))
        self.assertTrue(any("objective" in error for error in errors))

    def test_invalid_date_reports_field(self):
        record = dict(VALID_RECORD)
        record["date"] = "2026-13-40"
        errors = lablog.validate_record(record, Path("record.json"))
        self.assertTrue(any("date" in error for error in errors))

    def test_invalid_issue_reports_nested_field(self):
        record = dict(VALID_RECORD)
        record["issues"] = [{"symptom": "电机不转"}]
        errors = lablog.validate_record(record, Path("record.json"))
        self.assertTrue(any("issues[0].cause" in error for error in errors))

    def test_chinese_title_has_readable_slug(self):
        self.assertEqual(lablog.slugify("直流电机 PWM 调速"), "直流电机-pwm-调速")
```

- [ ] **Step 2: Run the tests and verify import failure**

Run: `python -m unittest tests.test_lablog.ValidationTests -v`

Expected: FAIL because `lablog` or `validate_record` does not exist.

- [ ] **Step 3: Implement the minimal record layer**

```python
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re


@dataclass(frozen=True)
class LoadedRecord:
    path: Path
    slug: str
    data: dict


def slugify(text: str) -> str:
    slug = re.sub(r"[^\w\u4e00-\u9fff]+", "-", text.strip().lower())
    return re.sub(r"-+", "-", slug).strip("-") or "record"


def _required_string(record: dict, field: str, source: Path, errors: list[str]) -> None:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{source}: {field} must be a non-empty string")


def validate_record(record: object, source: Path) -> list[str]:
    errors: list[str] = []
    if not isinstance(record, dict):
        return [f"{source}: record must be a JSON object"]

    for field in ("title", "date", "course", "objective", "result"):
        _required_string(record, field, source, errors)

    date_value = record.get("date")
    if isinstance(date_value, str) and date_value.strip():
        try:
            date.fromisoformat(date_value)
        except ValueError:
            errors.append(f"{source}: date must use YYYY-MM-DD")

    for field in ("equipment", "steps", "observations"):
        value = record.get(field)
        if not isinstance(value, list) or not value:
            errors.append(f"{source}: {field} must be a non-empty array")
        elif not all(isinstance(item, str) and item.strip() for item in value):
            errors.append(f"{source}: {field} items must be non-empty strings")

    issues = record.get("issues")
    if not isinstance(issues, list):
        errors.append(f"{source}: issues must be an array")
    else:
        for index, issue in enumerate(issues):
            if not isinstance(issue, dict):
                errors.append(f"{source}: issues[{index}] must be an object")
                continue
            for field in ("symptom", "cause", "solution"):
                value = issue.get(field)
                if not isinstance(value, str) or not value.strip():
                    errors.append(f"{source}: issues[{index}].{field} must be a non-empty string")

    tags = record.get("tags")
    if not isinstance(tags, list) or not all(isinstance(tag, str) and tag.strip() for tag in tags):
        errors.append(f"{source}: tags must be an array of non-empty strings")

    return errors


def load_record(path: Path) -> tuple[dict | None, list[str]]:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return None, [f"{path}: cannot read JSON: {exc}"]
    errors = validate_record(record, path)
    return (record if not errors else None), errors


def load_records(records_dir: Path) -> tuple[list[LoadedRecord], list[str]]:
    paths = sorted(records_dir.glob("*.json"))
    if not paths:
        return [], [f"{records_dir}: no JSON records found"]

    records: list[LoadedRecord] = []
    errors: list[str] = []
    seen: set[tuple[str, str]] = set()
    for path in paths:
        record, record_errors = load_record(path)
        errors.extend(record_errors)
        if record is None:
            continue
        key = (record["date"], record["title"])
        if key in seen:
            errors.append(f"{path}: duplicate date and title: {key[0]} / {key[1]}")
            continue
        seen.add(key)
        records.append(LoadedRecord(path=path, slug=path.stem, data=record))
    records.sort(key=lambda item: (item.data["date"], item.data["title"]), reverse=True)
    return records, errors
```

- [ ] **Step 4: Run the validation tests**

Run: `python -m unittest tests.test_lablog.ValidationTests -v`

Expected: PASS, 5 tests.

- [ ] **Step 5: Commit**

```bash
git add lablog.py tests/test_lablog.py
git commit -m "feat: add record validation and loading"
```

### Task 2: CLI Check, List and New

**Files:**
- Modify: `lablog.py`
- Test: `tests/test_lablog.py`

**Interfaces:**
- Consumes: `load_records(records_dir: Path) -> tuple[list[LoadedRecord], list[str]]`
- Produces: `split_items(value: str) -> list[str]`
- Produces: `prompt_record(input_func=input, today=today) -> dict`
- Produces: `save_record(record: dict, records_dir: Path) -> Path`
- Produces: `build_parser() -> argparse.ArgumentParser`
- Produces: `main(argv: list[str] | None = None) -> int`

- [ ] **Step 1: Add failing CLI and prompt tests**

```python
class CliTests(unittest.TestCase):
    def test_check_returns_zero_for_valid_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            records_dir = Path(temp_dir)
            (records_dir / "demo.json").write_text(
                json.dumps(VALID_RECORD, ensure_ascii=False), encoding="utf-8"
            )
            self.assertEqual(lablog.main(["check", "--records", temp_dir]), 0)

    def test_check_returns_one_for_invalid_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            records_dir = Path(temp_dir)
            (records_dir / "demo.json").write_text("{}", encoding="utf-8")
            self.assertEqual(lablog.main(["check", "--records", temp_dir]), 1)

    def test_prompt_record_uses_answers(self):
        answers = iter([
            "传感器标定实验", "2026-12-11", "检测技术", "完成标定。",
            "传感器, 万用表", "接线; 采集数据", "输出稳定", "无", "完成",
            "传感器, 标定",
        ])
        record = lablog.prompt_record(input_func=lambda _: next(answers))
        self.assertEqual(record["title"], "传感器标定实验")
        self.assertEqual(record["equipment"], ["传感器", "万用表"])
```

- [ ] **Step 2: Run the tests and verify failure**

Run: `python -m unittest tests.test_lablog.CliTests -v`

Expected: FAIL because `main` and `prompt_record` do not exist.

- [ ] **Step 3: Implement CLI functions**

```python
import argparse
import sys


def split_items(value: str) -> list[str]:
    return [item.strip() for item in re.split(r"[,;，；]", value) if item.strip()]


def prompt_record(input_func=input, today=date.today) -> dict:
    title = input_func("实验标题: ").strip()
    date_value = input_func(f"日期（默认 {today().isoformat()}）: ").strip() or today().isoformat()
    course = input_func("课程或项目: ").strip()
    objective = input_func("实验目标: ").strip()
    equipment = split_items(input_func("器材（逗号分隔）: "))
    steps = split_items(input_func("步骤（分号分隔）: "))
    observations = split_items(input_func("实验现象（分号分隔）: "))
    result = input_func("结论: ").strip()
    tags = split_items(input_func("标签（逗号分隔）: "))
    return {
        "title": title,
        "date": date_value,
        "course": course,
        "objective": objective,
        "equipment": equipment,
        "steps": steps,
        "observations": observations,
        "issues": [],
        "result": result,
        "tags": tags,
    }


def save_record(record: dict, records_dir: Path) -> Path:
    records_dir.mkdir(parents=True, exist_ok=True)
    path = records_dir / f"{record['date']}-{slugify(record['title'])}.json"
    if path.exists():
        raise FileExistsError(f"record already exists: {path}")
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Automation lab record and troubleshooting builder")
    parser.add_argument("--records", default="records", help="record directory")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="validate all records")
    commands.add_parser("list", help="list records")
    commands.add_parser("new", help="create a record interactively")
    build = commands.add_parser("build", help="generate the static website")
    build.add_argument("--out", default="dist", help="output directory")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    records_dir = Path(args.records)

    if args.command == "new":
        record = prompt_record()
        errors = validate_record(record, records_dir / "new-record.json")
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        path = save_record(record, records_dir)
        print(path)
        return 0

    records, errors = load_records(records_dir)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    if args.command == "check":
        print(f"OK: {len(records)} record(s)")
        return 0

    if args.command == "list":
        for record in records:
            print(f"{record.data['date']}  {record.data['course']}  {record.data['title']}")
        return 0

    return 0
```

- [ ] **Step 4: Run CLI tests and the full suite**

Run: `python -m unittest tests.test_lablog -v`

Expected: PASS, 7 tests.

- [ ] **Step 5: Commit**

```bash
git add lablog.py tests/test_lablog.py
git commit -m "feat: add lab record CLI"
```

### Task 3: Static Site Generation

**Files:**
- Modify: `lablog.py`
- Test: `tests/test_lablog.py`

**Interfaces:**
- Consumes: `LoadedRecord` and `load_records`
- Produces: `render_index(records: list[LoadedRecord]) -> str`
- Produces: `render_record(record: LoadedRecord) -> str`
- Produces: `render_issues(records: list[LoadedRecord]) -> str`
- Produces: `render_site(records: list[LoadedRecord], output_dir: Path) -> None`
- Produces: `build_site(records_dir: Path, output_dir: Path) -> int`

- [ ] **Step 1: Add failing site-generation tests**

```python
class SiteTests(unittest.TestCase):
    def test_build_creates_index_detail_issues_and_css(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            records_dir = root / "records"
            output_dir = root / "dist"
            records_dir.mkdir()
            (records_dir / "demo.json").write_text(
                json.dumps(VALID_RECORD, ensure_ascii=False), encoding="utf-8"
            )
            count = lablog.build_site(records_dir, output_dir)
            self.assertEqual(count, 1)
            self.assertTrue((output_dir / "index.html").exists())
            self.assertTrue((output_dir / "issues.html").exists())
            self.assertTrue((output_dir / "style.css").exists())
            self.assertTrue((output_dir / "records" / "demo.html").exists())

    def test_record_page_escapes_html(self):
        record = dict(VALID_RECORD)
        record["title"] = "<script>alert(1)</script>"
        loaded = lablog.LoadedRecord(Path("demo.json"), "demo", record)
        html = lablog.render_record(loaded)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_failed_build_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            records_dir = root / "records"
            output_dir = root / "dist"
            records_dir.mkdir()
            output_dir.mkdir()
            sentinel = output_dir / "keep.txt"
            sentinel.write_text("keep", encoding="utf-8")
            (records_dir / "bad.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(lablog.ValidationFailure):
                lablog.build_site(records_dir, output_dir)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")
```

- [ ] **Step 2: Run site tests and verify failure**

Run: `python -m unittest tests.test_lablog.SiteTests -v`

Expected: FAIL because `build_site` and render functions do not exist.

- [ ] **Step 3: Implement rendering and atomic output**

Use `html.escape`, `tempfile.TemporaryDirectory`, `shutil.rmtree`, and `Path.replace`. Record pages must include equipment, steps, observations, issues, result and tags. `issues.html` must show every issue with its source record and link. The shared CSS must include readable typography, responsive cards and a restrained navy-gray palette.

The key interfaces are mandatory:

```python
class ValidationFailure(RuntimeError):
    pass


def esc(value: object) -> str:
    return html.escape(str(value))


def page_shell(title: str, body: str) -> str:
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><link rel="stylesheet" href="{'style.css' if title != '实验详情' else '../style.css'}"></head>
<body><header><a href="{'index.html' if title != '实验详情' else '../index.html'}">AutoLab Log</a>
<nav><a href="{'index.html' if title != '实验详情' else '../index.html'}">实验记录</a>
<a href="{'issues.html' if title != '实验详情' else '../issues.html'}">故障排查</a></nav></header>
<main>{body}</main></body></html>'''


SITE_CSS = '''
:root{--ink:#17232d;--muted:#64748b;--line:#dbe3ea;--navy:#17324a;--bg:#f5f7f9}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.7 system-ui,'Microsoft YaHei',sans-serif}
a{color:var(--navy);text-decoration:none}a:hover{text-decoration:underline}
header{background:var(--navy);color:#fff;padding:18px 6vw;display:flex;justify-content:space-between;align-items:center}
header a{color:#fff;font-weight:700}nav{display:flex;gap:22px}main{max-width:1080px;margin:auto;padding:48px 24px 72px}
.hero{margin-bottom:30px}.eyebrow{color:#54748a;font-size:12px;letter-spacing:.12em;font-weight:700}.hero h1,.detail h1{font-size:38px;line-height:1.2;margin:8px 0 12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px}.card,.detail,.issue,.table-wrap{background:#fff;border:1px solid var(--line);border-radius:8px;padding:22px}
.meta{color:var(--muted);font-size:13px}.card p{color:var(--muted)}.card h2{font-size:20px;margin:6px 0}
.lead{font-size:18px;color:#334155}.detail h2{font-size:20px;margin-top:32px;border-bottom:1px solid var(--line);padding-bottom:8px}
.issue{margin-bottom:12px}.issue h3{margin:0 0 8px}.tags{display:flex;gap:8px;flex-wrap:wrap;margin-top:24px}.tags span{background:#e8eef3;padding:4px 10px;border-radius:99px;font-size:12px}
.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:12px;border-bottom:1px solid var(--line);vertical-align:top}th{background:#edf2f6}
@media(max-width:640px){header{padding:16px 20px;align-items:flex-start;gap:12px;flex-direction:column}.hero h1,.detail h1{font-size:30px}main{padding:32px 16px 56px}}
'''


def render_index(records: list[LoadedRecord]) -> str:
    cards = ''.join(
        f'<article class="card"><p class="meta">{esc(r.data["date"])} · {esc(r.data["course"])}</p>'
        f'<h2><a href="records/{esc(r.slug)}.html">{esc(r.data["title"])}</a></h2>'
        f'<p>{esc(r.data["objective"])}</p></article>'
        for r in records
    )
    body = f'<section class="hero"><p class="eyebrow">AUTOMATION LAB NOTEBOOK</p><h1>实验记录与故障排查知识库</h1><p>共 {len(records)} 条实验记录。</p></section><section class="grid">{cards}</section>'
    return page_shell('AutoLab Log', body)
def render_record(record: LoadedRecord) -> str:
    data = record.data
    items = lambda values: ''.join(f'<li>{esc(v)}</li>' for v in values)
    issues = ''.join(
        f'<article class="issue"><h3>{esc(i["symptom"])}</h3><p><strong>原因：</strong>{esc(i["cause"])}</p><p><strong>处理：</strong>{esc(i["solution"])}</p></article>'
        for i in data['issues']
    ) or '<p>暂无故障记录。</p>'
    body = f'<article class="detail"><p class="eyebrow">{esc(data["date"])} · {esc(data["course"])}</p><h1>{esc(data["title"])}</h1><p class="lead">{esc(data["objective"])}</p><h2>器材</h2><ul>{items(data["equipment"])}</ul><h2>步骤</h2><ol>{items(data["steps"])}</ol><h2>现象</h2><ul>{items(data["observations"])}</ul><h2>故障排查</h2>{issues}<h2>结论</h2><p>{esc(data["result"])}</p><p class="tags">{' '.join(f'<span>{esc(t)}</span>' for t in data["tags"])}</p></article>'
    return page_shell('实验详情', body)
def render_issues(records: list[LoadedRecord]) -> str:
    rows = []
    for record in records:
        for issue in record.data['issues']:
            rows.append(f'<tr><td>{esc(issue["symptom"])}</td><td>{esc(issue["cause"])}</td><td>{esc(issue["solution"])}</td><td><a href="records/{esc(record.slug)}.html">{esc(record.data["title"])}</a></td></tr>')
    rows_html = ''.join(rows) or '<tr><td colspan="4">暂无故障记录。</td></tr>'
    body = f'<section class="hero"><p class="eyebrow">TROUBLESHOOTING INDEX</p><h1>故障排查知识库</h1><p>汇总所有实验中的异常现象与处理方式。</p></section><div class="table-wrap"><table><thead><tr><th>现象</th><th>原因</th><th>处理</th><th>来源实验</th></tr></thead><tbody>{rows_html}</tbody></table></div>'
    return page_shell('故障排查', body)
def render_site(records: list[LoadedRecord], output_dir: Path) -> None:
    (output_dir / 'records').mkdir(parents=True, exist_ok=True)
    (output_dir / 'index.html').write_text(render_index(records), encoding='utf-8')
    (output_dir / 'issues.html').write_text(render_issues(records), encoding='utf-8')
    (output_dir / 'style.css').write_text(SITE_CSS, encoding='utf-8')
    for record in records:
        path = output_dir / 'records' / f'{record.slug}.html'
        path.write_text(render_record(record), encoding='utf-8')


def build_site(records_dir: Path, output_dir: Path) -> int:
    records, errors = load_records(records_dir)
    if errors:
        raise ValidationFailure("\n".join(errors))
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output_dir.parent, prefix=".autolab-") as temp:
        staging = Path(temp) / "site"
        render_site(records, staging)
        if output_dir.exists():
            backup = output_dir.with_name(output_dir.name + ".backup")
            if backup.exists():
                shutil.rmtree(backup)
            output_dir.replace(backup)
            try:
                staging.replace(output_dir)
            except Exception:
                backup.replace(output_dir)
                raise
            shutil.rmtree(backup)
        else:
            staging.replace(output_dir)
    return len(records)
```

Extend `main` so `build` calls `build_site`, prints the output path and record count, and catches `ValidationFailure` with exit code 1. Do not keep a partial `dist/`.

- [ ] **Step 4: Run site tests and full suite**

Run: `python -m unittest tests.test_lablog -v`

Expected: PASS, 10 tests.

- [ ] **Step 5: Commit**

```bash
git add lablog.py tests/test_lablog.py
git commit -m "feat: generate static lab site"
```

### Task 4: Samples, Documentation and CI

**Files:**
- Create: `records/2026-12-10-dc-motor-speed.json`
- Create: `records/2026-12-11-sensor-calibration.json`
- Create: `records/2026-12-12-plc-sorting.json`
- Create: `README.md`
- Create: `.gitignore`
- Create: `LICENSE`
- Create: `.github/workflows/test.yml`
- Create: `.github/workflows/pages.yml`

**Interfaces:**
- Consumes: `python lablog.py check`, `python lablog.py build`
- Produces: example records that pass validation and a documented GitHub Pages workflow.

- [ ] **Step 1: Add three complete sample records**

Each record must include all required fields and at least one realistic troubleshooting item. The PLC sample should describe a sensor-trigger failure caused by a loose connection; the sensor sample should include a calibration offset; the motor sample should include a PWM enabling issue.

- [ ] **Step 2: Add README and project metadata**

README must include:

- Project purpose and feature list
- Data model example
- Commands for `new`, `check`, `list`, `build`
- Local preview with `python -m http.server -d dist 8000`
- Generated site structure
- Testing command
- GitHub Pages deployment notes
- Architecture summary and limitations

- [ ] **Step 3: Add CI and Pages workflows**

`test.yml` runs on push and pull request:

```yaml
name: test
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m unittest discover -s tests -v
```

`pages.yml` runs on main, builds `dist` and deploys through `actions/configure-pages`, `actions/upload-pages-artifact` and `actions/deploy-pages`, with `pages: write` and `id-token: write` permissions.

- [ ] **Step 4: Verify examples and generated site**

Run:

```text
python lablog.py check
python lablog.py list
python lablog.py build
```

Expected:

- `check` reports 3 records
- `list` prints three dated records
- `build` prints the output directory and record count
- `dist/index.html`, `dist/issues.html` and three detail pages exist

- [ ] **Step 5: Commit**

```bash
git add records README.md .gitignore LICENSE .github
git commit -m "docs: add samples, usage and CI"
```

### Task 5: Final Verification

**Files:**
- Modify only if verification reveals a defect.

- [ ] **Step 1: Run the complete test suite**

Run: `python -m unittest discover -s tests -v`

Expected: PASS, 10 tests, 0 failures.

- [ ] **Step 2: Run the public CLI workflow**

Run:

```text
python lablog.py check
python lablog.py build
python -m http.server -d dist 8000
```

Open `http://127.0.0.1:8000` and verify index, record details and issue page render without console errors or missing styles.

- [ ] **Step 3: Inspect generated HTML for escaped text**

Search `dist/` for raw `<script>` user content and confirm no unescaped user payload exists.

- [ ] **Step 4: Check Git status and commits**

Run: `git status --short --branch` and `git log --oneline --decorate -5`.

Expected: clean working tree and one commit per completed task.

- [ ] **Step 5: Publish after GitHub authentication**

The current `gh` token is invalid. After the user re-authenticates, create `Frish1651/autolab-log`, add the remote and push the feature branch and main branch.
