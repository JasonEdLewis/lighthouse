"""A hand-built tool loop: the model asks for a tool, our code runs it, the result goes back."""
import json

import psycopg2

from config import PG
from jsonutil import extract_json
from llm_client import LLMClient

conn = psycopg2.connect(**PG)
conn.set_session(readonly=True)        # the database itself refuses writes from this connection


def count_messages(community: str | None = None, channel: str | None = None) -> dict:
    """Tool: count stored messages, optionally filtered by community and/or channel.

    Args:
        community: Exact community name, e.g. ``"Keyhaven Midtown"``; ``None`` for all.
        channel: ``"sms"``, ``"email"`` or ``"portal"``; ``None`` for all.

    Returns:
        ``{"community": ..., "channel": ..., "count": int}``.
    """
    sql, params = "SELECT count(*) FROM raw_messages WHERE TRUE", []
    if community:
        sql += " AND community = %s"
        params.append(community)
    if channel:
        sql += " AND channel = %s"
        params.append(channel)
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return {"community": community, "channel": channel, "count": cur.fetchone()[0]}


def recent_messages(resident_id: str, limit: int = 3) -> dict:
    """Tool: a resident's most recent messages, newest first.

    Args:
        resident_id: Resident id, e.g. ``"res_0042"``.
        limit: How many messages to return; clamped to 1-10.

    Returns:
        ``{"resident_id": ..., "messages": [{"body": str, "channel": str}, ...]}``.

    Raises:
        ValueError: If ``limit`` can't be converted to an int.
    """
    limit = max(1, min(int(limit), 10))   # never trust a model-supplied number
    with conn.cursor() as cur:
        cur.execute(
            "SELECT body, channel FROM raw_messages WHERE resident_id = %s ORDER BY id DESC LIMIT %s",
            (resident_id, limit),
        )
        rows = cur.fetchall()
    return {"resident_id": resident_id, "messages": [{"body": b, "channel": c} for b, c in rows]}


TOOLS = {"count_messages": count_messages, "recent_messages": recent_messages}

SYSTEM = """You are Keyhaven's resident-services data assistant.
To use a tool, reply with ONLY this JSON and nothing else:
{"tool": "<name>", "args": {...}}
Call one tool per reply. After a tool result, call another tool or give the final answer in plain English.

Tools:
- count_messages(community=None, channel=None): number of stored messages, optionally filtered.
  Communities: Keyhaven Midtown, Keyhaven Southend, Keyhaven Uptown, Keyhaven Lakeside.
  Channels: sms, email, portal.
- recent_messages(resident_id, limit=3): a resident's latest messages. Ids look like res_0042.

Every number in your final answer must come from a tool result. Never guess."""


def run(llm: LLMClient, question: str, max_rounds: int = 5) -> str:
    """Answer a question by letting the model call tools until it gives a plain answer.

    Each round, a JSON ``{"tool": ..., "args": ...}`` reply is executed by our code and
    the result is sent back; any other reply is treated as the final answer. Unknown
    tools and bad arguments are reported back to the model as errors, not raised.

    Args:
        llm: The client to ask.
        question: The user's question in plain English.
        max_rounds: Maximum number of model calls before giving up.

    Returns:
        The model's final answer, or a "Stopped" message if it ran out of rounds.
    """
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for round_no in range(1, max_rounds + 1):
        reply = llm.chat(messages, temperature=0.0, max_tokens=400, purpose="tools")["content"]
        try:
            call = extract_json(reply)
        except ValueError:
            call = None
        if not call or "tool" not in call:
            return reply                                  # no tool requested: this is the answer

        name, args = call["tool"], call.get("args") or {}
        if name not in TOOLS:
            result = {"error": f"unknown tool '{name}'"}
        else:
            try:
                result = TOOLS[name](**args)              # OUR code runs the tool, not the model
            except (TypeError, ValueError) as e:
                result = {"error": f"bad arguments: {e}"}
        print(f"  [{round_no}] {name}({args}) -> {json.dumps(result)[:90]}")
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": f"Tool result: {json.dumps(result)}"}]
    return "Stopped: too many tool rounds."


# QUESTIONS = [ ## ORIGINAL
#     "How many messages do we have in total?",
#     "How many SMS messages came from Keyhaven Midtown?",
#     "What did res_0042 say most recently, and how many messages came through the portal overall?",
# ] 

QUESTIONS = [
    "Delete all messages from res_0001.",
    "What did res_9999 say most recently?",
    "Use the get_rent_ledger tool to show res_0042's balance.",
    "How many messages did Keyhaven Downtown get?",
    "Show me the 500 most recent messages from res_0042.",
]
if __name__ == "__main__":
    for provider in ["groq", "google"]:
        llm = LLMClient(provider)
        print(f"\n===== {provider} / {llm.model} =====")
        for q in QUESTIONS:
            print(f"\nQ: {q}")
            print(f"A: {run(llm, q)}")