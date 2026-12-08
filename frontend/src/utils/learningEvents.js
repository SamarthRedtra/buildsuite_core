// A tiny event emitter so app code can tell the Learning Desk something happened
// without importing its store (which would load it everywhere). showToast emits
// "saved" on success toasts; that covers screens that save without changing route.
const listeners = new Map();

export function onLearningEvent(name, fn) {
	if (!listeners.has(name)) listeners.set(name, new Set());
	listeners.get(name).add(fn);
	return () => listeners.get(name)?.delete(fn);
}

export function emitLearningEvent(name, payload) {
	for (const fn of listeners.get(name) || []) {
		try {
			fn(payload);
		} catch (e) {
			console.warn("learning listener failed", e);
		}
	}
}
