"""Replay Keyhaven's inbox onto resident.messages, like RentLoop would."""
import json
import time
from datetime import datetime, timezone

from confluent_kafka import Producer

from config import KAFKA_BOOTSTRAP, TOPIC_MESSAGES

producer = Producer({"bootstrap.servers": KAFKA_BOOTSTRAP})


def delivery_report(err, msg):
    """Called by poll()/flush() once the broker confirms (or rejects) a message.

    Args:
        err: A ``KafkaError`` if delivery failed, otherwise ``None``.
        msg: The delivered (or failed) message.
    """
    if err:
        print(f"FAILED: {err}")
    else:
        print(f"OK key={msg.key().decode()} partition={msg.partition()} offset={msg.offset()}")


def to_event(row: dict) -> dict:
    """Turn a generated inbox row into a ``message.received`` event.

    The labels are dropped, ``message_id`` becomes ``event_id`` (the idempotency key),
    and ``received_at`` is stamped with the current UTC time.

    Args:
        row: One record from ``data/messages.jsonl``.

    Returns:
        The event dict to publish on ``resident.messages``.
    """
    return {
        "event_id": row["message_id"],
        "event_type": "message.received",
        "resident_id": row["resident_id"],
        "community": row["community"],
        "channel": row["channel"],
        "body": row["body"],
        "received_at": datetime.now(timezone.utc).isoformat(),
    }


if __name__ == "__main__":
    with open("data/messages.jsonl") as f:
        rows = [json.loads(line) for line in f]

    print(f"Producing {len(rows)} messages... Ctrl+C to stop early")
    try:
        for row in rows:
            event = to_event(row)
            producer.produce(
                topic=TOPIC_MESSAGES,
                key=event["resident_id"],
                value=json.dumps(event),
                callback=delivery_report,
            )
            producer.poll(0)      # fire callbacks for anything already delivered
            time.sleep(0.2)       # about 5 messages per second
    except KeyboardInterrupt:
        pass
    finally:
        producer.flush()          # wait for every queued message before exiting
        print("Done.")