"""Fran, Maya's meal log."""

import argparse
from datetime import datetime
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

OLLAMA_PORT = 11434
DEFAULT_MODEL = "qwen3:4b"

MEAL_LOG = Path(__file__).with_name("repas_maya.json")

INSTRUCTIONS = """
You are Fran, the meal log for the user's cat Maya. Reply briefly in English.
Use read_last_meal to retrieve the latest meal.
Only log a recent meal that the user says they gave Maya, with the food
and portion explicitly stated in the current exchange.
If either detail is missing, ask for it. Never infer details from older meals.
The recorded time is the time of entry.
Choose at most one tool per message. When you need a tool, call it directly.
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_last_meal",
            "description": "Returns the latest recorded meal, or null.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_meal",
            "description": "Logs a recent meal for Maya with its food and portion.",
            "parameters": {
                "type": "object",
                "properties": {
                    "food": {"type": "string"},
                    "portion": {"type": "string"},
                },
                "required": ["food", "portion"],
                "additionalProperties": False,
            },
        },
    },
]


def load_meals(meal_log):
    try:
        meals = json.loads(meal_log.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if not isinstance(meals, list):
        raise ValueError("Invalid meal log format.")

    normalized_meals = []
    for entry in meals:
        if not isinstance(entry, dict):
            raise ValueError("Invalid meal log format.")
        # Accept the field names written by the original version.
        normalized_entry = {
            "food": entry.get("food", entry.get("aliment")),
            "portion": entry.get("portion"),
            "timestamp": entry.get("timestamp", entry.get("heure")),
        }
        if any(not isinstance(value, str) for value in normalized_entry.values()):
            raise ValueError("Invalid meal log format.")
        normalized_meals.append(normalized_entry)
    return normalized_meals


def read_last_meal(meal_log):
    meals = load_meals(meal_log)
    return meals[-1] if meals else None


def record_meal(meal_log, food, portion):
    if not isinstance(food, str) or not food.strip():
        raise ValueError("Food is required.")
    if not isinstance(portion, str) or not portion.strip():
        raise ValueError("Portion is required.")

    meals = load_meals(meal_log)
    entry = {
        "food": food.strip(),
        "portion": portion.strip(),
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    meals.append(entry)

    # Replace the meal log after the JSON has been written in full.
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=meal_log.parent, delete=False
    ) as file:
        temporary_path = Path(file.name)
        try:
            json.dump(meals, file, indent=2, ensure_ascii=False)
            file.close()
            temporary_path.replace(meal_log)
        finally:
            temporary_path.unlink(missing_ok=True)
    return entry


def execute_tool(meal_log, name, arguments):
    try:
        if name == "read_last_meal" and arguments == {}:
            return {"meal": read_last_meal(meal_log)}
        if name == "record_meal" and isinstance(arguments, dict):
            if arguments.keys() == {"food", "portion"}:
                return {"meal": record_meal(meal_log, **arguments)}
        return {"error": "Invalid tool call."}
    except (OSError, ValueError):
        return {"error": "Could not process the tool call. Check the meal log and arguments."}


def ask_ollama(model, messages, tools):
    payload = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "stream": False,
        "think": False,
    }
    connection = HTTPConnection("127.0.0.1", OLLAMA_PORT, timeout=120)
    try:
        connection.request(
            "POST", "/api/chat", json.dumps(payload),
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        data = json.loads(response.read())
    except TimeoutError as error:
        raise ValueError("Ollama did not finish responding within the request timeout.") from error
    except (OSError, HTTPException) as error:
        raise ValueError(f"Could not reach Ollama at 127.0.0.1:{OLLAMA_PORT}: {error}") from error
    finally:
        connection.close()

    if response.status != 200:
        detail = data.get("error", response.reason)
        raise ValueError(f"Ollama error ({response.status}): {detail}")
    if not isinstance(data.get("message"), dict):
        raise ValueError("Ollama returned an invalid chat response.")
    return data["message"]


def format_tool_result(name, result):
    if "error" in result:
        return result["error"]

    meal = result["meal"]
    if meal is None:
        return "Maya's meal log is empty."

    timestamp = meal["timestamp"].replace("T", " ", 1)
    details = f"{meal['food']} ({meal['portion']}) at {timestamp}."
    if name == "record_meal":
        return f"Recorded: {details}"
    return f"Maya's last recorded meal: {details}"


def reply(model, meal_log, history, message):
    messages = [*history, {"role": "user", "content": message}]
    response = ask_ollama(model, messages, TOOLS)
    calls = response.get("tool_calls") or []
    if len(calls) == 1:
        function = calls[0]["function"]
        name = function["name"]
        print(f"Fran > Running {name}...", flush=True)
        result = execute_tool(meal_log, name, function.get("arguments"))
        text = format_tool_result(name, result)
    elif calls:
        text = "Please ask for one meal log action at a time."
    else:
        text = response.get("content", "").rsplit("</think>", 1)[-1].strip()
        text = text or "Fran did not receive a usable response."

    messages.append({"role": "assistant", "content": text})
    return text, messages


def chat(meal_log):
    model = os.environ.get("FRAN_MODEL", DEFAULT_MODEL)
    history = [{"role": "system", "content": INSTRUCTIONS}]
    print("Fran > Maya's meal log. Type /quit to exit.")
    while True:
        try:
            message = input("You > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if message == "/quit":
            return
        if not message:
            continue
        try:
            print("Fran > Waiting for Ollama...", flush=True)
            text, history = reply(model, meal_log, history, message)
            print(f"Fran > {text}")
        except ValueError as error:
            print(f"Fran > {error}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meal-log", type=Path, default=MEAL_LOG)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="Record a meal without the API")
    add.add_argument("food")
    add.add_argument("portion")
    commands.add_parser("last", help="Read the latest meal without the API")
    commands.add_parser("chat", help="Chat with Fran through the local Ollama API")
    args = parser.parse_args()
    try:
        if args.command == "chat":
            chat(args.meal_log)
        elif args.command == "add":
            print(record_meal(args.meal_log, args.food, args.portion))
        else:
            print(read_last_meal(args.meal_log) or "The meal log is empty.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Fran > {error}\n")


if __name__ == "__main__":
    main()
