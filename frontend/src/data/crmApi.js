import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";

// Thin wrappers over buildsuite_core.api.crm.* — the Lead → Customer → Quotation pipeline
// that precedes estimation. Leads/Quotations are native ERPNext documents; these calls drive
// the standard selling cycle so Customer / Project / BOQ / Sales Order link to it natively.

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.crm.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Request failed.");
	}
}

// Leads
export const listLeads = (opts = {}) =>
	call("list_leads", {
		stage: opts.stage || null,
		mine: opts.mine ? 1 : 0,
		search: opts.search || null,
	});
export const pipelineSummary = () => call("pipeline_summary", {});
export const getLead = (name) => call("get_lead", { name });
export const createLead = (payload) => call("create_lead", payload);
export const updateLead = (name, fields) => call("update_lead", { name, ...fields });
export const setStage = (name, stage) => call("set_stage", { name, stage });
export const addNote = (name, note, activityType) =>
	call("add_note", { name, note, activity_type: activityType || null });
export const assignLead = (name, user) => call("assign_lead", { name, user });
export const markLost = (name, reason) => call("mark_lost", { name, reason });
export const convertLead = (name, opts = {}) =>
	call("convert_lead", {
		name,
		create_project: opts.createProject === false ? 0 : 1,
		project_name: opts.projectName || null,
		project_category: opts.projectCategory || null,
	});

// Quotations (built from the priced BOQ)
export const listQuotations = () => call("list_quotations", {});
export const getQuotation = (name) => call("get_quotation", { name });
