<script setup>
// New Lead form — a native ERPNext Lead (organization + contact), the entry point of the CRM
// pipeline. Mirrors the New Subcontractor form.

import { reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { showToast } from "@/utils/appToast";
import { useFormErrors } from "@/composables/useFormErrors";
import { usePermissions } from "@/composables/usePermissions";
import { createLead } from "@/data/crmApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";

const router = useRouter();
const { canCreate } = usePermissions();

const form = reactive({
	organization: "",
	person: "",
	email: "",
	phone: "",
	source: "",
	lead_type: "Client",
	notes: "",
});
const { errors, applyServerErrors, setErrors } = useFormErrors({ company_name: "organization" });
const saving = ref(false);

function validate() {
	const e = {};
	if (!form.organization.trim()) e.organization = "Organization is required.";
	setErrors(e);
	return Object.keys(e).length === 0;
}

function onCancel() {
	router.back();
}

async function onSave() {
	if (!validate()) return;
	saving.value = true;
	try {
		const res = await createLead({
			organization: form.organization.trim(),
			person: form.person,
			email: form.email,
			phone: form.phone,
			source: form.source,
			lead_type: form.lead_type,
			notes: form.notes,
		});
		router.push(`/crm/leads/${res.name}`);
	} catch (err) {
		showToast(applyServerErrors(err) ?? "Failed to create lead", "error");
	} finally {
		saving.value = false;
	}
}

const breadcrumbs = [
	{ label: "MaxPro Suite", to: "/" },
	{ label: "CRM", to: "/crm" },
	{ label: "Leads", to: "/crm/leads" },
	{ label: "New" },
];
</script>

<template>
	<DeskPage title="New Lead" :breadcrumbs="breadcrumbs">
		<div
			v-if="!canCreate('lead')"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700"
			style="border-radius: 6px"
		>
			You don't have permission to create a lead.
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="saving ? 'Creating…' : 'Create lead'"
					:saving="saving"
					@save="onSave"
					@cancel="onCancel"
				/>
			</template>

			<DeskSection title="Prospect" :cols="3">
				<DeskField label="Organization" required :error="errors.organization">
					<DeskInput v-model="form.organization" />
				</DeskField>
				<DeskField label="Lead type">
					<DeskSelect v-model="form.lead_type">
						<option>Client</option>
						<option>Channel Partner</option>
						<option>Consultant</option>
					</DeskSelect>
				</DeskField>
				<DeskField label="Source" hint="e.g. Referral, Website, Tender portal">
					<DeskInput v-model="form.source" />
				</DeskField>
			</DeskSection>

			<DeskSection title="Contact" :cols="3">
				<DeskField label="Contact person">
					<DeskInput v-model="form.person" />
				</DeskField>
				<DeskField label="Phone number">
					<DeskInput v-model="form.phone" />
				</DeskField>
				<DeskField label="Email id">
					<DeskInput v-model="form.email" type="email" />
				</DeskField>
			</DeskSection>

			<DeskSection title="Notes" :cols="1">
				<DeskField label="Opening note" hint="Logged to the lead's activity timeline">
					<DeskInput v-model="form.notes" />
				</DeskField>
			</DeskSection>
		</DeskForm>
	</DeskPage>
</template>
