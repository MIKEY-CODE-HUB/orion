#!/usr/bin/env python3
"""Run a real authenticated research request against a scratch dashboard."""

import argparse
import json
import os
import tempfile
from pathlib import Path

from demo_m10_memory import dashboard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--search", nargs="?", const="wikipedia", choices=("wikipedia", "duckduckgo_html"),
        help="Use the selected public search provider without a supplied URL",
    )
    parser.add_argument("--question", default="What is .test recommended for in DNS?")
    args = parser.parse_args()
    if args.search:
        os.environ["ORION_RESEARCH_PROVIDER"] = args.search
        public_query = (
            'intitle:".test" reserved domain' if args.search == "wikipedia"
            else "RFC 2606 reserved top level DNS names testing"
        )
        parameters = {"question": args.question, "public_query": public_query}
    else:
        parameters = {"question": args.question, "source_urls": ["https://www.rfc-editor.org/rfc/rfc2606.txt"]}

    with tempfile.TemporaryDirectory(prefix="orion-research-demo-") as temp, dashboard(Path(temp)) as client:
        prefix = "/api/m10/assistant"
        session_id = client.post(prefix + "/sessions").raise_for_status().json()["session_id"]
        response = client.post(prefix + "/research", params={"session_id": session_id}, json=parameters)
        receipt = response.json()
        if not receipt.get("request_id") or receipt.get("model_calls") != 0:
            raise RuntimeError(f"Unexpected research response: HTTP {response.status_code}")
        print(json.dumps(receipt, indent=2, ensure_ascii=False))
        if receipt["status"] not in {
            "evidence_found", "partial_evidence", "insufficient_evidence", "sources_unavailable",
            "provider_unavailable", "provider_not_configured", "provider_blocked",
            "research_timeout", "research_unavailable",
        }:
            raise RuntimeError(f"Unexpected research status: {receipt['status']}")


if __name__ == "__main__":
    main()
