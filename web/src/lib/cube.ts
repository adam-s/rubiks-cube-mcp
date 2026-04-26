export const SOLVED = "UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB";

export function hammingDistance(facelet: string): number {
	if (facelet.length !== 54) return 0;
	let d = 0;
	for (let i = 0; i < 54; i++) {
		if (facelet[i] !== SOLVED[i]) d++;
	}
	return d;
}
