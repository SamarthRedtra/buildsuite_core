<script setup>
// One lesson in the desk: number, title, purpose, steps, XP, badge and the two ways to start.
import { computed } from "vue";
import { useLearningStore } from "@/stores/learning";

const props = defineProps({
	lesson: { type: Object, required: true },
	number: { type: Number, required: true },
	moduleName: { type: String, default: "" },
});
const emit = defineEmits(["start"]);

const learning = useLearningStore();
const status = computed(() => learning.lessonStatus(props.lesson.id));
const stepsDone = computed(() => learning.lessons[props.lesson.id]?.steps_done?.length || 0);
const statusTag = computed(() => {
	if (status.value === "Done")
		return {
			text: `🏅 ${props.lesson.badge}`,
			cls: "bg-brand-50 text-brand-700 border-brand-200",
		};
	if (status.value === "In Progress")
		return {
			text: `In progress · ${stepsDone.value}/${props.lesson.steps.length}`,
			cls: "bg-amber-50 text-amber-700 border-amber-200",
		};
	return { text: props.lesson.badge, cls: "bg-ink-50 text-ink-600 border-ink-200" };
});
</script>

<template>
	<article
		:data-test="`lesson-${lesson.id}`"
		class="border border-ink-200 bg-white p-4 flex flex-col gap-2"
		style="border-radius: 10px"
		:aria-label="`Lesson ${number}: ${lesson.title}`"
	>
		<div class="flex items-start gap-3">
			<span
				class="w-7 h-7 rounded-full flex items-center justify-center text-xs font-semibold flex-shrink-0"
				:class="status === 'Done' ? 'bg-brand-600 text-white' : 'bg-ink-100 text-ink-700'"
				aria-hidden="true"
			>
				<template v-if="status === 'Done'">✓</template>
				<template v-else>{{ number }}</template>
			</span>
			<div class="flex-1 min-w-0">
				<h4 class="text-sm font-semibold text-ink-900 leading-snug">{{ lesson.title }}</h4>
				<p class="text-xs text-ink-600 mt-0.5 leading-snug">{{ lesson.purpose }}</p>
				<p
					v-if="moduleName"
					class="text-[10px] uppercase tracking-wider text-ink-400 mt-1"
				>
					{{ moduleName }}
				</p>
			</div>
		</div>
		<div class="flex items-center flex-wrap gap-2 text-[11px] text-ink-600 pl-10">
			<span>{{ lesson.steps.length }} steps</span>
			<span aria-hidden="true">·</span>
			<span>{{ lesson.xp }} XP</span>
			<span class="px-1.5 py-0.5 rounded-full border text-[10px]" :class="statusTag.cls">{{
				statusTag.text
			}}</span>
		</div>
		<div class="flex items-center gap-2 pl-10 pt-1">
			<button
				type="button"
				data-test="lesson-watch"
				class="desk-save-btn"
				:disabled="learning.busy"
				:aria-label="`Watch first: ${lesson.title}`"
				@click="emit('start', lesson.id, 'Watch')"
			>
				Watch first
			</button>
			<button
				type="button"
				data-test="lesson-try"
				class="text-xs font-medium px-3 py-1.5 border border-ink-200 text-ink-700 hover:bg-ink-50"
				style="border-radius: 6px"
				:disabled="learning.busy"
				:aria-label="`Try it: ${lesson.title}`"
				@click="emit('start', lesson.id, 'Try')"
			>
				Try it
			</button>
		</div>
	</article>
</template>
