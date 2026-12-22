import { useEffect, useRef, useState } from "react";
import { Mic, Square, Volume2 } from "lucide-react";

type Recognizer = {
  lang: string;
  start(): void;
  abort(): void;
  onresult: (event: {
    results: ArrayLike<ArrayLike<{ transcript: string }>>;
  }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
};
type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognizer;
  webkitSpeechRecognition?: new () => Recognizer;
};

export function useDictation(append: (s: string) => void) {
  const live = useRef<Recognizer | null>(null);
  const [listening, listen] = useState(false);
  const [notice, say] = useState("");
  const [consent, ask] = useState(false);
  function stop() {
    const active = live.current;
    live.current = null;
    active?.abort();
    listen(false);
  }
  useEffect(
    () => () => {
      const active = live.current;
      live.current = null;
      active?.abort();
    },
    [],
  );
  function start() {
    ask(false);
    if (live.current) return;
    const w = window as SpeechWindow;
    const Speech = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Speech) {
      say("Speech input is unavailable here. Type your message instead.");
      return;
    }
    try {
      window.speechSynthesis?.cancel();
      const rec = new Speech();
      rec.lang = "en-IN";
      live.current = rec;
      rec.onresult = (e) => {
        if (live.current !== rec) return;
        const result = e.results[0]?.[0]?.transcript?.trim();
        if (result) {
          append(result);
          say("Review your draft, then press Send.");
        } else say("No words detected. Try again or type.");
        stop();
      };
      rec.onerror = (e) => {
        if (live.current !== rec) return;
        say(
          ["not-allowed", "service-not-allowed"].includes(e.error)
            ? "Microphone access denied. Type instead or change site permissions."
            : "Couldn’t hear you. Try again or type.",
        );
        stop();
      };
      rec.onend = () => {
        if (live.current === rec) {
          live.current = null;
          listen(false);
          say("Listening ended. Try again or type.");
        }
      };
      say("");
      listen(true);
      rec.start();
    } catch {
      stop();
      say("Speech input is unavailable here. Type your message instead.");
    }
  }
  function toggle() {
    say("");
    if (live.current) stop();
    else ask(!consent);
  }
  return {
    reset: () => {
      ask(false);
      say("");
    },
    listening,
    toggle,
    bar: consent ? (
      <div className="voicebar">
        Your browser may send audio to its speech service. Review the draft
        before sending.
        <button className="link" type="button" onClick={start}>
          Start listening
        </button>
        <button className="link" type="button" onClick={() => ask(false)}>
          Cancel
        </button>
      </div>
    ) : listening || notice ? (
      <div role="status" className="voicebar">
        {listening ? "Listening · English (India)" : notice}
      </div>
    ) : null,
    icon: listening ? (
      <Square size={17} fill="currentColor" color="#b62b31" />
    ) : (
      <Mic size={20} />
    ),
  };
}

export function ReadAloud({ text }: { text: string }) {
  const [active, set] = useState(false);
  const [failed, fail] = useState(false);
  const current = useRef<SpeechSynthesisUtterance | null>(null);
  useEffect(
    () => () => {
      if (current.current) {
        current.current = null;
        window.speechSynthesis?.cancel();
      }
    },
    [],
  );
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) return null;
  function speak() {
    if (active) {
      current.current = null;
      set(false);
      speechSynthesis.cancel();
      return;
    }
    speechSynthesis.cancel();
    const line = new SpeechSynthesisUtterance(text);
    line.lang = "en-IN";
    current.current = line;
    line.onend = () => {
      if (current.current === line) {
        current.current = null;
        set(false);
      }
    };
    line.onerror = (e) => {
      if (current.current === line) {
        current.current = null;
        set(false);
        fail(!["canceled", "interrupted"].includes(e.error));
      }
    };
    fail(false);
    set(true);
    speechSynthesis.speak(line);
  }
  return (
    <>
      <button
        className="link"
        aria-label={active ? "Stop reading" : "Read reply aloud"}
        onClick={speak}
      >
        {active ? <Square size={15} /> : <Volume2 size={16} />}
      </button>
      {failed && <small role="status">Audio unavailable</small>}
    </>
  );
}
