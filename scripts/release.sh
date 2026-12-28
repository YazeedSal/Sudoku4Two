#!/bin/sh
# Run before a new version takes over: the database schema, then the puzzle bank.
# The fill only adds what is missing, so after the first time it takes a moment.
set -e
if output=$(alembic upgrade head 2>&1); then
    echo "$output"
else
    echo "$output"
    # After a rollback the database is ahead of the code, which must not stop the rollback.
    echo "$output" | grep -q "Can't locate revision" || exit 1
    echo "The database is newer than this version: left as it is."
fi
count=${PUZZLE_COUNT:-100}
python -m app.puzzles.fill --levels "$count" --rooms "$count" --processes 1
