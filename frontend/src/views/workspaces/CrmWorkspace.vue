<script setup>
// CRM workspace landing — the pipeline that precedes estimation. A greeting strip, a lead
// pipeline funnel (counts per stage), and shortcut tiles to Leads and Quotations. Mirrors the
// other workspace landings (SubcontractWorkspace) in layout and palette.

import { computed, ref, onMounted } from "vue";
import { RouterLink } from "vue-router";
import WorkspaceShortcut from "@/components/WorkspaceShortcut.vue";
import { pipelineSummary } from "@/data/crmApi";

const today = computed(() => {
	const d = new Date();
	return d.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric" });
});

const shortcuts = [
	{ label: "Leads", icon: "users-2", to: "/crm/leads" },
	{ label: "Quotations", icon: "file-text", to: "/crm/quotations" },
	{ label: "Customers", icon: "users-2", to: "/project-finance" },
];

const STAGE_META = {
	New: { label: "New", class: "bg-ink-100 text-ink-700" },
	Contacted: { label: "Contacted", class: "bg-info-50 text-info-700" },
	Qualified: { label: "Qualified", class: "bg-warning-50 text-warning-700" },
	Converted: { label: "Converted", class: "bg-brand-100 text-brand-700" },
	Lost: { label: "Lost", class: "bg-danger-50 text-danger-700" },
};

const summary = ref(null);
const loading = ref(true);
onMounted(async () => {
	try {
		summary.value = await pipelineSummary();
	} catch {
		summary.value = null;
	} finally {
		loading.value = false;
	}
});

const funnel = computed(() => {
	if (!summary.value) return [];
	return summary.value.stages.map((s) => ({
		key: s,
		count: summary.value.counts[s] || 0,
		...(STAGE_META[s] || { label: s, class: "bg-ink-100 text-ink-700" }),
	}));
});
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<div class="mb-6">
				<div class="text-xs text-ink-500 mb-1">{{ today }}</div>
				<h1 class="text-2xl font-semibold text-ink-900">CRM</h1>
				<p class="text-sm text-ink-500 mt-1">
					Capture a lead, qualify it, convert it to a customer, and quote from the
					estimate — the pipeline before estimation.
				</p>
			</div>

			<!-- Pipeline funnel -->
			<div class="mb-6">
				<div class="flex items-center justify-between mb-2">
					<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700">
						Lead pipeline
					</h2>
					<RouterLink to="/crm/leads" class="desk-link text-xs">All leads →</RouterLink>
				</div>
				<div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
					<RouterLink
						v-for="f in funnel"
						:key="f.key"
						:to="`/crm/leads?stage=${f.key}`"
						class="block border border-ink-200 hover:border-brand-400 hover:shadow-sm rounded-lg p-3 transition-all"
					>
						<div class="text-2xl font-semibold text-ink-900">{{ f.count }}</div>
						<div class="mt-1">
							<span class="text-[11px] px-1.5 py-0.5 rounded" :class="f.class">{{
								f.label
							}}</span>
						</div>
					</RouterLink>
					<div v-if="!funnel.length" class="col-span-full text-sm text-ink-500 py-2">
						{{ loading ? "Loading pipeline…" : "No leads yet." }}
					</div>
				</div>
			</div>

			<!-- Shortcuts grid -->
			<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
				<WorkspaceShortcut
					v-for="sc in shortcuts"
					:key="sc.label"
					:icon="sc.icon"
					:label="sc.label"
					:to="sc.to"
				/>
			</div>
		</div>
	</div>
</template>
