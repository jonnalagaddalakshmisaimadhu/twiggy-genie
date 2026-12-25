import { useEffect, useRef, useState } from "react";
import { Mic, Square, Volume2, X } from "lucide-react";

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
  const [isError, setError] = useState(false);
  const [consent, ask] = useState(false);
  function show(msg: string, error = false) {
    say(msg);
    setError(error);
  }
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
      show(
        "Speech input is unavailable here. Type your message instead.",
        true,
      );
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
          show("Review your draft, then press Send.");
        } else show("No words detected. Try again or type.");
        stop();
      };
      rec.onerror = (e) => {
        if (live.current !== rec) return;
        const messages: Record<string, string> = {
          "not-allowed":
            "Microphone access denied. Type instead or change site permissions.",
          "service-not-allowed":
            "Microphone access denied. Type instead or change site permissions.",
          "audio-capture":
            "No microphone found. Connect a microphone or type your message.",
          network:
            "Speech service unreachable. Check your connection or type instead.",
          "no-speech": "No speech detected. Try again or type your message.",
          aborted: "Listening stopped. Try again or type.",
          "language-not-supported":
            "English (India) speech recognition isn’t supported here. Type your message instead.",
        };
        show(
          messages[e.error] || "Couldn’t hear you. Try again or type.",
          e.error !== "no-speech" && e.error !== "aborted",
        );
        stop();
      };
      rec.onend = () => {
        if (live.current === rec) {
          live.current = null;
          listen(false);
          show("Listening ended. Try again or type.");
        }
      };
      show("");
      listen(true);
      rec.start();
    } catch {
      stop();
      show(
        "Speech input is unavailable here. Type your message instead.",
        true,
      );
    }
  }
  function toggle() {
    show("");
    if (live.current) stop();
    else ask(!consent);
  }
  return {
    reset: () => {
      ask(false);
      show("");
    },
    listening,
    toggle,
    bar: consent ? (
      <div
        role="region"
        aria-label="Voice input confirmation"
        className="voicebar"
      >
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
      <div
        role="status"
        className={"voicebar" + (isError && !listening ? " error" : "")}
      >
        {listening ? "Listening · English (India)" : notice}
        {!listening && (
          <button
            type="button"
            className="icon dismiss"
            aria-label="Dismiss voice notice"
            onClick={() => show("")}
          >
            <X size={14} />
          </button>
        )}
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
        aria-pressed={active}
        aria-label={active ? "Stop reading" : "Read reply aloud"}
        onClick={speak}
      >
        {active ? <Square size={15} /> : <Volume2 size={16} />}
      </button>
      {failed && <small role="status">Audio unavailable</small>}
    </>
  );
}
