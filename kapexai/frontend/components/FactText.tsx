"use client";

import { Fragment } from "react";

import { displayFact, exactFact, type Scope, scopeNotes, splitFacts } from "@/lib/plan";
import type { Fact } from "@/lib/types";
import { useLang } from "./LangProvider";

interface Props {
  text: string;
  facts: Record<string, Fact>;
  numbers: Map<string, number>;
  /** False where the source list is not on the page: the figure is shown, with no link. */
  linked?: boolean;
}

/** Text with each {fact_id} replaced by its sourced value, linked to the source list. */
export function FactText({ text, facts, numbers, linked = true }: Props) {
  const { t, lang } = useLang();
  const segments = splitFacts(text, facts);
  const scopes = scopeNotes(segments);
  const note = (scope: Scope | null) =>
    scope && (
      <span className="fact-scope" title={t.counts(scope.full)}>
        {" "}
        ({t.counts(scope.short)})
      </span>
    );
  return (
    <>
      {segments.map((segment, i) => {
        if (segment.kind === "text") return <span key={i}>{segment.text}</span>;
        const { fact, id } = segment;
        if (!fact) return <span key={i} className="fact fact-missing">{t.dataUnavailable}</span>;
        const n = numbers.get(id);
        const value = displayFact(fact, lang);
        if (!linked) {
          return (
            <Fragment key={i}>
              <span className="fact" title={`${exactFact(fact, lang)} · ${fact.label} · ${fact.source_name}`}>
                {value}
              </span>
              {note(scopes[i])}
            </Fragment>
          );
        }
        return (
          <Fragment key={i}>
            <a className="fact" href={`#source-${id}`} aria-label={t.factAria(value, n, fact.label)}>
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
            {note(scopes[i])}
          </Fragment>
        );
      })}
    </>
  );
}
