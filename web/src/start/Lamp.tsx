import { useEffect, useRef } from "react";

/**
 * A tower of a castle on its cloud beside the box. In this version it stands where the desk lamp of the original does, and it is
 * still called the lamp. A small print head on its top prints a ball, its catapult throws that into the box, and a dragon flies
 * round it. It is decoration, hidden from screen readers, and stands still for whoever asked their computer for less motion.
 * The other one who lives here is the print head over the line: Title.tsx.
 */

const SUN = "var(--lamp, #f4c64e)";
const SKY = "#afc6dc";
const BRASS = "var(--brass, #ddb05a)";
const PAPER = "var(--sketch-paper)";
/** A waxing moon, its horns to the right, round the middle of its own drawing. */
const MOON = "M3 -12A12 12 0 1 0 12 5A10 10 0 0 1 3 -12Z";
/** After the last letter nothing is thrown into the box for this long, in milliseconds. */
const QUIET = 5000;

export const lively = () => typeof window.matchMedia !== "function" || !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** It throws its ball into the box, to say where to write. While somebody writes there, nothing flies into their words. */
export function Lamp() {
  const lamp = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const it = lamp.current;
    const box = it?.parentElement;
    if (!it || !box || !lively()) return;
    let timer = 0;
    const typed = () => {
      it.setAttribute("data-typing", "");
      window.clearTimeout(timer);
      timer = window.setTimeout(() => it.removeAttribute("data-typing"), QUIET);
    };
    box.addEventListener("input", typed);
    return () => {
      window.clearTimeout(timer);
      box.removeEventListener("input", typed);
    };
  }, []);
  const cloud = "M2 110V106Q2 97 12 97Q14 89 24 90Q31 83 39 90Q50 89 50 99Q58 100 58 106V110Z";
  const tower = "M13.4 97L15.6 16H36.4L38.6 97Z";
  const top = "M11 16V5H15.4V9.4H20.6V5H31.4V9.4H36.6V5H41V16Z";
  const door = "M21.4 97V82A4.6 4.6 0 0 1 30.6 82V97Z";
  const windows = "M23.6 58V47.6A2.4 2.4 0 0 1 28.4 47.6V58ZM23.6 36V27.6A2.4 2.4 0 0 1 28.4 27.6V36Z";
  const head = "M14.4 -45H21.6V-39.6H14.4Z";
  const nozzle = "M16 -39.6H20L19.2 -37H16.8Z";
  const flag = "M10 -60L21 -56.4L10 -52.8Z";
  const weight = "M36.6 -6.6H42.2V-1H36.6Z";
  return (
    <svg className="lamp" ref={lamp} viewBox="0 0 120 112" overflow="visible" aria-hidden="true">
      <Dragon where="back" />
      <g transform="translate(86 -44)">
        <path d={MOON} fill={SUN} opacity="0.85" />
        <path className="pen" d={MOON} />
        <path className="pen" d="M-27 -11V-5M-30 -8H-24M24 -22V-17M21.5 -19.5H26.5" opacity="0.6" />
      </g>
      <path d={tower} fill={PAPER} />
      <path d={top} fill={PAPER} />
      <path d="M15.6 16H36.4L36.6 21H15.4Z" fill={BRASS} opacity="0.45" />
      <path d={door} fill={BRASS} opacity="0.45" />
      <path d={windows} fill={SKY} opacity="0.7" />
      <g className="pen">
        <path d={tower} />
        <path d={top} />
        <path d="M15.4 21H36.6" />
        <path d={door} />
        <path d="M26 82V97" opacity="0.5" />
        <path d={windows} />
        <path d="M14.4 70H19M33 76H38.2M14.9 42H18.6M33.6 30H37" opacity="0.5" />
      </g>
      {/* the print head on its post, with the pennant */}
      <Rod from={[10, 5]} to={[10, -52]} width={3.4} />
      <Rod from={[10, -48]} to={[18, -48]} width={3.4} />
      <path d={flag} fill={BRASS} opacity="0.45" />
      <path d={head} fill={PAPER} />
      <path d={nozzle} fill={BRASS} opacity="0.75" />
      <circle className="print-tip" cx="18" cy="-36.4" r="2.4" fill={SUN} />
      <g className="pen">
        <path d="M10 -52V-60" />
        <path d={flag} />
        <path d={head} />
        <path d={nozzle} />
        <path d="M16 -43H20" opacity="0.5" />
      </g>
      {/* the catapult: its arm turns round the joint on its stand */}
      <Rod from={[25, 5]} to={[30, -13]} width={3.4} />
      <Rod from={[35, 5]} to={[30, -13]} width={3.4} />
      <g className="throws">
        <Rod from={[39.4, -3.8]} to={[18, -27.4]} width={4.6} />
        <path d={weight} fill={BRASS} opacity="0.75" />
        <path d="M13 -30.4Q18 -24.6 23 -30.4L21.6 -27Q18 -24.4 14.4 -27Z" fill={PAPER} />
        <g className="pen">
          <path d={weight} />
          <path d="M13 -30.4Q18 -24.6 23 -30.4" />
        </g>
      </g>
      <Joint at={[30, -13]} r={3.4} />
      <g className="ball-along">
        <g className="ball-up">
          <g className="ball">
            <circle cx="18" cy="-32.4" r="3.8" fill={SUN} />
            <circle className="pen" cx="18" cy="-32.4" r="3.8" />
            <path className="pen" d="M14.8 -33.8H21.2M14.4 -31.8H21.6M15.2 -29.9H20.8" opacity="0.4" strokeWidth={0.7} />
          </g>
        </g>
      </g>
      <path d={cloud} fill={PAPER} />
      <path d="M12 105.4H48" stroke={SKY} strokeWidth={3} strokeLinecap="round" />
      <path className="pen" d={cloud} />
      <Dragon where="front" />
    </svg>
  );
}

/** It flies to the right before the tower and back behind it, so it is drawn twice, and one of the two is seen. */
function Dragon({ where }: { where: "front" | "back" }) {
  const body = "M-14 4Q-9 -4 -2 0.6Q4 4.6 9.6 -0.4";
  const wing = "M-4 -0.6Q-7 -8 -10.4 -13Q-4.4 -11.4 -1 -8Q1 -11.6 5.4 -14Q5.6 -6 4 0.8Z";
  const snout = "M8.6 -4.2Q13.4 -4.6 17.6 -1.6Q18.6 0 17 1.2Q12.8 3.2 8.6 2.6Z";
  return (
    <g transform="translate(70 -74)">
      <g className="dragon" data-where={where}>
        <g className="dragon-turns">
          <g className="wing">
            <path d={wing} fill={BRASS} opacity="0.45" />
            <path className="pen" d={wing} strokeWidth={1.1} />
            <path className="pen" d="M-1 -8L0.4 -0.4" opacity="0.5" strokeWidth={0.8} />
          </g>
          <path d="M-14 4L-20.6 1.6L-17.4 7.4Z" fill={PAPER} stroke="currentColor" strokeWidth={1.1} strokeLinejoin="round" />
          <path d={body} fill="none" stroke="currentColor" strokeWidth={5.6} strokeLinecap="round" />
          <path d={body} fill="none" stroke={PAPER} strokeWidth={3.4} strokeLinecap="round" />
          <path d="M-9.4 -1.2L-8 -4.4L-6 -1.8M-3.6 -0.6L-2 -3.6L0 -0.4" className="pen" strokeWidth={0.9} />
          <path d={snout} fill={PAPER} stroke="currentColor" strokeWidth={1.1} strokeLinejoin="round" />
          <path className="pen" d="M9.6 -4.2L8.4 -7.6L11.8 -4.6" strokeWidth={0.9} />
          <circle cx="13.4" cy="-1.6" r="0.9" fill="currentColor" />
          <path className="fire" d="M19 -0.4Q23 -3 27 -1.4Q24.6 -0.2 27.4 1.6Q23 2.6 19 0.6Z" fill={SUN} />
        </g>
      </g>
    </g>
  );
}

/** As the arm of the lamp was drawn: a dark line with a paper one inside. */
function Rod({ from, to, width }: { from: [number, number]; to: [number, number]; width: number }) {
  const d = `M${from[0]} ${from[1]}L${to[0]} ${to[1]}`;
  return (
    <>
      <path d={d} stroke="currentColor" strokeWidth={width} strokeLinecap="round" />
      <path d={d} stroke={PAPER} strokeWidth={width - 2.4} strokeLinecap="round" />
    </>
  );
}

function Joint({ at, r }: { at: [number, number]; r: number }) {
  return (
    <g fill={PAPER} stroke="currentColor">
      <circle cx={at[0]} cy={at[1]} r={r} strokeWidth={1.3} />
      <circle cx={at[0]} cy={at[1]} r={r * 0.38} strokeWidth={0.9} />
    </g>
  );
}
