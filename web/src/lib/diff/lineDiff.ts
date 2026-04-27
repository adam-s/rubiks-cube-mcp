// Minimal LCS-based line diff. Two short strings -> sequence of ops
// classifying each line as equal / removed (only in `a`) / added (only in `b`).
// Output preserves original line order; consecutive matching lines collapse
// into a single "eq" op. Designed for prompt-body comparisons where bodies
// are at most a few KB; the O(n*m) DP is fine at that size.

export type DiffOp = { kind: "eq" | "del" | "add"; text: string };

export function lineDiff(a: string, b: string): DiffOp[] {
	const aLines = a.split("\n");
	const bLines = b.split("\n");
	const n = aLines.length;
	const m = bLines.length;

	// dp[i][j] = LCS length of aLines[0..i) and bLines[0..j)
	const dp: number[][] = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
	for (let i = 1; i <= n; i++) {
		for (let j = 1; j <= m; j++) {
			if (aLines[i - 1] === bLines[j - 1]) dp[i][j] = dp[i - 1][j - 1] + 1;
			else dp[i][j] = Math.max(dp[i - 1][j], dp[i][j - 1]);
		}
	}

	const ops: DiffOp[] = [];
	let i = n, j = m;
	while (i > 0 || j > 0) {
		if (i > 0 && j > 0 && aLines[i - 1] === bLines[j - 1]) {
			ops.push({ kind: "eq", text: aLines[i - 1] });
			i--; j--;
		} else if (j > 0 && (i === 0 || dp[i][j - 1] >= dp[i - 1][j])) {
			ops.push({ kind: "add", text: bLines[j - 1] });
			j--;
		} else {
			ops.push({ kind: "del", text: aLines[i - 1] });
			i--;
		}
	}
	ops.reverse();
	return ops;
}
