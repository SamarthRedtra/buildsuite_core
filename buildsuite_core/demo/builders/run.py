# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Load the whole demo dataset. Safe to run again: existing records are kept, not duplicated."""

import frappe

from buildsuite_core.demo import data

COUNTED = [
	"User",
	"Employee",
	"Construction Rate Master",
	"Assembly",
	"Estimate Template",
	"Customer",
	"Supplier",
	"Item",
	"Project",
	"Work Package",
	"Task",
	"Task Progress Entry",
	"Stage Planning",
	"BOQ",
	"Scope Change Order",
	"Material Request",
	"Purchase Order",
	"Purchase Receipt",
	"Stock Entry",
	"Purchase Invoice",
	"Subcontractor Work Order",
	"Measurement Book",
	"Subcontractor Bill",
	"Crew",
	"Field Attendance",
	"Labour Cost Sheet",
	"Machinery",
	"Machinery Usage",
	"Sales Order",
	"Sales Invoice",
	"Payment Entry",
	"Petty Cash Request",
	"Expense Entry",
	"Retention Release Entry",
]


def _odoo_sync_off():
	if frappe.db.exists("DocType", "Odoo Integration Settings") and frappe.db.get_single_value(
		"Odoo Integration Settings", "enabled"
	):
		frappe.throw("Turn off the Odoo sync before loading demo data, so demo records are not pushed.")


def load_all():
	from buildsuite_core.demo.builders import finance, masters, operations, projects

	_odoo_sync_off()
	frappe.flags.mute_emails = True
	frappe.flags.in_demo_load = True
	print(f"Loading demo data for {data.COMPANY}")
	masters.load()
	projects.load()
	operations.load()
	finance.load()
	counts = {dt: frappe.db.count(dt) for dt in COUNTED if frappe.db.exists("DocType", dt)}
	print(frappe.as_json(counts))
	print(f"Sign in as any of: {', '.join(data.email(k) for k in data.USERS)}")
	print(f"Password: {data.PASSWORD}")
	return counts
