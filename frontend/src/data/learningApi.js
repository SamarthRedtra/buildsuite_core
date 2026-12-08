// Learning Desk API (buildsuite_core.api.learning). Every call works on the signed-in
// user's own progress.
import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";

async function call(method, params, httpMethod = "POST") {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.learning.${method}`,
			method: httpMethod,
			params: params || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Request failed.");
	}
}

export const getLearningState = (includeCatalog = true) =>
	call("get_state", { include_catalog: includeCatalog ? 1 : 0 }, "GET");
export const setLearningPreferences = (prefs) => call("set_preferences", prefs);
export const startLesson = (lesson, mode) => call("start_lesson", { lesson, mode });
export const reportRoute = (path) => call("report_route", { path });
export const verifyLesson = () => call("verify");
export const leaveLesson = () => call("leave_lesson");
export const resetLearning = () => call("reset_progress", { confirm: 1 });
export const getCertificate = () => call("get_certificate", {}, "GET");
