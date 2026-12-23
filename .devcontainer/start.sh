#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .infraq
for snapshot in migrated-designs/*.json; do
    destination=".infraq/$(basename "$snapshot")"
    if [[ ! -e "$destination" ]]; then
        cp "$snapshot" "$destination"
    fi
done
if ! curl --silent --fail http://127.0.0.1:8080/ >/dev/null; then
    nohup python3 app.py --port 8080 > .infraq/server.log 2>&1 </dev/null &
fi
