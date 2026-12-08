# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Grant the CRM pipeline DocPerms (Lead / Opportunity / Quotation + Contact/Address/Customer
writer upgrades) to Director and Estimator on existing sites. The custom link fields are created
by after_migrate's create_custom_fields pass. Idempotent."""

from buildsuite_core.permissions.setup import setup_crm_permissions


def execute():
	setup_crm_permissions()
