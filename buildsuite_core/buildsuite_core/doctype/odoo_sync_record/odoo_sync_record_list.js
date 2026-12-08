// Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
// For license information, please see license.txt

frappe.listview_settings["Odoo Sync Record"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		const colour = { Queued: "blue", Synced: "green", Failed: "red", Cancelled: "gray", Skipped: "gray" };
		return [__(doc.status), colour[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
