from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import frappe
from frappe.model.document import Document


@dataclass(frozen=True)
class _Period:
    idx: int
    name: str
    start: date
    end: date


def _add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1

    import calendar

    last_day = calendar.monthrange(y, m)[1]
    return date(y, m, min(d.day, last_day))


def _month_periods(start: date, end: date) -> list[_Period]:
    periods: list[_Period] = []

    cursor = date(start.year, start.month, 1)
    i = 1
    while cursor <= end:
        next_month = _add_months(cursor, 1)

        from datetime import timedelta

        period_start = cursor
        period_end = next_month - timedelta(days=1)
        if period_end > end:
            period_end = end

        label = f"{cursor.year}-{cursor.month:02d}"
        periods.append(_Period(idx=i, name=label, start=period_start, end=period_end))

        i += 1
        cursor = next_month

    return periods


class FiscalYear(Document):
    def validate(self):
        if self.year_start_date and self.year_end_date and self.year_start_date > self.year_end_date:
            frappe.throw("Fiscal Year start date must be before end date")

    def after_insert(self):
        self.create_periods(overwrite=False)

    def create_periods(self, *, overwrite: bool = False) -> None:
        if not (self.year_start_date and self.year_end_date):
            return

        fy = self.name
        if overwrite:
            frappe.db.delete("Fiscal Period", {"fiscal_year": fy})

        exists = frappe.db.exists("Fiscal Period", {"fiscal_year": fy})
        if exists and not overwrite:
            return

        for p in _month_periods(self.year_start_date, self.year_end_date):
            doc = frappe.get_doc(
                {
                    "doctype": "Fiscal Period",
                    "fiscal_year": fy,
                    "period_index": p.idx,
                    "period_name": p.name,
                    "start_date": p.start,
                    "end_date": p.end,
                    "is_closed": 0,
                }
            )
            doc.insert(ignore_permissions=True)
