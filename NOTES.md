
**LH-101: Learn the event backbone (Day 1)**
`Q:`What is a topic? 
`A:` DB:
     table: 
        data -> rows & columns
    Kafka (HAS NO QUEUE, just logs):
        log (analogous to DB table): 
        - sequence of data items; `messages` or `events`
        - Each added to the end FIFO
        - Immutabe - don't change message or event entered into log
        `Topic`: Kafka type of log (Example: resident.messages)
        Topic:
        event (value) -> topic
        ex:
        topic: 
            resident.messages 
        value: 
            {
                "tpoic_id" : 101,
                "tenant" : "jane doe",
                "building": "b"
                "unit": "102",
                "created_at": 1797391046
            }
        key: "rm" *very important for partitioning messages/values to a particular partition
        timestamp : 1797391046

`Q:` What is a partition, and why have more than one?
`A:` Partition: breaks one topic/log into multiple logs allowing it to scale and be streamed into different nodes
     *there is no global ordering of messages when partitioned.*
    **events**:
- with key: 
    1. go to same partition
    2. preserve message order
- without key:
    get entered into partitions in round robin fashion

`Q:` What is an offset?
`A:` an offset is the number of a message produced by a certain topic. Starting at 0, which is the first message of that topic
• What is a consumer group?

• If Keyhaven uses resident_id as the message key, what does that guarantee?
    this will gaurentee that those messages will end up in the same partition
**LH-102: Run Kafka and Postgres locally (Day 2)**
 created docker-compose.yml
    services:
        kafka:
            image: apache/kafka:3.9.0
            container_name: kafka
            ports:
            - "9092:9092"
            environment:
            KAFKA_NODE_ID: 1
            KAFKA_PROCESS_ROLES: broker,controller
            KAFKA_LISTENERS: PLAINTEXT://:9092,CONTROLLER://:9093
            KAFKA_ADVERTISED_LISTENERS: PLAINTEXT://localhost:9092
            KAFKA_CONTROLLER_LISTENER_NAMES: CONTROLLER
            KAFKA_LISTENER_SECURITY_PROTOCOL_MAP: CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
            KAFKA_CONTROLLER_QUORUM_VOTERS: 1@localhost:9093
            KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR: 1
            KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS: 0

        postgres:
            image: pgvector/pgvector:pg16
            container_name: postgres
            ports:
            - "5433:5432"
            environment:
            POSTGRES_USER: lighthouse
            POSTGRES_PASSWORD: lighthouse
            POSTGRES_DB: lighthouse
            volumes:
            - pgdata:/var/lib/postgresql/data

        volumes:
            pgdata:

2. Start it:
docker compose up -d
docker compose ps          # kafka and postgres both "running"


Kafka Docker `base cmd`:
docker compose exec kafka /opt/kafka/bin/kafka-<file_of_what_you_want_to_do>.sh \ # topics/console-producer/console-consumer/
--bootstrap-server localhost:9092 \


3. Create kafka topic, amount of partitions and replicas:
 `base cmd +`
  --create --topic resident-messages --partitions 3 --replication-factor 1

4. Confirm 
  `base cmd +`
  --describe --topic resident.messages

5. Feed events in 
  `base cmd +`
 --topic resident.messages \
  --property parse.key=true --property key.separator=:
  ## --property `parse.key` is needed to send message to distict partion > --property key.separator=: ##

6. Read events 
  `base cmd +` 
  --topic resident.messages --from-beginning \
  --property print.key=true --property print.partition=true

7. Read events with group
  `base cmd +` 
  --topic resident.messages --from-beginning \
  --group triage-test \ ## -- group <`group-name`>
  --property print.key=true --property print.partition=true --property print.offset=true

8. List groups
    docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 --list

9. Describe group <`triage-test`>
  docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 --describe --group triage-test


Postgres DB
Clean database for fresh run

docker compose exec postgres psql -U lighthouse -d lighthouse -c "TRUNCATE raw_messages;"


Gotcha's:
    --group in cli is group.id in pythin consumer config object

**LH-203:**
`replay_count (src/reply.py L49 & L54):` a message bouncing between the consumer and the replay script forever

**LH-204:**
`consumer lag:` measures the remaining events left to read from what the producer ingested


**LH-304:**
`Literal` : src/triage.py L11 & L13 
Saying “return valid JSON” in the prompt is only a request, and the model can ignore it. The Literal types are a check your code runs on every answer, so a made-up category like “plumbing” fails and never reaches Dana’s dashboard. The exact error then goes back to the model, which fixes that one field on the retry.

`Literal` only accepts an exact match, so “Maintenance” or “Emergency” fails validation. The error then goes back to the model, which retries with the lowercase value.