"""Tools the agent can call. Each tool = a JSON schema (what Claude sees) + a Python function.

All file access is limited to one workspace folder, and only these tools exist,
so the model cannot touch anything else on the machine.
"""
import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    fn: Callable[..., dict]
    writes: bool = False  # tools that create or change files are logged as actions

    def spec(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.schema}


class Workspace:
    def __init__(self, data_dir: str | Path, out_dir: str | Path):
        self.data = Path(data_dir)
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)

    def _safe(self, base: Path, name: str) -> Path:
        path = (base / name).resolve()
        if base.resolve() not in path.parents and path != base.resolve():
            raise ValueError(f"path outside workspace: {name}")
        return path

    # ---- read tools -------------------------------------------------
    def list_files(self) -> dict:
        return {"files": sorted(p.name for p in self.data.iterdir() if p.is_file())}

    def sales_summary(self, group_by: str = "region", date_from: str = "", date_to: str = "") -> dict:
        if group_by not in ("region", "rep", "product"):
            raise ValueError("group_by must be region, rep or product")
        totals = defaultdict(lambda: {"revenue": 0, "units": 0})
        with self._safe(self.data, "sales.csv").open() as f:
            for row in csv.DictReader(f):
                if (date_from and row["date"] < date_from) or (date_to and row["date"] > date_to):
                    continue
                totals[row[group_by]]["revenue"] += int(row["revenue"])
                totals[row[group_by]]["units"] += int(row["units"])
        rows = sorted(({group_by: k, **v} for k, v in totals.items()), key=lambda r: -r["revenue"])
        return {"group_by": group_by, "rows": rows, "total_revenue": sum(r["revenue"] for r in rows)}

    def compare_to_target(self) -> dict:
        actual = {r["region"]: r["revenue"] for r in self.sales_summary("region")["rows"]}
        out = []
        with self._safe(self.data, "targets.csv").open() as f:
            for row in csv.DictReader(f):
                target = int(row["monthly_target"])
                got = actual.get(row["region"], 0)
                pct = round(100 * got / target, 1) if target else 0
                out.append({"region": row["region"], "revenue": got, "target": target, "achieved_pct": pct,
                            "status": "on track" if pct >= 100 else "at risk" if pct >= 80 else "behind"})
        return {"regions": sorted(out, key=lambda r: r["achieved_pct"])}

    # ---- write tools ------------------------------------------------
    def create_excel_report(self, filename: str, title: str, rows: list[dict]) -> dict:
        if not filename.endswith(".xlsx"):
            filename += ".xlsx"
        if not rows:
            raise ValueError("rows is empty")
        wb = Workbook()
        ws = wb.active
        ws.title = "Report"
        ws["A1"] = title
        ws["A1"].font = Font(bold=True, size=14)
        headers = list(rows[0].keys())
        ws.append([])
        ws.append(headers)
        for cell in ws[3]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0B3B2E")
        for r in rows:
            ws.append([r.get(h, "") for h in headers])
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, int):
                    cell.number_format = "#,##0"
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(12, max(len(str(c.value or "")) for c in col) + 2)
        numeric = [i for i, h in enumerate(headers, 1) if isinstance(rows[0].get(h), (int, float))]
        if numeric:  # bar chart of the first numeric column
            chart = BarChart()
            chart.title = title
            chart.add_data(Reference(ws, min_col=numeric[0], min_row=3, max_row=3 + len(rows)), titles_from_data=True)
            chart.set_categories(Reference(ws, min_col=1, min_row=4, max_row=3 + len(rows)))
            ws.add_chart(chart, f"{chr(66 + len(headers))}3")
        path = self._safe(self.out, filename)
        wb.save(path)
        return {"saved": path.name, "rows": len(rows)}

    def add_task(self, owner: str, task: str, due: str, priority: str = "medium") -> dict:
        path = self._safe(self.out, "tasks.csv")
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["owner", "task", "due", "priority", "status"])
            w.writerow([owner, task, due, priority, "open"])
        return {"added": task, "owner": owner}

    def draft_message(self, to: str, subject: str, body: str) -> dict:
        """Saved as a draft for a person to send; the agent never sends messages."""
        path = self._safe(self.out, "outbox.md")
        with path.open("a", encoding="utf-8") as f:
            f.write(f"## To: {to}\n**Subject:** {subject}\n\n{body}\n\n---\n")
        return {"drafted_for": to}


def build_tools(ws: Workspace) -> dict[str, Tool]:
    s = lambda props, req=(): {"type": "object", "properties": props, "required": list(req)}
    string = {"type": "string"}
    tools = [
        Tool("list_files", "List the data files available.", s({}), ws.list_files),
        Tool("sales_summary", "Total revenue and units from sales.csv, grouped by region, rep or product. "
             "Optional ISO date range (YYYY-MM-DD).",
             s({"group_by": {"type": "string", "enum": ["region", "rep", "product"]},
                "date_from": string, "date_to": string}), ws.sales_summary),
        Tool("compare_to_target", "Compare each region's revenue with its monthly target; "
             "returns achieved % and status (on track / at risk / behind).", s({}), ws.compare_to_target),
        Tool("create_excel_report", "Save an Excel report with a title, a table of rows and a bar chart.",
             s({"filename": string, "title": string, "rows": {"type": "array", "items": {"type": "object"}}},
               ["filename", "title", "rows"]), ws.create_excel_report, writes=True),
        Tool("add_task", "Add a follow-up task to tasks.csv.",
             s({"owner": string, "task": string, "due": string,
                "priority": {"type": "string", "enum": ["low", "medium", "high"]}}, ["owner", "task", "due"]),
             ws.add_task, writes=True),
        Tool("draft_message", "Draft a message (email/WhatsApp) for a person to review and send.",
             s({"to": string, "subject": string, "body": string}, ["to", "subject", "body"]),
             ws.draft_message, writes=True),
    ]
    return {t.name: t for t in tools}


def run_tool(tools: dict[str, Tool], name: str, args: dict) -> tuple[str, bool]:
    """Execute a tool safely. Returns (json result, is_error)."""
    if name not in tools:
        return json.dumps({"error": f"unknown tool {name}"}), True
    try:
        return json.dumps(tools[name].fn(**args), ensure_ascii=False), False
    except (TypeError, ValueError, FileNotFoundError, KeyError) as e:
        return json.dumps({"error": str(e)}), True
