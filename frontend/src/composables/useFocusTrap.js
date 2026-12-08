// Keep keyboard focus inside a dialog while it is open, and give it back on close.
//   const panel = ref(null)
//   useFocusTrap(panel, () => isOpen.value, { onEscape: close })
import { nextTick, onBeforeUnmount, watch } from "vue";

const FOCUSABLE =
	'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function useFocusTrap(containerRef, isActive, { onEscape } = {}) {
	let returnTo = null;

	function focusables() {
		const el = containerRef.value;
		if (!el) return [];
		return [...el.querySelectorAll(FOCUSABLE)].filter(
			(n) => n.offsetParent !== null || n === document.activeElement
		);
	}

	function onKeydown(e) {
		if (!isActive()) return;
		// A confirmation dialog opened on top owns the keyboard until it closes.
		if (document.querySelector('[data-test="confirm-dialog"]')) return;
		if (e.key === "Escape" && onEscape) {
			e.preventDefault();
			onEscape();
			return;
		}
		if (e.key !== "Tab") return;
		const items = focusables();
		if (!items.length) {
			e.preventDefault();
			return;
		}
		const first = items[0];
		const last = items[items.length - 1];
		if (e.shiftKey && document.activeElement === first) {
			e.preventDefault();
			last.focus();
		} else if (!e.shiftKey && document.activeElement === last) {
			e.preventDefault();
			first.focus();
		} else if (!containerRef.value?.contains(document.activeElement)) {
			e.preventDefault();
			first.focus();
		}
	}

	watch(
		() => isActive(),
		async (active) => {
			if (active) {
				returnTo = document.activeElement;
				document.addEventListener("keydown", onKeydown);
				await nextTick();
				const el = containerRef.value;
				const auto = el?.querySelector("[data-autofocus]");
				(auto || focusables()[0] || el)?.focus?.();
			} else {
				document.removeEventListener("keydown", onKeydown);
				if (returnTo && typeof returnTo.focus === "function") returnTo.focus();
				returnTo = null;
			}
		},
		{ immediate: true }
	);

	onBeforeUnmount(() => document.removeEventListener("keydown", onKeydown));
}
