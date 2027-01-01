import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api } from "../api/client";
import type { Beds, PrintColours, Version } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { Pop } from "../components/Pop";
import { said } from "../state";
import "./print.css";

const AGAIN = 1500;

/** "1 h 35 min", and with days where it takes some. */
export function lasts(seconds: number): string {
  const minutes = Math.max(1, Math.round(seconds / 60));
  const hours = minutes < 1440 ? Math.floor(minutes / 60) : Math.round(minutes / 60);
  if (hours >= 24) return [`${Math.floor(hours / 24)} d`, hours % 24 ? `${hours % 24} h` : ""].filter(Boolean).join(" ");
  return [hours ? `${hours} h` : "", minutes % 60 ? `${minutes % 60} min` : ""].filter(Boolean).join(" ");
}

export const weighs = (grams: number) => (grams >= 1000 ? `${(grams / 1000).toFixed(2)} kg` : `${Math.round(grams)} g`);

const pieces = (many: number) => (many === 1 ? "1 piece" : `${many} pieces`);

interface PrepareProps {
  version: Version;
  /** The slicer is connected. */
  on: boolean;
  /** What was changed by hand becomes a version first. */
  onOpen: () => void;
  /** What stands here until the version is the one that is on the screen. */
  wait: ReactNode;
  onSettings: () => void;
}

/** From the design to beds that are ready: each colour on beds of its own, sliced by the slicer. Whoever wants to print opens them there. */
export function Prepare({ version: { design, number }, on, onOpen, wait, onSettings }: PrepareProps) {
  const [beds, setBeds] = useState<Beds | null>(null);
  const [wrong, setWrong] = useState("");
  const [again, setAgain] = useState(false); // the colours once more, though there are beds
  const look = useCallback(() => api.beds(design).then(setBeds, () => undefined), [design]);
  const working = beds?.state === "working";
  useEffect(() => {
    if (on) void look();
  }, [on, look]);
  useEffect(() => {
    if (!working && !beds?.busy) return;
    const timer = window.setInterval(() => void look(), AGAIN);
    return () => window.clearInterval(timer);
  }, [working, beds?.busy, look]);
  const does = (what: Promise<unknown>) => {
    setWrong("");
    what.catch((error: unknown) => setWrong(said(error)));
  };
  const begin = (filaments: string[], spools?: (number | null)[]) => does(api.prepare(design, number, filaments, spools).then((now) => { setBeds(now); setAgain(false); }));
  const ready = beds?.file && !again;

  return (
    <Pop className="text-button" listClass="have prepare" label="Prepare the print" hint="Beds ready for your printer, with time and weight" onOpen={() => { setWrong(""); setAgain(false); onOpen(); if (on) void look(); }} stays fits button={working ? <><i className="dots" aria-hidden="true"><i /><i /><i /></i> Preparing</> : <><Icon name="push" /> Prepare the print</>}>
      {(close) => (
        <>
          <h3>Prepare the print</h3>
          {!on ? (
            <>
              <p>Connect Anycubic Slicer Next first, and choose your printer and its profiles.</p>
              <div><button type="button" className="strong" onClick={() => { close(); onSettings(); }}>Choose the printer</button></div>
            </>
          ) : wait ?? (working || ready ? (
            <>
              <Made beds={beds} number={number} />
              <div>
                {working ? <button type="button" className="link" onClick={() => does(api.stopPreparing(design).then(setBeds))}>Stop</button> : <button type="button" className="link" onClick={() => setAgain(true)}>Prepare again</button>}
                {beds.file ? <button type="button" className="strong" onClick={() => does(api.openBeds(design))}>Open in the slicer</button> : null}
              </div>
            </>
          ) : (
            <>
              {beds?.state === "failed" ? <p className="red" role="alert">{beds.trouble}</p> : null}
              {beds?.busy ? <p role="status">{`The slicer is preparing “${beds.busy}” right now. This one can begin after it.`}</p> : null}
              <Colours key={number} design={design} number={number} waits={Boolean(beds?.busy)} onBegin={begin} onSettings={() => { close(); onSettings(); }} />
            </>
          ))}
          {wrong ? <p className="red" role="alert">{wrong}</p> : null}
          <IconButton icon="close" label="Close" onClick={close} />
        </>
      )}
    </Pop>
  );
}

/** In a list: where it lies, its colour, and how much there is. */
const spool = ({ slot, name, left }: { slot: number; name: string; left: number | null }) => (left === null ? `Place ${slot}: ${name}` : `Place ${slot}: ${name}, ${left} %`);

/** Before it begins: one filament for each colour of the design. */
function Colours({ design, number, waits, onBegin, onSettings }: { design: string; number: number; waits: boolean; onBegin: (filaments: string[], spools?: (number | null)[]) => void; onSettings: () => void }) {
  const [there, setThere] = useState<PrintColours | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [spools, setSpools] = useState<(number | null)[]>([]);
  const [wrong, setWrong] = useState("");
  const [pressed, setPressed] = useState(false);
  useEffect(() => {
    let here = true;
    api.printColours(design, number).then(
      (now) => { if (here) { setThere(now); setChosen(now.colours.map((one) => one.filament ?? "")); setSpools(now.colours.map((one) => one.spool?.slot ?? null)); } },
      (error: unknown) => here && setWrong(said(error)),
    );
    return () => { here = false; };
  }, [design, number]);
  if (wrong) return <p className="red" role="alert">{wrong}</p>;
  if (!there) return <p role="status">Looking at the colours</p>;
  const lies = (at: number) => there.box?.lies.find((one) => one.slot === spools[at]);
  /** With the spool comes the filament that it is of. */
  const lay = (at: number, slot: number | null) => {
    const its = there.box?.lies.find((one) => one.slot === slot)?.filament;
    setSpools(spools.map((was, which) => (which === at ? slot : was)));
    if (its) setChosen(chosen.map((was, which) => (which === at ? its : was)));
  };
  const process = there.processes.find((one) => one.name === there.process)?.says;
  return (
    <>
      <p><b>{there.printer}</b> · <b>{there.auto ? "Automatic settings" : process}</b></p>
      <p className="hint">Each colour gets beds of its own, so nothing is wasted on changing filament. It doesn’t start printing.</p>
      <section className="its-colours" aria-label="Filament for each colour">
        {there.colours.map((one, at) => (
          <label key={`${one.hex} ${one.material}`}>
            <span><i className="its-dot" style={{ background: one.hex }} /> <span>{pieces(one.parts)}</span></span>
            <select aria-label={`Filament for ${one.name || one.hex}`} value={chosen[at]} onChange={(event) => setChosen(chosen.map((was, its) => (its === at ? event.target.value : was)))}>
              {there.filaments.map((each) => <option key={each.name} value={each.name}>{each.says}</option>)}
            </select>
            {there.box?.lies.length ? (
              <span className="its-spool">
                <i className="its-dot" style={{ background: lies(at)?.hex ?? "transparent" }} />
                <select aria-label={`Spool for ${one.name || one.hex}`} value={spools[at] ?? ""} onChange={(event) => lay(at, Number(event.target.value) || null)}>
                  {there.box.lies.map((each) => <option key={each.slot} value={each.slot}>{spool(each)}</option>)}
                  <option value="">Not in the box</option>
                </select>
              </span>
            ) : null}
          </label>
        ))}
      </section>
      {there.box?.trouble ? <p className="hint" role="status">{there.box.trouble}</p> : null}
      <div>
        <button type="button" className="link" onClick={onSettings}>Printer and profiles</button>
        <button type="button" className="strong" disabled={waits || pressed} onClick={() => { setPressed(true); window.setTimeout(() => setPressed(false), 2000); if (there.box) onBegin(chosen, spools); else onBegin(chosen); }}>Prepare</button>
      </div>
    </>
  );
}

/** How far it is, and what came of it. */
function Made({ beds, number }: { beds: Beds; number: number }) {
  const { beds: all = [], colours = [], state, step, sliced } = beds;
  const through = all.filter((one) => one.seconds !== undefined);
  const sum = (of: "seconds" | "grams") => through.reduce((so, one) => so + (one[of] ?? 0), 0);
  return (
    <>
      {state === "working" ? (
        <p role="status"><i className="dots" aria-hidden="true"><i /><i /><i /></i> {step === "beds" ? "Arranging the pieces on the beds" : `Working out how long each bed takes: ${through.length} of ${all.length}`}</p>
      ) : state === "failed" ? <p className="red" role="alert">{beds.trouble}</p> : null}
      {beds.number !== number && beds.number ? <p>{`These beds are from version ${beds.number}. Prepare them again for what you see now.`}</p> : null}
      {sliced ? <p><b>{all.length === 1 ? "1 bed" : `${all.length} beds`}</b> · <b>{lasts(sum("seconds"))}</b> · <b>{weighs(sum("grams"))}</b></p> : all.length && state === "working" ? <p>You can open them already. In the slicer you then press Slice.</p> : null}
      {all.length ? (
        <ul className="its-beds" aria-label="Beds">
          {all.map((one) => (
            <li key={one.number}>
              <details>
                <summary>
                  <span>{one.colours.map((at) => <i key={at} className="its-dot" style={{ background: colours[at]?.hex }} />)} <span>{`Bed ${one.number}`}</span></span>
                  <span>{pieces(one.parts.length)}</span>
                  <span>{one.seconds === undefined ? "" : lasts(one.seconds)}</span>
                  <span>{one.grams === undefined ? "" : weighs(one.grams)}</span>
                </summary>
                <small>{one.parts.join(", ")}</small>
              </details>
            </li>
          ))}
        </ul>
      ) : null}
      {beds.tuned && !(state === "working" && step === "beds") ? <p className="hint">{[beds.tuned.quick ? `Higher layers, so faster: ${beds.tuned.quick}` : "", beds.tuned.supports ? `With supports: ${beds.tuned.supports}` : "", beds.tuned.brim ? `With a brim: ${beds.tuned.brim}` : ""].filter(Boolean).map((one) => <span key={one}>{one}</span>)}</p> : null}
      {beds.file && !beds.tuned ? <p className="hint">In the slicer, look whether a piece needs supports before you print.</p> : null}
    </>
  );
}
