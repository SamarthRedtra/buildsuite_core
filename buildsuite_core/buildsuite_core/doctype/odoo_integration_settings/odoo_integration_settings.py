# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class OdooIntegrationSettings(Document):
	def validate(self):
		if self.odoo_url:
			self.odoo_url = self.odoo_url.strip().rstrip("/").removesuffix("/jsonrpc")
		if self.odoo_url and not self.odoo_url.startswith("https://"):
			frappe.msgprint(
				_("The Odoo URL is not HTTPS: the API key would be sent unencrypted."),
				indicator="orange",
				alert=True,
			)
