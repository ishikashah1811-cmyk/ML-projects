"use client";

import { type ReactNode, createContext, useContext, useEffect, useState } from "react";

import { type Lang, STRINGS, type Strings, isLang } from "@/lib/i18n";

const KEY = "kapexai:lang";

interface LangState {
  lang: Lang;
  t: Strings;
  setLang: (lang: Lang) => void;
}

const LangContext = createContext<LangState>({ lang: "en", t: STRINGS.en, setLang: () => {} });

/** The website's language, remembered in this browser. The page is first drawn in English. */
export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(KEY);
      if (isLang(saved)) setLangState(saved);
    } catch {
      // Storage blocked: English until the user picks.
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  function setLang(next: Lang) {
    setLangState(next);
    try {
      window.localStorage.setItem(KEY, next);
    } catch {
      // Storage blocked: the choice lasts until the page closes.
    }
  }

  return <LangContext.Provider value={{ lang, t: STRINGS[lang], setLang }}>{children}</LangContext.Provider>;
}

export function useLang(): LangState {
  return useContext(LangContext);
}
