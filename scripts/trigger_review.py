#!/usr/bin/env python3
"""
Send a signed test webhook to the local PR Reviewer service.

Usage:
    python scripts/trigger_review.py --pr-id 42 --repo-id <your-repo-guid>

Reads WEBHOOK_HMAC_SECRET from the environment (or .env file).
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
import urllib.request
from pathlib import Path


def load_env() -> None:
    env_file = Path(__file__).parent.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def build_payload(pr_id: int, repo_id: str) -> dict:  # type: ignore[type-arg]
    fixture = Path(__file__).parent.parent / "tests" / "fixtures" / "sample_webhook_payload.json"
    payload = json.loads(fixture.read_text())
    payload["resource"]["pullRequestId"] = pr_id
    payload["resource"]["repository"]["id"] = repo_id
    return payload


def main() -> None:
    load_env()

    parser = argparse.ArgumentParser(description="Trigger a test PR review webhook")
    parser.add_argument("--pr-id", type=int, default=42, help="Pull request ID")
    parser.add_argument("--repo-id", type=str, default="a7573007-6bf9-4ad1-8a3b-1d52d328d094", help="Repository GUID")
    parser.add_argument("--url", type=str, default="http://localhost:8000/api/v1/review", help="Webhook endpoint URL")
    args = parser.parse_args()

    secret = os.environ.get("WEBHOOK_HMAC_SECRET", "")
    if not secret:
        print("ERROR: WEBHOOK_HMAC_SECRET not set. Copy .env.example to .env and fill it in.", file=sys.stderr)
        sys.exit(1)

    payload = build_payload(args.pr_id, args.repo_id)
    body = json.dumps(payload).encode()

    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    sig_header = f"sha256={signature}"

    req = urllib.request.Request(
        args.url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": sig_header,
        },
        method="POST",
    )

    print(f"Sending webhook to {args.url}")
    print(f"  PR ID:   {args.pr_id}")
    print(f"  Repo ID: {args.repo_id}")
    print(f"  Signature: {sig_header[:30]}...")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f"  Response: {resp.status} {resp.read().decode()}")
    except urllib.error.HTTPError as exc:
        print(f"  HTTP {exc.code}: {exc.read().decode()}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
