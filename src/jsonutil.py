"""Pull the first JSON object out of a model reply, even with prose or ``` fences around it."""
import json


def extract_json(text: str) -> dict:
    """Return the first JSON object embedded anywhere in ``text``.

    Tries to decode from each ``{`` in turn, so leading prose, code fences and trailing
    text are all ignored.

    Args:
        text: A raw model reply.

    Returns:
        The first substring that decodes to a JSON object, as a dict.

    Raises:
        ValueError: If no JSON object can be decoded from the text.
    """
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                obj, _ = decoder.raw_decode(text[i:])
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                return obj
    raise ValueError("no JSON object found in the reply")