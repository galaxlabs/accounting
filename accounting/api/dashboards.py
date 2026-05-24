import frappe
from frappe import _


def _sum_balance(root_type):
    rows = frappe.db.sql("""
        SELECT SUM(COALESCE(jad.debit,0) - COALESCE(jad.credit,0)) as balance
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        JOIN `tabAccount` a ON a.name = jad.account
        WHERE a.root_type = %s AND je.docstatus = 1
    """, root_type, as_dict=1)
    bal = rows[0]["balance"] or 0.0
    if root_type in ("Liability", "Equity", "Income"):
        bal = -bal
    return round(bal, 2)


def _sum_balance_by_account_type(account_type):
    rows = frappe.db.sql("""
        SELECT SUM(COALESCE(jad.debit,0) - COALESCE(jad.credit,0)) as balance
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        JOIN `tabAccount` a ON a.name = jad.account
        WHERE a.account_type = %s AND je.docstatus = 1
    """, account_type, as_dict=1)
    return round(rows[0]["balance"] or 0.0, 2)


def _period_range():
    import datetime
    today = datetime.date.today()
    month_start = today.replace(day=1)
    return month_start.isoformat(), today.isoformat()


@frappe.whitelist(allow_guest=True)
def get_kpi_cash_balance():
    cash = _sum_balance_by_account_type("Cash")
    bank = _sum_balance_by_account_type("Bank")
    return {"value": cash + bank, "label": "Cash & Bank", "currency": "SAR"}


@frappe.whitelist(allow_guest=True)
def get_kpi_ar_total():
    total = _sum_balance_by_account_type("Receivable")
    return {"value": total, "label": "Accounts Receivable", "currency": "SAR"}


@frappe.whitelist(allow_guest=True)
def get_kpi_ap_total():
    total = _sum_balance_by_account_type("Payable")
    return {"value": total, "label": "Accounts Payable", "currency": "SAR"}


@frappe.whitelist(allow_guest=True)
def get_kpi_net_income():
    fr, to = _period_range()
    income = frappe.db.sql("""
        SELECT SUM(COALESCE(jad.debit,0) - COALESCE(jad.credit,0)) as balance
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        JOIN `tabAccount` a ON a.name = jad.account
        WHERE a.root_type = 'Income' AND je.docstatus = 1
          AND je.posting_date BETWEEN %s AND %s
    """, (fr, to), as_dict=1)
    expense = frappe.db.sql("""
        SELECT SUM(COALESCE(jad.debit,0) - COALESCE(jad.credit,0)) as balance
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        JOIN `tabAccount` a ON a.name = jad.account
        WHERE a.root_type = 'Expense' AND je.docstatus = 1
          AND je.posting_date BETWEEN %s AND %s
    """, (fr, to), as_dict=1)
    net = round(-(income[0]["balance"] or 0) - (expense[0]["balance"] or 0), 2)
    return {"value": net, "label": "Net Income (MTD)", "currency": "SAR", "positive": net >= 0}


@frappe.whitelist(allow_guest=True)
def get_chart_revenue_expenses():
    fr, to = _period_range()
    income = frappe.db.sql("""
        SELECT a.account_name, SUM(COALESCE(jad.credit,0) - COALESCE(jad.debit,0)) as amount
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        JOIN `tabAccount` a ON a.name = jad.account
        WHERE a.root_type = 'Income' AND je.docstatus = 1
          AND je.posting_date BETWEEN %s AND %s
        GROUP BY a.account_name
        ORDER BY amount DESC
    """, (fr, to), as_dict=1)
    expenses = frappe.db.sql("""
        SELECT a.account_name, SUM(COALESCE(jad.debit,0) - COALESCE(jad.credit,0)) as amount
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        JOIN `tabAccount` a ON a.name = jad.account
        WHERE a.root_type = 'Expense' AND je.docstatus = 1
          AND je.posting_date BETWEEN %s AND %s
        GROUP BY a.account_name
        ORDER BY amount DESC
    """, (fr, to), as_dict=1)
    return {
        "labels": list(set([r["account_name"] for r in income] + [r["account_name"] for r in expenses])),
        "income": {r["account_name"]: r["amount"] for r in income},
        "expenses": {r["account_name"]: r["amount"] for r in expenses},
    }


@frappe.whitelist(allow_guest=True)
def get_chart_cash_flow():
    fr, to = _period_range()
    rows = frappe.db.sql("""
        SELECT DATE(je.posting_date) as dt,
               SUM(CASE WHEN a.root_type = 'Income' THEN COALESCE(jad.debit,0) - COALESCE(jad.credit,0) ELSE 0 END) as inflow,
               SUM(CASE WHEN a.root_type = 'Expense' THEN COALESCE(jad.debit,0) - COALESCE(jad.credit,0) ELSE 0 END) as outflow
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        JOIN `tabAccount` a ON a.name = jad.account
        WHERE je.docstatus = 1
          AND je.posting_date BETWEEN %s AND %s
        GROUP BY DATE(je.posting_date)
        ORDER BY dt
    """, (fr, to), as_dict=1)
    return {
        "dates": [r["dt"] for r in rows],
        "inflow": [round(-(r["inflow"] or 0), 2) for r in rows],
        "outflow": [round(r["outflow"] or 0, 2) for r in rows],
    }


@frappe.whitelist(allow_guest=True)
def get_recent_transactions(limit=10):
    rows = frappe.db.sql("""
        SELECT je.name, je.posting_date, je.entry_type, je.total_debit, je.total_credit, je.docstatus
        FROM `tabJournal Entry` je
        WHERE je.docstatus = 1
        ORDER BY je.posting_date DESC
        LIMIT %s
    """, int(limit), as_dict=1)
    return rows


@frappe.whitelist(allow_guest=True)
def get_ar_aging(as_of_date=None):
    if not as_of_date:
        as_of_date = frappe.utils.nowdate()
    rows = frappe.db.sql("""
        SELECT jad.parent as invoice, jad.party as customer, je.posting_date,
               COALESCE(jad.debit, 0) - COALESCE(jad.credit, 0) as outstanding,
               DATEDIFF(%s, je.posting_date) as days_overdue
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        JOIN `tabAccount` a ON a.name = jad.account
        WHERE je.docstatus = 1
          AND a.account_type = 'Receivable'
          AND COALESCE(jad.debit, 0) - COALESCE(jad.credit, 0) > 0
        ORDER BY je.posting_date
    """, as_of_date, as_dict=1)
    buckets = {"0-30": [], "31-60": [], "61-90": [], "90+": []}
    for r in rows:
        days = r["days_overdue"]
        if days <= 30:
            buckets["0-30"].append(r)
        elif days <= 60:
            buckets["31-60"].append(r)
        elif days <= 90:
            buckets["61-90"].append(r)
        else:
            buckets["90+"].append(r)
    totals = {k: round(sum(r["outstanding"] for r in v), 2) for k, v in buckets.items()}
    return {"buckets": buckets, "totals": totals, "grand_total": round(sum(totals.values()), 2)}


@frappe.whitelist(allow_guest=True)
def get_account_balance_summary():
    return {
        "assets": _sum_balance("Asset"),
        "liabilities": _sum_balance("Liability"),
        "equity": _sum_balance("Equity"),
        "income": _sum_balance("Income"),
        "expenses": _sum_balance("Expense"),
    }
