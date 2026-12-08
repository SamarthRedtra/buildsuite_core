<script setup>
// Circular progress with a centred label (the level number by default).
import { computed } from "vue";

const props = defineProps({
	percent: { type: Number, default: 0 },
	size: { type: Number, default: 44 },
	stroke: { type: Number, default: 4 },
	label: { type: [String, Number], default: "" },
	ariaLabel: { type: String, default: "" },
});

const r = computed(() => (props.size - props.stroke) / 2);
const circ = computed(() => 2 * Math.PI * r.value);
const offset = computed(() => circ.value * (1 - Math.max(0, Math.min(100, props.percent)) / 100));
</script>

<template>
	<div
		class="relative inline-flex items-center justify-center flex-shrink-0"
		:style="{ width: `${size}px`, height: `${size}px` }"
		role="progressbar"
		aria-valuemin="0"
		aria-valuemax="100"
		:aria-valuenow="Math.round(percent)"
		:aria-label="ariaLabel || `${Math.round(percent)}% complete`"
	>
		<svg :width="size" :height="size" class="-rotate-90" aria-hidden="true">
			<circle
				:cx="size / 2"
				:cy="size / 2"
				:r="r"
				fill="none"
				stroke="currentColor"
				:stroke-width="stroke"
				class="text-ink-200"
			/>
			<circle
				:cx="size / 2"
				:cy="size / 2"
				:r="r"
				fill="none"
				stroke="currentColor"
				:stroke-width="stroke"
				stroke-linecap="round"
				:stroke-dasharray="circ"
				:stroke-dashoffset="offset"
				class="text-brand-600 transition-[stroke-dashoffset] duration-500"
			/>
		</svg>
		<span class="absolute text-xs font-semibold text-ink-900">{{ label }}</span>
	</div>
</template>
