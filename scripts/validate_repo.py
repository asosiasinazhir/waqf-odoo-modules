#!/usr/bin/env python3
"""Static validator for waqf-odoo-modules across Odoo 18.0, 19.0, and 20.0."""

import argparse
import ast
import csv
import glob
import os
import py_compile
import re
import sys
import xml.etree.ElementTree as ET

MODULES = [
    "waqf_core",
    "l10n_id_waqf_psak112",
    "waqf_distribution",
    "waqf_asset_management",
    "waqf_investment",
    "waqf_bwi_compliance",
]

CORE_ALLOWED_XMLID_PREFIXES = {
    "base.",
    "mail.",
    "account.",
    "portal.",
    "web.",
}


def check_manifests(root_dir, odoo_version, errors):
    graph = {}
    for mod in MODULES:
        mpath = os.path.join(root_dir, mod, "__manifest__.py")
        if not os.path.exists(mpath):
            errors.append(f"Missing manifest: {mpath}")
            continue
        with open(mpath, encoding="utf-8") as f:
            manifest = ast.literal_eval(f.read())

        if not manifest.get("name"):
            errors.append(f"{mod}: missing 'name' in manifest")
        if manifest.get("license") != "LGPL-3":
            errors.append(f"{mod}: license must be LGPL-3, got {manifest.get('license')}")
        if manifest.get("installable") is not True:
            errors.append(f"{mod}: installable must be True")
        version = manifest.get("version", "")
        if not version.startswith(f"{odoo_version}."):
            errors.append(f"{mod}: version '{version}' must start with '{odoo_version}.'")

        graph[mod] = [d for d in manifest.get("depends", []) if d in MODULES]

        for rel in manifest.get("data", []):
            full = os.path.join(root_dir, mod, rel)
            if not os.path.exists(full):
                errors.append(f"{mod}: missing data file '{rel}'")

        images = manifest.get("images", [])
        if "static/description/icon.png" not in images:
            errors.append(f"{mod}: missing 'static/description/icon.png' in manifest images")
        for rel in images:
            full = os.path.join(root_dir, mod, rel)
            if not os.path.exists(full):
                errors.append(f"{mod}: missing image file '{rel}'")
            elif full.endswith(".png"):
                with open(full, "rb") as imgf:
                    sig = imgf.read(8)
                    if sig != b"\x89PNG\r\n\x1a\n":
                        errors.append(f"{mod}: invalid PNG signature in '{rel}'")

    # Cycle detection in module dependency DAG
    visiting = set()
    visited = set()

    def dfs(node):
        if node in visiting:
            errors.append(f"Circular dependency detected involving '{node}'")
            return
        if node in visited:
            return
        visiting.add(node)
        for dep in graph.get(node, []):
            dfs(dep)
        visiting.remove(node)
        visited.add(node)

    for m in graph:
        dfs(m)


def check_python_compile(root_dir, errors):
    for mod in MODULES:
        for py_file in sorted(glob.glob(os.path.join(root_dir, mod, "**", "*.py"), recursive=True)):
            try:
                py_compile.compile(py_file, doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"Python compile error in {py_file}: {exc}")

    # Check anti-patterns in Python files
    for mod in MODULES:
        for py_file in sorted(glob.glob(os.path.join(root_dir, mod, "models", "*.py"))):
            with open(py_file, encoding="utf-8") as f:
                src = f.read()
            if 'env["account.account"].search' in src and re.search(r'env\["account\.account"\]\.search\([^)]*\("company_id",', src):
                errors.append(f"{py_file}: account.account.search uses 'company_ids' in Odoo 18+, not 'company_id'")


def collect_defined_xmlids_and_models(root_dir):
    xmlids = set()
    models_defined = set()
    for mod in MODULES:
        for xml_file in sorted(glob.glob(os.path.join(root_dir, mod, "**", "*.xml"), recursive=True)):
            try:
                tree = ET.parse(xml_file)
            except ET.ParseError:
                continue
            root = tree.getroot()
            for elem in root.iter():
                if elem.tag in ("record", "menuitem", "template", "report", "act_window"):
                    rec_id = elem.attrib.get("id")
                    if rec_id:
                        full_id = rec_id if "." in rec_id else f"{mod}.{rec_id}"
                        xmlids.add(full_id)
        for py_file in sorted(glob.glob(os.path.join(root_dir, mod, "models", "*.py"))):
            with open(py_file, encoding="utf-8") as f:
                src = f.read()
            for m_name in re.finditer(r'_name\s*=\s*"([^"]+)"', src):
                model_slug = "model_" + m_name.group(1).replace(".", "_")
                models_defined.add((mod, model_slug))
                xmlids.add(f"{mod}.{model_slug}")
    return xmlids, models_defined


def check_xml_and_security(root_dir, odoo_version, xmlids, errors):
    account_codes_term_re = re.compile(
        r"^(?P<sign>[+-]?)"
        r"(?P<prefix>([A-Za-z\d.]*|tag\([\w.]+\))((?=\\)|(?<=[^CD])))"
        r"(\\\((?P<excluded_prefixes>([A-Za-z\d.]+,)*[A-Za-z\d.]*)\))?"
        r"(?P<balance_character>[DC]?)$"
    )

    for mod in MODULES:
        for xml_file in sorted(glob.glob(os.path.join(root_dir, mod, "**", "*.xml"), recursive=True)):
            rel_path = os.path.relpath(xml_file, root_dir)
            try:
                tree = ET.parse(xml_file)
            except ET.ParseError as exc:
                errors.append(f"XML parse error in {rel_path}: {exc}")
                continue
            root = tree.getroot()
            raw = open(xml_file, encoding="utf-8").read()

            # View & QWeb checks
            if "<tree" in raw:
                errors.append(f"{rel_path}: deprecated <tree> tag found; use <list>")
            if re.search(r'\battrs\s*=', raw):
                errors.append(f"{rel_path}: deprecated attrs= attribute found")
            if re.search(r'\bstates\s*=', raw):
                errors.append(f"{rel_path}: deprecated states= attribute found")
            if "oe_chatter" in raw:
                errors.append(f"{rel_path}: deprecated <div class='oe_chatter'> found; use <chatter/>")
            if "t-esc=" in raw:
                errors.append(f"{rel_path}: deprecated t-esc= found; use t-out=")

            # Search <group> checks
            for search_el in root.iter("search"):
                for grp in search_el.iter("group"):
                    if "expand" in grp.attrib or "string" in grp.attrib:
                        errors.append(f"{rel_path}: <search><group> must not have expand= or string= in Odoo 18/19")

            # Check account.account 330100 equity_unaffected
            if os.path.basename(xml_file) == "account_chart_template_data.xml":
                for rec in root.iter("record"):
                    if rec.attrib.get("id") == "account_3301_net_asset_unrestricted":
                        for fld in rec.findall("field"):
                            if fld.attrib.get("name") == "account_type" and fld.text == "equity_unaffected":
                                errors.append(f"{rel_path}: 330100 must use 'equity', not 'equity_unaffected'")

            # Check account.report expressions
            for rec in root.iter("record"):
                if rec.attrib.get("model") == "account.report.expression":
                    fields_map = {f.attrib.get("name"): (f.text or "") for f in rec.findall("field")}
                    if fields_map.get("engine") == "account_codes":
                        formula = fields_map.get("formula", "")
                        if "%" in formula:
                            errors.append(f"{rel_path}: invalid '%' in account_codes formula '{formula}'")
                        for token in re.split(r"(?=[+-])", formula.replace(" ", "")):
                            if token and not account_codes_term_re.match(token):
                                errors.append(f"{rel_path}: invalid account_codes token '{token}'")
                        sub = fields_map.get("subformula", "")
                        if sub:
                            errors.append(f"{rel_path}: account_codes expression should not set subformula '{sub}'")

            # Check security group schema by Odoo version
            if os.path.basename(xml_file) == "waqf_security.xml":
                has_privilege = any(r.attrib.get("model") == "res.groups.privilege" for r in root.iter("record"))
                for rec in root.iter("record"):
                    if rec.attrib.get("model") == "res.groups":
                        fnames = {f.attrib.get("name") for f in rec.findall("field")}
                        if odoo_version in ("19.0", "20.0"):
                            if "category_id" in fnames:
                                errors.append(f"{rel_path}: res.groups must not use category_id in Odoo {odoo_version}")
                            if "users" in fnames:
                                errors.append(f"{rel_path}: res.groups must use user_ids instead of users in Odoo {odoo_version}")
                            if "privilege_id" not in fnames:
                                errors.append(f"{rel_path}: res.groups should reference privilege_id in Odoo {odoo_version}")
                        else:
                            if "user_ids" in fnames:
                                errors.append(f"{rel_path}: res.groups must use users instead of user_ids in Odoo 18.0")
                            if "privilege_id" in fnames:
                                errors.append(f"{rel_path}: res.groups must use category_id instead of privilege_id in Odoo 18.0")
                if odoo_version in ("19.0", "20.0") and not has_privilege:
                    errors.append(f"{rel_path}: missing res.groups.privilege record for Odoo {odoo_version}")
                if odoo_version == "18.0" and has_privilege:
                    errors.append(f"{rel_path}: res.groups.privilege is not valid in Odoo 18.0")

            # Cross-check local XML references (menuitem action/parent, field ref)
            for elem in root.iter():
                for attr in ("ref", "parent", "action", "inherit_id"):
                    if attr == "action" and elem.tag == "form":
                        continue
                    val = elem.attrib.get(attr)
                    if not val:
                        continue
                    if attr == "inherit_id" and not val.startswith("waqf_") and not val.startswith("l10n_id_waqf_"):
                        continue
                    full_val = val if "." in val else f"{mod}.{val}"
                    prefix = full_val.split(".", 1)[0] + "."
                    if prefix in CORE_ALLOWED_XMLID_PREFIXES:
                        continue
                    if full_val not in xmlids:
                        errors.append(f"{rel_path}: unresolved XML ID reference {attr}='{val}'")

        # Check ir.model.access.csv
        csv_path = os.path.join(root_dir, mod, "security", "ir.model.access.csv")
        if os.path.exists(csv_path):
            with open(csv_path, encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    model_ref = row["model_id:id"]
                    group_ref = row["group_id:id"]
                    full_model = model_ref if "." in model_ref else f"{mod}.{model_ref}"
                    full_group = group_ref if "." in group_ref else f"{mod}.{group_ref}"
                    if not any(full_model.startswith(p) for p in CORE_ALLOWED_XMLID_PREFIXES) and full_model not in xmlids:
                        errors.append(f"{mod}/security/ir.model.access.csv: unresolved model '{model_ref}'")
                    if not any(full_group.startswith(p) for p in CORE_ALLOWED_XMLID_PREFIXES) and full_group not in xmlids:
                        errors.append(f"{mod}/security/ir.model.access.csv: unresolved group '{group_ref}'")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--odoo-version", default="19.0", choices=["18.0", "19.0", "20.0"])
    args = parser.parse_args()

    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    errors = []
    check_manifests(root_dir, args.odoo_version, errors)
    check_python_compile(root_dir, errors)
    xmlids, _ = collect_defined_xmlids_and_models(root_dir)
    check_xml_and_security(root_dir, args.odoo_version, xmlids, errors)

    if errors:
        print(f"VALIDATION FAILED ({len(errors)} issues):")
        for err in errors:
            print("  -", err)
        sys.exit(1)

    print(f"ALL CHECKS PASSED for Odoo {args.odoo_version} across {len(MODULES)} modules.")


if __name__ == "__main__":
    main()
