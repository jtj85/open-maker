import { useRef, type KeyboardEvent, type PointerEvent } from "react";

interface CardEdgeProps {
  label: string;
  width: number;
  least: number;
  most: number;
  /** While it is drawn: only the card follows. */
  onDraw: (width: number | null) => void;
  /** Once it is let go: the design moves over, one time. `null` is the usual width. */
  onDone: (width: number | null) => void;
}

const STEP = 16;

/** The right edge of a card that floats on the design. One draws it to make the card wider, as those between the panels. */
export function CardEdge({ label, width, least, most, onDraw, onDone }: CardEdgeProps) {
  const held = useRef<{ from: number; width: number; now: number } | null>(null);
  const within = (wide: number) => Math.round(Math.min(most, Math.max(least, wide)));
  const begin = (event: PointerEvent<HTMLElement>) => {
    if (event.button !== 0) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture?.(event.pointerId);
    event.currentTarget.dataset["separator"] = "active"; // as the package says it of its own
    held.current = { from: event.clientX, width, now: width };
  };
  const move = (event: PointerEvent<HTMLElement>) => {
    if (!held.current) return;
    held.current.now = within(held.current.width + event.clientX - held.current.from);
    onDraw(held.current.now);
  };
  const end = (event: PointerEvent<HTMLElement>) => {
    const was = held.current;
    if (!was) return;
    held.current = null;
    delete event.currentTarget.dataset["separator"];
    onDraw(null);
    if (was.now !== was.width) onDone(was.now);
  };
  const press = (event: KeyboardEvent) => {
    const to = { ArrowLeft: width - STEP, ArrowRight: width + STEP, Home: least, End: most }[event.key];
    if (to === undefined) return;
    event.preventDefault();
    onDone(within(to));
  };
  return <div role="separator" tabIndex={0} className="edge" aria-orientation="vertical" aria-label={label} aria-valuenow={width} aria-valuemin={least} aria-valuemax={most} onPointerDown={begin} onPointerMove={move} onPointerUp={end} onPointerCancel={end} onLostPointerCapture={end} onDoubleClick={() => onDone(null)} onKeyDown={press} />;
}
