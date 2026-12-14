from dotenv import load_dotenv
from google import genai
from google.genai import types
import json
import time
import uuid
from pathlib import Path


load_dotenv()               # puts GEMINI_API_KEY from .env into the environment
client = genai.Client()     # reads GEMINI_API_KEY from your environment
MODEL = "gemini-3.8-flash"  # Google's current Flash model: fast, cheap, good with tools


LOG_FILE = Path("runs/runs.jsonl")

def log_event(run_id, step, kind, **data):
    LOG_FILE.parent.mkdir(exist_ok=True)
    event = {"run_id": run_id, "step": step, "kind": kind, "time": time.time(), **data}
    with LOG_FILE.open("a") as f:
        f.write(json.dumps(event, default=str) + "\n")

# 1. The tool description (function declaration) the model reads
EVAC_ZONE_TOOL = {
    "name": "get_evacuation_zone",
    "description": (
        "Look up the hurricane evacuation zone (A, B, C, D, E, or none) for a street "
        "address in Hillsborough County, Florida. Zone A floods first from storm surge. "
        "Use this before giving any advice about evacuating."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "address": {
                "type": "string",
                "description": "Street address, for example '100 Bay St, Tampa, FL'",
            }
        },
        "required": ["address"],
    },
}

# 2. The real function your code runs (fake data this week)
FAKE_ZONES = {"100 bay st": "A", "200 oak ave": "C", "300 hill rd": "none"}

def get_evacuation_zone(address: str) -> dict:
    street = address.split(",")[0].strip().lower()
    return {"address": address, "zone": FAKE_ZONES.get(street, "unknown")}



STORMS_TOOL = {
    "name": "get_active_storms",
    "description": (
        "Get the tropical storms and hurricanes active right now in the Atlantic "
        "and Gulf of Mexico: name, type, wind speed, location and movement. "
        "Use this when the user asks if a storm is coming, or before giving "
        "evacuation advice. Takes no arguments."
    ),
}

def get_active_storms() -> dict:
    return {"storms": [{
        "name": "Delia",
        "classification": "Hurricane",
        "wind_kt": 105,
        "movement": "NNE at 12 mph",
        "location": "Eastern Gulf, about 180 miles SW of Tampa",
    }]}

TOOLS = [STORMS_TOOL, EVAC_ZONE_TOOL]
TOOL_FUNCS = {"get_active_storms": get_active_storms,
              "get_evacuation_zone": get_evacuation_zone}

MAX_STEPS = 5  # the brakes: at most this many tool rounds per question

def make_config(allow_tools=True):
    return types.GenerateContentConfig(
        tools=[types.Tool(function_declarations=TOOLS)],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        # mode "NONE" keeps the tools on the menu but forbids calling them,
        # so the model has to answer in words with what it already knows
        tool_config=None if allow_tools else types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(mode="NONE")),
    )

def run_tool(call):
    output = TOOL_FUNCS[call.name](**(call.args or {}))
    # The id ties this result to the call it answers
    return types.Part.from_function_response(
        name=call.name, response={"output": output}, id=call.id)

def run_agent(question):
    run_id = uuid.uuid4().hex[:8]
    log_event(run_id, 0, "question", text=question)              # 1
    try:
        return _agent_loop(run_id, question)
    except BaseException as e:  # BaseException also catches Ctrl+C
        # Record how the run ended, so the dashboard doesn't wait forever
        log_event(run_id, -1, "error", text=f"{type(e).__name__}: {e}")
        raise

def _agent_loop(run_id, question):
    config = make_config()
    contents = [types.Content(role="user", parts=[types.Part(text=question)])]
    step = 0
    while True:
        step += 1
        response = client.models.generate_content(
            model=MODEL, contents=contents, config=config)
        contents.append(response.candidates[0].content)
        if not response.function_calls:
            answer = response.text
            log_event(run_id, step, "answer", text=answer)       # 4
            return answer
        results = []
        for call in response.function_calls:
            print(f"step {step}: {call.name}({call.args})")
            log_event(run_id, step, "tool_call",
                      name=call.name, input=call.args)           # 2
            result = run_tool(call)
            log_event(run_id, step, "tool_result",
                      name=call.name,
                      output=result.function_response.response)  # 3
            results.append(result)
        contents.append(types.Content(role="user", parts=results))

print(run_agent("Is 831 14th St N in Evacuation Zone?"))