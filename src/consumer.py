"""Store every resident message in Postgres. Commit the offset only after the row is saved."""
import json

import psycopg2
from confluent_kafka import Consumer, KafkaError

from config import KAFKA_BOOTSTRAP, PG, TOPIC_MESSAGES

consumer = Consumer({
    "bootstrap.servers": KAFKA_BOOTSTRAP,
    "group.id": "message-store-01",
    "auto.offset.reset": "earliest",   # only used when the group has no committed offsets
    "enable.auto.commit": False,        # we decide when an offset is committed
})
consumer.subscribe([TOPIC_MESSAGES])

conn = psycopg2.connect(**PG)
cur = conn.cursor()

INSERT = """
    INSERT INTO raw_messages (event_id, resident_id, community, channel, body, received_at)
    VALUES (%s, %s, %s, %s, %s, %s)
"""

if __name__ == "__main__":
    print("Consuming resident.messages... Ctrl+C to stop")
    try:
        while True:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() != KafkaError._PARTITION_EOF:
                    print(f"ERROR: {msg.error()}")
                continue

            event = json.loads(msg.value().decode())
            cur.execute(INSERT, (
                event["event_id"], event["resident_id"], event["community"],
                event["channel"], event["body"], event["received_at"],
            ))
            conn.commit()        # 1. the row is safe in Postgres
            consumer.commit()    # 2. only then tell Kafka we're done with this offset
            print(f"SAVED {event['resident_id']} [p={msg.partition()} o={msg.offset()}] {event['body'][:50]}")
    except KeyboardInterrupt:
        print("Shutting down...")
    finally:
        consumer.close()         # leave the group cleanly so the rebalance is immediate
        conn.close()