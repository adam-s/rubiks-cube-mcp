/**
 * Piano controller — the single seam any "driver presence" affordance
 * reads from.
 *
 * The dispatcher (`uiCommands.apply`) calls `noteApplied(type)` after
 * each successfully-applied command. This sets a transient "driving"
 * flag that auto-expires on a 2s timer. UI consumers read
 * `piano.isDriving` (gated on `ui.followLlm` so the user's manual mode
 * stays manual) and `piano.lastAppliedAt` (a monotonic ms timestamp
 * useful for keyed re-mounts that retrigger CSS animations).
 *
 * No DI container, no context API. A module-level singleton of Svelte
 * 5 runes — same shape as `ui.svelte.ts`. If a future driver-presence
 * affordance ("halo the focused run while driving") is wanted,
 * components read `piano.isDriving` and add CSS. The wire is one line.
 */

import { ui } from "$lib/stores/ui.svelte";

let lastAppliedAt = $state(0);
let lastAppliedType = $state<string | null>(null);
let driving = $state(false);
let driveTimer: ReturnType<typeof setTimeout> | null = null;

const DRIVE_EXPIRY_MS = 2_000;

export const piano = {
	get lastAppliedAt() {
		return lastAppliedAt;
	},
	get lastAppliedType() {
		return lastAppliedType;
	},
	get isDriving() {
		// `followLlm` off ⇒ commands are received but ignored by the
		// dispatcher, so `noteApplied` never fires. The explicit gate
		// here is belt-and-braces (avoids a stale-flag visual if someone
		// toggles followLlm off mid-drive).
		return ui.followLlm && driving;
	},
};

export function noteApplied(type: string): void {
	lastAppliedAt = Date.now();
	lastAppliedType = type;
	driving = true;
	if (driveTimer) clearTimeout(driveTimer);
	driveTimer = setTimeout(() => {
		driving = false;
		driveTimer = null;
	}, DRIVE_EXPIRY_MS);
}
