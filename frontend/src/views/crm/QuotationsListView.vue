<script setup>
// Quotations list — the client offers generated from priced BOQs. Each links back to its
// Customer, Project and BOQ.

import { computed, ref, onMounted } from "vue";
import { useRouter, RouterLink } from "vue-router";
import { listQuotations } from "@/data/crmApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskLink from "@/components/desk/DeskLink.vue";

const router = useRouter();
const quotations = ref([]);
const loading = ref(true);
const search = ref("");

async function load() {
	loading.value = true;
	try {
		quotations.value = await listQuotations();
	} finally {
		loading.value = false;
	}
}
onMounted(load);

const rows = computed(() => {
	const q = search.value.trim().toLowerCase();
	if (!q) return quotations.value;
	return quotations.value.filter((r) =>
		`${r.id} ${r.customer} ${r.project} ${r.boq}`.toLowerCase().includes(q),
	);
});

function money(v, currency) {
	try {
		return new Intl.NumberFormat("en-US", {
			style: "currency",
			currency: currency || "QAR",
			maximumFractionDigits: 0,
		}).format(v || 0);
	} catch {
		return `${currency || ""} ${Math.round(v || 0).toLocaleString()}`;
	}
}

const columns = [
	{ key: "id", label: "ID" },
	{ key: "customer", label: "Customer" },
	{ key: "project", label: "Project" },
	{ key: "total", label: "Total" },
	{ key: "status", label: "Status" },
	{ key: "date", label: "Date" },
];

const breadcrumbs = [
	{ label: "MaxPro Suite", to: "/" },
	{ label: "CRM", to: "/crm" },
	{ label: "Quotations" },
];

function onRowClick(row) {
	router.push(`/crm/quotations/${row.id}`);
}
</script>

<template>
	<DeskPage title="Quotations" :breadcrumbs="breadcrumbs">
		<DeskList
			v-model="search"
			:rows="rows"
			:columns="columns"
			row-key="id"
			search-placeholder="Search customer, project, BOQ…"
			@row-click="onRowClick"
		>
			<template #cell-id="{ row }">
				<DeskLink
					:to="`/crm/quotations/${row.id}`"
					class="font-mono text-xs"
					@click.stop
					>{{ row.id }}</DeskLink
				>
			</template>
			<template #cell-customer="{ row }">
				<span class="text-ink-900 font-medium">{{ row.customer }}</span>
			</template>
			<template #cell-project="{ row }">
				<span v-if="row.project" class="text-xs text-ink-700">{{ row.project }}</span>
				<span v-else class="text-ink-300">—</span>
			</template>
			<template #cell-total="{ row }">
				<span class="text-xs font-mono text-ink-900">{{
					money(row.total, row.currency)
				}}</span>
			</template>
			<template #cell-status="{ row }">
				<span class="text-[11px] px-1.5 py-0.5 rounded bg-ink-100 text-ink-700">{{
					row.status
				}}</span>
			</template>
			<template #cell-date="{ row }">
				<span class="text-xs text-ink-500">{{ row.date || "—" }}</span>
			</template>
			<template #empty>
				<div class="text-sm text-ink-500">
					{{
						loading
							? "Loading quotations…"
							: "No quotations yet — create one from an approved BOQ."
					}}
				</div>
			</template>
		</DeskList>
	</DeskPage>
</template>
