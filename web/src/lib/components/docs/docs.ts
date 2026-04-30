// Docs loader: bundles every markdown file under <repo>/docs/rubiks/ at
// build time using Vite's `?raw` glob import. Same source the Python
// `${include:...}` resolver reads at runtime — humans and agents are
// looking at the same bytes.
//
// One change to a .md file → the dashboard reflects it on next dev
// reload (or the next prod build) and the agent sees it on the next
// prompt expansion.

const RAW_MODULES = import.meta.glob<string>(
	"../../../../../docs/rubiks/**/*.md",
	{ query: "?raw", import: "default", eager: true },
);

export interface DocPage {
	slug: string;        // e.g. "shared/algorithms" or "human/index"
	path: string;        // file path under docs/rubiks/, with .md
	title: string;       // first H1 in the file
	group: DocGroup;     // top-level dir or "root"
	body: string;        // raw markdown
	order: number;       // sort within group (numeric prefix wins)
}

export type DocGroup = "root" | "shared" | "shared/solving" | "ai" | "human";

// Public groups in the order they appear in the TOC.
export const GROUPS: { id: DocGroup; label: string; description: string }[] = [
	{ id: "human", label: "Read me first", description: "Welcome, getting started, glossary" },
	{ id: "shared", label: "Reference", description: "Notation, mental model, state format, algorithms" },
	{ id: "shared/solving", label: "Solving", description: "Layer-by-layer beginner method, seven stages" },
	{ id: "ai", label: "Agent playbook", description: "Failure modes, escalation, hill-climbing" },
	{ id: "root", label: "Project", description: "Top-level cube docs" },
];

const NUM_PREFIX = /^(\d+)[-_]/;

function pathFromGlob(globKey: string): string {
	// "../../../../../docs/rubiks/shared/algorithms.md" → "shared/algorithms.md"
	const i = globKey.indexOf("docs/rubiks/");
	return i >= 0 ? globKey.slice(i + "docs/rubiks/".length) : globKey;
}

function slugFromPath(path: string): string {
	return path.replace(/\.md$/, "");
}

function groupFromPath(path: string): DocGroup {
	if (path.startsWith("shared/solving/")) return "shared/solving";
	if (path.startsWith("shared/")) return "shared";
	if (path.startsWith("ai/")) return "ai";
	if (path.startsWith("human/")) return "human";
	return "root";
}

function titleFromBody(body: string, fallback: string): string {
	for (const line of body.split("\n")) {
		const m = /^#\s+(.+?)\s*$/.exec(line);
		if (m) return m[1];
	}
	return fallback;
}

function orderFromPath(path: string): number {
	const base = path.split("/").pop() ?? path;
	const m = NUM_PREFIX.exec(base);
	if (m) return parseInt(m[1], 10);
	// Stable secondary sort by name; pick a high default so numbered
	// files always come first within their group.
	return 1000 + base.charCodeAt(0);
}

const PAGES: DocPage[] = Object.entries(RAW_MODULES)
	.map(([globKey, body]) => {
		const path = pathFromGlob(globKey);
		const slug = slugFromPath(path);
		return {
			slug,
			path,
			title: titleFromBody(body, slug),
			group: groupFromPath(path),
			body,
			order: orderFromPath(path),
		};
	})
	.sort((a, b) => {
		// Prefer the canonical group order, then numeric prefix, then path.
		const ai = GROUPS.findIndex((g) => g.id === a.group);
		const bi = GROUPS.findIndex((g) => g.id === b.group);
		if (ai !== bi) return ai - bi;
		if (a.order !== b.order) return a.order - b.order;
		return a.path.localeCompare(b.path);
	});

export function listPages(): DocPage[] {
	return PAGES;
}

export function pagesByGroup(): Map<DocGroup, DocPage[]> {
	const out = new Map<DocGroup, DocPage[]>();
	for (const g of GROUPS) out.set(g.id, []);
	for (const p of PAGES) {
		const arr = out.get(p.group);
		if (arr) arr.push(p);
	}
	return out;
}

export function getPage(slug: string): DocPage | undefined {
	return PAGES.find((p) => p.slug === slug);
}

// Picks the doc to land on when the user opens the Docs view with no
// active selection: prefer the human index, fall back to the first
// page found.
export function defaultSlug(): string {
	const idx = PAGES.find((p) => p.slug === "human/index");
	return (idx ?? PAGES[0])?.slug ?? "";
}
