// Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
// For license information, please see license.txt

frappe.ui.form.on("Odoo Sync Record", {
	refresh(frm) {
		frm.disable_save();
		if (!frm.doc.sub_key && frm.doc.status !== "Cancelled") {
			const label = frm.doc.status === "Synced" ? __("Sync Again") : __("Retry Now");
			frm.add_custom_button(label, () =>
				frappe
					.call({
						method: "buildsuite_core.integrations.odoo.api.retry",
						args: { record_name: frm.doc.name },
						freeze: true,
						freeze_message: __("Sending to Odoo..."),
					})
					.then(({ message }) => {
						frm.reload_doc();
						frappe.show_alert({
							message: __("Status: {0}", [__(message.status)]),
							indicator: message.status === "Synced" ? "green" : "red",
						});
					})
			);
		}
	},
});
