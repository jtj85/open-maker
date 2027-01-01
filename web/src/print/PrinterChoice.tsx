import { useEffect, useState, type ReactNode } from "react";
import { api } from "../api/client";
import type { Slicer } from "../api/types";
import { said } from "../state";
import "./print.css";

/** Stands for no profile: the program chooses. */
const AUTO = "auto";

/** In the settings: the slicer that is connected, the printer, and the profiles it prints with. */
export function PrinterChoice({ onChanged }: { onChanged: () => void }) {
  const [slicer, setSlicer] = useState<Slicer | null>(null);
  const [wrong, setWrong] = useState("");
  const [asking, setAsking] = useState(false);
  const take = (answer: Promise<Slicer>, changed: boolean) => {
    setWrong("");
    setAsking(true);
    answer.then(
      (now) => { setSlicer(now); if (changed) onChanged(); },
      (error: unknown) => setWrong(said(error)),
    ).finally(() => setAsking(false));
  };
  useEffect(() => {
    let here = true;
    api.slicer().then((now) => here && setSlicer(now), (error: unknown) => here && setWrong(said(error)));
    return () => { here = false; };
  }, []);
  const choose = (what: Parameters<typeof api.chooseSlicer>[0]) => take(api.chooseSlicer(what), true);

  return (
    <section className="chosen-printer" aria-label="My printer" aria-busy={asking}>
      <h3>My printer</h3>
      {!slicer ? (wrong ? null : <p className="hint" role="status">Looking for the slicer</p>) : !slicer.here ? (
        <>
          <p className="hint">Anycubic Slicer Next isn’t on this computer. Install it, open it once and choose your printer. Then it can be connected here.</p>
          <p><button type="button" className="done" disabled={asking} onClick={() => take(api.slicer(), false)}>Look again</button></p>
        </>
      ) : !slicer.on ? (
        <>
          <p className="hint">Anycubic Slicer Next is on this computer. Connect it, and it prepares the beds for your designs with the printer and the profiles that you choose here.</p>
          <p><button type="button" className="strong" disabled={asking} onClick={() => choose({ on: true })}>Connect the slicer</button></p>
        </>
      ) : <Chosen slicer={slicer} asking={asking} onChoose={choose} />}
      {wrong ? <p className="red" role="alert">{wrong}</p> : null}
    </section>
  );
}

function Chosen({ slicer, asking, onChoose }: { slicer: Slicer; asking: boolean; onChoose: (what: Parameters<typeof api.chooseSlicer>[0]) => void }) {
  const { printers = [], processes = [], filaments = [] } = slicer;
  const mine = printers.find((one) => one.name === slicer.printer);
  const models = [...new Set(printers.map((one) => one.model))];
  const nozzles = printers.filter((one) => one.model === mine?.model);
  /** With another model the nozzle stays as wide, where there is such a one. */
  const byModel = (model: string) => {
    const its = printers.filter((one) => one.model === model);
    const next = its.find((one) => one.nozzle === mine?.nozzle) ?? its.find((one) => one.nozzle === "0.4") ?? its[0];
    if (next) onChoose({ printer: next.name });
  };
  return (
    <>
      <Choice label="Printer" value={mine?.model} disabled={asking} onChange={byModel}>{models.map((one) => <option key={one}>{one}</option>)}</Choice>
      <Choice label="Nozzle" value={mine?.name} disabled={asking} onChange={(printer) => onChoose({ printer })}>{nozzles.map((one) => <option key={one.name} value={one.name}>{one.nozzle} mm</option>)}</Choice>
      <Choice label="Print profile" value={slicer.auto ? AUTO : slicer.process} disabled={asking} onChange={(process) => onChoose(process === AUTO ? { auto: true } : { process })}><option value={AUTO}>Automatic: the best for each piece</option>{processes.map((one) => <option key={one.name} value={one.name}>{one.says}</option>)}</Choice>
      <Choice label="Usual filament" value={slicer.filament} disabled={asking} onChange={(filament) => onChoose({ filament })}>{filaments.map((one) => <option key={one.name} value={one.name}>{one.says}</option>)}</Choice>
      {slicer.auto ? <p className="hint">Upright walls get higher layers and print faster. Round and small pieces stay fine. Supports and a brim come only where a piece needs them.</p> : null}
      {mine ? <p className="hint">{`It prints up to ${mine.bed.join(" × ")} mm. Designs are checked against that.`}</p> : null}
      <label className="reads-spools"><input type="checkbox" checked={Boolean(slicer.spools)} disabled={asking} onChange={(event) => onChoose({ spools: event.target.checked })} /><span>Suggest the filaments in my ACE</span></label>
      <p className="hint">It asks Anycubic’s cloud what lies in the box, with the account that you signed in with in the slicer. It only reads.</p>
      <p><span className="hint">Connected to Anycubic Slicer Next. Profiles that you save there stand here too.</span><button type="button" className="link" disabled={asking} onClick={() => onChoose({ on: false })}>Disconnect</button></p>
    </>
  );
}

function Choice({ label, value, disabled, onChange, children }: { label: string; value: string | null | undefined; disabled: boolean; onChange: (value: string) => void; children: ReactNode }) {
  return <label><span>{label}</span><select value={value ?? ""} disabled={disabled} onChange={(event) => onChange(event.target.value)}>{children}</select></label>;
}
