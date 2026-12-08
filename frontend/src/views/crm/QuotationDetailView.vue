<script setup>
// Quotation detail — the client offer built from a priced BOQ. Shows the line(s), the total,
// and links back to the Customer / Project / BOQ and on to the Sales Order.

import { ref, computed, onMounted } from "vue";
import { useRoute, RouterLink } from "vue-router";
import { showToast } from "@/utils/appToast";
import { getQuotation } from "@/data/crmApi";
import DeskPage from "@/components/desk/DeskPage.vue";

const route = useRoute();
const name = computed(() => route.params.id);
const q = ref(null);
const loading = ref(true);

onMounted(async () => {
	try {
		q.value = await getQuotation(name.value);
	} catch (err) {
		showToast(err.message || "Could not load quotation", "error");
	} finally {
		loading.value = false;
	}
});

function money(v) {
	const cur = q.value?.currency || "QAR";
	try {
		return new Intl.NumberFormat("en-US", { style: "currency", currency: cur }).format(v || 0);
	} catch {
		return `${cur} ${(v || 0).toLocaleString()}`;
	}
}

const breadcrumbs = computed(() => [
	{ label: "MaxPro Suite", to: "/" },
	{ label: "CRM", to: "/crm" },
	{ label: "Quotations", to: "/crm/quotations" },
	{ label: name.value },
]);
</script>

<template>
	<DeskPage :title="`Quotation ${name}`" :breadcrumbs="breadcrumbs">
		<div v-if="loading" class="text-sm text-ink-500 py-6">Loading quotation…</div>
		<div v-else-if="!q" class="text-sm text-ink-500 py-6">Quotation not found.</div>
		<div v-else class="space-y-5 max-w-3xl">
			<div class="border border-ink-200 rounded-lg bg-white p-4">
				<div class="flex items-center justify-between flex-wrap gap-3">
					<div>
						<div class="text-lg font-semibold text-ink-900">{{ q.customer }}</div>
						<div class="text-xs text-ink-500 mt-0.5">
							{{ q.date
							}}<span v-if="q.validTill"> · valid till {{ q.validTill }}</span>
						</div>
					</div>
					<span class="text-[11px] px-2 py-0.5 rounded bg-ink-100 text-ink-700">{{
						q.status
					}}</span>
				</div>
				<div class="mt-4 flex flex-wrap gap-x-6 gap-y-1 text-sm">
					<RouterLink v-if="q.project" :to="`/projects/${q.project}`" class="desk-link"
						>Project {{ q.project }}</RouterLink
					>
					<RouterLink v-if="q.boq" :to="`/boq/${q.boq}`" class="desk-link"
						>BOQ {{ q.boq }}</RouterLink
					>
					<RouterLink
						v-if="q.salesOrder"
						:to="`/records/Sales Order/${q.salesOrder}`"
						class="desk-link"
						>Sales Order {{ q.salesOrder }}</RouterLink
					>
				</div>
			</div>

			<div class="border border-ink-200 rounded-lg bg-white overflow-hidden">
				<table class="w-full text-sm">
					<thead>
						<tr class="bg-ink-50 text-ink-600 text-xs">
							<th class="text-left font-medium px-4 py-2">Description</th>
							<th class="text-right font-medium px-4 py-2">Qty</th>
							<th class="text-right font-medium px-4 py-2">Rate</th>
							<th class="text-right font-medium px-4 py-2">Amount</th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="(it, i) in q.items" :key="i" class="border-t border-ink-100">
							<td class="px-4 py-2 text-ink-800">{{ it.description }}</td>
							<td class="px-4 py-2 text-right font-mono text-ink-700">
								{{ it.qty }}
							</td>
							<td class="px-4 py-2 text-right font-mono text-ink-700">
								{{ money(it.rate) }}
							</td>
							<td class="px-4 py-2 text-right font-mono text-ink-900">
								{{ money(it.amount) }}
							</td>
						</tr>
					</tbody>
					<tfoot>
						<tr class="border-t border-ink-200 bg-ink-50">
							<td
								colspan="3"
								class="px-4 py-2 text-right text-xs font-semibold text-ink-600"
							>
								Total
							</td>
							<td class="px-4 py-2 text-right font-mono font-semibold text-ink-900">
								{{ money(q.total) }}
							</td>
						</tr>
					</tfoot>
				</table>
			</div>
		</div>
	</DeskPage>
</template>
