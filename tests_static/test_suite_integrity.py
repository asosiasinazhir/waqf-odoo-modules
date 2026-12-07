import os
import subprocess
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _detect_branch_odoo_version():
    for mod in ("waqf_core",):
        mpath = os.path.join(ROOT_DIR, mod, "__manifest__.py")
        with open(mpath, encoding="utf-8") as f:
            for line in f:
                if '"version"' in line:
                    ver = line.split('"')[3]
                    return ".".join(ver.split(".")[:2])
    return "19.0"


def test_repo_static_validation():
    odoo_version = _detect_branch_odoo_version()
    res = subprocess.run(
        [sys.executable, os.path.join(ROOT_DIR, "scripts", "validate_repo.py"), "--odoo-version", odoo_version],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"{res.stdout}\n{res.stderr}"


def test_subledger_hash_determinism_and_uniqueness():
    sys.path.insert(0, os.path.join(ROOT_DIR, "waqf_investment", "models"))
    # Pure function import via exec to avoid needing odoo package installed in pytest environment
    ns = {}
    with open(os.path.join(ROOT_DIR, "waqf_investment", "models", "waqf_cash_receipt.py"), encoding="utf-8") as f:
        code = f.read().split("class WaqfCashReceipt")[0]
    code_clean = "\n".join(line for line in code.splitlines() if not line.startswith("from odoo"))
    exec(code_clean, ns)
    fn = ns["compute_waqf_subledger_hash"]
    h1 = fn("SWU/2026/00001", "2026-09-25", 10, 1000000.0, "perpetual", "BATCH-1")
    h2 = fn("SWU/2026/00001", "2026-09-25", 10, 1000000.0, "perpetual", "BATCH-1")
    h3 = fn("SWU/2026/00001", "2026-09-25", 10, 1000001.0, "perpetual", "BATCH-1")
    assert len(h1) == 64
    assert h1 == h2
    assert h1 != h3


def test_wakif_name_masking_protects_pii():
    ns = {}
    with open(os.path.join(ROOT_DIR, "waqf_bwi_compliance", "models", "waqf_pledge.py"), encoding="utf-8") as f:
        code = f.read().split("class WaqfPledge")[0]
    code_clean = "\n".join(line for line in code.splitlines() if not line.startswith("from odoo"))
    exec(code_clean, ns)
    mask = ns["mask_wakif_name"]
    hash_fn = ns["compute_pledge_verification_hash"]

    assert mask("H. Ahmad Ridlo") == "H. A**** R****"
    assert mask("Budi Santoso") == "B*** S******"
    assert mask("") == "-"

    digest = hash_fn("AIW/2026/0001", "DOC-1", "2026-09-25", 5000000.0, "perpetual", "WQF-ABCDEF123456")
    assert len(digest) == 64
