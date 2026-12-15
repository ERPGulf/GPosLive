import frappe


def execute():
	"""Add an index on `tabSales Invoice Item`.`sales_invoice_item`.

	ERPNext core (sales_and_purchase_return.py) filters Sales Invoice Item
	by sales_invoice_item on every Sales Return submit. Without this index
	that is a full table scan (millions of rows), making return submit very
	slow on large sites. Idempotent: safe if the index already exists.
	"""
	try:
		if not frappe.db.sql(
			"""
			SHOW INDEX FROM `tabSales Invoice Item`
			WHERE Column_name = 'sales_invoice_item'
			"""
		):
			frappe.db.add_index("Sales Invoice Item", ["sales_invoice_item"])
	except Exception:
		frappe.log_error(title="Add sales_invoice_item index")