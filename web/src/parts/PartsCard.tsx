import { Fragment, useState, type CSSProperties, type ReactNode } from "react";
import type { CheckRow } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { sample, type Paint } from "../filaments/look";
import { onRelease } from "../lib/release";
import { measures } from "../lib/words";
import { letGo } from "../live/live";
import { CardEdge } from "./CardEdge";
import { kinds, type Kind } from "./kinds";
import type { Parts } from "./useParts";
import "./parts.css";

export interface PartsCardProps {
  parts: Parts;
  left: number;
  /** How wide the card is, and how wide one may draw it. Without it, it is as wide as ever. */
  width?: { now: number; least: number; most: number; onDone: (width: number | null) => void };
  below: boolean;
  /** Reset and Save, when they stand nowhere else. */
  unsaved?: ReactNode;
  rests?: boolean;
  colour: Paint;
  /** What one sets for the colour of one part (filaments/Colour.tsx). */
  colouring?: ((part: string, onPicking: (open: boolean) => void) => ReactNode) | undefined;
  onPicking?: (open: boolean) => void;
}

const nothing = () => {};
const NO_KIND: ReadonlySet<string> = new Set();
const turned = (some: ReadonlySet<string>, one: string) => new Set(some.has(one) ? [...some].filter((other) => other !== one) : [...some, one]);
const seen = (row: HTMLElement | null) => row?.scrollIntoView?.({ block: "nearest" });

/** Which parts there are, and what one can do with them. It stands beside the design, and folds away to one word. */
export function PartsCard({ parts, left, width, below, unsaved, rests, colour, colouring, onPicking = nothing }: PartsCardProps) {
  const [painting, setPainting] = useState<string | null>(null);
  const [unfolded, setUnfolded] = useState<ReadonlySet<string>>(NO_KIND);
  const { list, about, fresh, hidden, lit, apart, open, bent, joints } = parts;
  const [drawing, setDrawing] = useState<number | null>(null);
  const style = { left } as CSSProperties;
  if (parts.folded) {
    return (
      <button type="button" className="card pill parts-pill" data-below={below || undefined} style={style} onClick={() => parts.fold(false)}>
        <Icon name="parts" /> {list.length} parts
      </button>
    );
  }
  const row = (at: number, depth = 0) => {
    const part = list[at]!;
    return (
      <li key={part.name} data-inside={depth || undefined} ref={painting === part.name ? seen : undefined} data-hidden={hidden.has(at) || undefined}>
        {colouring ? (
          <button type="button" className="icon-button" aria-label={`Colour of ${part.name}`} data-hint={painting === part.name ? undefined : "Its colour"} data-more="Choose the filament for this part alone" aria-expanded={painting === part.name} onClick={() => setPainting(painting === part.name ? null : part.name)}>
            <i className="sample" style={{ background: sample(colour.parts?.[part.name] ?? colour) }} />
          </button>
        ) : null}
        <button type="button" className="its-name" aria-pressed={lit === at} data-hint={`${measures(part.size_mm)}. ${lit === at ? "Show all of them alike again" : "Light it up"}`} onClick={() => parts.light(at)}>
          <b>{part.name}</b>
          <span>{measures(part.size_mm)}</span>
        </button>
        {about?.parts[at]?.opens ? <button type="button" className="text-button" aria-label={`${open.has(at) ? "Close" : "Open"} ${part.name}`} disabled={hidden.has(at)} onClick={() => parts.lift(at)}>{open.has(at) ? "Close" : "Open"}</button> : null}
        <button type="button" className="icon-button" aria-label={`Show ${part.name}`} aria-pressed={!hidden.has(at)} data-hint={hidden.has(at) ? "Show it" : "Hide it"} data-more={hidden.has(at) ? undefined : "To see what’s behind it. Your download still has it"} onClick={() => parts.hide(at)}>
          <Icon name={hidden.has(at) ? "hidden" : "view"} />
        </button>
        {painting === part.name ? colouring?.(part.name, onPicking) : null}
      </li>
    );
  };
  // With many parts, those of one kind stand under one line, which hides and shows them all.
  const sorted = list.length > MANY ? kinds(list.map((part) => part.name)) : [];
  const byKind = sorted.some((kind) => kind.at.length > 1);
  /** A kind under one line, and each of its sorts under one of its own. */
  const group = (kind: Kind, depth = 0): ReactNode => {
    if (kind.at.length === 1) return row(kind.at[0]!, depth);
    const away = kind.at.every((at) => hidden.has(at));
    const shown = unfolded.has(kind.name) || kind.at.some((at) => at === lit || list[at]!.name === painting);
    const unfold = () => setUnfolded(turned(unfolded, kind.name));
    return (
      <Fragment key={`kind ${kind.name}`}>
        <li className="of-a-kind" data-inside={depth || undefined} data-hidden={away || undefined}>
          <button type="button" className="icon-button" aria-label={`${shown ? "Fold" : "Unfold"} ${kind.name}`} aria-expanded={shown} data-hint={shown ? "Fold them away" : "Show each of them"} onClick={unfold}>
            <Icon name={shown ? "down" : "fold"} />
          </button>
          <button type="button" className="its-name" onClick={unfold}>
            <b>{kind.name}</b> <i>({kind.at.length})</i>
          </button>
          <button type="button" className="icon-button" aria-label={`Show all of ${kind.name}`} aria-pressed={!away} data-hint={away ? "Show them all" : "Hide them all"} onClick={() => parts.hideSome(kind.at, !away)}>
            <Icon name={away ? "hidden" : "view"} />
          </button>
        </li>
        {shown ? (kind.sorts?.map((sort) => group(sort, depth + 1)) ?? kind.at.map((at) => row(at, depth + 1))) : null}
      </Fragment>
    );
  };
  const comesApart = about?.parts.some((part) => part.move.some((side) => side !== 0));
  return (
    <section className="card parts" aria-label="Parts" data-many={list.length > MANY || undefined} data-below={below || undefined} style={width ? { ...style, width: drawing ?? width.now } : style}>
      {width && width.most > width.least ? <CardEdge label="Width of Parts" width={drawing ?? width.now} least={width.least} most={width.most} onDraw={setDrawing} onDone={width.onDone} /> : null}
      <div className="head">
        <b>Parts</b>
        {unsaved}
        <button type="button" className="icon-button all" aria-label="Show all parts" aria-pressed={hidden.size < list.length} data-hint={hidden.size ? "Show all parts" : "Hide all parts"} onClick={() => parts.hideSome(list.map((_, at) => at), hidden.size === 0)}>
          <Icon name={hidden.size === list.length ? "hidden" : "view"} />
        </button>
        <IconButton icon="unfold" label="Fold the parts away" onClick={() => parts.fold(true)} />
      </div>
      <ul>
        {byKind ? sorted.map((kind) => group(kind)) : list.map((_, at) => row(at))}
      </ul>
      {comesApart ? (
        <div className="pull">
          <span aria-hidden="true">Together</span>
          <span className="slide" style={{ "--at": apart } as CSSProperties}>
            <i />
            <input type="range" min={0} max={100} value={Math.round(apart * 100)} aria-label="Pull the parts apart" aria-valuetext={apart === 0 ? "Together" : apart === 1 ? "Apart" : `${Math.round(apart * 100)} percent apart`} onChange={(event) => parts.pull(Number(event.target.value) / 100)} />
          </span>
          <span aria-hidden="true">Apart</span>
        </div>
      ) : null}
      {joints.length ? (
        <div role="group" aria-label="Bend it" className="bend">
          <p><b>Bend it</b></p>
          {joints.map(({ at, bends }) => (
            <label key={at} className="joint">
              <span>{bends.label}</span>
              <b>{Math.round(bent[at]!)}°</b>
              <span className="slide" style={{ "--at": (bent[at]! - bends.from) / (bends.to - bends.from) } as CSSProperties}>
                <i />
                <input type="range" min={bends.from} max={bends.to} step={1} value={bent[at]} aria-label={bends.label} aria-valuetext={`${Math.round(bent[at]!)} degrees`} disabled={rests} onChange={(event) => parts.bend(at, Number(event.target.value))} onPointerDown={() => onRelease(letGo)} onKeyUp={letGo} onBlur={letGo} />
              </span>
            </label>
          ))}
        </div>
      ) : null}
      <Fit rows={fresh ? (about?.together ?? []) : []} />
    </section>
  );
}

const MOST = 3;
/** With more parts than this, each gets a line and no more. */
const MANY = 6;

/** Whether they go together. What is good of many is said in one sentence, and only what isn't is told one by one. */
function Fit({ rows }: { rows: CheckRow[] }) {
  const wrong = rows.filter((row) => row.status === "look");
  const told = rows.length === 1 ? rows : wrong.slice(0, MOST);
  return (
    <div className="fit" aria-live="polite">
      {told.map((row) => (
        <p key={row.id} data-look={row.status === "look" || undefined}>
          <Icon name={row.status === "look" ? "look" : "good"} size="small" />
          <span><b>{row.label}.</b> {row.says}</span>
        </p>
      ))}
      {rows.length > 1 && wrong.length === 0 ? <p><Icon name="good" size="small" /> <span>They all go together well.</span></p> : null}
      {wrong.length > MOST ? <p><i /> <span>And {wrong.length - MOST} more. “Will it print?” tells all of them.</span></p> : null}
    </div>
  );
}
