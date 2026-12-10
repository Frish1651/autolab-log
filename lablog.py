import argparse
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
import sys
import html
import shutil
import uuid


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
                    errors.append(
                        f"{source}: issues[{index}].{field} must be a non-empty string"
                    )

    tags = record.get("tags")
    if not isinstance(tags, list) or not all(
        isinstance(tag, str) and tag.strip() for tag in tags
    ):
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


class ValidationFailure(RuntimeError):
    pass


def esc(value: object) -> str:
    return html.escape(str(value))


def page_shell(title: str, body: str, css_href: str, home_href: str, issues_href: str) -> str:
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><link rel="stylesheet" href="{css_href}"></head>
<body><header><a href="{home_href}">AutoLab Log</a><nav>
<a href="{home_href}">实验记录</a><a href="{issues_href}">故障排查</a>
</nav></header><main>{body}</main></body></html>'''


def render_index(records: list[LoadedRecord]) -> str:
    cards = ''.join(
        f'<article class="card"><p class="meta">{esc(r.data["date"])} · {esc(r.data["course"])}</p>'
        f'<h2><a href="records/{esc(r.slug)}.html">{esc(r.data["title"])}</a></h2>'
        f'<p>{esc(r.data["objective"])}</p></article>'
        for r in records
    )
    body = f'<section class="hero"><p class="eyebrow">AUTOMATION LAB NOTEBOOK</p><h1>实验记录与故障排查知识库</h1><p>共 {len(records)} 条实验记录。</p></section><section class="grid">{cards}</section>'
    return page_shell('AutoLab Log', body, 'style.css', 'index.html', 'issues.html')


def render_record(record: LoadedRecord) -> str:
    data = record.data
    items = lambda values: ''.join(f'<li>{esc(v)}</li>' for v in values)
    issues = ''.join(
        f'<article class="issue"><h3>{esc(i["symptom"])}</h3><p><strong>原因：</strong>{esc(i["cause"])}</p><p><strong>处理：</strong>{esc(i["solution"])}</p></article>'
        for i in data['issues']
    ) or '<p>暂无故障记录。</p>'
    tags = ' '.join(f'<span>{esc(t)}</span>' for t in data['tags'])
    body = f'<article class="detail"><p class="eyebrow">{esc(data["date"])} · {esc(data["course"])}</p><h1>{esc(data["title"])}</h1><p class="lead">{esc(data["objective"])}</p><h2>器材</h2><ul>{items(data["equipment"])}</ul><h2>步骤</h2><ol>{items(data["steps"])}</ol><h2>现象</h2><ul>{items(data["observations"])}</ul><h2>故障排查</h2>{issues}<h2>结论</h2><p>{esc(data["result"])}</p><p class="tags">{tags}</p></article>'
    return page_shell('实验详情', body, '../style.css', '../index.html', '../issues.html')


def render_issues(records: list[LoadedRecord]) -> str:
    rows = []
    for record in records:
        for issue in record.data['issues']:
            rows.append(f'<tr><td>{esc(issue["symptom"])}</td><td>{esc(issue["cause"])}</td><td>{esc(issue["solution"])}</td><td><a href="records/{esc(record.slug)}.html">{esc(record.data["title"])}</a></td></tr>')
    rows_html = ''.join(rows) or '<tr><td colspan="4">暂无故障记录。</td></tr>'
    body = f'<section class="hero"><p class="eyebrow">TROUBLESHOOTING INDEX</p><h1>故障排查知识库</h1><p>汇总所有实验中的异常现象与处理方式。</p></section><div class="table-wrap"><table><thead><tr><th>现象</th><th>原因</th><th>处理</th><th>来源实验</th></tr></thead><tbody>{rows_html}</tbody></table></div>'
    return page_shell('故障排查', body, 'style.css', 'index.html', 'issues.html')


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


def render_site(records: list[LoadedRecord], output_dir: Path) -> None:
    (output_dir / 'records').mkdir(parents=True, exist_ok=True)
    (output_dir / 'index.html').write_text(render_index(records), encoding='utf-8')
    (output_dir / 'issues.html').write_text(render_issues(records), encoding='utf-8')
    (output_dir / 'style.css').write_text(SITE_CSS, encoding='utf-8')
    for record in records:
        (output_dir / 'records' / f'{record.slug}.html').write_text(
            render_record(record), encoding='utf-8'
        )


def build_site(records_dir: Path, output_dir: Path) -> int:
    records, errors = load_records(records_dir)
    if errors:
        raise ValidationFailure('\n'.join(errors))
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = output_dir.with_name(f'.{output_dir.name}-{uuid.uuid4().hex}')
    backup = output_dir.with_name(f'.{output_dir.name}-backup-{uuid.uuid4().hex}')
    try:
        render_site(records, staging)
        if output_dir.exists():
            output_dir.replace(backup)
        try:
            staging.replace(output_dir)
        except Exception:
            if backup.exists() and not output_dir.exists():
                backup.replace(output_dir)
            raise
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if backup.exists() and output_dir.exists():
            shutil.rmtree(backup, ignore_errors=True)
    return len(records)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Automation lab record and troubleshooting builder"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("check", "validate all records"),
        ("list", "list records"),
        ("new", "create a record interactively"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--records", default="records", help="record directory")
    build = commands.add_parser("build", help="generate the static website")
    build.add_argument("--records", default="records", help="record directory")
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

    if args.command == "build":
        try:
            count = build_site(records_dir, Path(args.out))
        except ValidationFailure as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"Built {count} record(s) in {args.out}")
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
            print(
                f"{record.data['date']}  {record.data['course']}  {record.data['title']}"
            )
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
