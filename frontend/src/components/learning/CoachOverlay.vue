<script setup>
// The coach: a panel that walks the user through the active lesson's steps on the real
// app, with an optional spotlight on the element the current step is about.
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useLearningStore } from "@/stores/learning";
import ProgressRing from "@/components/learning/ProgressRing.vue";

const learning = useLearningStore();
const route = useRoute();
const router = useRouter();

const lesson = computed(() => learning.activeLesson);
const step = computed(() => learning.activeStep);
const module = computed(() => (lesson.value ? learning.moduleById(lesson.value.module) : null));
const visible = computed(
	() => learning.loaded && learning.profile.learning_mode && lesson.value && !learning.deskOpen
);
const celebrating = computed(
	() =>
		learning.loaded &&
		learning.profile.learning_mode &&
		!lesson.value &&
		learning.celebrate &&
		!learning.deskOpen
);
const doneCount = computed(() => learning.activeDone.length);
const total = computed(() => lesson.value?.steps.length || 0);
const help = computed(() => learning.helpLevel);
const recentXp = ref(null);
const minimised = ref(false);

const onStepScreen = computed(() => {
	const target = step.value?.route;
	return target ? learning.pathMatches(route.path, target) : false;
});

watch(
	() => learning.lastCompleted?.at,
	() => {
		if (!learning.lastCompleted) return;
		recentXp.value = learning.lastCompleted.xp;
		setTimeout(() => (recentXp.value = null), 2500);
	}
);

function takeMeThere() {
	if (step.value?.route) router.push(step.value.route);
}

function nextLesson() {
	const done = (id) => learning.lessonStatus(id) === "Done";
	const all = learning.lessonList;
	const last = all.findIndex((l) => l.title === learning.celebrate?.lesson);
	return all.slice(last + 1).find((l) => !done(l.id)) || all.find((l) => !done(l.id)) || null;
}

async function startNext() {
	const next = nextLesson();
	learning.celebrate = null;
	if (next) await learning.start(next.id, "Watch", route.path);
	else learning.openDesk();
}

// --- spotlight ---------------------------------------------------------------------------
const spot = ref(null);
let spotTimer = null;

function findTarget() {
	const s = step.value;
	if (!s) return null;
	const ids = [
		s.target,
		s.route && `tile:${s.route}`,
		module.value?.workspace && `nav:${module.value.workspace}`,
	];
	for (const id of ids.filter(Boolean)) {
		for (const el of document.querySelectorAll(`[data-tour="${CSS.escape(id)}"]`)) {
			const r = el.getBoundingClientRect();
			if (r.width > 0 && r.height > 0) return r;
		}
	}
	return null;
}

function updateSpot() {
	if (
		!visible.value ||
		minimised.value ||
		help.value !== "Full" ||
		learning.profile.active_mode !== "Watch"
	) {
		spot.value = null;
		return;
	}
	const r = findTarget();
	spot.value = r
		? { top: r.top - 6, left: r.left - 6, width: r.width + 12, height: r.height + 12 }
		: null;
}

onMounted(() => {
	spotTimer = setInterval(updateSpot, 400);
	window.addEventListener("resize", updateSpot);
	window.addEventListener("scroll", updateSpot, true);
});
onBeforeUnmount(() => {
	clearInterval(spotTimer);
	window.removeEventListener("resize", updateSpot);
	window.removeEventListener("scroll", updateSpot, true);
});
</script>

<template>
	<Teleport to="body">
		<!-- Spotlight: a ring around the step's target. Clicks pass straight through. -->
		<div
			v-if="spot"
			aria-hidden="true"
			class="fixed z-[61] pointer-events-none rounded-lg ring-2 ring-brand-500 transition-all duration-200 print:hidden"
			:style="{
				top: `${spot.top}px`,
				left: `${spot.left}px`,
				width: `${spot.width}px`,
				height: `${spot.height}px`,
				boxShadow: '0 0 0 9999px rgba(15, 23, 42, 0.28)',
			}"
		/>

		<!-- Coach panel -->
		<aside
			v-if="visible"
			data-test="coach-overlay"
			role="complementary"
			:aria-label="`Lesson: ${lesson.title}`"
			class="fixed bottom-4 right-4 z-[62] w-[22rem] max-w-[calc(100vw-2rem)] bg-white border border-ink-200 shadow-fp-lg print:hidden"
			style="border-radius: 12px"
		>
			<header class="flex items-center gap-3 px-4 py-3 border-b border-ink-200">
				<ProgressRing
					:percent="total ? (doneCount / total) * 100 : 0"
					:label="`${doneCount}/${total}`"
					:size="38"
					:aria-label="`${doneCount} of ${total} steps done`"
				/>
				<div class="flex-1 min-w-0">
					<div class="text-[10px] uppercase tracking-wider text-ink-500">
						{{ module?.name }} ·
						{{ learning.profile.active_mode === "Try" ? "Try it" : "Watch first" }}
					</div>
					<div class="text-sm font-semibold text-ink-900 truncate">
						{{ lesson.title }}
					</div>
				</div>
				<span
					v-if="recentXp"
					class="text-xs font-semibold text-brand-700 bg-brand-50 border border-brand-200 px-1.5 py-0.5 rounded-full"
					role="status"
					>+{{ recentXp }} XP</span
				>
				<button
					type="button"
					class="p-1 text-ink-400 hover:text-ink-700 rounded"
					:aria-label="
						minimised ? 'Expand the lesson panel' : 'Minimise the lesson panel'
					"
					:aria-expanded="minimised ? 'false' : 'true'"
					@click="minimised = !minimised"
				>
					<svg
						class="w-4 h-4"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2"
						aria-hidden="true"
					>
						<path v-if="minimised" d="m6 15 6-6 6 6" />
						<path v-else d="m6 9 6 6 6-6" />
					</svg>
				</button>
			</header>

			<div v-if="!minimised" class="px-4 py-3">
				<div v-if="step" aria-live="polite">
					<div class="flex items-start justify-between gap-2">
						<h3
							class="text-sm font-semibold text-ink-900"
							data-test="coach-step-title"
						>
							Step {{ learning.activeStepIndex + 1 }}: {{ step.title }}
						</h3>
						<span class="text-[11px] font-medium text-brand-700 whitespace-nowrap"
							>+{{ step.xp }} XP</span
						>
					</div>
					<p v-if="help !== 'Off'" class="text-xs text-ink-700 mt-1 leading-relaxed">
						{{ step.instruction }}
					</p>
					<p
						v-if="learning.hintOpen"
						class="text-xs text-ink-600 mt-2 px-2.5 py-2 bg-ink-50 rounded-md"
						data-test="coach-hint"
					>
						💡 {{ step.hint }}
					</p>
					<p
						v-if="learning.waitingOnRecord"
						class="text-[11px] text-ink-500 mt-2 flex items-center gap-1.5"
					>
						<span
							class="inline-block w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse"
							aria-hidden="true"
						/>
						Waiting for you to do this in the app…
					</p>
					<div class="flex flex-wrap items-center gap-2 mt-3">
						<button
							v-if="help !== 'Off'"
							type="button"
							class="text-xs text-ink-700 px-2.5 py-1 border border-ink-200 rounded-md hover:bg-ink-50"
							:aria-expanded="learning.hintOpen ? 'true' : 'false'"
							data-test="coach-show-hint"
							@click="learning.hintOpen = !learning.hintOpen"
						>
							{{ learning.hintOpen ? "Hide the hint" : "Show a hint" }}
						</button>
						<button
							v-if="step.route && !onStepScreen"
							type="button"
							class="desk-save-btn"
							data-test="coach-take-me-there"
							@click="takeMeThere"
						>
							Take me there
						</button>
					</div>
				</div>

				<ol class="mt-3 space-y-1" aria-label="Lesson steps">
					<li
						v-for="(s, i) in lesson.steps"
						:key="s.id"
						class="flex items-center gap-2 text-[11px]"
						:class="
							learning.activeDone.includes(s.id)
								? 'text-ink-500'
								: s.id === step?.id
								? 'text-ink-900 font-medium'
								: 'text-ink-600'
						"
					>
						<span
							class="w-4 h-4 rounded-full flex items-center justify-center text-[9px] flex-shrink-0"
							:class="
								learning.activeDone.includes(s.id)
									? 'bg-brand-600 text-white'
									: 'border border-ink-300'
							"
							aria-hidden="true"
							>{{ learning.activeDone.includes(s.id) ? "✓" : i + 1 }}</span
						>
						<span :class="learning.activeDone.includes(s.id) ? 'line-through' : ''">{{
							s.title
						}}</span>
						<span class="sr-only">{{
							learning.activeDone.includes(s.id) ? "(done)" : ""
						}}</span>
					</li>
				</ol>
			</div>

			<footer
				v-if="!minimised"
				class="px-4 py-2.5 border-t border-ink-200 flex items-center gap-2"
			>
				<button
					type="button"
					class="text-xs text-ink-700 hover:text-ink-900"
					@click="learning.openDesk(lesson.module)"
				>
					All lessons
				</button>
				<div
					class="mx-auto flex items-center rounded-md border border-ink-200 overflow-hidden"
					role="group"
					aria-label="Help"
				>
					<button
						v-for="lvl in ['Full', 'Brief', 'Off']"
						:key="lvl"
						type="button"
						class="text-[11px] px-2 py-0.5"
						:class="
							help === lvl ? 'bg-ink-900 text-white' : 'text-ink-600 hover:bg-ink-50'
						"
						:aria-pressed="help === lvl ? 'true' : 'false'"
						@click="learning.setPref('help_level', lvl)"
					>
						{{ lvl }}
					</button>
				</div>
				<button
					type="button"
					class="text-xs text-red-600 hover:text-red-700"
					data-test="coach-leave"
					@click="learning.leave()"
				>
					Leave lesson
				</button>
			</footer>
		</aside>

		<!-- Lesson complete -->
		<aside
			v-if="celebrating"
			data-test="lesson-complete"
			role="status"
			class="fixed bottom-4 right-4 z-[62] w-80 bg-white border border-brand-200 shadow-fp-lg p-4 print:hidden"
			style="border-radius: 12px"
		>
			<div class="text-2xl" aria-hidden="true">🏅</div>
			<h3 class="text-sm font-semibold text-ink-900 mt-1">
				Lesson done: {{ learning.celebrate.lesson }}
			</h3>
			<p class="text-xs text-ink-600 mt-1">
				Badge earned: <strong>{{ learning.celebrate.badge }}</strong> · +{{
					learning.celebrate.xp
				}}
				XP
			</p>
			<div class="flex items-center gap-2 mt-3">
				<button
					type="button"
					class="desk-save-btn"
					data-test="next-lesson"
					@click="startNext"
				>
					Next lesson
				</button>
				<button
					type="button"
					class="text-xs text-ink-700 px-2.5 py-1 border border-ink-200 rounded-md hover:bg-ink-50"
					@click="(learning.celebrate = null), learning.openDesk()"
				>
					Open the desk
				</button>
				<button
					type="button"
					class="ml-auto text-ink-400 hover:text-ink-700"
					aria-label="Dismiss"
					@click="learning.celebrate = null"
				>
					×
				</button>
			</div>
		</aside>
	</Teleport>
</template>
