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

/** The limits of the lens, until Gemini says the first words. Gemini has these limits, but no disability. */
export const GEMINI_LIMITS: Record<PersonaId, string> = {
  screen_reader: "Gemini now has only the keyboard and the names of the controls. It gets no picture.",
  low_vision: "Gemini now gets a blurred picture of the page, with low contrast.",
  color_blind: "Gemini now gets a picture without some of the color differences.",
  tunnel_vision: "Gemini now gets only a part of the picture at one time.",
  deaf_hard_of_hearing: "Gemini now gets the page without its sound.",
  motor_tremor: "The clicks of Gemini now land a few pixels away from the target.",
  switch_access: "Gemini now has one switch. It goes from control to control, and it can press one.",
  voice_control: "Gemini can now only say commands, with the words that are on the page.",
  cognitive_dyslexia: "Gemini now gets a picture in which dense text is hard to read.",
  photosensitive_epilepsy: "Gemini must now leave a page that flashes more than three times in one second.",
  vestibular_motion: "Gemini now uses the page with the setting for less motion.",
  magnifier_reflow: "Gemini now gets a page that is enlarged to 200%, so it sees only a part.",
};
