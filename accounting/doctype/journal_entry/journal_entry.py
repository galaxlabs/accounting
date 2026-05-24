import frappe
from frappe.model.document import Document


class JournalEntry(Document):
    def validate(self):
        self.total_debit = sum(
            row.debit or 0 for row in self.accounts
        )
        self.total_credit = sum(
            row.credit or 0 for row in self.accounts
        )
        if abs(self.total_debit - self.total_credit) > 0.01:
            frappe.throw("Total Debit must equal Total Credit")
