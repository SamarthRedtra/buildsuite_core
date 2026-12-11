<script setup>
// BuildSuite brand icon — the MaxPro mark: a white M with motion lines on a blue rounded
// square (public/maxpro-logo.svg), vector so it stays crisp at every size. The brand blue
// (#2A7DF4 → #1551B0) is the single source of visual truth throughout the prototype.

defineProps({
	size: { type: [String, Number], default: 28 },
});
</script>

<template>
	<img
		src="/maxpro-logo.svg"
		alt="MaxPro Suite"
		:width="size"
		:height="size"
		:style="`width:${size}px;height:${size}px;`"
		class="block"
	/>
</template>
