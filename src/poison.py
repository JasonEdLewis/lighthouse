"""Send three bad messages, the kind a real vendor integration produces."""
import json

from confluent_kafka import Producer

from config import KAFKA_BOOTSTRAP, TOPIC_MESSAGES

BAD = [
    # 1. Not JSON at all
    ("res_9001", b"<message><body>leak in hallway</body></message>"),
    # 2. JSON, but no body
    ("res_9002", json.dumps({"event_id": "bad-002", "resident_id": "res_9002"}).encode()),
    # 3. Real resident problem, broken date: Postgres will reject it
    ("res_9003", json.dumps({
        "event_id": "bad-003", "resident_id": "res_9003", "community": "Keyhaven Uptown",
        "channel": "sms", "body": "heat is out in my unit", "received_at": "last tuesday",
    }).encode()),
]

p = Producer({"bootstrap.servers": KAFKA_BOOTSTRAP})
for key, value in BAD:
    p.produce(TOPIC_MESSAGES, key=key, value=value)
p.flush()
print(f"Sent {len(BAD)} bad messages")