#!/bin/sh
# The server of the container. One process: live games and rate limits are kept in its memory.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 \
    --no-proxy-headers --no-server-header --ws-max-size 4096 --timeout-graceful-shutdown 20
