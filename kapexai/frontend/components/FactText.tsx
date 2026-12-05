"use client";

import { displayFact, exactFact, splitFacts } from "@/lib/plan";
import type { Fact } from "@/lib/types";
import { useLang } from "./LangProvider";

interface Props {
  text: string;
  facts: Record<string, Fact>;
  numbers: Map<string, number>;
}

/** Text with each {fact_id} replaced by its sourced value, linked to the source list. */
export function FactText({ text, facts, numbers }: Props) {
  const { t, lang } = useLang();
  return (
    <>
      {splitFacts(text, facts).map((segment, i) => {
        if (segment.kind === "text") return <span key={i}>{segment.text}</span>;
        const { fact, id } = segment;
        if (!fact) return <span key={i} className="fact fact-missing">{t.dataUnavailable}</span>;
        const n = numbers.get(id);
        const value = displayFact(fact, lang);
        return (
          <a key={i} className="fact" href={`#source-${id}`} aria-label={t.factAria(value, n, fact.label)}>
            {value}
            <sup aria-hidden="true">{n}</sup>
            <span className="fact-pop" aria-hidden="true">
              <strong>{exactFact(fact, lang)}</strong>
              <span>{fact.label}</span>
              <span className="fact-src">
                {fact.source_name} · {t.sourceN(n)}
              </span>
            </span>
          </a>
        );
      })}
    </>
  );
}
