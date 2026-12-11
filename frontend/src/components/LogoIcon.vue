<script setup>
// BuildSuite brand icon — the MaxPro mark: the three blue motion lines
// (public/maxpro-mark.svg), vector so it stays crisp at every size. Filename is bumped on
// each artwork change to defeat browser/CDN caching of the fixed path.

defineProps({
	size: { type: [String, Number], default: 28 },
});
</script>

<template>
	<img
		src="/maxpro-mark.svg"
		alt="MaxPro Suite"
		:width="size"
		:height="size"
		:style="`width:${size}px;height:${size}px;`"
		class="block"
	/>
</template>
