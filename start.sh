#!/bin/sh
# Demo container: Postgres, MongoDB and the app together. Data is mock and is seeded again on every start.
set -e
service postgresql start
su postgres -c "psql -qc \"CREATE USER shramii PASSWORD 'shramii'\" -c 'CREATE DATABASE shramii OWNER shramii'" || true
mkdir -p /tmp/mongo
mongod --dbpath /tmp/mongo --bind_ip 127.0.0.1 --wiredTigerCacheSizeGB 0.25 --quiet --logpath /tmp/mongo.log --fork
export MALLOC_ARENA_MAX=2  # keep memory under the 512 MB free limit
if [ "$RUN_CASES" = "1" ]; then  # run the test cases once with the server's Groq key and print the report to the log
  python3 run_cases.py || true
  gzip -c results/test_cases.md | base64 -w 1500 | awk '{print "REPORT " NR " " $0}'
fi
python3 check_langsmith.py || true
exec python3 -m uvicorn server:app --host 0.0.0.0 --port "${PORT:-8000}"
