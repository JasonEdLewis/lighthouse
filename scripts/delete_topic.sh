#!/usr/bin/env bash
set -euo pipefail

docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server localhost:9092 \
    --delete --topic  "$1" 


#delete resident.messages
#delete resident.messages.dlq