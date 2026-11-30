"""The agent loop (Claude tool use).

1. Send the goal + tool list to Claude.
2. If Claude asks for tools, run them and send the results back.
3. Repeat until Claude gives a final answer or the step limit is reached.
"""
import json
import os
from dataclasses import dataclass, field

from .tools import Tool, run_tool

SYSTEM = """You are an operations assistant for a sales company in the GCC.
Use the tools to get real numbers; never invent figures.
Plan briefly, call tools, then finish with a short summary of what you did and the key findings.
Write actions (reports, tasks, messages) are drafts for people to review."""


@dataclass
class Step:
    tool: str
    args: dict
    result: str
    error: bool


@dataclass
class RunResult:
    summary: str
    steps: list[Step] = field(default_factory=list)
    stopped_reason: str = "done"

    @property
    def actions(self) -> list[Step]:
        return [s for s in self.steps if not s.error and s.tool in ("create_excel_report", "add_task", "draft_message")]


class Agent:
    def __init__(self, client, tools: dict[str, Tool], model: str | None = None, max_steps: int = 12):
        self.client = client  # anthropic.Anthropic() or a stand-in with the same messages.create()
        self.tools = tools
        self.model = model or os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
        self.max_steps = max_steps

    def run(self, goal: str, on_step=None) -> RunResult:
        messages = [{"role": "user", "content": goal}]
        result = RunResult(summary="")
        for _ in range(self.max_steps):
            response = self.client.messages.create(
                model=self.model, max_tokens=1500, system=SYSTEM,
                tools=[t.spec() for t in self.tools.values()], messages=messages,
            )
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason != "tool_use":
                result.summary = "".join(b.text for b in response.content if b.type == "text").strip()
                return result
            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                output, is_error = run_tool(self.tools, block.name, dict(block.input))
                step = Step(block.name, dict(block.input), output, is_error)
                result.steps.append(step)
                if on_step:
                    on_step(step)
                tool_results.append({"type": "tool_result", "tool_use_id": block.id,
                                     "content": output, "is_error": is_error})
            messages.append({"role": "user", "content": tool_results})
        result.stopped_reason = "step limit reached"
        result.summary = "Stopped: too many steps. Partial results are saved."
        return result


def make_client():
    if os.getenv("ANTHROPIC_API_KEY"):
        import anthropic

        return anthropic.Anthropic()
    from .demo import DemoClient

    return DemoClient()


def pretty(step: Step) -> str:
    data = json.loads(step.result)
    short = json.dumps(data, ensure_ascii=False)
    return f"{'✗' if step.error else '→'} {step.tool}({', '.join(f'{k}=' + repr(v)[:30] for k, v in step.args.items())})  {short[:90]}"
