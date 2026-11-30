import csv
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from taskagent import Agent, Workspace, build_tools
from taskagent.demo import Block, DemoClient, Response
from taskagent.tools import run_tool

DATA = Path(__file__).parent.parent / "data"


@pytest.fixture
def tools(tmp_path):
    return build_tools(Workspace(DATA, tmp_path))


def test_compare_to_target_flags_weak_regions(tools):
    regions = {r["region"]: r for r in json.loads(run_tool(tools, "compare_to_target", {})[0])["regions"]}
    assert regions["Dammam"]["status"] == "behind"
    assert regions["Riyadh"]["status"] == "at risk"
    assert regions["Dubai"]["status"] == "on track"


def test_sales_summary_date_filter(tools):
    full = json.loads(run_tool(tools, "sales_summary", {"group_by": "region"})[0])
    first_week = json.loads(run_tool(tools, "sales_summary", {"group_by": "region", "date_to": "2026-11-07"})[0])
    assert 0 < first_week["total_revenue"] < full["total_revenue"]


def test_bad_tool_input_returns_error_not_crash(tools):
    out, err = run_tool(tools, "sales_summary", {"group_by": "color"})
    assert err and "group_by" in out
    out, err = run_tool(tools, "delete_everything", {})
    assert err and "unknown tool" in out


def test_files_cannot_escape_workspace(tools):
    out, err = run_tool(tools, "create_excel_report", {"filename": "../../hack.xlsx", "title": "x", "rows": [{"a": 1}]})
    assert err and "outside workspace" in out


def test_full_demo_run_creates_report_tasks_and_draft(tmp_path):
    result = Agent(DemoClient(), build_tools(Workspace(DATA, tmp_path))).run("weekly report")
    assert result.stopped_reason == "done"
    assert [s.tool for s in result.steps][:2] == ["compare_to_target", "create_excel_report"]
    wb = load_workbook(tmp_path / "monthly_sales_report.xlsx")
    assert wb.active["A1"].value == "November Sales vs Target"
    assert len(wb.active._charts) == 1
    tasks = list(csv.DictReader((tmp_path / "tasks.csv").open(encoding="utf-8-sig")))
    assert {t["owner"].split()[0] for t in tasks} == {"Dammam", "Riyadh"}
    assert "Sales Director" in (tmp_path / "outbox.md").read_text(encoding="utf-8")
    assert "Dammam" in result.summary and len(result.actions) == 4


class LoopingClient:
    """Always asks for a tool: the agent must stop at max_steps."""

    def __init__(self):
        self.messages = self

    def create(self, **kwargs):
        return Response([Block("tool_use", id="x", name="list_files", input={})], "tool_use")


def test_step_limit_stops_runaway_agent(tmp_path):
    result = Agent(LoopingClient(), build_tools(Workspace(DATA, tmp_path)), max_steps=3).run("loop")
    assert result.stopped_reason == "step limit reached" and len(result.steps) == 3


def test_tool_specs_are_valid_for_claude(tools):
    for t in tools.values():
        spec = t.spec()
        assert set(spec) == {"name", "description", "input_schema"}
        assert spec["input_schema"]["type"] == "object"
