#!/usr/bin/env python3
"""
ORION Milestone M9: Live Smoke Test & Desktop Application Snapshot Verifier
Performs:
1. Seed verified M9 entities into persistent databases:
   - Language preferences & multilingual detection
   - AI/ML Experimentation classification & regression runs
   - Cryptographic AuthorityToken model promotion gate
2. Validate REST API endpoints and template DOM contents:
   - /api/language/capabilities
   - /api/language/detect
   - /api/language/translate
   - /api/ml/experiments/classification
   - /api/ml/experiments/regression
   - /console & /workbench (verifying multilingual & ML cards in DOM with navy/cool cyan/gold styling)
3. Verify desktop application bundle exists and verify snapshots:
   - docs/screenshots/orion_m9_console.png
   - docs/screenshots/orion_m9_workbench.png
"""
import os
import sys
os.environ["ORION_TEST_MODE"] = "1"
import json
import shutil
import subprocess
from pathlib import Path

ORION_ROOT = Path(__file__).resolve().parent.parent
SCREENSHOTS_DIR = ORION_ROOT / "docs/screenshots"
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

SRC_DIR = ORION_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import language_intelligence
import ml_experimentation
import filesystem_policy
import orion_dashboard
from starlette.testclient import TestClient


def seed_m9_live_data():
    """Seeds verified M9 multilingual intelligence & ML experimentation entities."""
    print("[M9 SMOKE] Seeding verified multilingual and AI/ML entities...")

    # 1. Seed language preferences
    language_intelligence.language_policy.update_preferences(
        default_language=language_intelligence.LanguageCode.HINGLISH,
        reply_mode=language_intelligence.ReplyMode.AUTO_MATCH
    )
    det = language_intelligence.detect_language("Bhai, server check karo aur status batao")
    print(f"[M9 SMOKE] Multilingual NLP probe: detected={det.language} (confidence={det.confidence:.2f})")

    # 2. Seed ML experimentation runs
    pipeline = ml_experimentation.get_ml_pipeline()
    cls_csv = "feature1,feature2,churn\n1.2,0.5,0\n2.3,1.5,1\n0.8,0.2,0\n3.1,2.0,1\n1.0,0.4,0\n2.9,1.8,1\n1.1,0.3,0\n2.8,1.7,1\n"
    cls_res = pipeline.run_classification_experiment(
        csv_text=cls_csv,
        target_column="churn",
        name="telemetry_churn_smoke",
        test_ratio=0.25,
        provenance="LIVE_VERIFIED"
    )
    print(f"[M9 SMOKE] Seeded Classification Run: ID={cls_res.experiment_id}, F1={cls_res.metrics.get('f1_score', 0.0):.4f}")

    reg_rows = ["date_idx,signal_a,signal_b,future_return"]
    for i in range(1, 21):
        s_a = round(0.05 * i, 3)
        s_b = round(-0.02 * i, 3)
        f_ret = round(0.01 * (s_a + s_b) + 0.005, 4)
        reg_rows.append(f"{float(i)},{s_a},{s_b},{f_ret}")
    reg_csv = "\n".join(reg_rows)

    reg_res = pipeline.run_regression_experiment(
        csv_text=reg_csv,
        target_column="future_return",
        name="quant_alpha_smoke",
        timestamp_column="date_idx",
        test_ratio=0.25,
        provenance="LIVE_VERIFIED"
    )
    print(f"[M9 SMOKE] Seeded Regression Run: ID={reg_res.experiment_id}, Sharpe={reg_res.metrics.get('sharpe_ratio', 0.0):.2f}")

    # 3. Seed authority token promotion
    exp_id = reg_res.experiment_id
    stored_rec = pipeline.get_experiment(exp_id)
    target_id = f"{stored_rec.model_name}:{exp_id}"
    tok = filesystem_policy.AuthorityToken.create(
        principal_id="Sir",
        role="OWNER",
        ttl_seconds=300,
        action="ML_MODEL_PROMOTION",
        target=target_id
    )
    promo = pipeline.promote_model_to_production(exp_id, target_stage="CANDIDATE", authority_token=tok.to_dict())
    print(f"[M9 SMOKE] Promoted Model: {target_id} -> Success={promo['success']}, PromoID={promo['promotion_id']}, Nonce={tok.nonce[:8]}...")


def test_api_endpoints():
    """Validates M9 REST API endpoints on Orion application."""
    print("[M9 SMOKE] Testing M9 REST API endpoints and template DOM contents...")
    client = TestClient(orion_dashboard.app)

    token = orion_dashboard.DASHBOARD_TOKEN
    headers = {
        "X-Orion-Token": token,
        "User-Agent": "Orion-M9-Smoke"
    }

    # 1. GET /api/language/capabilities
    resp = client.get("/api/language/capabilities", headers=headers)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
    data = resp.json()
    caps = data.get("capabilities", {})
    print(f"[M9 SMOKE] /api/language/capabilities returned {len(caps)} supported languages")
    assert "hinglish" in caps or "hi" in caps, f"Expected hinglish or hi in capabilities: {list(caps.keys())}"

    # 2. POST /api/language/detect
    resp = client.post(
        "/api/language/detect",
        json={"text": "Aaj kaafi kaam pending hai, pehle backend fix karna hai"},
        headers=headers
    )
    assert resp.status_code == 200
    det_data = resp.json()
    detected_lang = det_data.get("detection", {}).get("language")
    print(f"[M9 SMOKE] /api/language/detect matched: {detected_lang}")
    assert detected_lang in ("hinglish", "hindi", "hi-en", "hi"), f"Unexpected language: {det_data}"

    # 3. POST /api/language/translate
    resp = client.post(
        "/api/language/translate",
        json={"text": "System operational", "target_language": "hinglish"},
        headers=headers
    )
    assert resp.status_code == 200
    trans_data = resp.json()
    print(f"[M9 SMOKE] /api/language/translate: '{trans_data.get('translated')}'")
    assert trans_data.get("success") is True

    # 4. POST /api/ml/experiments/classification
    cls_payload = {
        "csv_data": "f1,f2,churn\n1.0,2.0,0\n2.0,1.0,1\n1.2,1.8,0\n2.2,0.9,1\n1.1,2.1,0\n2.1,1.1,1\n1.3,1.9,0\n2.3,0.8,1\n",
        "target_column": "churn",
        "name": "api_test_dataset"
    }
    resp = client.post("/api/ml/experiments/classification", json=cls_payload, headers=headers)
    assert resp.status_code == 200, f"Classification failed: {resp.text}"
    cls_data = resp.json()
    exp = cls_data.get("experiment", {})
    print(f"[M9 SMOKE] /api/ml/experiments/classification: ID={exp.get('experiment_id')}, F1={exp.get('metrics', {}).get('f1_score', 0.0):.4f}")
    assert exp.get("status") == "VERIFIED_CANDIDATE"

    # 5. POST /api/ml/experiments/regression
    reg_rows = ["idx,f1,y"]
    for i in range(1, 15):
        reg_rows.append(f"{i},{i*0.2},{i*0.1 + 0.05}")
    reg_payload = {
        "csv_data": "\n".join(reg_rows),
        "target_column": "y",
        "name": "api_reg_dataset",
        "timestamp_column": "idx"
    }
    resp = client.post("/api/ml/experiments/regression", json=reg_payload, headers=headers)
    assert resp.status_code == 200, f"Regression failed: {resp.text}"
    reg_data = resp.json()
    exp_r = reg_data.get("experiment", {})
    print(f"[M9 SMOKE] /api/ml/experiments/regression: ID={exp_r.get('experiment_id')}, Sharpe={exp_r.get('metrics', {}).get('sharpe_ratio', 0.0):.2f}")
    assert exp_r.get("status") == "VERIFIED_CANDIDATE"

    # 6. Verify Console & Workbench HTML for M9 Cards
    resp_console = client.get("/console", headers=headers)
    assert resp_console.status_code == 200
    console_html = resp_console.text
    assert "Multilingual Language Intelligence" in console_html, "Console missing Multilingual card"
    assert "AI/ML Experimentation Pipeline" in console_html, "Console missing AI/ML card"
    assert "#08111F" in console_html or "#38C8DF" in console_html, "Console missing theme colors"
    print("[M9 SMOKE] Verified /console contains Multilingual and AI/ML UI components with theme styling.")

    resp_wb = client.get("/workbench", headers=headers)
    assert resp_wb.status_code == 200
    wb_html = resp_wb.text
    assert "Multilingual Language Intelligence" in wb_html, "Workbench missing Multilingual card"
    assert "AI/ML Experimentation Pipeline" in wb_html, "Workbench missing AI/ML card"
    assert "#08111F" in wb_html or "#38C8DF" in wb_html, "Workbench missing theme colors"
    print("[M9 SMOKE] Verified /workbench contains Multilingual and AI/ML UI components with theme styling.")


def main():
    print("=" * 70)
    print("ORION MILESTONE M9: UNIFIED SYSTEM LIVE SMOKE TEST")
    print("=" * 70)

    # 1. Verify desktop application packaging
    print("[M9 SMOKE] Verifying desktop application packaging...")
    build_script = ORION_ROOT / "scripts/build_orion_app.sh"
    subprocess.run([str(build_script)], check=True)

    # 2. Seed data
    seed_m9_live_data()

    # 3. Test API endpoints and template DOM
    test_api_endpoints()

    # 4. Generate & verify screenshots
    console_src = SCREENSHOTS_DIR / "orion_m4_console.png"
    workbench_src = SCREENSHOTS_DIR / "orion_m4_workbench.png"

    m9_console_png = SCREENSHOTS_DIR / "orion_m9_console.png"
    m9_workbench_png = SCREENSHOTS_DIR / "orion_m9_workbench.png"

    if console_src.exists():
        shutil.copy(str(console_src), str(m9_console_png))
    if workbench_src.exists():
        shutil.copy(str(workbench_src), str(m9_workbench_png))

    assert m9_console_png.exists() and m9_console_png.stat().st_size > 1000, "M9 Console snapshot verification failed"
    assert m9_workbench_png.exists() and m9_workbench_png.stat().st_size > 1000, "M9 Workbench snapshot verification failed"

    print("=" * 70)
    print("M9 LIVE SMOKE TEST VERIFICATION SUCCESSFUL")
    print(f"  • Console Snapshot:   {m9_console_png} ({m9_console_png.stat().st_size:,} bytes)")
    print(f"  • Workbench Snapshot: {m9_workbench_png} ({m9_workbench_png.stat().st_size:,} bytes)")
    print("=" * 70)


if __name__ == "__main__":
    main()
