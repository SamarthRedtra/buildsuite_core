<script setup>
// Leads list — Desk-styled, mirrors the Subcontractors master. Stage filter (New / Contacted /
// Qualified / Converted / Lost), "my leads" toggle, and search. A lead's stage drives the pill.

import { computed, ref, onMounted, watch } from "vue";
import { useRouter, useRoute, RouterLink } from "vue-router";
import { usePermissions } from "@/composables/usePermissions";
import { listLeads } from "@/data/crmApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskLink from "@/components/desk/DeskLink.vue";

const router = useRouter();
const route = useRoute();
const { canCreate } = usePermissions();

const STAGES = ["New", "Contacted", "Qualified", "Converted", "Lost"];
const STAGE_CLASS = {
	New: "bg-ink-100 text-ink-700",
	Contacted: "bg-info-50 text-info-700",
	Qualified: "bg-warning-50 text-warning-700",
	Converted: "bg-brand-100 text-brand-700",
	Lost: "bg-danger-50 text-danger-700",
};

const leads = ref([]);
const loading = ref(true);
const stageFilter = ref(
	route.query.stage && STAGES.includes(route.query.stage) ? route.query.stage : "",
);
const mine = ref(false);
const search = ref("");

async function load() {
	loading.value = true;
	try {
		leads.value = await listLeads({ mine: mine.value });
	} finally {
		loading.value = false;
	}
}
onMounted(load);
watch(mine, load);
watch(
	() => route.query.stage,
	(s) => {
		stageFilter.value = s && STAGES.includes(s) ? s : "";
	},
);

const rows = computed(() => {
	let data = leads.value;
	if (stageFilter.value) data = data.filter((l) => l.stage === stageFilter.value);
	const q = search.value.trim().toLowerCase();
	if (q)
		data = data.filter((l) =>
			`${l.organization} ${l.person} ${l.email} ${l.phone}`.toLowerCase().includes(q),
		);
	return data;
});

const columns = [
	{ key: "id", label: "ID" },
	{ key: "organization", label: "Organization" },
	{ key: "person", label: "Contact" },
	{ key: "phone", label: "Phone" },
	{ key: "source", label: "Source" },
	{ key: "stage", label: "Stage" },
	{ key: "owner", label: "Owner" },
];

const breadcrumbs = [
	{ label: "MaxPro Suite", to: "/" },
	{ label: "CRM", to: "/crm" },
	{ label: "Leads" },
];

function onRowClick(row) {
	router.push(`/crm/leads/${row.id}`);
}
function setStageFilter(s) {
	stageFilter.value = stageFilter.value === s ? "" : s;
}
</script>

<template>
	<DeskPage title="Leads" :breadcrumbs="breadcrumbs">
		<template #actions>
			<label
				class="flex items-center gap-1.5 text-xs text-ink-600 px-2 py-1.5 border border-ink-200 rounded-md cursor-pointer select-none"
			>
				<input v-model="mine" type="checkbox" class="accent-brand-600" /> My leads
			</label>
			<RouterLink v-if="canCreate('lead')" to="/crm/leads/new" class="desk-save-btn"
				>+ New lead</RouterLink
			>
		</template>

		<!-- Stage tabs -->
		<div class="flex flex-wrap gap-1.5 mb-3">
			<button
				type="button"
				class="text-xs px-2.5 py-1 rounded-full border transition-colors"
				:class="
					!stageFilter
						? 'bg-ink-900 text-white border-ink-900'
						: 'bg-white text-ink-600 border-ink-200 hover:border-ink-400'
				"
				@click="stageFilter = ''"
			>
				All
			</button>
			<button
				v-for="s in STAGES"
				:key="s"
				type="button"
				class="text-xs px-2.5 py-1 rounded-full border transition-colors"
				:class="
					stageFilter === s
						? 'bg-ink-900 text-white border-ink-900'
						: 'bg-white text-ink-600 border-ink-200 hover:border-ink-400'
				"
				@click="setStageFilter(s)"
			>
				{{ s }}
			</button>
		</div>

		<DeskList
			v-model="search"
			:rows="rows"
			:columns="columns"
			row-key="id"
			search-placeholder="Search organization, contact, email…"
			@row-click="onRowClick"
		>
			<template #cell-id="{ row }">
				<DeskLink :to="`/crm/leads/${row.id}`" class="font-mono text-xs" @click.stop>{{
					row.id
				}}</DeskLink>
			</template>
			<template #cell-organization="{ row }">
				<span class="text-ink-900 font-medium">{{ row.organization }}</span>
			</template>
			<template #cell-person="{ row }">
				<span v-if="row.person" class="text-xs text-ink-700">{{ row.person }}</span>
				<span v-else class="text-ink-300">—</span>
			</template>
			<template #cell-phone="{ row }">
				<span v-if="row.phone" class="text-xs font-mono text-ink-700">{{
					row.phone
				}}</span>
				<span v-else class="text-ink-300">—</span>
			</template>
			<template #cell-source="{ row }">
				<span
					v-if="row.source"
					class="text-[11px] px-1.5 py-0.5 bg-ink-100 text-ink-700 rounded"
					>{{ row.source }}</span
				>
				<span v-else class="text-ink-300">—</span>
			</template>
			<template #cell-stage="{ row }">
				<span
					class="text-[11px] px-1.5 py-0.5 rounded"
					:class="STAGE_CLASS[row.stage] || 'bg-ink-100 text-ink-700'"
					>{{ row.stage }}</span
				>
			</template>
			<template #cell-owner="{ row }">
				<span v-if="row.owner" class="text-xs text-ink-600">{{ row.owner }}</span>
				<span v-else class="text-ink-300">—</span>
			</template>

			<template #empty>
				<div class="text-sm text-ink-500">
					{{ loading ? "Loading leads…" : "No leads here yet." }}
					<RouterLink
						v-if="!loading && canCreate('lead')"
						to="/crm/leads/new"
						class="desk-link"
						>Add one →</RouterLink
					>
				</div>
			</template>
		</DeskList>
	</DeskPage>
</template>
