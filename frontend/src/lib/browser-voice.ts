"use client";

import { useCallback, useEffect, useRef, useState } from "react";

interface SpeechRecognitionResultAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechRecognitionResultAlternativeLike;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: SpeechRecognitionResultLike;
  };
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onspeechstart: (() => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

interface UseBrowserVoiceOptions {
  lang: string;
  speakEnabled: boolean;
  onFinalTranscript: (transcript: string) => void;
  onVoiceBargeIn: (spokenPrefix: string) => void;
}

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

function sanitizeForSpeech(text: string): string {
  return text
    .replaceAll("[REDACTED_PAN]", "redacted card number")
    .replaceAll("[REDACTED_CVV]", "redacted security code")
    .replaceAll("[REDACTED_SSN]", "redacted social security number")
    .trim();
}

export function useBrowserVoice({
  lang,
  speakEnabled,
  onFinalTranscript,
  onVoiceBargeIn,
}: UseBrowserVoiceOptions) {
  const [sttSupported, setSttSupported] = useState(false);
  const [ttsSupported, setTtsSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState("");
  const [voiceError, setVoiceError] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const speechGenRef = useRef(0);
  const completedClausesRef = useRef<string[]>([]);
  const currentClauseConfirmedRef = useRef("");
  const pendingUtterancesRef = useRef(0);
  const speakingRef = useRef(false);
  const speakEnabledRef = useRef(speakEnabled);
  speakEnabledRef.current = speakEnabled;
  const onFinalRef = useRef(onFinalTranscript);
  onFinalRef.current = onFinalTranscript;
  const onBargeInRef = useRef(onVoiceBargeIn);
  onBargeInRef.current = onVoiceBargeIn;

  useEffect(() => {
    setSttSupported(Boolean(getSpeechRecognitionCtor()));
    setTtsSupported(
      typeof window !== "undefined" &&
        "speechSynthesis" in window &&
        typeof SpeechSynthesisUtterance !== "undefined",
    );
  }, []);

  const resetTurnSpeech = useCallback(() => {
    speechGenRef.current += 1;
    pendingUtterancesRef.current = 0;
    speakingRef.current = false;
    setSpeaking(false);
    completedClausesRef.current = [];
    currentClauseConfirmedRef.current = "";
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }, []);

  const cancelSpeech = useCallback((): string => {
    speechGenRef.current += 1;
    const heard = [...completedClausesRef.current, currentClauseConfirmedRef.current.trim()]
      .filter(Boolean)
      .join(" ")
      .trim();
    pendingUtterancesRef.current = 0;
    speakingRef.current = false;
    setSpeaking(false);
    completedClausesRef.current = [];
    currentClauseConfirmedRef.current = "";
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    return heard;
  }, []);

  const speakClause = useCallback(
    (rawText: string) => {
      if (!speakEnabledRef.current) return;
      if (
        typeof window === "undefined" ||
        !("speechSynthesis" in window) ||
        typeof SpeechSynthesisUtterance === "undefined"
      ) {
        return;
      }
      const cleaned = sanitizeForSpeech(rawText);
      if (!cleaned) return;
      const gen = speechGenRef.current;
      const utterance = new SpeechSynthesisUtterance(cleaned);
      utterance.lang = lang;
      utterance.rate = 1.02;
      utterance.onstart = () => {
        if (gen !== speechGenRef.current) return;
        currentClauseConfirmedRef.current = "";
        speakingRef.current = true;
        setSpeaking(true);
      };
      utterance.onboundary = (event) => {
        if (gen !== speechGenRef.current) return;
        if (typeof event.charIndex === "number" && event.charIndex > 0) {
          currentClauseConfirmedRef.current = cleaned.slice(0, event.charIndex);
        }
      };
      const finish = (completed: boolean) => {
        if (gen !== speechGenRef.current) return;
        if (completed) {
          completedClausesRef.current = [...completedClausesRef.current, cleaned];
        }
        currentClauseConfirmedRef.current = "";
        pendingUtterancesRef.current = Math.max(0, pendingUtterancesRef.current - 1);
        if (pendingUtterancesRef.current === 0) {
          speakingRef.current = false;
          setSpeaking(false);
        }
      };
      utterance.onend = () => finish(true);
      utterance.onerror = () => finish(false);
      pendingUtterancesRef.current += 1;
      try {
        window.speechSynthesis.speak(utterance);
      } catch {
        finish(false);
      }
    },
    [lang],
  );

  const stopListening = useCallback(() => {
    const rec = recognitionRef.current;
    recognitionRef.current = null;
    if (rec) {
      rec.onresult = null;
      rec.onspeechstart = null;
      rec.onerror = null;
      rec.onend = null;
      rec.stop();
    }
    setListening(false);
    setInterimTranscript("");
  }, []);

  const startListening = useCallback(() => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) return;
    stopListening();
    setVoiceError(null);
    const rec = new Ctor();
    rec.lang = lang;
    rec.continuous = true;
    rec.interimResults = true;
    rec.onspeechstart = () => {
      if (speakingRef.current) {
        onBargeInRef.current(cancelSpeech());
      }
    };
    rec.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        const text = result[0]?.transcript?.trim() ?? "";
        if (!text) continue;
        if (result.isFinal) {
          if (speakingRef.current) {
            onBargeInRef.current(cancelSpeech());
          }
          setInterimTranscript("");
          onFinalRef.current(text);
        } else {
          interim += (interim ? " " : "") + text;
        }
      }
      if (interim) {
        setInterimTranscript(interim);
      }
    };
    rec.onerror = () => {
      setVoiceError("Microphone recognition unavailable or permission denied.");
      stopListening();
    };
    rec.onend = () => {
      recognitionRef.current = null;
      setListening(false);
      setInterimTranscript("");
    };
    recognitionRef.current = rec;
    try {
      rec.start();
      setListening(true);
    } catch {
      recognitionRef.current = null;
      setListening(false);
      setVoiceError("Unable to start browser microphone recognition.");
    }
  }, [cancelSpeech, lang, stopListening]);

  useEffect(() => {
    if (recognitionRef.current) {
      startListening();
    }
  }, [lang, startListening]);

  useEffect(() => {
    if (!speakEnabled) {
      cancelSpeech();
    }
  }, [cancelSpeech, speakEnabled]);

  useEffect(
    () => () => {
      stopListening();
      cancelSpeech();
    },
    [cancelSpeech, stopListening],
  );

  return {
    sttSupported,
    ttsSupported,
    listening,
    speaking,
    interimTranscript,
    voiceError,
    speakClause,
    cancelSpeech,
    resetTurnSpeech,
    startListening,
    stopListening,
  };
}
