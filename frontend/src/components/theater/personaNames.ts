import type { PersonaId } from "../../types";

export const PERSONA_SHORT: Record<PersonaId, string> = {
  screen_reader: "Screen Reader",
  low_vision: "Low Vision",
  color_blind: "Color Blind",
  tunnel_vision: "Tunnel Vision",
  deaf_hard_of_hearing: "Deaf / HoH",
  motor_tremor: "Motor Tremor",
  switch_access: "Switch Access",
  voice_control: "Voice Control",
  cognitive_dyslexia: "Dyslexia",
  photosensitive_epilepsy: "Epilepsy",
  vestibular_motion: "Motion",
  magnifier_reflow: "Reflow 200%",
};

/** Who tries the task, until Gemini says the first words. */
export const WHO_TRIES: Record<PersonaId, string> = {
  screen_reader: "This user cannot see the page. They use the keyboard, and software reads the page to them.",
  low_vision: "This user sees the page blurred and with low contrast.",
  color_blind: "This user cannot tell some colors apart.",
  tunnel_vision: "This user sees only a part of the page at one time.",
  deaf_hard_of_hearing: "This user does not hear the page.",
  motor_tremor: "The hand of this user shakes, so small buttons are hard to hit.",
  switch_access: "This user has one switch. It goes from control to control, and it can press one.",
  voice_control: "This user does not use their hands. They say the words that they see on the page.",
  cognitive_dyslexia: "This user reads slowly, and dense text makes it harder.",
  photosensitive_epilepsy: "Fast flashes can cause a seizure for this user.",
  vestibular_motion: "Motion on the screen makes this user dizzy.",
  magnifier_reflow: "This user enlarges the page to 200%, so they see only a part of it.",
};
