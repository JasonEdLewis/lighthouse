#!/usr/bin/env bash
set -euo pipefail

  docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server localhost:9092 \
    --create --if-not-exists --topic "$1" --partitions "$2" --replication-factor 1

#create resident.messages 3
#create resident.messages.dlq 1