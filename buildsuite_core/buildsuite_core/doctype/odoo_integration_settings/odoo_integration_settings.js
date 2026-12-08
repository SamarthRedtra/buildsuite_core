// Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
// For license information, please see license.txt

const ODOO_API = "buildsuite_core.integrations.odoo.api";

frappe.ui.form.on("Odoo Integration Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Test Connection"), () => test_connection(frm));
		if (frm.doc.enabled) {
			frm.add_custom_button(__("Queue Existing Records"), () => queue_existing(frm));
		}
		frm.add_custom_button(__("Sync Log"), () => frappe.set_route("List", "Odoo Sync Record"));
	},
});

function test_connection(frm) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save the settings first."));
		return;
	}
	frappe.call({
		method: `${ODOO_API}.test_connection`,
		freeze: true,
		freeze_message: __("Connecting to Odoo..."),
	}).then(({ message: r }) => {
		frm.reload_doc();
		if (!r.ok) {
			frappe.msgprint({ title: __("Odoo Connection"), indicator: "red", message: frappe.utils.escape_html(r.status) });
			return;
		}
		const esc = frappe.utils.escape_html;
		const table = (rows, cols) =>
			`<table class="table table-bordered table-sm"><thead><tr>${cols
				.map((c) => `<th>${esc(c)}</th>`)
				.join("")}</tr></thead><tbody>${rows
				.map((r) => `<tr>${cols.map((c) => `<td>${esc(String(r[c] ?? ""))}</td>`).join("")}</tr>`)
				.join("")}</tbody></table>`;
		const filled = Object.keys(r.filled || {});
		const parts = [`<p>${esc(r.status)}</p>`];
		if (filled.length) parts.push(`<p>${__("Filled")}: ${esc(filled.join(", "))}</p>`);
		(r.warnings || []).forEach((w) => parts.push(`<p class="text-warning">${esc(w)}</p>`));
		parts.push(`<h5>${__("Journals")}</h5>`, table(r.journals, ["id", "code", "name", "type"]));
		parts.push(`<h5>${__("Analytic Plans")}</h5>`, table(r.plans, ["id", "name"]));
		parts.push(
			`<h5>${__("Taxes")}</h5>`,
			r.taxes.length
				? table(r.taxes, ["id", "name", "type_tax_use", "amount_type", "amount"])
				: `<p>${__("No taxes are configured in Odoo.")}</p>`
		);
		frappe.msgprint({ title: __("Odoo Connection"), indicator: "green", message: parts.join(""), wide: true });
	});
}

function queue_existing(frm) {
	frappe.prompt(
		[
			{
				fieldname: "from_date",
				fieldtype: "Date",
				label: __("Transactions dated from"),
				description: __("Leave empty for all. Master data (customers, items...) is always included."),
			},
		],
		(values) =>
			frappe
				.call({ method: `${ODOO_API}.queue_existing`, args: values, freeze: true })
				.then(({ message }) => {
					const lines = Object.entries(message).map(([dt, n]) => `${__(dt)}: ${n}`);
					frappe.msgprint({
						title: __("Queued for Odoo"),
						message: lines.join("<br>") + `<br><br>${__("A background job is sending them now.")}`,
					});
				}),
		__("Queue Existing Records"),
		__("Queue")
	);
}
