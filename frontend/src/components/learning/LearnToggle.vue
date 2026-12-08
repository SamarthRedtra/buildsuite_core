<script setup>
// Top-bar "Learn" button: turns learning mode on and off.
import { computed } from "vue";
import { useLearningStore } from "@/stores/learning";

const learning = useLearningStore();
const on = computed(() => Boolean(learning.profile.learning_mode));
const label = computed(() =>
	on.value ? "Learning Mode is on — click to turn it off" : "Turn on Learning Mode"
);
</script>

<template>
	<button
		v-if="learning.loaded"
		type="button"
		data-test="learn-toggle"
		class="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium rounded-md border transition-colors"
		:class="
			on
				? 'bg-brand-50 border-brand-300 text-brand-700 hover:bg-brand-100'
				: 'bg-white border-ink-200 text-ink-600 hover:text-ink-900 hover:border-ink-300'
		"
		:aria-pressed="on ? 'true' : 'false'"
		:aria-label="label"
		:title="label"
		@click="learning.toggleLearningMode()"
	>
		<svg
			class="w-3.5 h-3.5"
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="2"
			aria-hidden="true"
		>
			<path d="M22 10 12 5 2 10l10 5 10-5Z" />
			<path d="M6 12v5c3 2 9 2 12 0v-5" />
		</svg>
		<span>Learn</span>
		<span v-if="on" class="w-1.5 h-1.5 rounded-full bg-brand-600" aria-hidden="true" />
	</button>
</template>
