// Machado, Oliveira & Fernandes (2009), severity 1.0. SVG filters apply these in linear RGB, as the model requires.
// The server uses the same values (backend/app/personas.py).
const MATRICES = {
  deuteranopia: [
    0.367322, 0.860646, -0.227968,
    0.280085, 0.672501, 0.047413,
    -0.01182, 0.04294, 0.968881,
  ],
  protanopia: [
    0.152286, 1.05258, -0.204868,
    0.114503, 0.786281, 0.099216,
    -0.003882, -0.048116, 1.052,
  ],
  tritanopia: [
    1.25553, -0.076749, -0.178779,
    -0.078411, 0.930809, 0.147602,
    0.004733, 0.691367, 0.3039,
  ],
} as const;

export type ColorVisionMode = keyof typeof MATRICES;

/** Values for an SVG feColorMatrix, blended from normal vision (0) to the full deficiency (1). */
export function colorVisionFilter(mode: ColorVisionMode, severity: number): string {
  const identity = [1, 0, 0, 0, 1, 0, 0, 0, 1];
  const m = identity.map((v, i) => Number((v + (MATRICES[mode][i] - v) * severity).toFixed(4)));
  return `${m[0]} ${m[1]} ${m[2]} 0 0  ${m[3]} ${m[4]} ${m[5]} 0 0  ${m[6]} ${m[7]} ${m[8]} 0 0  0 0 0 1 0`;
}
