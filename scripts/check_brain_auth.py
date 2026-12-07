#!/usr/bin/env python3
"""
ORION Milestone M9-Q: WorldQuant BRAIN Local Authentication & Entitlement Verifier

This script is meant to be run in an interactive local macOS Terminal.
It safely verifies:
1. macOS Keychain metadata and password rotation timestamps for service 'worldquant_brain'.
2. Secure retrieval of credentials via BrainCredentialsProvider.
3. One initial authentication POST and, when requested and confirmed, one Persona completion POST.
4. Optional simulation API entitlement check (OPTIONS /simulations).

SECURITY GUARANTEES:
- NEVER logs, prints, or exports passwords, Basic auth headers, session cookies, or tokens.
- NEVER queues, executes, or submits simulations or Alphas.
- Strictly adheres to the fail-closed security policy.
"""
import argparse
import json
import sys
import re
import subprocess
from pathlib import Path
from datetime import datetime, timezone

# Add src to sys.path
ORION_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ORION_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from brain_research import first_candidate_preview
from brain_simulation_engine import (
    BrainCredentialsProvider,
    WorldQuantBrainClient,
    BrainSecurityError,
    BrainPersonaChallengeRequired,
    BrainProviderUnavailableError
)


def mask_email(email: str) -> str:
    """Masks an email address for safe display."""
    if not email:
        return "UNKNOWN"
    if "@" in email:
        user, domain = email.split("@", 1)
        masked_user = user[:4] + "***" if len(user) > 4 else user[:1] + "***"
        return f"{masked_user}@{domain}"
    return email[:4] + "***" if len(email) > 4 else email[:1] + "***"


def check_keychain_metadata() -> dict:
    """Reads Keychain metadata without requesting the password blob (-w)."""
    result = {
        "exists": False,
        "account": None,
        "created_at": None,
        "modified_at": None,
        "is_rotated": False,
        "raw_status": None
    }
    try:
        import shutil
        security_bin = shutil.which("security") or "/usr/bin/security"
        cmd = [security_bin, "find-generic-password", "-s", "worldquant_brain"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5.0, close_fds=True)
        if proc.returncode == 0:
            result["exists"] = True
            result["raw_status"] = "PRESENT"

            # Parse account
            acct_m = re.search(r'"acct"<blob>="([^"]+)"', proc.stdout)
            if acct_m:
                result["account"] = acct_m.group(1)

            # Parse creation date (cdat)
            cdat_m = re.search(r'"cdat"<timedate>=.*?(\d{14}Z)', proc.stdout)
            if cdat_m:
                result["created_at"] = cdat_m.group(1)

            # Parse modification date (mdat)
            mdat_m = re.search(r'"mdat"<timedate>=.*?(\d{14}Z)', proc.stdout)
            if mdat_m:
                result["modified_at"] = mdat_m.group(1)

            # Check rotation: mdat differs from cdat
            if result["created_at"] and result["modified_at"]:
                result["is_rotated"] = (result["created_at"] != result["modified_at"])
        else:
            result["raw_status"] = "NOT_FOUND"
    except Exception as e:
        result["raw_status"] = f"ERROR: {str(e)}"

    return result


def confirm_persona(challenge: BrainPersonaChallengeRequired) -> bool:
    import webbrowser

    print(f"  [!] {challenge}")
    print("  [!] Complete the official identity challenge in the browser opened by this audit.")
    try:
        if not webbrowser.open(challenge.browser_url):
            print("  [-] The browser could not be opened.")
            return False
        return input("Type VERIFIED after completing this challenge, or press Enter to stop: ").strip() == "VERIFIED"
    except (EOFError, KeyboardInterrupt):
        return False
    except Exception:
        print("  [-] The browser challenge could not be opened.")
        return False


def main():
    parser = argparse.ArgumentParser(description="Verify BRAIN authentication without submitting a simulation.")
    parser.add_argument(
        "--open-persona", action="store_true",
        help="Open a validated challenge and complete the API callback after explicit confirmation.",
    )
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument(
        "--authentication-only", action="store_true",
        help="Stop after authentication and skip the simulation entitlement probe.",
    )
    probes.add_argument(
        "--simulation-preflight", action="store_true",
        help="Read account permissions and the simulation settings schema without simulating.",
    )
    probes.add_argument(
        "--first-candidate-preview", action="store_true",
        help="Print the offline candidate without opening Keychain or making network requests.",
    )
    probes.add_argument(
        "--first-candidate-catalog", action="store_true",
        help="Authenticate, read the preflight, and look up the proposed candidate's field and operators.",
    )
    args = parser.parse_args()
    if args.first_candidate_preview:
        print(json.dumps(first_candidate_preview(), indent=2, allow_nan=False))
        return
    if args.open_persona and not sys.stdin.isatty():
        parser.error("--open-persona requires an interactive terminal.")
    print("=" * 72)
    print(" ORION Milestone M9-Q: WorldQuant BRAIN Authentication & Entitlement Audit")
    print("=" * 72)
    print(f"Timestamp (UTC): {datetime.now(timezone.utc).isoformat()}")
    print("Target Endpoint: https://api.worldquantbrain.com/authentication")
    if not args.authentication_only:
        print("Entitlement Probe: https://api.worldquantbrain.com/simulations (OPTIONS)")
    print("-" * 72)

    # 1. Keychain Metadata Check
    print("\n[STEP 1/4] Checking macOS Keychain Item 'worldquant_brain' Metadata...")
    meta = check_keychain_metadata()
    if not meta["exists"]:
        print("  [-] Keychain item 'worldquant_brain' was NOT found in login keychain.")
        print("      Status: BLOCKED_ACCESS (Credentials missing)")
        sys.exit(1)

    account_masked = mask_email(meta["account"])
    print(f"  [+] Service: worldquant_brain")
    print(f"  [+] Redacted Account: {account_masked}")
    print(f"  [+] Created At (cdat): {meta['created_at']}")
    print(f"  [+] Modified At (mdat): {meta['modified_at']}")

    print("  [+] Keychain item timestamps describe metadata changes only.")

    # 2. Credential Retrieval via Orion Provider
    print("\n[STEP 2/4] Reading Credentials via BrainCredentialsProvider...")
    BrainCredentialsProvider.reset_keychain_cooldown()

    creds = None
    try:
        # Permit interactive user-initiated audit with sufficient 30s timeout and single read
        creds = BrainCredentialsProvider._get_from_keychain(interactive=True)
    except Exception as e:
        print(f"  [-] Credential lookup failed: {str(e)}")

    if not creds:
        last_status = BrainCredentialsProvider.get_last_keychain_status()
        print(f"  [-] Keychain lookup returned None. Last status: {last_status}")
        print("      Verdict: BLOCKED_ACCESS")
        print("      Note: If running in a background agent, macOS SecurityAgent GUI confirmation")
        print("      is required. Run this script in an interactive Terminal window.")
        sys.exit(1)

    print(f"  [+] Successfully acquired credentials from source: {creds.get('source')}")
    print(f"  [+] Account: {mask_email(creds.get('email'))}")

    # 3. Single Authentication Request to Official BRAIN API
    print("\n[STEP 3/4] Sending the initial authentication request to BRAIN...")
    client = WorldQuantBrainClient()

    auth_success = False
    auth_status_code = None
    auth_err = None

    try:
        # Pass acquired credentials directly to reuse in memory without redundant Keychain lookups
        auth_result = client.authenticate(
            force_reauth=True, credentials=creds,
            confirm_persona=confirm_persona if args.open_persona else None,
        )
        auth_success = auth_result.get("authenticated", False)
        auth_status_code = auth_result.get("status_code")
        print(f"  [+] HTTP Status: {auth_status_code}")
        print(f"  [+] Authentication: {'SUCCESS' if auth_success else 'FAILED'}")
        print(f"  [+] Session Source: {auth_result.get('source')}")
        session_info = client.get_session_info()
        print(f"  [+] In-Memory Session Valid: {session_info.get('session_active')}")
        print(f"  [+] Session TTL: {session_info.get('expires_in_sec')}s")
    except BrainPersonaChallengeRequired as challenge:
        auth_err = str(challenge)
        print(f"  [!] {auth_err}")
        if not args.open_persona:
            print("  [!] Use --open-persona in an interactive terminal to complete the official challenge.")
    except BrainSecurityError as bse:
        auth_err = str(bse)
        print(f"  [-] Authentication Rejected: {auth_err}")
    except BrainProviderUnavailableError as bpue:
        auth_err = str(bpue)
        print(f"  [-] Platform Unavailable: {auth_err}")
    except Exception as e:
        auth_err = type(e).__name__
        print(f"  [-] Unexpected Error: {type(e).__name__}")

    if not auth_success:
        print("\n" + "=" * 72)
        verdict = "IDENTITY_VERIFICATION_REQUIRED" if (auth_err or "").startswith(
            "PERSONA_VERIFICATION_REQUIRED"
        ) else "AUTHENTICATION_FAILED"
        print(f" AUDIT VERDICT: {verdict}")
        print(f" Details: {auth_err or 'Authentication was not established'}")
        print("=" * 72)
        sys.exit(1)

    if args.authentication_only:
        print(f" AUDIT VERDICT: AUTHENTICATED (HTTP {auth_status_code})")
        return

    if args.simulation_preflight or args.first_candidate_catalog:
        try:
            preflight = client.read_simulation_preflight()
            report = {"preflight": preflight} if args.first_candidate_catalog else preflight
            if (args.first_candidate_catalog and preflight["status"] == "READ_ONLY_METADATA"
                    and preflight.get("simulation_post_advertised") and preflight.get("post_schema")):
                preview = first_candidate_preview()
                report["catalog"] = client.read_candidate_catalog(
                    preview["payload"]["settings"],
                    field_id=preview["analysis"]["unique_fields"][0],
                    operators=preview["analysis"]["unique_operators"],
                )
            print(json.dumps(report, indent=2, allow_nan=False))
        except Exception as error:
            print(f"  [-] Simulation preflight failed: {type(error).__name__}")
            sys.exit(1)
        return

    # 4. Simulation API Entitlement Probe
    print("\n[STEP 4/4] Verifying Simulation API Entitlement (Zero Sim Submissions)...")
    entitlement_result = None
    try:
        entitlement_result = client.check_simulation_api_entitlement()
        accessible = entitlement_result.get("simulation_endpoint_accessible", False)
        status_code = entitlement_result.get("status_code")
        methods = entitlement_result.get("allowed_methods", "")
        print(f"  [+] Simulation Endpoint Accessible: {accessible}")
        print(f"  [+] HTTP Status: {status_code}")
        if methods:
            print(f"  [+] Permitted HTTP Methods: {methods}")
    except Exception as e:
        print(f"  [-] Entitlement probe failed: {type(e).__name__}")

    # Summary Report
    print("\n" + "=" * 72)
    print(" ORION WORLDQUANT BRAIN READINESS AUDIT SUMMARY")
    print("=" * 72)
    print(f" Account:                   {account_masked}")
    print(f" Keychain Credential:       PRESENT & ACCESSIBLE")
    print(f" API Authentication:        {'AUTHENTICATED (HTTP ' + str(auth_status_code) + ')' if auth_success else 'FAILED'}")
    if entitlement_result:
        sim_auth = "POST ADVERTISED" if entitlement_result.get("simulation_endpoint_accessible") else "UNCONFIRMED"
        print(f" Simulation API Entitlement: {sim_auth} (HTTP {entitlement_result.get('status_code')})")
    else:
        print(f" Simulation API Entitlement: UNCONFIRMED")
    print(" In-Flight Simulations:     0 (Zero simulations executed or queued)")
    print(" Alpha Submissions:         0 (Zero alphas submitted)")
    print("=" * 72)


if __name__ == "__main__":
    main()
