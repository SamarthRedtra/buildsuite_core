# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from buildsuite_core.integrations.odoo.engine import record_name


class OdooSyncRecord(Document):
	def autoname(self):
		# Deterministic name = the mapping key, so the primary key itself prevents duplicates.
		self.sub_key = self.sub_key or ""
		self.name = record_name(self.reference_doctype, self.reference_name, self.odoo_model, self.sub_key)
