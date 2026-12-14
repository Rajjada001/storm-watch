# StormWatch

A small hurricane-preparedness agent built on Google Gemini, with a live dashboard that shows each agent run as it happens.

You ask StormWatch a question such as *"Should I evacuate from 100 Bay St, Tampa?"*. Gemini decides which tools it needs, the agent runs them, and Gemini writes an answer from the results. Every step is logged, and the dashboard shows the question, each tool call with its input and result, and the final answer in real time.

> **Note:** the tools return **sample data**. Hurricane "Delia" and the evacuation zones are made up for development. Do not use StormWatch for real evacuation decisions. Follow your local emergency management office.

## How it works

```
stormwatch.py ──writes──▶ runs/runs.jsonl ──read by──▶ app.py ──streams──▶ dashboard.html
  (the agent)               (event log)               (FastAPI)            (browser)
```

1. **The agent** ([stormwatch.py](stormwatch.py)) sends your question to Gemini along with two tool descriptions:
   - `get_active_storms`: active tropical storms and hurricanes (sample data)
   - `get_evacuation_zone`: the Hillsborough County, FL evacuation zone for an address (sample data)

   Gemini replies with the tool calls it wants. The agent runs them, sends the results back, and repeats until Gemini answers in plain text.
2. **Every event is logged** as one JSON line in `runs/runs.jsonl`: the question, each tool call, each tool result, the answer, or an error if the run crashed.
3. **The server** ([app.py](app.py)) groups those events into runs and serves them to the dashboard.
4. **The dashboard** ([static/dashboard.html](static/dashboard.html)) updates within about half a second of each new event. It uses plain HTML and JavaScript, with no framework and no build step.

## Requirements

- Python 3.10 or newer
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

## Setup

```bash
git clone https://github.com/Rajjada001/storm-watch.git
cd storm-watch

python -m venv .venv
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install fastapi "uvicorn[standard]" python-dotenv google-genai
```

Create a file called `.env` in the project root containing your key:

```
GEMINI_API_KEY=your-key-here
```

`.env` is listed in `.gitignore`, so the key never gets committed.

## Usage

**1. Start the dashboard server:**

```bash
uvicorn app:app --reload
```

Open http://127.0.0.1:8000/. It redirects to the dashboard.

**2. Run the agent** in a second terminal, with the virtual environment active:

```bash
python stormwatch.py
```

The run appears on the dashboard straight away, and each tool call and the answer show up as they happen. To ask a different question, edit the `run_agent(...)` call at the bottom of `stormwatch.py`.

## The dashboard

- **Summary row:** total runs, active runs, success rate, average duration and tool calls.
- **Run list:** search, status filters (Running, Done, Failed, Stopped), and a live duration for active runs.
- **Run timeline:** the question, each tool call with its input, result and timing, then the formatted answer.
- **Follow live:** jumps to each new run as it starts.
- **Shareable links:** `?run=<run_id>` opens a specific run.
- **Keyboard shortcuts:** `↑`/`↓` or `j`/`k` move between runs, `/` searches, `F` toggles Follow live, `Esc` clears the search.

Run statuses:

| Status | Meaning |
|---|---|
| Running | Events are still arriving |
| Done | Gemini gave an answer |
| Failed | The agent crashed or was interrupted, and logged the error |
| Stopped | No answer and no error, and no new events for 5 minutes |

## API

| Endpoint | Returns |
|---|---|
| `GET /` | Redirects to the dashboard |
| `GET /health` | `{"ok": true}` |
| `GET /runs` | All runs, newest first, each with its events |
| `GET /runs/stream` | Server-Sent Events: the full run list, sent again whenever the log changes |

Each line in `runs/runs.jsonl` is one event:

```json
{"run_id": "0bdb5c49", "step": 1, "kind": "tool_call", "time": 1797131239.03,
 "name": "get_evacuation_zone", "input": {"address": "100 Bay St, Tampa, FL"}}
```

`kind` is one of `question`, `tool_call`, `tool_result`, `answer` or `error`.

## Project layout

```
storm-watch/
├── app.py                 FastAPI server: /runs, /runs/stream, static files
├── stormwatch.py          The Gemini agent and its tools
├── static/
│   ├── dashboard.html     Live dashboard
│   └── index.html
├── runs/                  Run logs (created automatically, not committed)
└── .env                   Your API key (not committed)
```
