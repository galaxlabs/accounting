from __future__ import annotations

import frappe


@frappe.whitelist()
def regenerate_fiscal_periods(fiscal_year: str, *, overwrite: int = 0) -> dict:
    """Recreate monthly Fiscal Period rows for a given Fiscal Year."""

    frappe.only_for("System Manager")

    fy = frappe.get_doc("Fiscal Year", fiscal_year)
    fy.create_periods(overwrite=bool(overwrite))
    return {"ok": True}
