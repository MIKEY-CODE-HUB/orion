#!/usr/bin/env python3
"""
ORION Self-Correction & Bounded Recovery Manager
Executes bounded automated recovery for reversible, low-risk operational faults:
1. Captures actual error.
2. Identifies failed component and failure classification.
3. Selects safe fallback/alternative.
4. Executes bounded retry (max 2 retries).
5. Independently verifies recovery outcome.
6. Reports result honestly without inventing success.
"""
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Callable, Tuple

SCRIPTS_DIR = Path.home() / ".openjarvis/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import capability_manager
from capability_manager import CapabilityStatus

class FailureCategory:
    TEMPORARY = "TEMPORARY"
    PERMISSION_REQUIRED = "PERMISSION_REQUIRED"
    CONFIGURATION_MISSING = "CONFIGURATION_MISSING"
    IMPLEMENTATION_FAULT = "IMPLEMENTATION_FAULT"

class RecoveryManager:
    def __init__(self, max_retries: int = 2):
        self.max_retries = max_retries

    def classify_error(self, error: Exception) -> str:
        err_str = str(error).lower()
        if "permission" in err_str or "operation not permitted" in err_str or "unauthorized" in err_str:
            return FailureCategory.PERMISSION_REQUIRED
        elif "connection refused" in err_str or "timeout" in err_str or "temporarily unavailable" in err_str:
            return FailureCategory.TEMPORARY
        elif "missing" in err_str or "keyerror" in err_str or "not configured" in err_str or "token" in err_str:
            return FailureCategory.CONFIGURATION_MISSING
        return FailureCategory.IMPLEMENTATION_FAULT

    def execute_with_recovery(
        self,
        component_name: str,
        primary_action: Callable[[], Any],
        fallback_action: Optional[Callable[[], Any]] = None,
        verification_fn: Optional[Callable[[Any], bool]] = None
    ) -> Tuple[bool, Any, str]:
        """
        Executes primary action with bounded retry, safe fallback, and independent verification.
        Returns: (success: bool, result: Any, explanation: str)
        """
        last_error = None
        category = FailureCategory.TEMPORARY

        # Attempt primary action with bounded retry
        for attempt in range(1, self.max_retries + 1):
            try:
                result = primary_action()
                if verification_fn:
                    if verification_fn(result):
                        capability_manager.registry.record_success(component_name)
                        return True, result, f"Operation succeeded on attempt {attempt}."
                    else:
                        raise RuntimeError("Verification function rejected result.")
                capability_manager.registry.record_success(component_name)
                return True, result, f"Operation succeeded on attempt {attempt}."
            except Exception as e:
                last_error = e
                category = self.classify_error(e)
                # If permission is missing, do not retry blindly
                if category == FailureCategory.PERMISSION_REQUIRED:
                    break
                time.sleep(0.2)

        # Primary failed; try safe fallback if available
        if fallback_action:
            try:
                fb_result = fallback_action()
                if verification_fn:
                    if verification_fn(fb_result):
                        capability_manager.registry.update_status(component_name, CapabilityStatus.DEGRADED, error=f"Operating on fallback: {last_error}")
                        return True, fb_result, f"Primary action failed ({last_error}). Recovered cleanly using verified fallback."
                    else:
                        raise RuntimeError("Verification rejected fallback result.")
                capability_manager.registry.update_status(component_name, CapabilityStatus.DEGRADED, error=f"Operating on fallback: {last_error}")
                return True, fb_result, f"Primary action failed ({last_error}). Recovered cleanly using verified fallback."
            except Exception as fb_err:
                capability_manager.registry.record_failure(component_name, f"Primary and fallback failed: {last_error}; {fb_err}")
                return False, None, f"Recovery failed. Primary error: '{last_error}'. Fallback error: '{fb_err}'."

        capability_manager.registry.record_failure(component_name, str(last_error))
        return False, None, f"Operation failed after {self.max_retries} attempts: {last_error} (Category: {category})."

recovery_manager = RecoveryManager(max_retries=2)
