# Business Task Agent

An AI agent that does routine operations work end to end: it **reads the company's sales data, compares it with targets, builds an Excel report with a chart, opens follow-up tasks for weak regions and drafts a summary for the manager**, all from one sentence.

It uses **Claude tool use**: the model decides which tool to call next, the code runs the tool, and the real result goes back to the model. Numbers always come from the data, never from the model's imagination.

**Demo video (1 min):** [watch one sentence turn into an Excel report, follow-up tasks and a director briefing](docs/business-task-agent-demo.mp4)

## Example

```
$ python run.py
Goal: Prepare November's sales vs target report as Excel, open follow-up tasks for every
      region below target, and draft a short summary for the Sales Director.

→ compare_to_target()            {"regions": [{"region": "Dammam", "achieved_pct": 53.8 ...
→ create_excel_report(...)       {"saved": "monthly_sales_report.xlsx", "rows": 5}
→ add_task(owner='Dammam sales lead', priority='high')
→ add_task(owner='Riyadh sales lead', priority='medium')
→ draft_message(to='Sales Director', ...)

Done. Built monthly_sales_report.xlsx, opened 2 follow-up task(s) and drafted a summary
for the Sales Director. Best region: Amman (162.8%). Needs attention: Dammam (53.8%).
```

Outputs in `output/`: `monthly_sales_report.xlsx` (table + bar chart), `tasks.csv`, `outbox.md`.

## How it works

```
goal ──► Claude (with tool list) ──► tool_use? ──yes──► run tool in workspace ──► tool_result ──┐
              ▲                          │                                                      │
              └──────────────────────────┴──no──► final summary                                 │
              └─────────────────────────────────────────────────────────────────────────────────┘
```

| Tool | Type | What it does |
|---|---|---|
| `list_files` | read | Lists available data files |
| `sales_summary` | read | Revenue and units by region, rep or product, with an optional date range |
| `compare_to_target` | read | Achieved % and status per region (on track / at risk / behind) |
| `create_excel_report` | write | Formatted Excel table with a bar chart |
| `add_task` | write | Appends a follow-up task to `tasks.csv` |
| `draft_message` | write | Drafts a message for a person to send (never sent automatically) |

## Safety built in

- **Allowlisted tools only.** Unknown tool names return an error instead of running anything.
- **Sandboxed files.** Every path is checked to stay inside the workspace (`../../` is blocked).
- **Step limit.** A runaway loop stops after `max_steps`.
- **Errors go back to the model.** Bad inputs return a readable error the model can correct, instead of a crash.
- **Drafts, not actions.** Messages are saved for review, never sent.

## Run it

```bash
pip install -r requirements.txt

python run.py                      # demo mode: scripted client, real tools and data
export ANTHROPIC_API_KEY=sk-ant-...
python run.py "Which rep sold the most Automation Packages in the second half of November? Put it in a report."
pytest -q                          # 7 tests
```

Demo mode uses `DemoClient`, which returns the same response format as the Anthropic API, so the full agent loop and every tool run for real without a key.

## Adapting it

Add a tool = one Python function + one JSON schema in `taskagent/tools.py`. The same pattern connects to Google Sheets, an ERP or CRM API, a database, or WhatsApp Business.

## Author

**Hamza Foutah** — AI & Digital Transformation Specialist · [LinkedIn](https://www.linkedin.com/in/hamza-foutah)
