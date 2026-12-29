"""Read the DLQ, fix what can be fixed and send it back, park the rest for a human."""
import json
from pathlib import Path

from confluent_kafka import Consumer, Producer

from config import KAFKA_BOOTSTRAP, TOPIC_MESSAGES

TOPIC_DLQ = f"{TOPIC_MESSAGES}.dlq"
PARKED = Path("data/dlq_parked.jsonl")

consumer = Consumer({
    "bootstrap.servers": KAFKA_BOOTSTRAP,
    "group.id": "dlq-replay",
    "auto.offset.reset": "earliest",
    "enable.auto.commit": False,
})
consumer.subscribe([TOPIC_DLQ])
producer = Producer({"bootstrap.servers": KAFKA_BOOTSTRAP})


def header_dict(msg) -> dict:
    """Return a Kafka message's headers as a dict of decoded strings.

    Args:
        msg: A Kafka message.

    Returns:
        Header names mapped to their UTF-8 values (``""`` for empty headers). If a
        name repeats, the last value wins.
    """
    return {k: (v or b"").decode() for k, v in (msg.headers() or [])}


def try_fix(raw: bytes, reason: str) -> dict | None:
    """Return a repaired event, or None if a human needs to look at it.

    Only bad timestamps are fixed, by clearing ``received_at``. Unparseable or
    incomplete messages are left for a person.

    Args:
        raw: The original message bytes from the DLQ.
        reason: The ``error_reason`` header set by the consumer.

    Returns:
        The repaired event dict, or ``None`` if it can't be fixed automatically.
    """
    if reason.startswith("db_error") and "timestamp" in reason.lower():
        event = json.loads(raw)
        event["received_at"] = None      # unknown time beats a lost message
        return event
    return None                          # unparseable or missing content: not ours to invent


if __name__ == "__main__":
    fixed = parked = idle = 0
    try:
        while idle < 5:                  # stop after 5 quiet seconds
            msg = consumer.poll(1.0)
            if msg is None:
                idle += 1
                continue
            idle = 0
            if msg.error():
                continue

            h = header_dict(msg)
            reason = h.get("error_reason", "")
            replays = int(h.get("replay_count", "0")) ## there is only 1 replay per dlq *see L54* so that there is no infinite bouncing 
            ## between the consumer and replay script
            event = try_fix(msg.value(), reason) if replays == 0 else None   # one retry, no loops

            if event:
                producer.produce(TOPIC_MESSAGES, key=msg.key(), value=json.dumps(event),
                                 headers=[("replay_count", str(replays + 1).encode())])
                producer.flush()
                fixed += 1
                print(f"FIXED and replayed: {event['event_id']}")
            else:
                with PARKED.open("a") as f:
                    f.write(json.dumps({
                        "reason": reason,
                        "key": (msg.key() or b"").decode(),
                        "value": (msg.value() or b"").decode(errors="replace"),
                    }) + "\n")
                parked += 1
                print(f"PARKED for a human: {reason[:60]}")
            consumer.commit()
    finally:
        consumer.close()
        print(f"Done. Replayed {fixed}, parked {parked}.")