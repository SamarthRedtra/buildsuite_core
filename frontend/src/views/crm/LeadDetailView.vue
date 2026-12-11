<script setup>
// Lead detail — the operations hub. Qualify (stage), log notes (activity timeline), assign an
// owner, mark lost with a reason, and convert to a Customer (+ Project) to hand off to estimation.

import { ref, computed, onMounted } from "vue";
import { useRoute, useRouter, RouterLink } from "vue-router";
import { showToast } from "@/utils/appToast";
import { useConfirm } from "@/composables/useConfirm";
import { usePermissions } from "@/composables/usePermissions";
import { listBuildsuiteUsers } from "@/data/usersApi";
import { getLead, setStage, addNote, assignLead, markLost, convertLead } from "@/data/crmApi";
import DeskPage from "@/components/desk/DeskPage.vue";

const route = useRoute();
const router = useRouter();
const confirm = useConfirm();
const { canEdit } = usePermissions();

const name = computed(() => route.params.id);
const lead = ref(null);
const loading = ref(true);
const busy = ref(false);

const OPEN_STAGES = ["New", "Contacted", "Qualified"];
const STAGE_CLASS = {
	New: "bg-ink-100 text-ink-700",
	Contacted: "bg-info-50 text-info-700",
	Qualified: "bg-warning-50 text-warning-700",
	Converted: "bg-brand-100 text-brand-700",
	Lost: "bg-danger-50 text-danger-700",
};

const canWrite = computed(() => canEdit("lead"));
const isOpen = computed(() => lead.value && OPEN_STAGES.includes(lead.value.stage));

const users = ref([]);
async function load() {
	loading.value = true;
	try {
		lead.value = await getLead(name.value);
	} catch (err) {
		showToast(err.message || "Could not load lead", "error");
	} finally {
		loading.value = false;
	}
}
onMounted(async () => {
	await load();
	try {
		users.value = await listBuildsuiteUsers();
	} catch {
		users.value = [];
	}
});

async function changeStage(stage) {
	if (busy.value || lead.value.stage === stage) return;
	busy.value = true;
	try {
		lead.value = { ...lead.value, ...(await setStage(name.value, stage)) };
		await load();
	} catch (err) {
		showToast(err.message || "Could not update stage", "error");
	} finally {
		busy.value = false;
	}
}

// Notes
const noteText = ref("");
const noteType = ref("Note");
async function postNote() {
	const text = noteText.value.trim();
	if (!text) return;
	busy.value = true;
	try {
		const res = await addNote(
			name.value,
			text,
			noteType.value === "Note" ? null : noteType.value,
		);
		lead.value.timeline = res.timeline;
		noteText.value = "";
	} catch (err) {
		showToast(err.message || "Could not add note", "error");
	} finally {
		busy.value = false;
	}
}

// Assign
const assignee = ref("");
async function doAssign() {
	if (!assignee.value) return;
	busy.value = true;
	try {
		await assignLead(name.value, assignee.value);
		assignee.value = "";
		await load();
		showToast("Lead assigned.");
	} catch (err) {
		showToast(err.message || "Could not assign lead", "error");
	} finally {
		busy.value = false;
	}
}

// Mark lost
const lostOpen = ref(false);
const lostReason = ref("");
async function doMarkLost() {
	busy.value = true;
	try {
		await markLost(name.value, lostReason.value);
		lostOpen.value = false;
		lostReason.value = "";
		await load();
		showToast("Lead marked as lost.");
	} catch (err) {
		showToast(err.message || "Could not mark lost", "error");
	} finally {
		busy.value = false;
	}
}

// Convert
const convertOpen = ref(false);
const createProject = ref(true);
const projectName = ref("");
async function doConvert() {
	const ok = await confirm({
		title: "Convert to customer?",
		message: createProject.value
			? "This creates a Customer and opens a Project to estimate against. The lead's contact carries over."
			: "This creates a Customer from this lead. The lead's contact carries over.",
		confirmLabel: "Convert",
	});
	if (!ok) return;
	busy.value = true;
	try {
		const res = await convertLead(name.value, {
			createProject: createProject.value,
			projectName: projectName.value || null,
		});
		convertOpen.value = false;
		showToast(`Converted to customer ${res.customer}.`);
		if (res.project) {
			router.push(`/projects/${res.project}`);
		} else {
			await load();
		}
	} catch (err) {
		showToast(err.message || "Could not convert lead", "error");
	} finally {
		busy.value = false;
	}
}

const breadcrumbs = computed(() => [
	{ label: "MaxPro Suite", to: "/" },
	{ label: "CRM", to: "/crm" },
	{ label: "Leads", to: "/crm/leads" },
	{ label: lead.value?.organization || name.value },
]);

function fmtWhen(s) {
	if (!s) return "";
	return new Date(s.replace(" ", "T")).toLocaleString("en-US", {
		month: "short",
		day: "numeric",
		hour: "numeric",
		minute: "2-digit",
	});
}
</script>

<template>
	<DeskPage :title="lead?.organization || 'Lead'" :breadcrumbs="breadcrumbs">
		<div v-if="loading" class="text-sm text-ink-500 py-6">Loading lead…</div>
		<div v-else-if="!lead" class="text-sm text-ink-500 py-6">Lead not found.</div>
		<div v-else class="grid grid-cols-1 lg:grid-cols-3 gap-5">
			<!-- Left: details + operations -->
			<div class="lg:col-span-2 space-y-5">
				<!-- Status + quick actions -->
				<div class="border border-ink-200 rounded-lg bg-white p-4">
					<div class="flex items-center justify-between flex-wrap gap-3">
						<div class="flex items-center gap-2">
							<span
								class="text-[11px] px-2 py-0.5 rounded"
								:class="STAGE_CLASS[lead.stage] || 'bg-ink-100 text-ink-700'"
								>{{ lead.stage }}</span
							>
							<span class="text-xs text-ink-500 font-mono">{{ lead.id }}</span>
						</div>
						<div v-if="canWrite && isOpen" class="flex items-center gap-1.5" data-tour="lead-qualify">
							<span class="text-[11px] text-ink-500 mr-1">Qualify:</span>
							<button
								v-for="s in OPEN_STAGES"
								:key="s"
								type="button"
								:disabled="busy"
								class="text-xs px-2 py-1 border rounded-md transition-colors"
								:class="
									lead.stage === s
										? 'bg-ink-900 text-white border-ink-900'
										: 'bg-white text-ink-600 border-ink-200 hover:border-ink-400'
								"
								@click="changeStage(s)"
							>
								{{ s }}
							</button>
						</div>
					</div>

					<!-- Convert / Lost / Converted summary -->
					<div v-if="canWrite" class="mt-4 pt-4 border-t border-ink-100">
						<div v-if="lead.stage === 'Converted'" class="text-sm text-ink-700">
							Converted to customer
							<RouterLink
								v-if="lead.customer"
								:to="`/project-finance`"
								class="desk-link font-medium"
								>{{ lead.customer }}</RouterLink
							>
							<template v-if="lead.project">
								·
								<RouterLink :to="`/projects/${lead.project}`" class="desk-link"
									>Open project {{ lead.project }} →</RouterLink
								>
							</template>
						</div>
						<div v-else-if="lead.stage === 'Lost'" class="text-sm text-danger-700">
							Marked lost{{ lead.lostReason ? ` — ${lead.lostReason}` : "" }}
						</div>
						<div v-else class="flex items-center gap-2 flex-wrap">
							<button
								type="button"
								class="desk-save-btn"
								:disabled="busy"
								data-tour="lead-convert"
								@click="convertOpen = !convertOpen"
							>
								Convert to customer
							</button>
							<button
								type="button"
								class="text-xs px-3 py-1.5 border border-ink-200 text-ink-600 rounded-md hover:border-danger-300 hover:text-danger-600"
								:disabled="busy"
								@click="lostOpen = !lostOpen"
							>
								Mark as lost
							</button>
						</div>

						<!-- Convert panel -->
						<div
							v-if="convertOpen && isOpen"
							class="mt-3 p-3 bg-brand-50 border border-brand-200 rounded-lg space-y-2"
						>
							<label class="flex items-center gap-2 text-xs text-ink-700">
								<input
									v-model="createProject"
									type="checkbox"
									class="accent-brand-600"
								/>
								Also open a project to estimate against
							</label>
							<input
								v-if="createProject"
								v-model="projectName"
								type="text"
								:placeholder="`Project name (default: ${lead.organization})`"
								class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
							/>
							<div class="flex gap-2">
								<button
									type="button"
									class="desk-save-btn"
									:disabled="busy"
									@click="doConvert"
								>
									Convert
								</button>
								<button
									type="button"
									class="text-xs px-3 py-1.5 border border-ink-200 text-ink-600 rounded-md"
									@click="convertOpen = false"
								>
									Cancel
								</button>
							</div>
						</div>

						<!-- Lost panel -->
						<div
							v-if="lostOpen && isOpen"
							class="mt-3 p-3 bg-danger-50 border border-danger-100 rounded-lg space-y-2"
						>
							<input
								v-model="lostReason"
								type="text"
								placeholder="Reason (e.g. budget, lost to competitor)"
								class="w-full text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-danger-200"
							/>
							<div class="flex gap-2">
								<button
									type="button"
									class="text-xs px-3 py-1.5 bg-danger-600 text-white rounded-md hover:bg-danger-700"
									:disabled="busy"
									@click="doMarkLost"
								>
									Mark lost
								</button>
								<button
									type="button"
									class="text-xs px-3 py-1.5 border border-ink-200 text-ink-600 rounded-md"
									@click="lostOpen = false"
								>
									Cancel
								</button>
							</div>
						</div>
					</div>
				</div>

				<!-- Details -->
				<div class="border border-ink-200 rounded-lg bg-white p-4">
					<h2
						class="text-[11px] font-semibold uppercase tracking-wider text-ink-700 mb-3"
					>
						Details
					</h2>
					<dl class="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
						<div>
							<dt class="text-xs text-ink-500">Contact person</dt>
							<dd class="text-ink-900">{{ lead.person || "—" }}</dd>
						</div>
						<div>
							<dt class="text-xs text-ink-500">Phone</dt>
							<dd class="text-ink-900 font-mono">{{ lead.phone || "—" }}</dd>
						</div>
						<div>
							<dt class="text-xs text-ink-500">Email</dt>
							<dd class="text-ink-900">{{ lead.email || "—" }}</dd>
						</div>
						<div>
							<dt class="text-xs text-ink-500">Source</dt>
							<dd class="text-ink-900">{{ lead.source || "—" }}</dd>
						</div>
						<div>
							<dt class="text-xs text-ink-500">Type</dt>
							<dd class="text-ink-900">{{ lead.type || "—" }}</dd>
						</div>
						<div>
							<dt class="text-xs text-ink-500">Owner</dt>
							<dd class="text-ink-900">{{ lead.owner || "—" }}</dd>
						</div>
					</dl>
				</div>

				<!-- Activity timeline -->
				<div class="border border-ink-200 rounded-lg bg-white p-4">
					<h2
						class="text-[11px] font-semibold uppercase tracking-wider text-ink-700 mb-3"
					>
						Activity
					</h2>
					<div v-if="canWrite" class="flex items-start gap-2 mb-4" data-tour="lead-add-note">
						<select
							v-model="noteType"
							class="text-xs px-2 py-1.5 border border-ink-200 rounded-md bg-white text-ink-700"
						>
							<option>Note</option>
							<option>Call</option>
							<option>Meeting</option>
							<option>Email</option>
						</select>
						<input
							v-model="noteText"
							type="text"
							placeholder="Log a note, call or meeting…"
							class="flex-1 text-sm px-2.5 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
							@keyup.enter="postNote"
						/>
						<button
							type="button"
							class="desk-save-btn"
							:disabled="busy || !noteText.trim()"
							@click="postNote"
						>
							Add
						</button>
					</div>
					<ul class="space-y-3">
						<li v-for="(t, i) in lead.timeline" :key="i" class="flex gap-3 text-sm">
							<div
								class="w-1.5 h-1.5 mt-1.5 rounded-full flex-shrink-0"
								:class="t.type === 'Comment' ? 'bg-brand-500' : 'bg-ink-300'"
							/>
							<div class="min-w-0">
								<div class="text-ink-800">{{ t.text }}</div>
								<div class="text-[11px] text-ink-400">
									{{ t.by }} · {{ fmtWhen(t.on) }}
								</div>
							</div>
						</li>
						<li
							v-if="!lead.timeline || !lead.timeline.length"
							class="text-sm text-ink-400"
						>
							No activity yet.
						</li>
					</ul>
				</div>
			</div>

			<!-- Right: assign + pipeline hint -->
			<div class="space-y-5">
				<div
					v-if="canWrite && lead.stage !== 'Lost'"
					class="border border-ink-200 rounded-lg bg-white p-4"
					data-tour="lead-assign"
				>
					<h2
						class="text-[11px] font-semibold uppercase tracking-wider text-ink-700 mb-3"
					>
						Owner
					</h2>
					<div class="text-sm text-ink-700 mb-2">{{ lead.owner || "Unassigned" }}</div>
					<div class="flex gap-2">
						<select
							v-model="assignee"
							class="flex-1 text-xs px-2 py-1.5 border border-ink-200 rounded-md bg-white text-ink-700"
						>
							<option value="">Assign to…</option>
							<option
								v-for="u in users"
								:key="u.email || u.name"
								:value="u.email || u.name"
							>
								{{ u.full_name || u.email || u.name }}
							</option>
						</select>
						<button
							type="button"
							class="desk-save-btn"
							:disabled="busy || !assignee"
							@click="doAssign"
						>
							Assign
						</button>
					</div>
				</div>

				<div
					class="border border-ink-200 rounded-lg bg-ink-50 p-4 text-xs text-ink-600 leading-relaxed"
				>
					<div class="font-semibold text-ink-700 mb-1">Pipeline</div>
					Lead → qualify → <span class="font-medium">convert to customer</span> → build
					the project's BOQ estimate → generate a
					<span class="font-medium">Quotation</span> from the priced BOQ → Sales Order.
				</div>
			</div>
		</div>
	</DeskPage>
</template>
