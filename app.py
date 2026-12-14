import asyncio
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY is not set. Add it to the .env file in the project root.")

RUNS_FILE = Path(__file__).parent / "runs" / "runs.jsonl"

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def home():
    # The homepage just sends you to the dashboard
    return RedirectResponse("/static/dashboard.html")


@app.get("/health")
def health():
    return {"ok": True}


STALE_AFTER = 300  # seconds of silence before an unfinished run counts as stopped


def run_status(events):
    kinds = {e["kind"] for e in events}
    if "answer" in kinds:
        return "done"
    if "error" in kinds:
        return "error"
    # No answer and no error: the agent died without saying so (old runs),
    # or it is genuinely still working. Long silence means it died.
    if time.time() - events[-1]["time"] > STALE_AFTER:
        return "stopped"
    return "running"


@app.get("/runs")
def runs():
    if not RUNS_FILE.exists():
        return []

    # One JSON event per line; collect them into a dict keyed by run_id
    grouped = {}
    for line in RUNS_FILE.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue  # blank line, or a line the agent is still writing
        grouped.setdefault(event["run_id"], []).append(event)

    result = []
    for run_id, events in grouped.items():
        question = next((e for e in events if e["kind"] == "question"), {})
        result.append({
            "run_id": run_id,
            "question": question.get("text", ""),
            "time": events[0]["time"],
            "status": run_status(events),
            "events": events,
        })

    # Newest run first
    result.sort(key=lambda r: r["time"], reverse=True)
    return result


STREAM_LIFETIME = 15  # seconds; the browser reconnects by itself, and short streams
                      # keep `uvicorn --reload` and Ctrl+C from waiting on open pages


@app.get("/runs/stream")
async def runs_stream(request: Request):
    """Server-Sent Events: push the full run list whenever runs.jsonl changes."""

    async def events():
        yield "retry: 1000\n\n"  # tell the browser to reconnect after 1 s
        last = object()  # forces a first snapshot on every new connection
        end = time.monotonic() + STREAM_LIFETIME
        while time.monotonic() < end and not await request.is_disconnected():
            try:
                stat = RUNS_FILE.stat()
                stamp = (stat.st_mtime_ns, stat.st_size)
            except FileNotFoundError:
                stamp = None
            if stamp != last:
                last = stamp
                yield f"data: {json.dumps(runs())}\n\n"
            await asyncio.sleep(0.4)  # check the file 2-3 times a second

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})
