import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import io
import shutil
import uuid
import json
from pathlib import Path

import lablog


@contextmanager
def workspace_temp_dir():
    path = Path.cwd() / f".test-tmp-{uuid.uuid4().hex}"
    path.mkdir()
    try:
        yield str(path)
    finally:
        shutil.rmtree(path, ignore_errors=True)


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


class CliTests(unittest.TestCase):
    def test_check_returns_zero_for_valid_record(self):
        with workspace_temp_dir() as temp_dir:
            records_dir = Path(temp_dir)
            (records_dir / "demo.json").write_text(
                json.dumps(VALID_RECORD, ensure_ascii=False), encoding="utf-8"
            )
            with redirect_stdout(io.StringIO()):
                exit_code = lablog.main(["check", "--records", temp_dir])
            self.assertEqual(exit_code, 0)

    def test_check_returns_one_for_invalid_record(self):
        with workspace_temp_dir() as temp_dir:
            records_dir = Path(temp_dir)
            (records_dir / "demo.json").write_text("{}", encoding="utf-8")
            with redirect_stderr(io.StringIO()):
                exit_code = lablog.main(["check", "--records", temp_dir])
            self.assertEqual(exit_code, 1)

    def test_prompt_record_uses_answers(self):
        answers = iter([
            "传感器标定实验", "2026-12-11", "检测技术", "完成标定。",
            "传感器, 万用表", "接线; 采集数据", "输出稳定", "无", "完成",
            "传感器, 标定",
        ])
        record = lablog.prompt_record(input_func=lambda _: next(answers))
        self.assertEqual(record["title"], "传感器标定实验")
        self.assertEqual(record["equipment"], ["传感器", "万用表"])


class SiteTests(unittest.TestCase):
    def test_build_creates_index_detail_issues_and_css(self):
        with workspace_temp_dir() as temp_dir:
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
        with workspace_temp_dir() as temp_dir:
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


if __name__ == "__main__":
    unittest.main()
