"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { useLang } from "./LangProvider";

/** Whether the user asked their device for less motion. */
export function prefersLessMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * The example idea, typed into the empty box's placeholder once, a letter at a time. It stops, and
 * shows in full, as soon as the user is in the box; with less motion asked for, it never types.
 */
export function useTypedPlaceholder(text: string): [string, () => void] {
  const [shown, setShown] = useState("");
  const stopped = useRef(false);

  useEffect(() => {
    stopped.current = false;
    if (prefersLessMotion()) {
      setShown(text);
      return;
    }
    let i = 0;
    let timer = window.setTimeout(function tick() {
      if (stopped.current) return;
      i += 1;
      setShown(text.slice(0, i));
      if (i < text.length) timer = window.setTimeout(tick, 42);
    }, 900);
    return () => window.clearTimeout(timer);
  }, [text]);

  const stop = () => {
    stopped.current = true;
    setShown(text);
  };
  return [shown, stop];
}

/**
 * A picture of routes from India to a few markets. Only decoration: it says nothing the page does
 * not say in words. One dot travels to the UAE once, about three seconds; nothing loops.
 */
export function RouteMap() {
  const dot = useRef<SVGAnimateMotionElement>(null);
  // Before the trip there is no dot; with less motion asked for, it simply sits at the UAE.
  const [dotAt, setDotAt] = useState<"none" | "moving" | "still">("none");
  const moving = dotAt === "moving";

  useEffect(() => {
    if (prefersLessMotion()) {
      setDotAt("still");
      return;
    }
    const timer = window.setTimeout(() => setDotAt("moving"), 700);
    return () => window.clearTimeout(timer);
  }, []);

  // Start before the first paint, so the dot is never seen at the corner of the picture.
  useLayoutEffect(() => {
    if (moving) dot.current?.beginElement();
  }, [moving]);

  const route = "M300 290 C 270 210 230 190 190 215";
  return (
    <div className="route-map" aria-hidden="true">
      <svg viewBox="0 0 520 520" width="100%">
        <defs>
          <pattern id="route-dots" width="14" height="14" patternUnits="userSpaceOnUse">
            <circle cx="2" cy="2" r="1.3" fill="#7fd8be" fillOpacity="0.34" />
          </pattern>
          <radialGradient id="route-halo" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#7fd8be" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#7fd8be" stopOpacity="0" />
          </radialGradient>
        </defs>
        <circle cx="260" cy="260" r="250" fill="url(#route-halo)" />
        <circle cx="260" cy="260" r="205" fill="url(#route-dots)" />
        <circle cx="260" cy="260" r="205" fill="none" stroke="#7fd8be" strokeOpacity="0.22" />
        <circle cx="260" cy="260" r="238" fill="none" stroke="#b5ebda" strokeOpacity="0.3" strokeDasharray="2 12" strokeLinecap="round" />
        <circle cx="260" cy="260" r="222" fill="none" stroke="#f2b866" strokeOpacity="0.26" strokeDasharray="40 30 4 30" />

        <g fill="none" stroke="#7fd8be" strokeWidth="1.8" strokeDasharray="6 14" strokeLinecap="round" strokeOpacity="0.8">
          <path d="M300 290 C 260 150 200 110 150 110" />
          <path d="M300 290 C 220 380 130 360 80 300" />
          <path d="M300 290 C 330 350 370 360 410 380" />
        </g>
        <path d={route} fill="none" stroke="#f2b866" strokeWidth="3" strokeDasharray="8 12" strokeLinecap="round" className="route-main" />

        <circle cx="150" cy="110" r="6" fill="#7fd8be" />
        <circle cx="80" cy="300" r="6" fill="#7fd8be" />
        <circle cx="410" cy="380" r="6" fill="#7fd8be" />
        <circle cx="190" cy="215" r="9" fill="#f2b866" />
        <circle cx="190" cy="215" r="9" fill="#f2b866" className="route-pulse" />
        <circle cx="300" cy="290" r="11" fill="#e9f1ec" />
        <circle cx="300" cy="290" r="11" fill="#e9f1ec" className="route-pulse is-late" />

        {/* Rests at the UAE; travels there from India once when the page opens. */}
        {moving ? (
          <circle r="5" fill="#ffe2b0">
            <animateMotion
              ref={dot}
              dur="3s"
              begin="indefinite"
              fill="freeze"
              path={route}
              keyPoints="0;1"
              keyTimes="0;1"
              calcMode="spline"
              keySplines="0.4 0 0.2 1"
            />
          </circle>
        ) : (
          dotAt === "still" && <circle cx="190" cy="215" r="5" fill="#ffe2b0" />
        )}

        <g fontWeight="600">
          <text x="316" y="296" fill="#e9f1ec" fontSize="15">India</text>
          <text x="128" y="204" fill="#ffd9a0" fontSize="15">UAE</text>
          <text x="162" y="104" fill="#bfe9dc" fontSize="14" fontWeight="500">UK</text>
          <text x="38" y="328" fill="#bfe9dc" fontSize="14" fontWeight="500">USA</text>
          <text x="388" y="408" fill="#bfe9dc" fontSize="14" fontWeight="500">Singapore</text>
        </g>
      </svg>
    </div>
  );
}

/** Below the form: how it works, and where the figures come from. */
export function Intro({ onSample }: { onSample: () => void }) {
  const { t } = useLang();
  return (
    <div className="intro">
      <section id="how" className="intro-block" aria-labelledby="how-title">
        <h2 id="how-title">{t.howTitle}</h2>
        <ol className="how-steps">
          {t.howSteps.map(([title, text], i) => (
            <li key={title} style={{ animationDelay: `${0.1 + i * 0.12}s` }}>
              <span className="how-num" aria-hidden="true">
                {i + 1}
              </span>
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="figures-band" aria-labelledby="figures-title">
        <div>
          <h2 id="figures-title">{t.figuresTitle}</h2>
          <p>{t.figuresText}</p>
        </div>
        <button type="button" className="primary" onClick={onSample}>
          {t.seeSample}
        </button>
      </section>
    </div>
  );
}
