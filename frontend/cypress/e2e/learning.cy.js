// Learning Desk — the estimator walks Estimation lesson 1 ("Keep a price book") end to end:
// turn learning on, open the desk, find the lesson by goal search, Watch first, reach the
// Rate Master (route step), add a rate (record step, verified server-side), see the badge,
// then leave a lesson and reset with confirmation.

const API = "/api/method/buildsuite_core.api.learning";

function csrf() {
	return cy.window().its("csrf_token");
}

function call(method, body = {}) {
	return csrf().then((token) =>
		cy.request({
			method: "POST",
			url: `${API}.${method}`,
			body,
			headers: { "X-Frappe-CSRF-Token": token },
		})
	);
}

describe("Learning Desk", () => {
	beforeEach(() => {
		cy.loginAs("estimator");
		cy.visitApp("/home");
		call("reset_progress", { confirm: 1 });
		call("set_preferences", { learning_mode: 1, open_on_start: 1, desk_dismissed: 0 });
		cy.visitApp("/home");
	});

	it("completes lesson 1 from real app state", () => {
		cy.dt("learn-toggle").should("have.attr", "aria-pressed", "true");
		cy.dt("learning-desk").should("be.visible");

		cy.dt("learning-search").type("add a rate to the price book");
		cy.dt("learning-results").within(() => {
			cy.dt("lesson-est-price-book").should("exist");
		});
		cy.dt("lesson-est-price-book").find('[data-test="lesson-watch"]').click();

		cy.dt("learning-desk").should("not.exist");
		cy.dt("coach-overlay").should("contain", "Keep a price book");
		cy.dt("coach-step-title").should("contain", "Open the Rate Master");
		cy.dt("coach-show-hint").click();
		cy.dt("coach-hint").should("be.visible");

		cy.dt("coach-take-me-there").click();
		cy.location("pathname").should("match", /\/rate-master$/);
		cy.dt("coach-step-title").should("contain", "Add a rate");

		const code = `CY-LRN-${Date.now()}`;
		csrf().then((token) =>
			cy.request({
				method: "POST",
				url: "/api/resource/Construction Rate Master",
				body: {
					rate_code: code,
					rate_name: "Cypress learning rate",
					category: "Material",
					uom: "Nos",
					current_rate: 10,
				},
				headers: { "X-Frappe-CSRF-Token": token },
			})
		);

		// The coach polls verify() every few seconds while it waits on a record.
		cy.dt("lesson-complete", { timeout: 20000 }).should("contain", "Rates on file");
		cy.dt("coach-overlay").should("not.exist");

		cy.dt("lesson-complete").contains("Open the desk").click();
		cy.dt("module-estimation").should("contain", "1/5");
		cy.dt("course-count").should("contain", "1/30");
		cy.dt("close-learning-desk").click();
	});

	it("leaves a lesson at once and resets with confirmation", () => {
		cy.dt("lesson-est-boq").find('[data-test="lesson-watch"]').click();
		cy.dt("coach-overlay").should("be.visible");
		cy.dt("coach-leave").click();
		cy.dt("coach-overlay").should("not.exist");

		cy.dt("open-learning-desk").click();
		cy.dt("reset-learning").click();
		cy.dt("confirm-dialog").should("be.visible");
		cy.confirmAccept();
		cy.dt("course-count").should("contain", "0/30");
	});
});
