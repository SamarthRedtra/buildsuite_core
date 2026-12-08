# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Change the display brand from Redtra Suite to MaxPro Suite. Labels only: record names
such as the BuildSuite workspace and the buildsuite_core app stay as they are."""

import frappe

from buildsuite_core.buildsuite_core.doctype.subcontractor.seed_print_assets import (
	_LETTER_HEAD_HTML,
	LETTER_HEAD,
)

OLD = "Redtra Suite"
NEW = "MaxPro Suite"
OLD_LETTER_HEADS = ("Redtra Suite Standard", "BuildSuite Standard")

LABELS = (
	("Workspace", "BuildSuite", ("label", "title")),
	("Workspace Sidebar", "BuildSuite", ("title",)),
	("Desktop Icon", "BuildSuite", ("label",)),
	("Module Onboarding", "BuildSuite Onboarding", ("title",)),
)


def execute():
	_rename_letter_head()
	for doctype, name, fields in LABELS:
		if not frappe.db.exists(doctype, name):
			continue
		current = frappe.db.get_value(doctype, name, fields, as_dict=True)
		values = {f: current[f].replace(OLD, NEW) for f in fields if current.get(f) and OLD in current[f]}
		if values:
			frappe.db.set_value(doctype, name, values, update_modified=False)

	frappe.cache.delete_key("desktop_icons")
	frappe.cache.delete_key("bootinfo")


def _rename_letter_head():
	for old in OLD_LETTER_HEADS:
		if frappe.db.exists("Letter Head", old) and not frappe.db.exists("Letter Head", LETTER_HEAD):
			frappe.rename_doc("Letter Head", old, LETTER_HEAD, force=True)
	if frappe.db.exists("Letter Head", LETTER_HEAD):
		frappe.db.set_value(
			"Letter Head",
			LETTER_HEAD,
			{"letter_head_name": LETTER_HEAD, "content": _LETTER_HEAD_HTML},
			update_modified=False,
		)
