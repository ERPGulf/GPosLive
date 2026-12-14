# -*- coding: utf-8 -*-
# Copyright (c) 2020, Youssef Restom and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
import json
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt
from typing import Any


class POSClosingShift(Document):
    def validate(self):
        user = frappe.get_all(
            "POS Closing Shift",
            filters={
                "user": self.user,
                "docstatus": 1,
                "pos_opening_shift": self.pos_opening_shift,
                "name": ["!=", self.name],
            },
        )

        if user:
            frappe.throw(
                _(
                    "POS Closing Shift {0} against {1} between selected period"
                ).format(
                    frappe.bold(_("already exists")),
                    frappe.bold(self.user),
                ),
                title=_("Invalid Period"),
            )

        if (
            frappe.db.get_value("POS Opening Shift", self.pos_opening_shift, "status")
            != "Open"
        ):
            frappe.throw(
                _("Selected POS Opening Shift should be open."),
                title=_("Invalid Opening Entry"),
            )
        self.update_payment_reconciliation()

    def update_payment_reconciliation(self):
        # update the difference values in Payment Reconciliation child table
        # get default precision for site
        precision = (
            frappe.get_cached_value("System Settings", None, "currency_precision") or 3
        )
        for d in self.payment_reconciliation:
            d.difference = +flt(d.closing_amount, precision) - flt(
                d.expected_amount, precision
            )

    def on_submit(self):
        opening_entry = frappe.get_doc("POS Opening Shift", self.pos_opening_shift)
        opening_entry.pos_closing_shift = self.name
        opening_entry.set_status()
        self.delete_draft_invoices()
        opening_entry.save()

    def delete_draft_invoices(self):
        if frappe.get_value("POS Profile", self.pos_profile, "posa_allow_delete"):
            data = frappe.db.sql(
                """
                select
                    name
                from
                    `tabSales Invoice`
                where
                    docstatus = 0 and posa_is_printed = 0 and posa_pos_opening_shift = %s
                """,
                (self.pos_opening_shift),
                as_dict=1,
            )

            for invoice in data:
                frappe.delete_doc("Sales Invoice", invoice.name, force=1)


    # def delete_draft_invoices(self):
    #     if frappe.get_value("POS Profile", self.pos_profile, "posa_allow_delete"):
    #         data = frappe.db.sql(
    #             """
    #             select
    #                 name
    #             from
    #                 `tabSales Invoice`
    #             where
    #                 docstatus = 0 and posa_is_printed = 0 and posa_pos_opening_shift = %s
    #             """,
    #             (self.pos_opening_shift),
    #             as_dict=1,
    #         )
    #         skipped = []
    #         for invoice in data:
    #             if not self._safe_delete_draft_invoice(invoice.name):
    #                 skipped.append(invoice.name)

    #         if skipped:
    #             frappe.log_error(
    #                 title="POS Closing Shift: draft invoices kept back",
    #                 message=(
    #                     "{0} draft invoice(s) were not deleted during shift close "
    #                     "because they have an approved card transaction attached. "
    #                     "Review manually: {1}"
    #                 ).format(len(skipped), ", ".join(skipped)),
    #             )

    # def _safe_delete_draft_invoice(self, invoice_name):
    #     """Delete a draft Sales Invoice left over from an abandoned POS session.

    #     Alhamrani Transaction rows link to the invoice and block deletion via
    #     Frappe's normal LinkExistsError check -- force=1 alone does not
    #     bypass that check, only workflow/naming-series validation. Handle
    #     the link deliberately instead of letting every draft fail:

    #     - If any linked transaction is Approved, a card was actually charged
    #       against this draft. Deleting the invoice would orphan a real
    #       payment with no invoice trail -- refuse and flag for manual
    #       review instead of silently discarding it.
    #     - Otherwise (Pending / Unconfirmed / Declined only), no money was
    #       captured, or the non-charge is already confirmed. Clear those
    #       transactions' link to the invoice (keep the transaction log
    #       itself -- it's still useful audit history) and proceed.
    #     """
    #     linked = frappe.get_all(
    #         "Alhamrani Transaction",
    #         filters={"sales_invoice": invoice_name},
    #         fields=["name", "status"],
    #     )

    #     if not linked:
    #         frappe.delete_doc("Sales Invoice", invoice_name, force=1)
    #         return True

    #     approved = [t for t in linked if t.status == "Approved"]
    #     if approved:
    #         frappe.log_error(
    #             title="Draft invoice cleanup skipped -- has an approved card transaction",
    #             message=(
    #                 "Sales Invoice {0} was left in Draft but has {1} Approved "
    #                 "Alhamrani Transaction(s): {2}. NOT deleted automatically -- "
    #                 "a card payment was taken against this draft. Review "
    #                 "manually: either resubmit the invoice, or process a "
    #                 "refund and clear the transaction."
    #             ).format(invoice_name, len(approved), [t.name for t in approved]),
    #         )
    #         return False

    #     for t in linked:
    #         frappe.db.set_value(
    #             "Alhamrani Transaction", t.name, "sales_invoice", None, update_modified=False
    #         )
    #     frappe.delete_doc("Sales Invoice", invoice_name, force=1)
    #     return True
    
    @frappe.whitelist()
    def get_payment_reconciliation_details(self):
        currency = frappe.get_cached_value("Company", self.company, "default_currency")
        # nosemgrep - frappe-semgrep-rules.rules.security.frappe-ssti
        return frappe.render_template(
            "gposlive/gposlive/doctype/pos_closing_shift/closing_shift_details.html",
            {"data": self, "currency": currency},
        )


@frappe.whitelist()
def get_cashiers(
    doctype: str,
    txt: str,
    searchfield: str,
    start: int,
    page_len: int,
    filters: dict[str, Any] | None,
) -> list[str]:
    cashiers_list = frappe.get_all("POS Profile User", filters=filters, fields=["user"])
    return [c["user"] for c in cashiers_list]


@frappe.whitelist()
def get_pos_invoices(pos_opening_shift: str) -> list[str]:
    submit_printed_invoices(pos_opening_shift)
    data = frappe.db.sql(
        """
	select
		name
	from
		`tabSales Invoice`
	where
		docstatus = 1 and posa_pos_opening_shift = %s
	""",
        (pos_opening_shift),
        as_dict=1,
    )

    data = [frappe.get_doc("Sales Invoice", d.name).as_dict() for d in data]

    return data


@frappe.whitelist()
def get_payments_entries(pos_opening_shift: str) -> list[dict]:
    return frappe.get_all(
        "Payment Entry",
        filters={
            "docstatus": 1,
            "reference_no": pos_opening_shift,
            "payment_type": "Receive",
        },
        fields=[
            "name",
            "mode_of_payment",
            "paid_amount",
            "reference_no",
            "posting_date",
            "party",
        ],
    )


@frappe.whitelist()
def make_closing_shift_from_opening(opening_shift: str) -> dict:
    opening_shift = json.loads(opening_shift)
    submit_printed_invoices(opening_shift.get("name"))
    closing_shift = frappe.new_doc("POS Closing Shift")
    closing_shift.pos_opening_shift = opening_shift.get("name")
    closing_shift.period_start_date = opening_shift.get("period_start_date")
    closing_shift.period_end_date = frappe.utils.get_datetime()
    closing_shift.pos_profile = opening_shift.get("pos_profile")
    closing_shift.user = opening_shift.get("user")
    closing_shift.company = opening_shift.get("company")
    closing_shift.grand_total = 0
    closing_shift.net_total = 0
    closing_shift.total_quantity = 0

    invoices = get_pos_invoices(opening_shift.get("name"))

    pos_transactions = []
    taxes = []
    payments = []
    pos_payments_table = []
    for detail in opening_shift.get("balance_details"):
        payments.append(
            frappe._dict(
                {
                    "mode_of_payment": detail.get("mode_of_payment"),
                    "opening_amount": detail.get("amount") or 0,
                    "expected_amount": detail.get("amount") or 0,
                }
            )
        )

    for d in invoices:
        pos_transactions.append(
            frappe._dict(
                {
                    "sales_invoice": d.name,
                    "posting_date": d.posting_date,
                    "grand_total": d.grand_total,
                    "customer": d.customer,
                }
            )
        )
        closing_shift.grand_total += flt(d.grand_total)
        closing_shift.net_total += flt(d.net_total)
        closing_shift.total_quantity += flt(d.total_qty)

        for t in d.taxes:
            existing_tax = [
                tx
                for tx in taxes
                if tx.account_head == t.account_head and tx.rate == t.rate
            ]
            if existing_tax:
                existing_tax[0].amount += flt(t.tax_amount)
            else:
                taxes.append(
                    frappe._dict(
                        {
                            "account_head": t.account_head,
                            "rate": t.rate,
                            "amount": t.tax_amount,
                        }
                    )
                )

        for p in d.payments:
            existing_pay = [
                pay for pay in payments if pay.mode_of_payment == p.mode_of_payment
            ]
            if existing_pay:
                cash_mode_of_payment = frappe.get_value(
                    "POS Profile",
                    opening_shift.get("pos_profile"),
                    "posa_cash_mode_of_payment",
                )
                if not cash_mode_of_payment:
                    cash_mode_of_payment = "Cash"
                if existing_pay[0].mode_of_payment == cash_mode_of_payment:
                    amount = p.amount - d.change_amount
                else:
                    amount = p.amount
                existing_pay[0].expected_amount += flt(amount)
            else:
                payments.append(
                    frappe._dict(
                        {
                            "mode_of_payment": p.mode_of_payment,
                            "opening_amount": 0,
                            "expected_amount": p.amount,
                        }
                    )
                )

    pos_payments = get_payments_entries(opening_shift.get("name"))

    for py in pos_payments:
        pos_payments_table.append(
            frappe._dict(
                {
                    "payment_entry": py.name,
                    "mode_of_payment": py.mode_of_payment,
                    "paid_amount": py.paid_amount,
                    "posting_date": py.posting_date,
                    "customer": py.party,
                }
            )
        )
        existing_pay = [
            pay for pay in payments if pay.mode_of_payment == py.mode_of_payment
        ]
        if existing_pay:
            existing_pay[0].expected_amount += flt(py.paid_amount)
        else:
            payments.append(
                frappe._dict(
                    {
                        "mode_of_payment": py.mode_of_payment,
                        "opening_amount": 0,
                        "expected_amount": py.paid_amount,
                    }
                )
            )

    closing_shift.set("pos_transactions", pos_transactions)
    closing_shift.set("payment_reconciliation", payments)
    closing_shift.set("taxes", taxes)
    closing_shift.set("pos_payments", pos_payments_table)

    return closing_shift


@frappe.whitelist()
def submit_closing_shift(closing_shift: str) -> dict:
    closing_shift = json.loads(closing_shift)
    # Only ever build a POS Closing Shift here. Without this guard the endpoint
    # would create and submit any doctype the caller names (e.g. a User with
    # System Manager) because permissions are ignored below.
    if closing_shift.get("doctype") != "POS Closing Shift":
        frappe.throw(_("Invalid document type"))
    opening = closing_shift.get("pos_opening_shift")
    if opening and not (
        frappe.db.get_value("POS Opening Shift", opening, "user") == frappe.session.user
        or frappe.has_permission("POS Closing Shift", "submit")
    ):
        frappe.throw(_("You can only close your own POS shift"), frappe.PermissionError)
    closing_shift_doc = frappe.get_doc(closing_shift)
    closing_shift_doc.flags.ignore_permissions = True
    closing_shift_doc.save()
    closing_shift_doc.submit()
    # return closing_shift_doc.name
    return {
        "success": True,
        "name": closing_shift_doc.name  # (optional, you can also send name if needed)
    }
    


def submit_printed_invoices(pos_opening_shift):
    invoices_list = frappe.get_all(
        "Sales Invoice",
        filters={
            "posa_pos_opening_shift": pos_opening_shift,
            "docstatus": 0,
            "posa_is_printed": 1,
        },
    )
    for invoice in invoices_list:
        invoice_doc = frappe.get_doc("Sales Invoice", invoice.name)
        invoice_doc.submit()

def before_delete_sales_invoice(doc, method=None):
    """Runs on every Sales Invoice delete -- desk UI, POS 'Cancel Sale', and
    the automated shift-close cleanup all go through this same check.

    Alhamrani Transaction rows link to the invoice and Frappe's normal
    LinkExistsError blocks deletion unconditionally. Handle that
    deliberately instead of leaving every draft stuck:

    - Approved transaction linked: a card was actually charged against this
      draft. Refuse -- deleting it would orphan a real payment with no
      invoice trail. Resubmit the invoice, or refund first.
    - Only Pending / Unconfirmed / Declined linked: no money was captured,
      or the non-charge is already confirmed. Clear the link (keep the
      transaction log itself for audit history) and let the delete proceed.
    """
    if doc.docstatus != 0:
        return  # only ever intervene for drafts

    linked = frappe.get_all(
        "Alhamrani Transaction",
        filters={"sales_invoice": doc.name},
        fields=["name", "status"],
    )
    if not linked:
        return

    approved = [t for t in linked if t.status == "Approved"]
    if approved:
        frappe.throw(
            _(
                "Cannot delete {0}: it has an approved card transaction ({1}). "
                "A payment was taken against this draft. Resubmit the invoice, "
                "or process a refund before deleting."
            ).format(doc.name, ", ".join(t.name for t in approved)),
            title=_("Cannot Delete"),
        )

    for t in linked:
        frappe.db.set_value(
            "Alhamrani Transaction", t.name, "sales_invoice", None, update_modified=False
        )