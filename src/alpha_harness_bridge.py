"""Local-only Alpha Harness integration. API contract: v2026.12.4."""
import argparse
import json
import os
import re
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import URLError, HTTPError


class BridgeError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def harness_port():
    raw = os.getenv("ORION_HARNESS_PORT")
    if raw is None:
        marker = Path.home() / "Library/Application Support/AlphaHarness/served.json"
        try:
            raw = json.loads(marker.read_text(encoding="utf-8")).get("port", 8000)
        except (OSError, ValueError, AttributeError):
            raw = 8000
    try:
        port = int(raw)
    except (ValueError, TypeError):
        raise BridgeError("Invalid Harness port") from None
    if not 1 <= port <= 65535:
        raise BridgeError("Invalid Harness port")
    return port


class Harness:
    def __init__(self, port=None):
        self.port = harness_port() if port is None else port
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise BridgeError("Invalid Harness port")
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def _request(self, method, path, payload=None):
        allowed = {("GET", "/openapi.json"), ("GET", "/api/today"),
                   ("GET", "/api/lab-tasks"),
                   ("GET", "/api/vault/submittable?limit=10"),
                   ("POST", "/api/today/run")}
        if (method, path) not in allowed:
            raise BridgeError("Unsupported operation")
        req = Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                      headers={"X-Harness-Client": "1", "Content-Type": "application/json"},
                      data=None if payload is None else json.dumps(payload).encode())
        try:
            with self.opener.open(req, timeout=30 if method == "GET" else 120) as response:
                data = response.read(16_000_001)
                if len(data) > 16_000_000:
                    raise BridgeError("Harness response too large")
                return json.loads(data)
        except (HTTPError, URLError, TimeoutError, OSError, ValueError):
            if method == "POST":
                raise BridgeError("Run result uncertain or refused; inspect Harness Tasks before retrying.") from None
            raise BridgeError("Harness unavailable or returned an invalid response.") from None

    def verify(self):
        schema = self._request("GET", "/openapi.json")
        if schema.get("info", {}).get("title") != "Alpha Harness":
            raise BridgeError("Local service is not Alpha Harness")
        paths = schema.get("paths", {})
        if not all(p in paths for p in ("/api/today", "/api/today/run", "/api/lab-tasks", "/api/vault/submittable")):
            raise BridgeError("Incompatible Alpha Harness API")

    def status(self):
        self.verify()
        data = self._request("GET", "/api/today")
        sims = data["simulations"]
        return {"signedIn": data["you"]["signedIn"],
                "catalogSynced": data["catalog"]["anySynced"],
                **{key: sims[key] for key in ("limit", "used", "remaining", "queued", "unspoken", "exact")}}

    def run(self, count):
        if type(count) is not int or not 1 <= count <= 5000:
            raise BridgeError("Request an explicit count between 1 and 5000")
        current = self.status()
        if current["signedIn"] is not True or current["catalogSynced"] is not True:
            raise BridgeError("Sign in and sync BRAIN datasets in Alpha Harness first")
        if current["exact"] is not True:
            raise BridgeError("Quota is not verified; check Harness before launching")
        if count > current["unspoken"]:
            raise BridgeError("Requested count exceeds unclaimed quota")
        result = self._request("POST", "/api/today/run", {"simulations": count})
        if not result.get("tasks"):
            raise BridgeError("No tasks confirmed by Harness; inspect the dashboard")
        return {"tasks": result["tasks"], "simulationsQueued": result["simulations"],
                "notes": result.get("notes", [])}

    def progress(self):
        self.verify()
        data = self._request("GET", "/api/lab-tasks")
        keys = ("id", "status", "target", "simulated", "cached", "queued", "running", "failed")
        return {"slots": data["slots"], "tasks": [{k: t.get(k) for k in keys} for t in data["tasks"]]}

    def shortlist(self):
        current = self.status()
        if current["signedIn"] is not True:
            raise BridgeError("Sign in to BRAIN first")
        result = self._request("GET", "/api/vault/submittable?limit=10")
        keys = ("alphaId", "sharpe", "fitness", "turnover", "brainUrl", "checks")
        return {"total": result["total"], "pending": result.get("pending", 0),
                "shortlist": [{k: a.get(k) for k in keys} for a in result["shortlist"]],
                "note": "Review current checks and submit manually on BRAIN."}


def dispatch(text, authorize, client_factory=Harness):
    """Explicit, narrow commands only; the caller supplies ORION permission checks."""
    command = re.sub(r"^orion[ ,]+", "", text.strip().lower()).strip()
    commands = {"alpha status": "status", "alpha progress": "progress", "alpha shortlist": "shortlist"}
    match = re.fullmatch(r"alpha run ([0-9]{1,5}) confirm", command)
    if command not in commands and not match:
        if command.startswith("alpha "):
            return "Use alpha status, alpha progress, alpha shortlist, or alpha run NUMBER confirm. Final submission is manual."
        return None
    scope = "quant.simulate" if match else "quant.read"
    allowed, reason = authorize(scope)
    if not allowed:
        return "Alpha Harness blocked: " + reason
    try:
        client = client_factory()
        result = client.run(int(match.group(1))) if match else getattr(client, commands[command])()
        return json.dumps(result, indent=2)
    except (BridgeError, KeyError, TypeError, AttributeError) as exc:
        return "Alpha Harness operation failed: " + str(exc)


def main():
    parser = argparse.ArgumentParser(description="ORION local Alpha Harness bridge")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "progress", "shortlist"):
        sub.add_parser(command)
    run = sub.add_parser("run")
    run.add_argument("count", type=int)
    run.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    from permission_manager import permission_manager, PermissionTier
    scope = "quant.simulate" if args.command == "run" else "quant.read"
    allowed, reason = permission_manager.is_authorized(scope, PermissionTier.SENSITIVE)
    if not allowed:
        parser.exit(1, reason + "\n")
    try:
        client = Harness()
        result = client.run(args.count) if args.command == "run" else getattr(client, args.command)()
        print(json.dumps(result, indent=2))
    except (BridgeError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(1, f"Harness operation failed: {exc}\n")


if __name__ == "__main__":
    main()
