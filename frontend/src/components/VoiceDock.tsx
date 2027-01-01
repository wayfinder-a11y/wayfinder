import { useEffect, useRef, useState } from "react";
import { Mic, Square } from "lucide-react";

export interface VoiceResult {
  message: string;
  worked: boolean;
}

interface VoiceDockProps {
  result: VoiceResult | null;
  onSay: (text: string) => void;
}

interface Recognition {
  lang: string;
  onresult: ((e: { results: { 0: { 0: { transcript: string } } } }) => void) | null;
  onend: (() => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  start: () => void;
  stop: () => void;
}

const SpeechRecognition = ((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition) as
  | (new () => Recognition)
  | undefined;

/** Spoken or typed commands for the Voice Control lens. */
export function VoiceDock({ result, onSay }: VoiceDockProps) {
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [micError, setMicError] = useState("");
  const recognition = useRef<Recognition | null>(null);

  useEffect(() => () => recognition.current?.stop(), []);

  const say = (words: string) => {
    const clean = words.trim();
    if (!clean) return;
    setText(clean);
    onSay(clean);
  };

  const toggleMic = () => {
    if (listening) {
      recognition.current?.stop();
      return;
    }
    if (!SpeechRecognition) return;
    const mic = new SpeechRecognition();
    recognition.current = mic;
    mic.lang = "en-US";
    mic.onresult = (e) => say(e.results[0][0].transcript);
    mic.onend = () => setListening(false);
    mic.onerror = (e) => setMicError(e.error === "no-speech" ? "I heard nothing. Try again." : "The microphone is not available. Type the command.");
    setMicError("");
    setListening(true);
    mic.start();
  };

  const status = micError || result?.message;

  return (
    <form
      className="voice-dock"
      aria-label="Voice commands"
      onSubmit={(e) => {
        e.preventDefault();
        setMicError("");
        say(text);
      }}
    >
      <div className="voice-dock-row">
        {SpeechRecognition && (
          <button type="button" className="btn-secondary" aria-pressed={listening} onClick={toggleMic}>
            {listening ? <Square size={14} aria-hidden="true" /> : <Mic size={14} aria-hidden="true" />}
            <span>{listening ? "Listening…" : "Speak"}</span>
          </button>
        )}
        <label className="visually-hidden" htmlFor="voice-command">
          Voice command
        </label>
        <input
          id="voice-command"
          type="text"
          value={text}
          maxLength={200}
          autoComplete="off"
          placeholder="Click Workspace"
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" className="btn-emerald">
          Say it
        </button>
      </div>
      <p className={status && (micError || !result?.worked) ? "voice-miss" : undefined} role="status">
        {status || "Say the words that you see: “Click …”, “Type …”, “Scroll down”."}
      </p>
    </form>
  );
}
