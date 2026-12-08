<script setup>
// Floating "Learning mode" card, bottom-left. Hidden when learning mode is off or a
// lesson is running (the coach panel takes over then).
import { computed } from "vue";
import { useLearningStore } from "@/stores/learning";
import ProgressRing from "@/components/learning/ProgressRing.vue";

const learning = useLearningStore();
const visible = computed(
	() =>
		learning.loaded &&
		learning.profile.learning_mode &&
		!learning.profile.active_lesson &&
		!learning.deskOpen
);
const p = computed(() => learning.profile);
</script>

<template>
	<section
		v-if="visible"
		data-test="learning-card"
		aria-label="Learning mode"
		class="fixed bottom-4 left-4 z-[60] w-72 bg-white border border-ink-200 shadow-fp-lg print:hidden"
		style="border-radius: 12px"
	>
		<header
			class="flex items-center gap-3 px-4 pt-3"
			:class="learning.cardMinimised ? 'pb-3' : 'pb-2'"
		>
			<ProgressRing
				:percent="learning.levelProgress"
				:label="p.level"
				:size="40"
				:aria-label="`Level ${p.level}, ${learning.levelProgress}% of the way to the next level`"
			/>
			<div class="flex-1 min-w-0">
				<div class="text-sm font-semibold text-ink-900">Learning mode</div>
				<div class="text-[11px] text-ink-500">
					{{ learning.counts.done }} of {{ learning.counts.total }} lessons done
				</div>
			</div>
			<button
				type="button"
				class="p-1 text-ink-400 hover:text-ink-700 rounded"
				:aria-label="
					learning.cardMinimised
						? 'Expand the learning card'
						: 'Minimise the learning card'
				"
				:aria-expanded="learning.cardMinimised ? 'false' : 'true'"
				@click="learning.toggleCard()"
			>
				<svg
					class="w-4 h-4"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="2"
					aria-hidden="true"
				>
					<path v-if="learning.cardMinimised" d="m6 15 6-6 6 6" />
					<path v-else d="m6 9 6 6 6-6" />
				</svg>
			</button>
		</header>

		<div v-if="!learning.cardMinimised" class="px-4 pb-4">
			<div class="flex items-center justify-between text-[11px] text-ink-600 mb-1">
				<span>{{ p.total_xp }} XP · level {{ p.level }}</span>
				<span v-if="p.next_level_xp"
					>{{ p.next_level_xp - p.total_xp }} XP to level {{ p.level + 1 }}</span
				>
			</div>
			<div
				class="h-1.5 bg-ink-100 rounded-full overflow-hidden"
				role="progressbar"
				aria-label="Course progress"
				aria-valuemin="0"
				:aria-valuemax="learning.counts.total"
				:aria-valuenow="learning.counts.done"
			>
				<div
					class="h-full bg-brand-600 transition-all duration-500"
					:style="{ width: `${learning.percentDone}%` }"
				/>
			</div>

			<div class="flex items-center gap-3 mt-3 text-[11px] text-ink-600">
				<label class="inline-flex items-center gap-1.5 cursor-pointer">
					<input
						type="checkbox"
						class="accent-brand-600"
						:checked="!!p.sound"
						@change="learning.setPref('sound', $event.target.checked ? 1 : 0)"
					/>
					Sound effects
				</label>
				<label class="inline-flex items-center gap-1.5 cursor-pointer">
					<input
						type="checkbox"
						class="accent-brand-600"
						:checked="!!p.read_aloud"
						@change="learning.setPref('read_aloud', $event.target.checked ? 1 : 0)"
					/>
					Read aloud
				</label>
			</div>

			<button
				type="button"
				data-test="open-learning-desk"
				class="mt-3 w-full desk-save-btn text-center"
				@click="learning.openDesk()"
			>
				Open the learning desk
			</button>

			<div
				v-if="learning.badges.length"
				class="mt-3 flex flex-wrap gap-1"
				aria-label="Badges earned"
			>
				<span
					v-for="b in learning.badges.slice(-6)"
					:key="b.badge"
					class="text-[10px] px-1.5 py-0.5 rounded-full bg-brand-50 text-brand-700 border border-brand-200"
					>🏅 {{ b.badge }}</span
				>
			</div>
		</div>
	</section>
</template>
