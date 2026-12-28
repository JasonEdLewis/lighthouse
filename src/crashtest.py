"""Crash after saving but before committing the offset, to break (or prove) idempotency.

Usage: python src/crashtest.py [--safe] [--crash-after N]   (N=0 means never crash)
"""
import json
import sys

import psycopg2
from confluent_kafka import Consumer, KafkaError

from config import KAFKA_BOOTSTRAP, PG, TOPIC_MESSAGES

SAFE = "--safe" in sys.argv
CRASH_AFTER = int(sys.argv[sys.argv.index("--crash-after") + 1]) if "--crash-after" in sys.argv else 10

INSERT = (
    "INSERT INTO raw_messages (event_id, resident_id, community, channel, body, received_at) "
    "VALUES (%s, %s, %s, %s, %s, %s)"
)
if SAFE:
    INSERT += " ON CONFLICT (event_id) DO NOTHING"

consumer = Consumer({
    "bootstrap.servers": KAFKA_BOOTSTRAP,
    "group.id": "crashtest",
    "auto.offset.reset": "earliest",
    "enable.auto.commit": False,
})
consumer.subscribe([TOPIC_MESSAGES])
conn = psycopg2.connect(**PG)
cur = conn.cursor()

count = 0
try:
    while True:
        msg = consumer.poll(1.0)
        if msg is None:
            continue
        if msg.error():
            if msg.error().code() != KafkaError._PARTITION_EOF:
                print(f"ERROR: {msg.error()}")
            continue

        e = json.loads(msg.value().decode())
        cur.execute(INSERT, (e["event_id"], e["resident_id"], e["community"],
                             e["channel"], e["body"], e["received_at"]))
        conn.commit()
        count += 1
        if count == CRASH_AFTER:
            print(f"CRASH: message {count} saved, offset NOT committed")
            sys.exit(1)
        consumer.commit()
        print(f"SAVED {count} [p={msg.partition()} o={msg.offset()}]")
except KeyboardInterrupt:
    pass
finally:
    consumer.close()
    conn.close()