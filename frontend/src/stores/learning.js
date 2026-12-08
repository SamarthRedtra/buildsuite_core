// Learning Desk state: the course catalog, the user's progress, the desk and coach UI,
// step detection (route changes, saves, polling) and the sound / read-aloud feedback.
import { defineStore } from "pinia";
import {
	getLearningState,
	leaveLesson,
	reportRoute,
	resetLearning,
	setLearningPreferences,
	startLesson,
	verifyLesson,
} from "@/data/learningApi";
import { onLearningEvent } from "@/utils/learningEvents";
import { showToast } from "@/utils/appToast";

const CARD_KEY = "buildsuite:learning-card-min";
const POLL_MS = 5000;

let pollTimer = null;
let verifyTimer = null;
let audioCtx = null;
let unsubscribeSaved = null;

function tone(freqs, duration = 0.12) {
	try {
		audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
		freqs.forEach((f, i) => {
			const osc = audioCtx.createOscillator();
			const gain = audioCtx.createGain();
			const start = audioCtx.currentTime + i * duration;
			osc.type = "sine";
			osc.frequency.value = f;
			gain.gain.setValueAtTime(0.0001, start);
			gain.gain.exponentialRampToValueAtTime(0.18, start + 0.02);
			gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
			osc.connect(gain).connect(audioCtx.destination);
			osc.start(start);
			osc.stop(start + duration + 0.02);
		});
	} catch {
		/* audio not available */
	}
}

// Decoded path without the trailing slash, as the server compares it.
function cleanPath(path) {
	try {
		return decodeURIComponent(path || "/").replace(/\/+$/, "") || "/";
	} catch {
		return path || "/";
	}
}

// "x-new" → "x-detail" (or the generic record form) means a record was just created.
function isCreateTransition(to, from) {
	const f = String(from?.name || "");
	const t = String(to?.name || "");
	if (!f || !t) return false;
	if (f === "record-new" && t === "record-edit") return true;
	return (
		f.endsWith("-new") && (t.endsWith("-detail") || t.endsWith("-edit") || !t.endsWith("-new"))
	);
}

function scoreLesson(query, lesson, module) {
	const words = query
		.toLowerCase()
		.split(/[^a-z0-9]+/)
		.filter(
			(w) =>
				w.length > 1 && !["a", "an", "the", "to", "do", "how", "i", "my", "of"].includes(w)
		);
	if (!words.length) return 0;
	const title = lesson.title.toLowerCase();
	const purpose = lesson.purpose.toLowerCase();
	const keys = lesson.keywords.map((k) => k.toLowerCase());
	const q = query.toLowerCase();
	let score = 0;
	for (const k of keys) if (q.includes(k)) score += k.includes(" ") ? 8 : 5;
	for (const w of words) {
		if (title.includes(w)) score += 4;
		if (keys.some((k) => k.split(" ").includes(w))) score += 3;
		if (purpose.includes(w)) score += 1;
		if (module.name.toLowerCase().includes(w)) score += 1;
	}
	return score;
}

export const useLearningStore = defineStore("learning", {
	state: () => ({
		loaded: false,
		catalog: { modules: [], total_xp: 0, lesson_count: 30 },
		levels: [],
		profile: {
			learning_mode: 0,
			open_on_start: 1,
			sound: 1,
			read_aloud: 0,
			help_level: "Full",
			desk_dismissed: 0,
			active_lesson: null,
			active_mode: null,
			total_xp: 0,
			level: 1,
			next_level_xp: 80,
			certified: false,
		},
		lessons: {},
		badges: [],
		counts: { done: 0, total: 30, modules: {} },
		deskOpen: false,
		cardMinimised: localStorage.getItem(CARD_KEY) === "1",
		selectedModule: null,
		hintOpen: false,
		lastCompleted: null,
		celebrate: null,
		busy: false,
	}),

	getters: {
		lessonList: (s) =>
			s.catalog.modules.flatMap((m) => m.lessons.map((l) => ({ ...l, module: m.id }))),
		lessonById() {
			const map = Object.fromEntries(this.lessonList.map((l) => [l.id, l]));
			return (id) => map[id] || null;
		},
		moduleById: (s) => (id) => s.catalog.modules.find((m) => m.id === id) || null,
		activeLesson() {
			return this.profile.active_lesson ? this.lessonById(this.profile.active_lesson) : null;
		},
		activeDone() {
			const id = this.profile.active_lesson;
			return id ? this.lessons[id]?.steps_done || [] : [];
		},
		activeStep() {
			const lesson = this.activeLesson;
			if (!lesson) return null;
			return lesson.steps.find((s) => !this.activeDone.includes(s.id)) || null;
		},
		activeStepIndex() {
			const lesson = this.activeLesson;
			return lesson && this.activeStep ? lesson.steps.indexOf(this.activeStep) : -1;
		},
		// Watch first = Full help with the spotlight; Try it = Brief help, no spotlight,
		// unless the user picked a level themselves in the coach.
		helpLevel() {
			if (this.profile.active_mode === "Try" && this.profile.help_level === "Full")
				return "Brief";
			return this.profile.help_level || "Full";
		},
		waitingOnRecord() {
			return Boolean(this.activeStep?.done_when?.check);
		},
		lessonStatus: (s) => (id) => s.lessons[id]?.status || "Not Started",
		percentDone: (s) =>
			s.counts.total ? Math.round((s.counts.done / s.counts.total) * 100) : 0,
		levelProgress(s) {
			const floor = s.levels[s.profile.level - 1] ?? 0;
			const next = s.profile.next_level_xp;
			if (!next) return 100;
			return Math.max(
				0,
				Math.min(100, Math.round(((s.profile.total_xp - floor) / (next - floor)) * 100))
			);
		},
		badgeNames: (s) => s.badges.map((b) => b.badge),
	},

	actions: {
		async init() {
			if (this.loaded) return;
			try {
				this.apply(await getLearningState(true));
				this.loaded = true;
			} catch (e) {
				console.warn("Learning Desk unavailable", e);
				return;
			}
			if (!unsubscribeSaved)
				unsubscribeSaved = onLearningEvent("saved", () => this.verifySoon());
			const p = this.profile;
			if (p.learning_mode && p.open_on_start && !p.desk_dismissed && !p.active_lesson)
				this.deskOpen = true;
			this.syncPolling();
			if (p.active_lesson) this.speakStep();
		},

		apply(data) {
			if (!data) return;
			if (data.catalog) this.catalog = data.catalog;
			if (data.levels) this.levels = data.levels;
			if (data.profile) this.profile = { ...this.profile, ...data.profile };
			if (data.lessons) this.lessons = data.lessons;
			if (data.badges) this.badges = data.badges;
			if (data.counts) this.counts = data.counts;
			this.react(data);
			this.syncPolling();
		},

		// Feedback for what the server just completed.
		react(data) {
			const completed = data.completed || [];
			const lesson = data.lesson ? this.lessonById(data.lesson) : null;
			if (completed.length && lesson) {
				const xp = lesson.steps
					.filter((s) => completed.includes(s.id))
					.reduce((a, s) => a + s.xp, 0);
				this.lastCompleted = { lesson: lesson.id, steps: completed, xp, at: Date.now() };
				this.hintOpen = false;
				if (this.profile.sound)
					tone(data.lesson_completed ? [523, 659, 784, 1047] : [660, 880]);
			}
			if (data.lesson_completed && lesson) {
				this.celebrate = { lesson: lesson.title, badge: lesson.badge, xp: lesson.xp };
				showToast(
					`Lesson done: ${lesson.title}. Badge earned: ${lesson.badge}.`,
					"info",
					6000
				);
			} else if (completed.length) {
				this.speakStep();
			}
			for (const badge of data.awarded || []) showToast(`Badge earned: ${badge}`, "info");
		},

		async setPref(key, value) {
			const before = this.profile[key];
			this.profile[key] = value;
			try {
				this.apply(await setLearningPreferences({ [key]: value }));
			} catch (e) {
				this.profile[key] = before;
				showToast(e.message, "error");
			}
		},

		async toggleLearningMode() {
			const on = this.profile.learning_mode ? 0 : 1;
			await this.setPref("learning_mode", on);
			if (on) this.deskOpen = true;
			else {
				this.deskOpen = false;
				if (typeof window !== "undefined" && window.speechSynthesis)
					window.speechSynthesis.cancel();
			}
		},

		openDesk(moduleId = null) {
			this.selectedModule =
				moduleId || this.selectedModule || this.catalog.modules[0]?.id || null;
			this.deskOpen = true;
		},

		closeDesk() {
			this.deskOpen = false;
			// With "Open this on start" off, closing the desk means it stays closed next time.
			if (!this.profile.open_on_start && !this.profile.desk_dismissed)
				this.setPref("desk_dismissed", 1);
		},

		toggleCard() {
			this.cardMinimised = !this.cardMinimised;
			localStorage.setItem(CARD_KEY, this.cardMinimised ? "1" : "0");
		},

		async start(lessonId, mode, currentPath) {
			this.busy = true;
			try {
				this.apply(await startLesson(lessonId, mode));
				this.deskOpen = false;
				this.celebrate = null;
				this.hintOpen = false;
				if (!this.profile.learning_mode) await this.setPref("learning_mode", 1);
				if (currentPath) await this.report(currentPath);
				await this.verify();
				this.speakStep();
			} catch (e) {
				showToast(e.message, "error");
			} finally {
				this.busy = false;
			}
		},

		async leave() {
			// Clear the waiting state at once; the server call follows.
			this.profile = { ...this.profile, active_lesson: null, active_mode: null };
			this.hintOpen = false;
			this.syncPolling();
			if (window.speechSynthesis) window.speechSynthesis.cancel();
			try {
				this.apply(await leaveLesson());
			} catch (e) {
				showToast(e.message, "error");
			}
		},

		async reset() {
			this.apply(await resetLearning());
			this.celebrate = null;
			showToast("Learning progress reset. Records you made are kept.", "info");
		},

		async report(path) {
			if (!this.profile.active_lesson) return;
			const lesson = this.activeLesson;
			const wanted = lesson?.steps.some(
				(s) =>
					s.done_when.path &&
					!this.activeDone.includes(s.id) &&
					this.pathMatches(path, s.done_when.path)
			);
			if (!wanted) return;
			try {
				this.apply(await reportRoute(cleanPath(path)));
			} catch (e) {
				console.warn("report_route failed", e);
			}
		},

		pathMatches(path, prefix) {
			const p = cleanPath(path);
			const x = prefix.replace(/\/+$/, "") || "/";
			return p === x || p.startsWith(`${x}/`);
		},

		async verify() {
			if (!this.profile.active_lesson) return;
			try {
				this.apply(await verifyLesson());
			} catch (e) {
				console.warn("verify failed", e);
			}
		},

		verifySoon() {
			if (!this.profile.active_lesson) return;
			clearTimeout(verifyTimer);
			verifyTimer = setTimeout(() => this.verify(), 700);
		},

		onRoute(to, from) {
			if (!this.loaded || !this.profile.active_lesson) return;
			this.report(to.path);
			if (isCreateTransition(to, from)) this.verifySoon();
		},

		syncPolling() {
			const want = Boolean(
				this.profile.learning_mode && this.profile.active_lesson && this.waitingOnRecord
			);
			if (want && !pollTimer) {
				pollTimer = setInterval(() => {
					if (document.visibilityState === "visible") this.verify();
				}, POLL_MS);
			} else if (!want && pollTimer) {
				clearInterval(pollTimer);
				pollTimer = null;
			}
		},

		speak(text) {
			if (!this.profile.read_aloud || !text || !window.speechSynthesis) return;
			window.speechSynthesis.cancel();
			const u = new SpeechSynthesisUtterance(text);
			u.rate = 1;
			window.speechSynthesis.speak(u);
		},

		speakStep() {
			const step = this.activeStep;
			if (step) this.speak(`${step.title}. ${step.instruction}`);
		},

		search(query) {
			const q = (query || "").trim();
			if (q.length < 2) return [];
			return this.catalog.modules
				.flatMap((m) =>
					m.lessons.map((l) => ({ lesson: l, module: m, score: scoreLesson(q, l, m) }))
				)
				.filter((r) => r.score > 0)
				.sort((a, b) => b.score - a.score)
				.slice(0, 5);
		},
	},
});
