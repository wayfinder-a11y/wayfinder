import type { PersonaId } from "../types";

export const LENS_NAMES: { id: PersonaId; label: string }[] = [
  { id: "color_blind", label: "Color Blindness" },
  { id: "screen_reader", label: "Screen Reader" },
  { id: "low_vision", label: "Low Vision" },
  { id: "tunnel_vision", label: "Tunnel Vision" },
  { id: "magnifier_reflow", label: "200% Magnifier & Reflow" },
  { id: "deaf_hard_of_hearing", label: "Deaf / Hard of Hearing" },
  { id: "motor_tremor", label: "Motor Tremor" },
  { id: "switch_access", label: "Switch Access" },
  { id: "voice_control", label: "Voice Control" },
  { id: "cognitive_dyslexia", label: "Cognitive & Dyslexia" },
  { id: "photosensitive_epilepsy", label: "Photosensitive Epilepsy" },
  { id: "vestibular_motion", label: "Vestibular & Motion" },
];

export function lensName(id: string): string {
  return LENS_NAMES.find((lens) => lens.id === id)?.label ?? id;
}
