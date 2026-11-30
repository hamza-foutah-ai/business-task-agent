"""DemoClient: imitates Claude's tool-use replies so the agent runs without an API key.

It follows a fixed plan for the weekly-report goal, but reads every number from the
real tool results, exactly like the real model would. Tests also use it to check
the agent loop end to end.
"""
import json
from dataclasses import dataclass, field


@dataclass
class Block:
    type: str
    text: str = ""
    id: str = ""
    name: str = ""
    input: dict = field(default_factory=dict)


@dataclass
class Response:
    content: list
    stop_reason: str


class _Messages:
    def __init__(self, parent):
        self.parent = parent

    def create(self, **kwargs):
        return self.parent._next(kwargs["messages"])


class DemoClient:
    def __init__(self):
        self.messages = _Messages(self)
        self.n = 0

    @staticmethod
    def _last_results(messages) -> dict:
        out = {}
        last = messages[-1]["content"]
        if isinstance(last, list):
            for r in last:
                out[r["tool_use_id"]] = json.loads(r["content"])
        return out

    def _call(self, name, **args):
        self.n += 1
        return Response([Block("text", text=f"Step {self.n}: {name}"),
                         Block("tool_use", id=f"t{self.n}", name=name, input=args)], "tool_use")

    def _next(self, messages):
        results = self._last_results(messages)
        step = sum(1 for m in messages if m["role"] == "assistant")
        if step == 0:
            return self._call("compare_to_target")
        if step == 1:
            self.regions = next(iter(results.values()))["regions"]
            rows = [{"Region": r["region"], "Revenue (SAR)": r["revenue"], "Target (SAR)": r["target"],
                     "Achieved %": r["achieved_pct"], "Status": r["status"]} for r in self.regions]
            return self._call("create_excel_report", filename="monthly_sales_report.xlsx",
                              title="November Sales vs Target", rows=rows)
        weak = [r for r in self.regions if r["status"] != "on track"]
        if step - 2 < len(weak):
            r = weak[step - 2]
            gap = r["target"] - r["revenue"]
            return self._call("add_task", owner=f"{r['region']} sales lead",
                              task=f"Recovery plan for {r['region']}: {r['achieved_pct']}% of target, gap {gap:,} SAR",
                              due="2026-12-03", priority="high" if r["status"] == "behind" else "medium")
        if step - 2 == len(weak):
            lines = "\n".join(f"- {r['region']}: {r['achieved_pct']}% ({r['status']})" for r in self.regions)
            return self._call("draft_message", to="Sales Director", subject="November sales vs target",
                              body=f"Hi,\n\nNovember results by region:\n{lines}\n\n"
                                   f"Recovery tasks were opened for: {', '.join(r['region'] for r in weak)}.\n"
                                   "Full report attached: monthly_sales_report.xlsx")
        best = max(self.regions, key=lambda r: r["achieved_pct"])
        worst = min(self.regions, key=lambda r: r["achieved_pct"])
        text = (f"Done. Built monthly_sales_report.xlsx, opened {len(weak)} follow-up task(s) and drafted a summary "
                f"for the Sales Director. Best region: {best['region']} ({best['achieved_pct']}%). "
                f"Needs attention: {worst['region']} ({worst['achieved_pct']}%).")
        return Response([Block("text", text=text)], "end_turn")
