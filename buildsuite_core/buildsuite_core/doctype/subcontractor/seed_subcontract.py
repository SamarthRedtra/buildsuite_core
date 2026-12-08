# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Seed the Subcontract module masters — Construction Trades and Work Order Delivery
Types. Idempotent; run from install.after_install / after_migrate."""

import frappe

TRADES = (
	"Earthwork",
	"Concreting",
	"Masonry",
	"Structural Steel",
	"Plastering",
	"Flooring",
	"Tiling",
	"Waterproofing",
	"Painting",
	"Carpentry",
	"Electrical",
	"Plumbing",
	"HVAC",
	"False Ceiling",
	"Landscaping",
)

# (delivery_type, description)
DELIVERY_TYPES = (
	("Labour-only", "Subcontractor supplies labour; materials by the main contractor."),
	("Full sub", "Subcontractor supplies both labour and materials."),
)


def seed_construction_trades():
	created = []
	for trade in TRADES:
		if not frappe.db.exists("Construction Trade", trade):
			frappe.get_doc(
				{"doctype": "Construction Trade", "trade_name": trade, "enabled": 1}
			).insert(ignore_permissions=True)
			created.append(trade)
	return created


def seed_delivery_types():
	created = []
	for name, desc in DELIVERY_TYPES:
		if not frappe.db.exists("Subcontract Delivery Type", name):
			frappe.get_doc(
				{
					"doctype": "Subcontract Delivery Type",
					"delivery_type": name,
					"description": desc,
					"enabled": 1,
				}
			).insert(ignore_permissions=True)
			created.append(name)
	return created


def ensure_root_supplier_group():
	"""Return a group Supplier Group to parent under, creating ERPNext's root node when a site
	that never completed the setup wizard has no Supplier Group tree at all. Idempotent."""
	parent = frappe.db.get_value("Supplier Group", {"is_group": 1}, "name")
	if parent:
		return parent
	root = "All Supplier Groups"
	if not frappe.db.exists("Supplier Group", root):
		frappe.get_doc(
			{
				"doctype": "Supplier Group",
				"supplier_group_name": root,
				"is_group": 1,
				"parent_supplier_group": "",
			}
		).insert(ignore_permissions=True)
	return root


def seed_subcontractor_supplier_group():
	"""A 'Subcontractor' Supplier Group so subcontractor Suppliers group cleanly. Idempotent."""
	if frappe.db.exists("Supplier Group", "Subcontractor"):
		return
	parent = ensure_root_supplier_group()
	frappe.get_doc(
		{"doctype": "Supplier Group", "supplier_group_name": "Subcontractor", "parent_supplier_group": parent}
	).insert(ignore_permissions=True)


def seed_subcontract_masters():
	seed_construction_trades()
	seed_delivery_types()
	seed_subcontractor_supplier_group()

	# Print assets — default Letter Head + the Subcontractor Work Order Print Format.
	from buildsuite_core.buildsuite_core.doctype.subcontractor.seed_print_assets import (
		seed_print_assets,
	)

	seed_print_assets()
