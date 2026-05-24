import frappe
from frappe import _

TABLE_NAME = "tabFiscal Year"

FISCAL_YEAR_COLS = """
CREATE TABLE IF NOT EXISTS `{table}` (
    `name` varchar(255) NOT NULL,
    `creation` datetime DEFAULT NULL,
    `modified` datetime DEFAULT NULL,
    `modified_by` varchar(255) DEFAULT NULL,
    `owner` varchar(255) DEFAULT NULL,
    `docstatus` int DEFAULT 0,
    `idx` int DEFAULT 0,
    `year` varchar(10) DEFAULT NULL,
    `year_start_date` date DEFAULT NULL,
    `year_end_date` date DEFAULT NULL,
    `is_short_year` int DEFAULT 0,
    `is_closed` int DEFAULT 0,
    PRIMARY KEY (`name`),
    KEY `year` (`year`),
    KEY `year_start_date` (`year_start_date`),
    KEY `year_end_date` (`year_end_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""".format(table=TABLE_NAME)


def _ensure_table():
    if not frappe.db.sql("SHOW TABLES LIKE %s", TABLE_NAME):
        frappe.db.sql_ddl(FISCAL_YEAR_COLS)


def _fiscal_year_doc(name):
    row = frappe.db.sql(
        "SELECT name, year, year_start_date, year_end_date, is_short_year, is_closed, creation, modified, owner, docstatus, idx FROM `{table}` WHERE name=%s".format(table=TABLE_NAME),
        name, as_dict=1
    )
    if not row:
        frappe.throw(_("Fiscal Year {0} not found").format(name))
    return row[0]


@frappe.whitelist(allow_guest=True)
def get_fiscal_years():
    _ensure_table()
    return frappe.db.sql(
        "SELECT name, year, year_start_date, year_end_date, COALESCE(is_short_year, 0) as is_short_year, COALESCE(is_closed, 0) as is_closed, creation, modified, owner FROM `{table}` ORDER BY year_start_date DESC".format(
            table=TABLE_NAME
        ), as_dict=1
    )


@frappe.whitelist(allow_guest=True)
def get_fiscal_year(name):
    _ensure_table()
    return _fiscal_year_doc(name)


@frappe.whitelist(allow_guest=True)
def create_fiscal_year(year, year_start_date, year_end_date, is_short_year=0):
    _ensure_table()
    existing = frappe.db.sql("SELECT name FROM `{table}` WHERE year=%s".format(table=TABLE_NAME), year)
    if existing:
        frappe.throw(_("Fiscal Year {0} already exists").format(year))
    doc = {
        "name": year,
        "year": year,
        "year_start_date": year_start_date,
        "year_end_date": year_end_date,
        "is_short_year": int(is_short_year),
        "is_closed": 0,
        "creation": frappe.utils.now(),
        "modified": frappe.utils.now(),
        "modified_by": frappe.session.user,
        "owner": frappe.session.user,
        "docstatus": 0,
        "idx": 0,
    }
    fields = ", ".join(doc.keys())
    placeholders = ", ".join(["%s"] * len(doc))
    values = list(doc.values())
    frappe.db.sql(
        "INSERT INTO `{table}` ({fields}) VALUES ({placeholders})".format(
            table=TABLE_NAME, fields=fields, placeholders=placeholders
        ),
        values,
    )
    frappe.db.commit()
    return doc


@frappe.whitelist(allow_guest=True)
def close_fiscal_year(name, close_date=None):
    _ensure_table()
    doc = _fiscal_year_doc(name)
    if not close_date:
        close_date = frappe.utils.nowdate()

    income_accounts = frappe.db.get_all("Account", filters={"root_type": "Income"}, pluck="name")
    expense_accounts = frappe.db.get_all("Account", filters={"root_type": "Expense"}, pluck="name")

    retained = frappe.db.get_value("Account", {"account_name": "Retained Earnings"}, "name")
    if not retained:
        retained = frappe.db.get_value("Account", {"account_name": "Profit and Loss Account"}, "name")
    if not retained:
        frappe.throw(_("No Retained Earnings or Profit and Loss account found"))

    total_income = 0.0
    total_expense = 0.0

    for acct in income_accounts:
        bal = _get_account_balance(acct, doc["year_start_date"], close_date)
        total_income += bal

    for acct in expense_accounts:
        bal = _get_account_balance(acct, doc["year_start_date"], close_date)
        total_expense += bal

    net = round(total_income - total_expense, 2)

    if net == 0:
        return {"closed": True, "message": "No net profit to close"}

    accounts = []
    for acct in income_accounts:
        bal = _get_account_balance(acct, doc["year_start_date"], close_date)
        if bal > 0:
            accounts.append({"account": acct, "debit": abs(bal), "credit": 0})
    for acct in expense_accounts:
        bal = _get_account_balance(acct, doc["year_start_date"], close_date)
        if bal > 0:
            accounts.append({"account": acct, "debit": 0, "credit": abs(bal)})

    if net > 0:
        accounts.append({"account": retained, "debit": 0, "credit": net})
    else:
        accounts.append({"account": retained, "debit": abs(net), "credit": 0})

    je = frappe.get_doc({
        "doctype": "Journal Entry",
        "posting_date": close_date,
        "entry_type": "Closing Entry",
        "accounts": accounts,
    })
    je.flags.ignore_permissions = True
    je.insert()
    je.submit()

    frappe.db.sql(
        "UPDATE `{table}` SET is_closed=1, modified=%s WHERE name=%s".format(table=TABLE_NAME),
        (frappe.utils.now(), name)
    )
    frappe.db.commit()

    return {"closed": True, "journal_entry": je.name, "net_profit": net}


@frappe.whitelist(allow_guest=True)
def reopen_fiscal_year(name):
    _ensure_table()
    frappe.db.sql(
        "UPDATE `{table}` SET is_closed=0, modified=%s WHERE name=%s".format(table=TABLE_NAME),
        (frappe.utils.now(), name)
    )
    frappe.db.commit()
    return {"success": True}


def _get_account_balance(account, from_date, to_date):
    rows = frappe.db.sql("""
        SELECT SUM(jad.debit) - SUM(jad.credit) as balance
        FROM `tabJournal Entry Account` jad
        JOIN `tabJournal Entry` je ON je.name = jad.parent
        WHERE jad.account = %s
          AND je.docstatus = 1
          AND je.posting_date BETWEEN %s AND %s
    """, (account, from_date, to_date), as_dict=1)
    return rows[0]["balance"] or 0.0
