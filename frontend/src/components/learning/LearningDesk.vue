<script setup>
// The learning desk: course header, goal search, module list and lesson cards.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useLearningStore } from "@/stores/learning";
import { useDataStore } from "@/stores";
import { useConfirm } from "@/composables/useConfirm";
import { useFocusTrap } from "@/composables/useFocusTrap";
import ProgressRing from "@/components/learning/ProgressRing.vue";
import LessonCard from "@/components/learning/LessonCard.vue";

const learning = useLearningStore();
const data = useDataStore();
const route = useRoute();
const router = useRouter();
const confirm = useConfirm();

const panel = ref(null);
const query = ref("");
const open = computed(() => learning.deskOpen);
useFocusTrap(panel, () => open.value, { onEscape: () => learning.closeDesk() });

watch(open, (v) => {
	if (v) {
		query.value = "";
		if (!learning.selectedModule)
			learning.selectedModule = learning.catalog.modules[0]?.id || null;
	}
});

const modules = computed(() => learning.catalog.modules);
const current = computed(
	() => learning.moduleById(learning.selectedModule) || modules.value[0] || null
);
const results = computed(() => learning.search(query.value));
const p = computed(() => learning.profile);
const latestBadge = computed(() => learning.badges[learning.badges.length - 1]?.badge || null);
const companyName = computed(() => data.currentCompany?.name || "your company");

function lessonNumber(moduleId, lessonId) {
	const m = learning.moduleById(moduleId);
	return (m?.lessons.findIndex((l) => l.id === lessonId) ?? -1) + 1;
}

async function start(lessonId, mode) {
	if (mode === "Try") {
		const ok = await confirm({
			title: "Try it creates real records",
			message: `This lesson runs in the live app. Anything you save is a real record in ${companyName.value}. You can keep it or delete it afterwards.`,
			confirmLabel: "Start the lesson",
		});
		if (!ok) return;
	}
	await learning.start(lessonId, mode, route.path);
}

async function reset() {
	const ok = await confirm({
		title: "Reset your learning progress?",
		message:
			"This clears your XP, badges and lesson progress. Records you made during lessons are kept.",
		confirmLabel: "Reset progress",
		destructive: true,
	});
	if (ok) await learning.reset();
}

function openCertificate() {
	learning.closeDesk();
	router.push({ name: "learning-certificate" });
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 z-[65] bg-ink-900/40 flex items-center justify-center p-3 sm:p-6 print:hidden"
			@click.self="learning.closeDesk()"
		>
			<div
				ref="panel"
				role="dialog"
				aria-modal="true"
				aria-labelledby="learning-desk-title"
				data-test="learning-desk"
				tabindex="-1"
				class="bg-white border border-ink-200 shadow-fp-lg w-full max-w-5xl max-h-[92vh] flex flex-col outline-none"
				style="border-radius: 14px"
			>
				<!-- Header -->
				<header
					class="px-5 py-4 border-b border-ink-200 flex flex-wrap items-center gap-4"
				>
					<ProgressRing
						:percent="learning.percentDone"
						:label="p.level"
						:size="48"
						:aria-label="`${learning.counts.done} of ${learning.counts.total} lessons done`"
					/>
					<div class="flex-1 min-w-[12rem]">
						<h2 id="learning-desk-title" class="text-base font-semibold text-ink-900">
							Learning desk
						</h2>
						<p class="text-xs text-ink-600">
							{{ learning.counts.done }} of {{ learning.counts.total }} lessons ·
							{{ p.total_xp }} XP · level
							{{ p.level }}
						</p>
					</div>
					<span
						v-if="latestBadge"
						class="text-[11px] px-2 py-0.5 rounded-full bg-brand-50 text-brand-700 border border-brand-200"
						>🏅 {{ latestBadge }}</span
					>
					<label
						class="inline-flex items-start gap-2 text-xs text-ink-700 cursor-pointer max-w-[15rem]"
					>
						<input
							type="checkbox"
							class="accent-brand-600 mt-0.5"
							data-test="open-on-start"
							:checked="!!p.open_on_start"
							@change="
								learning.setPref('open_on_start', $event.target.checked ? 1 : 0)
							"
						/>
						<span>
							Open this on start
							<span v-if="!p.open_on_start" class="block text-[10px] text-ink-500"
								>Persists — this desk will not open itself again.</span
							>
						</span>
					</label>
					<button
						type="button"
						class="text-ink-500 hover:text-ink-900 text-xl leading-none px-1"
						aria-label="Close the learning desk"
						data-test="close-learning-desk"
						@click="learning.closeDesk()"
					>
						×
					</button>
				</header>

				<!-- Goal search -->
				<div class="px-5 pt-4">
					<label for="learning-goal" class="sr-only">What are you trying to do?</label>
					<input
						id="learning-goal"
						v-model="query"
						data-autofocus
						data-test="learning-search"
						type="search"
						autocomplete="off"
						class="desk-input w-full"
						placeholder="What are you trying to do? e.g. raise a purchase order."
					/>
				</div>

				<div class="flex-1 min-h-0 overflow-y-auto px-5 py-4">
					<!-- Search results -->
					<section
						v-if="query.trim().length >= 2"
						aria-live="polite"
						aria-label="Matching lessons"
					>
						<p v-if="!results.length" class="text-sm text-ink-600">
							No lesson matches that yet. Try words like "rate", "invoice" or
							"attendance".
						</p>
						<div
							v-else
							class="grid grid-cols-1 md:grid-cols-2 gap-3"
							data-test="learning-results"
						>
							<LessonCard
								v-for="r in results"
								:key="r.lesson.id"
								:lesson="r.lesson"
								:number="lessonNumber(r.module.id, r.lesson.id)"
								:module-name="r.module.name"
								@start="start"
							/>
						</div>
					</section>

					<!-- Modules -->
					<div v-else class="flex flex-col md:flex-row gap-5">
						<nav class="md:w-56 flex-shrink-0" aria-label="Modules">
							<ul class="space-y-1">
								<li v-for="m in modules" :key="m.id">
									<button
										type="button"
										:data-test="`module-${m.id}`"
										class="w-full flex items-center justify-between px-3 py-2 text-sm rounded-md text-left"
										:class="
											current?.id === m.id
												? 'bg-brand-50 text-brand-700 font-medium'
												: 'text-ink-700 hover:bg-ink-50'
										"
										:aria-current="current?.id === m.id ? 'true' : null"
										@click="learning.selectedModule = m.id"
									>
										<span>{{ m.name }}</span>
										<span class="text-[11px] text-ink-500 tabular-nums"
											>{{ learning.counts.modules[m.id]?.done || 0 }}/{{
												m.lessons.length
											}}</span
										>
									</button>
								</li>
							</ul>
						</nav>
						<section
							v-if="current"
							class="flex-1 min-w-0"
							:aria-labelledby="`module-title-${current.id}`"
						>
							<div class="flex items-baseline justify-between gap-3 mb-1">
								<h3
									:id="`module-title-${current.id}`"
									class="text-base font-semibold text-ink-900"
								>
									{{ current.title }}
								</h3>
								<span class="text-xs text-ink-500 tabular-nums"
									>{{ learning.counts.modules[current.id]?.done || 0 }}/{{
										current.lessons.length
									}}</span
								>
							</div>
							<p class="text-xs text-ink-600 mb-4">{{ current.outcome }}</p>
							<div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
								<LessonCard
									v-for="(l, i) in current.lessons"
									:key="l.id"
									:lesson="l"
									:number="i + 1"
									@start="start"
								/>
							</div>
						</section>
					</div>
				</div>

				<!-- Footer -->
				<footer
					class="px-5 py-3 border-t border-ink-200 flex flex-wrap items-center gap-4"
				>
					<div class="flex items-center gap-2 min-w-[12rem] flex-1">
						<div
							class="h-1.5 flex-1 bg-ink-100 rounded-full overflow-hidden"
							role="progressbar"
							aria-label="Course progress"
							aria-valuemin="0"
							:aria-valuemax="learning.counts.total"
							:aria-valuenow="learning.counts.done"
						>
							<div
								class="h-full bg-brand-600"
								:style="{ width: `${learning.percentDone}%` }"
							/>
						</div>
						<span class="text-xs text-ink-600 tabular-nums" data-test="course-count"
							>{{ learning.counts.done }}/{{ learning.counts.total }}</span
						>
					</div>
					<button
						v-if="p.certified"
						type="button"
						class="text-xs font-medium text-brand-700 hover:underline"
						data-test="open-certificate"
						@click="openCertificate"
					>
						View your certificate
					</button>
					<span v-else class="text-[11px] text-ink-500"
						>Finish all {{ learning.counts.total }} lessons to unlock your
						certificate.</span
					>
					<label
						class="inline-flex items-center gap-1.5 text-xs text-ink-700 cursor-pointer"
					>
						<input
							type="checkbox"
							class="accent-brand-600"
							:checked="!!p.sound"
							@change="learning.setPref('sound', $event.target.checked ? 1 : 0)"
						/>
						Sound
					</label>
					<label
						class="inline-flex items-center gap-1.5 text-xs text-ink-700 cursor-pointer"
					>
						<input
							type="checkbox"
							class="accent-brand-600"
							:checked="!!p.read_aloud"
							@change="learning.setPref('read_aloud', $event.target.checked ? 1 : 0)"
						/>
						Read aloud
					</label>
					<button
						type="button"
						data-test="reset-learning"
						class="text-xs text-red-600 hover:text-red-700 hover:underline"
						@click="reset"
					>
						Reset progress
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
