import frappe
from frappe import _


@frappe.whitelist(allow_guest=True)
def get_account_tree():
    roots = frappe.db.sql("""
        SELECT name, account_name, root_type, is_group
        FROM `tabAccount`
        WHERE parent_account IS NULL OR parent_account = ''
        ORDER BY lft ASC
    """, as_dict=1)

    def build_children(parent):
        children = frappe.db.sql("""
            SELECT name, account_name, root_type, is_group
            FROM `tabAccount`
            WHERE parent_account = %s
            ORDER BY lft ASC
        """, parent, as_dict=1)
        for c in children:
            c["children"] = build_children(c.name)
        return children

    for r in roots:
        r["children"] = build_children(r.name)
    return roots


@frappe.whitelist(allow_guest=True)
def get_account(name):
    row = frappe.db.sql("""
        SELECT name, account_name, account_number, root_type, account_type,
               is_group, parent_account, balance, account_currency, freeze_account,
               report_type, balance_must_be, lft, rgt
        FROM `tabAccount`
        WHERE name = %s
    """, name, as_dict=1)
    return row[0] if row else {}


@frappe.whitelist(allow_guest=True)
def create_account(**kwargs):
    doc = frappe.new_doc("Account")
    for key, val in kwargs.items():
        if key != "cmd":
            setattr(doc, key, val)
    doc.flags.ignore_permissions = True
    doc.insert()
    return doc


@frappe.whitelist(allow_guest=True)
def trial_balance(from_date=None, to_date=None):
    if not from_date:
        from_date = "2000-01-01"
    if not to_date:
        to_date = frappe.utils.nowdate()

    accounts = frappe.db.sql("""
        SELECT name, account_name, root_type, is_group
        FROM `tabAccount`
        ORDER BY lft ASC
    """, as_dict=1)

    result = []
    for ac in accounts:
        if ac.is_group:
            continue
        entries = frappe.db.sql(
            """
            SELECT SUM(jad.debit) as total_debit,
                   SUM(jad.credit) as total_credit
            FROM `tabJournal Entry Account` jad
            JOIN `tabJournal Entry` je ON je.name = jad.parent
            WHERE jad.account = %s
              AND je.docstatus = 1
              AND je.posting_date BETWEEN %s AND %s
        """,
            (ac.name, from_date, to_date),
            as_dict=1,
        )
        row = entries[0]
        balance = round((row.total_debit or 0) - (row.total_credit or 0), 2)
        if ac.root_type in ("Liability", "Income", "Equity"):
            balance = -balance
        result.append(
            {
                "account": ac.name,
                "account_name": ac.account_name,
                "root_type": ac.root_type,
                "debit": round(row.total_debit or 0, 2),
                "credit": round(row.total_credit or 0, 2),
                "balance": balance,
            }
        )
    return result


@frappe.whitelist(allow_guest=True)
def balance_sheet(from_date=None, to_date=None):
    tb = trial_balance(from_date, to_date)
    assets = [r for r in tb if r["root_type"] == "Asset"]
    liabilities = [r for r in tb if r["root_type"] == "Liability"]
    equity = [r for r in tb if r["root_type"] == "Equity"]
    return {
        "assets": {
            "accounts": assets,
            "total": round(sum(a["balance"] for a in assets), 2),
        },
        "liabilities": {
            "accounts": liabilities,
            "total": round(sum(l["balance"] for l in liabilities), 2),
        },
        "equity": {
            "accounts": equity,
            "total": round(sum(e["balance"] for e in equity), 2),
        },
    }


@frappe.whitelist(allow_guest=True)
def profit_loss(from_date=None, to_date=None):
    tb = trial_balance(from_date, to_date)
    income = [r for r in tb if r["root_type"] == "Income"]
    expenses = [r for r in tb if r["root_type"] == "Expense"]
    total_income = round(sum(i["balance"] for i in income), 2)
    total_expenses = round(sum(e["balance"] for e in expenses), 2)
    return {
        "income": {"accounts": income, "total": total_income},
        "expenses": {"accounts": expenses, "total": total_expenses},
        "net_profit": round(total_income - total_expenses, 2),
    }
