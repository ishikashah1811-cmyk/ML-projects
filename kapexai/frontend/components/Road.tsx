"use client";

import { useEffect, useRef, useState } from "react";

import {
  type NodeState,
  ROAD,
  fitsAcross,
  labelLeft,
  labelWidth,
  roadPoints,
  segment,
  walked,
} from "@/lib/road";
import type { Step } from "@/lib/types";
import { useLang } from "./LangProvider";

interface Props {
  steps: Step[];
  states: NodeState[];
  /** Go to a step: in the conversation, show it; in the report, scroll to it. */
  onPick?: (index: number) => void;
}

/**
 * Every step as a stop on a winding road, with "You are here". Across the page where there is room,
 * top to bottom on a phone. The road draws itself once; nothing keeps moving.
 */
export function Road({ steps, states, onPick }: Props) {
  const { t } = useLang();
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setWidth(Math.round(el.clientWidth));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const name = (i: number) => {
    const words = [t.roadStep(String(i + 1), steps[i].title)];
    if (states[i] === "now") words.push(t.youAreHere);
    else if (states[i] === "done") words.push(t.roadDone);
    return words.join(", ");
  };

  const across = width > 0 && fitsAcross(steps.length, width);

  return (
    <div ref={box} className={across ? "road" : "road is-down"}>
      {width === 0 ? null : across ? (
        <Across steps={steps} states={states} width={width} name={name} onPick={onPick} />
      ) : (
        <ol className="road-down" aria-label={t.roadLabel}>
          {steps.map((step, i) => (
            <li
              key={step.id}
              className={`road-stop is-${states[i]}${walked(states, i) ? " is-walked" : ""}`}
              aria-current={states[i] === "now" ? "step" : undefined}
            >
              <Stop index={i} state={states[i]} name={name(i)} onPick={onPick} />
              <span className="road-label" aria-hidden="true">
                <span className="road-title">{step.title}</span>
                {states[i] === "now" && <span className="road-here">{t.youAreHere}</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function Across({ steps, states, width, name, onPick }: {
  steps: Step[];
  states: NodeState[];
  width: number;
  name: (i: number) => string;
  onPick?: (index: number) => void;
}) {
  const { t } = useLang();
  const points = roadPoints(steps.length, width);
  const label = labelWidth(steps.length, width);

  return (
    <div className="road-across" style={{ height: ROAD.height }}>
      <svg className="road-lines" width={width} height={ROAD.height} aria-hidden="true">
        {points.slice(1).map((to, i) => {
          const d = segment(points[i], to);
          return walked(states, i + 1) ? (
            <path
              key={i}
              d={d}
              pathLength={1}
              className="road-walked"
              style={{ animationDelay: `${0.15 + i * 0.22}s` }}
            />
          ) : (
            <path key={i} d={d} className="road-ahead" />
          );
        })}
      </svg>
      <ol aria-label={t.roadLabel}>
        {steps.map((step, i) => {
          const p = points[i];
          const left = labelLeft(p.x, label, width);
          return (
            <li
              key={step.id}
              className={`road-stop is-${states[i]}`}
              aria-current={states[i] === "now" ? "step" : undefined}
            >
              <span className="road-node" style={{ left: p.x, top: p.y }}>
                <Stop index={i} state={states[i]} name={name(i)} onPick={onPick} />
              </span>
              <span
                className={p.up ? "road-label is-up" : "road-label"}
                aria-hidden="true"
                style={
                  p.up
                    ? { left, width: label, bottom: ROAD.height - p.y + ROAD.gap }
                    : { left, width: label, top: p.y + ROAD.gap }
                }
              >
                <span className="road-title">{step.title}</span>
                {states[i] === "now" && <span className="road-here">{t.youAreHere}</span>}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** One stop: a tick when done, its number otherwise. A button when it can take you to the step. */
function Stop({ index, state, name, onPick }: {
  index: number;
  state: NodeState;
  name: string;
  onPick?: (index: number) => void;
}) {
  const mark = state === "done" ? <Tick /> : <span className="road-num">{index + 1}</span>;
  return onPick ? (
    <button type="button" className="road-dot" aria-label={name} onClick={() => onPick(index)}>
      {mark}
    </button>
  ) : (
    <span className="road-dot">
      <span className="visually-hidden">{name}</span>
      <span aria-hidden="true">{mark}</span>
    </span>
  );
}

function Tick() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
