# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class BuildSuiteCoreSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		project_naming: DF.Literal["Project ID", "Name Series"]
		rate_master_update_threshold: DF.Percent
	# end: auto-generated types

	def on_update(self):
		# Login destination is cached per user; a Hide Desk change must take effect at once.
		if self.has_value_changed("hide_desk"):
			from buildsuite_core.utils.routing import clear_home_page_cache

			clear_home_page_cache()
