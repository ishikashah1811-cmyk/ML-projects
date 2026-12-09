"use client";

import { useEffect, useRef, useState } from "react";

import { PlanError, requestAnswer } from "@/lib/api";
import { askExample, suggestedQuestions } from "@/lib/plan";
import type { Plan, Reply, Turn } from "@/lib/types";
import { FactText } from "./FactText";
import { useLang } from "./LangProvider";

/** Earlier answered turns sent with each question, so "and the UK?" makes sense. */
const HISTORY = 6;

/** Words to start a question with, from "Ask about this step". `n` changes on every click. */
export interface AskDraft {
  text: string;
  n: number;
}

interface Exchange {
  question: string;
  reply: Reply | null;
  error?: string;
}

export function AskBox({ plan, numbers, linked = true, draft = null }: {
  plan: Plan;
  numbers: Map<string, number>;
  linked?: boolean;
  draft?: AskDraft | null;
}) {
  const { t, lang } = useLang();
  const [text, setText] = useState("");
  const field = useRef<HTMLInputElement>(null);

  // "Ask about this step": start the question with the step's name, and put the cursor after it.
  useEffect(() => {
    if (!draft) return;
    setText(draft.text);
    const el = field.current;
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    el.focus({ preventScroll: true });
    requestAnimationFrame(() => el.setSelectionRange(draft.text.length, draft.text.length));
  }, [draft]);
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const controller = useRef<AbortController | null>(null);
  const busy = exchanges.some((e) => e.reply === null && !e.error);

  async function ask(question: string) {
    const q = question.trim();
    if (q.length < 3 || busy) return;
    const history: Turn[] = exchanges
      .filter((e) => e.reply?.status === "answered")
      .slice(-HISTORY)
      .map((e) => ({ question: e.question, answer: e.reply!.answer }));
    const index = exchanges.length;
    setExchanges((all) => [...all, { question: q, reply: null }]);
    setText("");
    const current = new AbortController();
    controller.current = current;
    try {
      const reply = await requestAnswer(plan, q, history, lang, current.signal);
      setExchanges((all) => all.map((e, i) => (i === index ? { ...e, reply } : e)));
    } catch (error) {
      if (current.signal.aborted) return;
      const message = error instanceof PlanError ? error.message : t.failed;
      setExchanges((all) => all.map((e, i) => (i === index ? { ...e, error: message } : e)));
    }
  }

  function stop() {
    controller.current?.abort();
    setExchanges((all) => all.filter((e) => e.reply !== null || e.error));
  }

  return (
    <section id="ask" className="section ask-box" aria-labelledby="ask-title">
      <h3 id="ask-title">{t.askTitle}</h3>
      <p className="muted">{Object.keys(plan.facts).length > 0 ? t.askNoteFacts : t.askNoteNoFacts}</p>

      {exchanges.length > 0 && (
        <ol className="thread" aria-live="polite">
          {exchanges.map((e, i) => (
            <li key={i}>
              <p className="you-said">{e.question}</p>
              {e.error ? (
                <p className="error">{e.error}</p>
              ) : e.reply === null ? (
                <p className="answer thinking">
                  <span className="spinner" aria-hidden="true" /> {t.thinking}{" "}
                  <button type="button" className="link" onClick={stop}>
                    {t.stop}
                  </button>
                </p>
              ) : (
                <p className={e.reply.status === "answered" ? "answer" : "answer muted"}>
                  <FactText text={e.reply.answer} facts={plan.facts} numbers={numbers} linked={linked} />
                </p>
              )}
            </li>
          ))}
        </ol>
      )}

      {exchanges.length === 0 && (
        <div className="suggestions">
          {suggestedQuestions(plan, lang).map((q) => (
            <button key={q} type="button" className="chip" onClick={() => ask(q)}>
              {q}
            </button>
          ))}
        </div>
      )}

      <form
        className="ask-form"
        onSubmit={(e) => {
          e.preventDefault();
          ask(text);
        }}
      >
        <label htmlFor="follow-up" className="visually-hidden">
          {t.yourQuestion}
        </label>
        <input
          ref={field}
          id="follow-up"
          type="text"
          maxLength={500}
          value={text}
          placeholder={askExample(plan, lang)}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" className="primary" disabled={busy || text.trim().length < 3}>
          {t.ask}
        </button>
      </form>
    </section>
  );
}
