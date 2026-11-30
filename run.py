"""Run the business task agent.

    python run.py                                   # demo mode (no API key)
    ANTHROPIC_API_KEY=... python run.py "Prepare the monthly sales report, flag weak regions and brief the director"
"""
import sys

from taskagent import Agent, Workspace, build_tools, make_client
from taskagent.agent import pretty
from taskagent.demo import DemoClient

DEFAULT_GOAL = ("Prepare November's sales vs target report as Excel, open follow-up tasks for every region "
                "below target, and draft a short summary for the Sales Director.")


def main() -> None:
    goal = " ".join(sys.argv[1:]) or DEFAULT_GOAL
    client = make_client()
    print(f"Mode: {'demo' if isinstance(client, DemoClient) else 'Claude'}\nGoal: {goal}\n")
    tools = build_tools(Workspace("data", "output"))
    result = Agent(client, tools).run(goal, on_step=lambda s: print(pretty(s)))
    print(f"\n{result.summary}\n\nFiles in output/: monthly report, tasks.csv, outbox.md")


if __name__ == "__main__":
    main()
