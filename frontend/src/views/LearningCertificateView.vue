<script setup>
// Printable course certificate with the subscription discount claim code.
import { onMounted, ref } from "vue";
import { getCertificate } from "@/data/learningApi";
import { usePageTitle } from "@/composables/usePageTitle";
import { fmtDate } from "@/utils/format";

usePageTitle("Learning certificate");

const cert = ref(null);
const error = ref("");
const loading = ref(true);

onMounted(async () => {
	try {
		cert.value = await getCertificate();
	} catch (e) {
		error.value = e.message;
	} finally {
		loading.value = false;
	}
});

function print() {
	window.print();
}
</script>

<template>
	<div class="min-h-full bg-ink-50 px-4 py-8 print:bg-white print:p-0">
		<div v-if="loading" class="text-sm text-ink-500 text-center">
			Loading your certificate…
		</div>
		<div
			v-else-if="error"
			class="max-w-lg mx-auto bg-white border border-ink-200 p-6 text-center"
			style="border-radius: 12px"
			data-test="certificate-locked"
		>
			<h1 class="text-base font-semibold text-ink-900">Certificate locked</h1>
			<p class="text-sm text-ink-600 mt-2">{{ error }}</p>
		</div>
		<div v-else class="max-w-3xl mx-auto">
			<div class="flex justify-end mb-3 print:hidden">
				<button type="button" class="desk-save-btn" @click="print">
					Print or save as PDF
				</button>
			</div>
			<article
				data-test="certificate"
				class="bg-white border-4 border-double border-brand-600 px-10 py-12 text-center"
				style="border-radius: 6px"
			>
				<p class="text-[11px] uppercase tracking-[0.3em] text-brand-700">
					Certificate of completion
				</p>
				<h1 class="text-3xl font-semibold text-ink-900 mt-6">{{ cert.full_name }}</h1>
				<p class="text-sm text-ink-600 mt-4">
					has completed all {{ cert.lessons }} lessons of the
				</p>
				<p class="text-xl font-semibold text-ink-900 mt-1">{{ cert.course }}</p>
				<p class="text-sm text-ink-600 mt-1">
					{{ cert.total_xp }} XP · level {{ cert.level
					}}<template v-if="cert.company"> · {{ cert.company }}</template>
				</p>
				<p class="text-sm text-ink-600 mt-6">Awarded {{ fmtDate(cert.certified_on) }}</p>
				<div
					class="mt-10 inline-block border border-ink-300 px-6 py-3"
					style="border-radius: 8px"
				>
					<p class="text-[10px] uppercase tracking-wider text-ink-500">
						Subscription discount claim code
					</p>
					<p
						class="text-lg font-mono font-semibold text-ink-900 tracking-wider mt-1"
						data-test="claim-code"
					>
						{{ cert.claim_code }}
					</p>
				</div>
				<p class="text-[11px] text-ink-500 mt-3">
					Quote this code when you renew to claim your discount.
				</p>
			</article>
		</div>
	</div>
</template>
