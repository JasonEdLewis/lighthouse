"""Message store consumer: idempotent writes, bad messages to a dead-letter queue."""
import json

import psycopg2
from confluent_kafka import Consumer, KafkaError, Producer

from config import KAFKA_BOOTSTRAP, PG, TOPIC_MESSAGES

TOPIC_DLQ = f"{TOPIC_MESSAGES}.dlq"
REQUIRED = ("event_id", "resident_id", "body")

consumer = Consumer({
    "bootstrap.servers": KAFKA_BOOTSTRAP,
    "group.id": "message-store",
    "auto.offset.reset": "earliest",
    "enable.auto.commit": False,
})
consumer.subscribe([TOPIC_MESSAGES])
dlq = Producer({"bootstrap.servers": KAFKA_BOOTSTRAP})
conn = psycopg2.connect(**PG)
cur = conn.cursor()

INSERT = """
    INSERT INTO raw_messages (event_id, resident_id, community, channel, body, received_at)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON CONFLICT (event_id) DO NOTHING
"""


def send_to_dlq(msg, reason: str) -> None:
    """Forward the original bytes untouched, plus where they came from and why they failed.

    The value and key are copied as-is so nothing is lost; the original topic, partition,
    offset and failure reason are appended as headers so the DLQ replay can decide what to do.

    Args:
        msg: The Kafka message that could not be stored.
        reason: Short machine-readable reason, e.g. ``"json_parse_error: ..."``.
    """
    headers = (msg.headers() or []) + [
        ("original_topic", msg.topic().encode()),
        ("original_partition", str(msg.partition()).encode()),
        ("original_offset", str(msg.offset()).encode()),
        ("error_reason", reason.encode()),
    ]
    dlq.produce(topic=TOPIC_DLQ, key=msg.key(), value=msg.value(), headers=headers)
    dlq.flush()


def process(msg) -> tuple[dict | None, str | None]:
    """Return (event, None) on success or (None, reason) on failure. Never raises.

    Parses the message as JSON, checks the required fields, and inserts it into
    ``raw_messages``. The insert uses ``ON CONFLICT DO NOTHING``, so a redelivered
    message is a no-op rather than a duplicate row.

    Args:
        msg: A Kafka message from ``resident.messages``.

    Returns:
        ``(event, None)`` if the event was stored (or already existed), otherwise
        ``(None, reason)`` where reason starts with ``json_parse_error``,
        ``not_a_json_object``, ``missing_fields`` or ``db_error``.
    """
    try:
        event = json.loads((msg.value() or b"").decode())
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return None, f"json_parse_error: {e}"
    if not isinstance(event, dict):
        return None, "not_a_json_object"

    missing = [f for f in REQUIRED if not event.get(f)]
    if missing:
        return None, f"missing_fields: {', '.join(missing)}"

    try:
        cur.execute(INSERT, (
            event["event_id"], event["resident_id"], event.get("community"),
            event.get("channel"), event["body"], event.get("received_at"),
        ))
        conn.commit()
    except psycopg2.Error as e:
        conn.rollback()            # a failed transaction must be rolled back before the next insert
        return None, f"db_error: {(e.pgerror or str(e)).strip()}"
    return event, None


if __name__ == "__main__":
    print("Consuming resident.messages (DLQ on)... Ctrl+C to stop")
    try:
        while True:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() != KafkaError._PARTITION_EOF:
                    print(f"ERROR: {msg.error()}")
                continue

            event, error = process(msg)
            if error:
                send_to_dlq(msg, error)
                print(f"DLQ  [p={msg.partition()} o={msg.offset()}] {error[:70]}")
            else:
                print(f"SAVED {event['resident_id']} [p={msg.partition()} o={msg.offset()}]")
            consumer.commit()        # good or bad, this message is handled
    except KeyboardInterrupt:
        print("Shutting down...")
    finally:
        consumer.close()
        conn.close()