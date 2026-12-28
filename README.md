# Lighthouse

AI triage for Keyhaven Living's resident messages (a fictional company; all data is synthetic).

## Architecture

```mermaid
flowchart LR
    G[gen_messages.py] --> P[producer.py]
    P -->|key = resident_id| T[(resident.messages\n3 partitions)]
    T --> C[consumer.py\ngroup: message-store]
    C -->|ON CONFLICT DO NOTHING| DB[(Postgres\nraw_messages)]
    C -->|bad payloads| D[(resident.messages.dlq)]
    D --> R[replay.py]
    R -->|fixed| T
    R -->|unfixable| H[data/dlq_parked.jsonl]
```

## Guarantees

- Per-resident ordering (messages keyed by resident_id)
- No lost messages (offsets committed only after the row is saved)
- No duplicates (idempotent inserts; verified across 3 forced crashes)
- One bad message never stops the line (dead-letter queue + replay)

## Run it

    docker compose up -d
    ./scripts/create_topics.sh
    docker compose exec -T postgres psql -U lighthouse -d lighthouse < db/001_raw_messages.sql
    python src/gen_messages.py
    python src/consumer.py      # terminal A
    python src/producer.py      # terminal B