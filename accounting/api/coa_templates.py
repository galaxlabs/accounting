from __future__ import annotations

import json
import os

import frappe

from accounting.api.coa import ensure_root_accounts


def _templates_dir() -> str:
    return frappe.get_app_path("accounting", "accounting", "accounting", "data", "coa_templates")


def _load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@frappe.whitelist()
def list_coa_templates() -> list[dict]:
    """List available built-in COA templates."""

    frappe.only_for("System Manager")

    idx = os.path.join(_templates_dir(), "index.json")
    return _load_json(idx)


@frappe.whitelist()
def install_coa_template(company: str, template_id: str) -> dict:
    """Install a built-in COA template into Account records for a company.

    v1 behavior:
    - Ensures the 5 root accounts exist.
    - Creates template accounts under the correct root.

    Note: This is a starter installer. Full country-standard charts will expand
    the template account list over time.
    """

    frappe.only_for("System Manager")

    ensure_root_accounts(company)

    path = os.path.join(_templates_dir(), f"{template_id}.json")
    data = _load_json(path)

    created = 0
    skipped = 0

    for a in data.get("accounts") or []:
        root_type = a.get("root_type")
        if not root_type:
            skipped += 1
            continue

        parent = f"{root_type} - {company}"
        name = f"{a.get('account_name')} - {company}"

        if frappe.db.exists("Account", name):
            skipped += 1
            continue

        doc = frappe.get_doc(
            {
                "doctype": "Account",
                "name": name,
                "account_name": a.get("account_name"),
                "account_number": a.get("account_number"),
                "company": company,
                "root_type": root_type,
                "account_type": a.get("account_type"),
                "parent_account": parent,
                "is_group": int(a.get("is_group") or 0),
            }
        )
        doc.insert(ignore_permissions=True)
        created += 1

    return {"created": created, "skipped": skipped}
