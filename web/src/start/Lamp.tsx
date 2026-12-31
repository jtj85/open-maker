import { useEffect, useRef } from "react";

/**
 * A tower of a castle on its cloud beside the box, and the moon above it. In this version it stands where the desk lamp of the
 * original does, and it is still called the lamp. It is decoration, hidden from screen readers, and stands still for whoever asked
 * their computer for less motion. The other one who lives here is the print head: Shelf.tsx.
 */

const SUN = "var(--lamp, #f4c64e)";
const SKY = "#afc6dc";
/** A waxing moon, its horns to the right, round the middle of its own drawing. */
const MOON = "M3 -12A12 12 0 1 0 12 5A10 10 0 0 1 3 -12Z";
const ROOF = "var(--tower-roof, #3a63d8)";
const FLAG = "var(--tower-flag, #ff6e50)";
const PAPER = "var(--sketch-paper)";
/** How long the lamp stays with one thing before it turns to the next, in milliseconds. */
const STAY = [2600, 6400] as const;

export const lively = () => typeof window.matchMedia !== "function" || !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * The moon lights the box. When somebody writes, its light grows and nods. Left alone, the light goes up to the line above now and then, or along the box.
 */
export function Lamp() {
  const lamp = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const it = lamp.current;
    const box = it?.parentElement;
    if (!it || !box || !lively()) return;
    let typed = 0;
    // The box is ready to write in from the start, so what counts is whether somebody writes.
    const nod = () => {
      typed = performance.now();
      delete it.dataset.looks;
      it.setAttribute("data-typing", "");
      it.setAttribute("data-nod", "");
    };
    const done = () => it.removeAttribute("data-nod");
    let timer = 0;
    const next = () => {
      const busy = performance.now() - typed < 5000;
      if (!busy) it.removeAttribute("data-typing");
      if (busy || it.dataset.looks) delete it.dataset.looks;
      else it.dataset.looks = Math.random() < 0.6 ? "up" : "along";
      timer = window.setTimeout(next, STAY[0] + Math.random() * (STAY[1] - STAY[0]));
    };
    timer = window.setTimeout(next, STAY[0]);
    box.addEventListener("input", nod);
    it.addEventListener("animationend", done);
    return () => {
      window.clearTimeout(timer);
      box.removeEventListener("input", nod);
      it.removeEventListener("animationend", done);
    };
  }, []);
  const cloud = "M2 110V106Q2 97 12 97Q14 89 24 90Q31 83 39 90Q50 89 50 99Q58 100 58 106V110Z";
  const tower = "M12 97V8H40V97Z";
  const top = "M8 8V-4H14V2H20V-4H32V2H38V-4H44V8Z";
  const roof = "M13 -22L26 -50L39 -22Z";
  return (
    <svg className="lamp" ref={lamp} viewBox="0 0 120 112" overflow="visible" aria-hidden="true">
      <defs>
        <linearGradient id="lamp-light" gradientUnits="userSpaceOnUse" x1="0" y1="8" x2="0" y2="150">
          <stop offset="0" stopColor={SUN} stopOpacity="0.8" />
          <stop offset="0.5" stopColor={SUN} stopOpacity="0.32" />
          <stop offset="1" stopColor={SUN} stopOpacity="0" />
        </linearGradient>
      </defs>
      {/* the light comes from the moon over the tower, and turns with what it looks at */}
      <g transform="translate(78 -34)">
        <g className="head">
          <g transform="rotate(-24)">
            <path className="light" d="M-9 10L-58 150H58L9 10Z" fill="url(#lamp-light)" />
          </g>
        </g>
        <path d={MOON} fill={SUN} />
        <path className="pen" d={MOON} />
        <path d="M-27 -13l1.6 3.6 3.6 1.6-3.6 1.6-1.6 3.6-1.6-3.6-3.6-1.6 3.6-1.6ZM24 -22l1.1 2.5 2.5 1.1-2.5 1.1-1.1 2.5-1.1-2.5-2.5-1.1 2.5-1.1Z" fill={SUN} />
      </g>
      <g>
        <path d={tower} fill={PAPER} />
        <path d={top} fill={PAPER} />
        <path d="M17 -4V-22H35V-4Z" fill={PAPER} />
        <path d="M23 -8V-15A3 3 0 0 1 29 -15V-8Z" fill={SKY} />
        <path d={roof} fill={ROOF} />
        <path d="M26 -50V-64" stroke="currentColor" strokeWidth={1.4} strokeLinecap="round" />
        <path d="M26 -64L40 -59L26 -54Z" fill={FLAG} />
        <path d="M21 97V80A5 5 0 0 1 31 80V97Z" fill={ROOF} opacity="0.85" />
        <path d="M23 52V40A3 3 0 0 1 29 40V52Z" fill={SKY} />
        <path d="M23 28V20A3 3 0 0 1 29 20V28Z" fill={SKY} />
        <g className="pen">
          <path d={tower} />
          <path d={top} />
          <path d="M17 -4V-22M35 -4V-22" />
          <path d="M23 -8V-15A3 3 0 0 1 29 -15V-8Z" />
          <path d={roof} />
          <path d="M26 -64L40 -59L26 -54" />
          <path d="M21 97V80A5 5 0 0 1 31 80V97" />
          <path d="M23 52V40A3 3 0 0 1 29 40V52ZM23 28V20A3 3 0 0 1 29 20V28Z" />
          <path d="M12 66H18M34 74H40M12 36H17M35 14H40" opacity="0.5" />
        </g>
      </g>
      <path d={cloud} fill={PAPER} />
      <path d="M12 105.4H48" stroke={SKY} strokeWidth={3} strokeLinecap="round" />
      <g className="pen">
        <path d={cloud} />
      </g>
    </svg>
  );
}
