import type { PersonaId } from "../types";

/** The two kinds of lenses. A new kind of control stops a task more often than a new picture does (docs/BENCHMARK.md). */
export const LENS_GROUPS: { id: string; label: string; lenses: PersonaId[] }[] = [
  { id: "control", label: "Control the page", lenses: ["screen_reader", "switch_access", "voice_control", "motor_tremor"] },
  {
    id: "see",
    label: "See, hear, read",
    lenses: [
      "low_vision",
      "color_blind",
      "tunnel_vision",
      "magnifier_reflow",
      "deaf_hard_of_hearing",
      "cognitive_dyslexia",
      "photosensitive_epilepsy",
      "vestibular_motion",
    ],
  },
];
