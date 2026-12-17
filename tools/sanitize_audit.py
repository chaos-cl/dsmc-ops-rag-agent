#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Strict Desensitization Audit Tool for dsmc-v381-agent-kit.
Verifies zero internal IPs, hostnames, sensitive usernames, local paths,
RSA private keys, or ciphertext/password literals exist in the portable kit.
"""

import os
import re
import sys

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Allowed non-host IPv4-like strings (loopback & known version numbers)
ALLOW_IP_LITERALS = {
    "127.0.0.1",
    "0.0.0.0",
    "25.8.28.1",
    "23.8.16.40",
    "3.7.2.3",
    "3.7.2.4",
    "1.0.0.1",
}

FORBIDDEN_PATTERNS = [
    ("RSA_PRIVATE_KEY", re.compile(r"MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcw|BEGIN\s+RSA\s+PRIVATE\s+KEY")),
    ("CIPHERTEXT_ENC", re.compile(r"ENC\([A-Za-z0-9+/=]{16,}\)")),
    ("SENSITIVE_USER_OR_HOST", re.compile(r"(?i)\b(dsmcweihu2|tardis|xuhuiyun|xuebo1|staap-hcpod11-core-b1k--\d+|p520|dsmc_hn)\b")),
    ("PROVINCE_TENANT_NAME", re.compile(r"河南移动")),
    ("LOCAL_MAC_PATH", re.compile(r"/Users/[A-Za-z0-9_]+")),
    ("NON_LOOPBACK_IP", re.compile(r"\b(?:10|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b")),
    (
        "PRIVATE_OPS_SCRIPT",
        re.compile(
            r"(?i)\b(?:dsmc_daily_ops|auto_dispose_risk_loop|normalize_ops_history|enrich_ops_session_context|"
            r"dsmc_health_diag|dsmc_prod_full_diagnose|diag_ops_history_prod|"
            r"export_general_table_catalog_g34|export_sensitive_upload_log|"
            r"inspect_dasb_task_assets|diag_dasb_prod|setup_dasb_tasks_and_schedule|backfill_dasb_6m_history|"
            r"diag_dscg_prod|diag_dscg_ai_prod|diag_dscg_hang_prod|diag_dscg_check_and_rescan|"
            r"make_dscg_batch_plan|batch_create_dscg_tasks|auto_check_dscg_via_api|"
            r"run_dscg_sequential_catchup|guard_dscg_catchup|backfill_dscg_history_check_flag|fix_dscg_ck_schema_drift|"
            r"dsmc_env_loader|dsf_password_tool|fix_taglist_indexes)(?:\.py)?\b"
        ),
    ),
    (
        "PRIVATE_OPS_DIR_OR_ARTIFACT",
        re.compile(r"(?:dsmc-daily-ops|dasb-ops|dscg-ops|sdd-4a-ops|ops-history-ops|scripts/archive|sdd_synth|组巡|迎检)"),
    ),
]

IP_SCAN_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def is_valid_ipv4(s):
    parts = s.split(".")
    return all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def main():
    findings = []
    scanned_files = 0
    for root, dirs, files in os.walk(KIT_ROOT):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for fname in sorted(files):
            fpath = os.path.join(root, fname)
            rel = os.path.relpath(fpath, KIT_ROOT)
            if rel == os.path.join("tools", "sanitize_audit.py"):
                continue
            scanned_files += 1
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                for lineno, line in enumerate(f, 1):
                    for label, pat in FORBIDDEN_PATTERNS:
                        m = pat.search(line)
                        if m:
                            findings.append((rel, lineno, label, m.group(0)))
                    for m in IP_SCAN_RE.finditer(line):
                        cand = m.group(0)
                        if not is_valid_ipv4(cand):
                            continue
                        if cand in ALLOW_IP_LITERALS:
                            continue
                        # Allow version strings like 3.8.1.260930 or 1.2.0.6
                        if any(int(p) > 255 for p in cand.split(".")):
                            continue
                        if cand.startswith(("1.0.", "1.1.", "1.2.", "3.7.", "3.8.", "8.0.", "7.4.")):
                            continue
                        findings.append((rel, lineno, "UNREVIEWED_IP", cand))

    if findings:
        print("FAILED: %d desensitization issues found across %d files:" % (len(findings), scanned_files))
        for rel, ln, label, val in findings[:50]:
            print("  %s:%d [%s] %s" % (rel, ln, label, val))
        return 1

    print("PASSED: 0 sensitive leaks across %d files in %s" % (scanned_files, KIT_ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
