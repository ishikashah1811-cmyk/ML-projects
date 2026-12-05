"use client";

import { useRef, useState } from "react";

import { PlanError, requestAnswer } from "@/lib/api";
import { askExample, suggestedQuestions } from "@/lib/plan";
import type { Plan, Reply, Turn } from "@/lib/types";
import { FactText } from "./FactText";

/** Earlier answered turns sent with each question, so "and the UK?" makes sense. */
const HISTORY = 6;

interface Exchange {
  question: string;
  reply: Reply | null;
  error?: string;
}

export function AskBox({ plan, numbers }: { plan: Plan; numbers: Map<string, number> }) {
  const [text, setText] = useState("");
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
      const reply = await requestAnswer(plan, q, history, current.signal);
      setExchanges((all) => all.map((e, i) => (i === index ? { ...e, reply } : e)));
    } catch (error) {
      if (current.signal.aborted) return;
      const message = error instanceof PlanError ? error.message : "Something went wrong. Please try again.";
      setExchanges((all) => all.map((e, i) => (i === index ? { ...e, error: message } : e)));
    }
  }

  function stop() {
    controller.current?.abort();
    setExchanges((all) => all.filter((e) => e.reply !== null || e.error));
  }

  return (
    <section id="ask" className="section ask-box" aria-labelledby="ask-title">
      <h3 id="ask-title">Questions about this report</h3>
      <p className="muted">
        {Object.keys(plan.facts).length > 0
          ? "Ask anything about the plan. Answers follow the same rule as the report: every number comes from a source listed below."
          : "Ask anything about the plan. Answers never make up figures: where a number would matter, we tell you how to find it."}
      </p>

      {exchanges.length > 0 && (
        <ol className="thread" aria-live="polite">
          {exchanges.map((e, i) => (
            <li key={i}>
              <p className="you-said">{e.question}</p>
              {e.error ? (
                <p className="error">{e.error}</p>
              ) : e.reply === null ? (
                <p className="answer thinking">
                  <span className="spinner" aria-hidden="true" /> Thinking…{" "}
                  <button type="button" className="link" onClick={stop}>
                    Stop
                  </button>
                </p>
              ) : (
                <p className={e.reply.status === "answered" ? "answer" : "answer muted"}>
                  <FactText text={e.reply.answer} facts={plan.facts} numbers={numbers} />
                </p>
              )}
            </li>
          ))}
        </ol>
      )}

      {exchanges.length === 0 && (
        <div className="suggestions">
          {suggestedQuestions(plan).map((q) => (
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
          Your question
        </label>
        <input
          id="follow-up"
          type="text"
          maxLength={500}
          value={text}
          placeholder={askExample(plan)}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" className="primary" disabled={busy || text.trim().length < 3}>
          Ask
        </button>
      </form>
    </section>
  );
}
