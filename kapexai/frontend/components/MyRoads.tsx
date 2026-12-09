"use client";

import { type RefObject, useState } from "react";

import { longDate } from "@/lib/plan";
import { type SavedRoad, browserStore, doneCount, readRoads, removeRoad } from "@/lib/roads";
import { useLang } from "./LangProvider";

/** The plans kept in this browser: open one to carry on, or remove it. */
export function MyRoads({ headingRef, onOpen, onStart }: {
  headingRef: RefObject<HTMLHeadingElement | null>;
  onOpen: (road: SavedRoad) => void;
  onStart: () => void;
}) {
  const { t, lang } = useLang();
  const store = browserStore();
  // Only shown after a click, never drawn on the server, so storage can be read straight away.
  const [roads, setRoads] = useState<SavedRoad[]>(() => (store ? readRoads(store) : []));
  const [said, setSaid] = useState("");

  function remove(road: SavedRoad) {
    if (!store) return;
    setRoads(removeRoad(store, road.key));
    setSaid(t.removed(road.plan.title));
    headingRef.current?.focus();
  }

  return (
    <section className="my-roads" aria-labelledby="roads-title">
      <h2 id="roads-title" ref={headingRef} tabIndex={-1}>
        {t.myRoads}
      </h2>
      <p className="muted">{t.roadsNote}</p>
      <p className="visually-hidden" aria-live="polite">
        {said}
      </p>

      {roads.length === 0 ? (
        <div className="roads-empty">
          <p>{t.roadsEmpty}</p>
          <button type="button" className="primary" onClick={onStart}>
            {t.startPlan}
          </button>
        </div>
      ) : (
        <ul className="roads">
          {roads.map((road) => {
            const total = road.plan.steps.length;
            const done = store ? doneCount(store, road) : 0;
            return (
              <li key={road.key} className="road-card">
                <div className="road-card-text">
                  <p className="road-card-kicker">
                    {t.pathShort[road.plan.direction]} <span aria-hidden="true">·</span>{" "}
                    {t.savedOn(longDate(new Date(road.savedAt), lang))}
                  </p>
                  <h3>{road.plan.title}</h3>
                  <p className="road-card-query">“{road.context.query}”</p>
                  <p className="road-card-progress">
                    <span className="road-meter" aria-hidden="true">
                      <span style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
                    </span>
                    {t.progress(done, total)}
                  </p>
                </div>
                <div className="talk-actions">
                  <button
                    type="button"
                    className="primary"
                    aria-label={t.openAria(road.plan.title)}
                    onClick={() => onOpen(road)}
                  >
                    {t.open}
                  </button>
                  <button
                    type="button"
                    className="quiet"
                    aria-label={t.removeAria(road.plan.title)}
                    onClick={() => remove(road)}
                  >
                    {t.remove}
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
