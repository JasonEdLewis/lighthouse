import os
from dotenv import load_dotenv

load_dotenv()

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "localhost:9093")
PG = {
    "dbname": "lighthouse",
    "user": "lighthouse",
    "password": "lighthouse",
    "host": "localhost",
    "port": int(os.getenv("PG_PORT", "5432")),
}
TOPIC_MESSAGES = "resident.messages"