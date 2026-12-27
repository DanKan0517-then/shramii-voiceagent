"""Finds which LangSmith region accepts LANGSMITH_API_KEY. Prints status codes only, never the key."""
import os
import uuid
from datetime import datetime, timezone

import requests

key = os.getenv("LANGSMITH_API_KEY", "")
print("CHECK key type:", key[:7] if key.startswith("lsv2_") else "not a LangSmith key", "| spaces around it:", key != key.strip())
for region in ("", "eu.", "apac.", "aws."):
    run = {"id": str(uuid.uuid4()), "name": "connection_check", "run_type": "chain", "inputs": {}, "outputs": {},
           "start_time": datetime.now(timezone.utc).isoformat(), "end_time": datetime.now(timezone.utc).isoformat(),
           "session_name": os.getenv("LANGSMITH_PROJECT", "default")}
    url = f"https://{region}api.smith.langchain.com/runs"
    try:
        r = requests.post(url, json=run, headers={"x-api-key": key.strip()}, timeout=15)
        print("CHECK", url, r.status_code, r.text[:120])
    except requests.RequestException as error:
        print("CHECK", url, type(error).__name__)
