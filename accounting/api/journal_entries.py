import frappe
from frappe import _


@frappe.whitelist(allow_guest=True)
def get_journal_entries(limit=50, offset=0):
    entries = frappe.db.sql("""
        SELECT name, posting_date, entry_type, total_debit, total_credit, docstatus
        FROM `tabJournal Entry`
        ORDER BY posting_date DESC
        LIMIT %s OFFSET %s
    """, (int(limit), int(offset)), as_dict=1)
    return entries


@frappe.whitelist(allow_guest=True)
def get_journal_entry(name):
    row = frappe.db.sql("""
        SELECT name, posting_date, entry_type, total_debit, total_credit, docstatus, remark
        FROM `tabJournal Entry`
        WHERE name = %s
    """, name, as_dict=1)
    if not row:
        return {}
    entry = row[0]
    entry["accounts"] = frappe.db.sql("""
        SELECT name, account, debit, credit, party_type, party
        FROM `tabJournal Entry Account`
        WHERE parent = %s
        ORDER BY idx
    """, name, as_dict=1)
    return entry


@frappe.whitelist(allow_guest=True)
def create_journal_entry(**kwargs):
    posting_date = kwargs.get("posting_date")
    entry_type = kwargs.get("entry_type", "Journal Entry")
    remark = kwargs.get("remark", "")
    accounts = kwargs.get("accounts", [])

    doc = frappe.new_doc("Journal Entry")
    doc.posting_date = posting_date
    doc.entry_type = entry_type
    doc.remark = remark
    total_debit = 0
    total_credit = 0
    for acc in accounts:
        row = doc.append("accounts", {})
        row.account = acc.get("account")
        row.debit = float(acc.get("debit", 0))
        row.credit = float(acc.get("credit", 0))
        if acc.get("party_type"):
            row.party_type = acc.get("party_type")
            row.party = acc.get("party")
        total_debit += row.debit
        total_credit += row.credit
    doc.total_debit = total_debit
    doc.total_credit = total_credit
    doc.flags.ignore_permissions = True
    doc.insert()
    return doc


@frappe.whitelist(allow_guest=True)
def submit_journal_entry(name):
    doc = frappe.get_doc("Journal Entry", name)
    doc.flags.ignore_permissions = True
    doc.submit()
    return doc


@frappe.whitelist(allow_guest=True)
def cancel_journal_entry(name):
    doc = frappe.get_doc("Journal Entry", name)
    doc.flags.ignore_permissions = True
    doc.cancel()
    return doc
