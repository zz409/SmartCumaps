"""Small manual smoke-test helper: python scripts/smoke_agent.py [message] [base_url]."""

from __future__ import annotations

import json
import sys
import uuid

import httpx


def main() -> None:
    message = sys.argv[1] if len(sys.argv) > 1 else "我明天有什么课？"
    base_url = (sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000").rstrip("/")
    session_id = sys.argv[3] if len(sys.argv) > 3 else "smoke-" + uuid.uuid4().hex[:8]
    with httpx.Client(timeout=180.0) as client:
        health = client.get(f"{base_url}/api/health")
        print("GET /api/health ->", health.status_code)
        print(json.dumps(health.json(), ensure_ascii=False, indent=2))
        print("session:", session_id)
        response = client.post(
            f"{base_url}/api/agent/chat",
            json={"sessionId": session_id, "message": message},
        )
        print(f"\nPOST /api/agent/chat ({message}) ->", response.status_code)
        print(json.dumps(response.json(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
