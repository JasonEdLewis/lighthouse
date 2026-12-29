"""Triage a resident message into a validated structure, self-healing bad output."""
import json
import random
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from jsonutil import extract_json
from llm_client import LLMClient

Category = Literal["maintenance", "rent_payment", "lease_renewal", "move_out",
                   "noise_complaint", "amenity", "leasing_inquiry"]
Urgency = Literal["emergency", "high", "normal", "low"]


class Triage(BaseModel):
    """The validated triage result for one resident message.

    Attributes:
        category: What the message is about.
        urgency: How fast it needs action (see the urgency rules in ``SYSTEM_PROMPT``).
        needs_human: Whether a staff member should handle it personally.
        summary: One-line summary, at most 120 characters.
    """

    category: Category
    urgency: Urgency
    needs_human: bool
    summary: str = Field(max_length=120)


SYSTEM_PROMPT = """You triage messages sent to Keyhaven Living, a property management company.
Return ONLY a JSON object with these keys and no other text:
{"category": one of maintenance | rent_payment | lease_renewal | move_out | noise_complaint | amenity | leasing_inquiry,
 "urgency": one of emergency | high | normal | low,
 "needs_human": true or false,
 "summary": "one line, at most 15 words"}

Urgency rules:
- emergency: risk to people or property right now (flooding, no heat, gas smell, fire)
- high: needs action today but nobody is in danger (ongoing noise, lockout)
- normal: needs a reply within one business day
- low: general questions"""


def triage(llm: LLMClient, body: str, retries: int = 2) -> tuple[Triage, dict]:
    """Classify a message, feeding validation errors back to the model to self-heal.

    If the reply isn't valid JSON or fails ``Triage`` validation, the error is sent
    back to the model with a request for corrected JSON, up to ``retries`` times.

    Args:
        llm: The client to ask.
        body: The resident's message text.
        retries: Extra attempts after the first invalid reply.

    Returns:
        The validated ``Triage`` and the raw result dict from ``LLMClient.chat`` for the
        successful call (tokens, cost, latency).

    Raises:
        ValueError: If every attempt produced invalid output.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": body}]
    last_error = None
    for attempt in range(retries + 1):
        result = llm.chat(messages, temperature=0.0, max_tokens=200, purpose="triage")
        raw = result["content"]
        try:
            return Triage(**extract_json(raw)), result
        except (ValueError, ValidationError) as e:
            last_error = e
            print(f"  heal attempt {attempt + 1}: {str(e).splitlines()[0][:90]}")
            messages += [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": f"That was invalid: {e}\nReturn ONLY the corrected JSON object."},
            ]
    raise ValueError(f"triage failed after {retries + 1} attempts: {last_error}")


if __name__ == "__main__":
    with open("data/messages.jsonl") as f:
        rows = [json.loads(line) for line in f]
    random.seed(7)
    sample = random.sample(rows, 10)

    llm = LLMClient("ollama")
    right = 0
    for row in sample:
        t, _ = triage(llm, row["body"])
        ok = t.category == row["label_category"]
        right += ok
        print(f"{'OK  ' if ok else 'MISS'} {t.category:16} {t.urgency:9} "
              f"(truth {row['label_category']}/{row['label_urgency']})  {row['body'][:45]}")
    print(f"\nCategory correct: {right}/10")