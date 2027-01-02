/** The free voice of the computer or the telephone. */
export const hasDeviceVoice = () => typeof window !== "undefined" && "speechSynthesis" in window;
