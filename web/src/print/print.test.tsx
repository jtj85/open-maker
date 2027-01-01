import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { Beds, Slicer, Version } from "../api/types";
import { lasts, Prepare, weighs } from "./Prepare";
import { PrinterChoice } from "./PrinterChoice";

const S1 = "One 0.4 nozzle";
const chosen = {
  printer: S1, process: "0.20 @One", filament: "PLA @One",
  processes: [{ name: "0.12 @One", says: "0.12mm Fine" }, { name: "0.20 @One", says: "0.20mm Standard" }],
  filaments: [{ name: "PLA @One", says: "Maker PLA", material: "PLA" }, { name: "PETG @One", says: "Maker PETG", material: "PETG" }],
};
const slicer: Slicer = { here: true, on: true, ...chosen, printers: [{ name: S1, model: "One", nozzle: "0.4", bed: [250, 250, 250] }, { name: "One 0.6 nozzle", model: "One", nozzle: "0.6", bed: [250, 250, 250] }, { name: "Big 0.4 nozzle", model: "Big", nozzle: "0.4", bed: [420, 420, 500] }] };
const version = { design: "box", number: 3 } as Version;
const white = { hex: "#ffffff", material: "PLA", name: "White", parts: 2, filament: "PLA @One" };
const made: Beds = { state: "done", number: 3, sliced: true, file: "Box-v3.3mf", colours: [white], beds: [{ number: 1, colours: [0], parts: ["Box", "Lid"], seconds: 5698, grams: 51.6 }, { number: 2, colours: [0], parts: ["Foot"], seconds: 90000, grams: 1000 }] };

afterEach(() => vi.restoreAllMocks());

describe("the printer in the settings", () => {
  it("is connected with one press, and then there is something to choose", async () => {
    vi.spyOn(api, "slicer").mockResolvedValue({ here: true, on: false });
    const choose = vi.spyOn(api, "chooseSlicer").mockResolvedValue(slicer);
    const changed = vi.fn();
    render(<PrinterChoice onChanged={changed} />);
    fireEvent.click(await screen.findByRole("button", { name: "Connect the slicer" }));
    expect(await screen.findByLabelText("Printer")).toHaveProperty("value", "One");
    expect(changed).toHaveBeenCalledOnce();
    expect(screen.getByText("It prints up to 250 × 250 × 250 mm. Designs are checked against that.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Printer"), { target: { value: "Big" } }); // the nozzle stays as wide
    await waitFor(() => expect(choose).toHaveBeenLastCalledWith({ printer: "Big 0.4 nozzle" }));
    await waitFor(() => expect(screen.getByLabelText("Print profile")).toHaveProperty("disabled", false));
    fireEvent.change(screen.getByLabelText("Print profile"), { target: { value: "0.12 @One" } });
    await waitFor(() => expect(choose).toHaveBeenLastCalledWith({ process: "0.12 @One" }));
    await waitFor(() => expect(screen.getByLabelText("Print profile")).toHaveProperty("disabled", false));
    fireEvent.change(screen.getByLabelText("Print profile"), { target: { value: "auto" } });
    await waitFor(() => expect(choose).toHaveBeenLastCalledWith({ auto: true }));
  });

  it("says where to get the slicer when there is none", async () => {
    vi.spyOn(api, "slicer").mockResolvedValue({ here: false, on: false });
    render(<PrinterChoice onChanged={vi.fn()} />);
    expect(await screen.findByText(/isn’t on this computer/)).toBeTruthy();
  });
});

const card = (on = true, onSettings = vi.fn()) => render(<div><Prepare version={version} on={on} onOpen={vi.fn()} wait={null} onSettings={onSettings} /></div>);
const open = async () => act(async () => { fireEvent.click(screen.getByRole("button", { name: /Prepare the print/ })); });

describe("preparing a print", () => {
  it("leads to the settings when nothing is connected, and asks for nothing", async () => {
    const beds = vi.spyOn(api, "beds");
    const settings = vi.fn();
    card(false, settings);
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Choose the printer" }));
    expect(settings).toHaveBeenCalledOnce();
    expect(beds).not.toHaveBeenCalled();
  });

  it("takes a filament for each colour, and shows each bed with its time and weight", async () => {
    vi.spyOn(api, "beds").mockResolvedValue({ state: "none" });
    vi.spyOn(api, "printColours").mockResolvedValue({ ...chosen, colours: [white] });
    const prepare = vi.spyOn(api, "prepare").mockResolvedValue(made);
    const opens = vi.spyOn(api, "openBeds").mockResolvedValue({});
    card();
    await open();
    fireEvent.change(await screen.findByLabelText("Filament for White"), { target: { value: "PETG @One" } });
    fireEvent.click(screen.getByRole("button", { name: "Prepare" }));
    expect(prepare).toHaveBeenCalledWith("box", 3, ["PETG @One"], undefined);
    expect(await screen.findByText("2 beds")).toBeTruthy();
    expect(screen.getByText("1 d 3 h")).toBeTruthy();
    expect(screen.getByText("1.05 kg")).toBeTruthy();
    expect(screen.getByText("Box, Lid")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Open in the slicer" }));
    expect(opens).toHaveBeenCalledWith("box");
  });

  it("says which spool in the box goes with each colour, and when there is none or it can't be read", async () => {
    vi.spyOn(api, "beds").mockResolvedValue({ state: "none" });
    const lies = [{ slot: 2, hex: "#f1f0ed", name: "White", material: "PLA", left: 91, filament: "PLA @One" }, { slot: 1, hex: "#333333", name: "Black", material: "PETG", left: null, filament: "PETG @One" }];
    const colours = vi.spyOn(api, "printColours").mockResolvedValue({ ...chosen, colours: [{ ...white, spool: { ...lies[0]!, alike: true } }, { ...white, hex: "#808080", name: "Grey", spool: { ...lies[1]!, alike: false } }, { ...white, hex: "#6a3fa0", name: "Purple", spool: null }], box: { lies, trouble: "" } });
    const { unmount } = card();
    await open();
    expect(await screen.findByLabelText("Spool for White")).toHaveProperty("value", "2");
    const purple = screen.getByLabelText("Spool for Purple");
    expect(purple).toHaveProperty("value", "");
    const prepare = vi.spyOn(api, "prepare").mockResolvedValue(made);
    fireEvent.change(purple, { target: { value: "1" } }); // it is printed in another colour, and with what that spool is of
    expect(screen.getByLabelText("Filament for Purple")).toHaveProperty("value", "PETG @One");
    expect(screen.getAllByText("Place 2: White, 91 %").length).toBe(3);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Prepare" })); });
    expect(prepare).toHaveBeenCalledWith("box", 3, ["PLA @One", "PLA @One", "PETG @One"], [2, 1, 1]);
    unmount();
    colours.mockResolvedValue({ ...chosen, colours: [white], box: { lies: [], trouble: "The filament box could not be read. Are you online?" } });
    card();
    await open();
    expect(await screen.findByText(/could not be read/)).toBeTruthy();
    expect(screen.queryByLabelText("Spool for White")).toBeNull();
  });

  it("says how far it is, and which version the beds are of", async () => {
    vi.spyOn(api, "beds").mockResolvedValue({ ...made, state: "working", step: "times", sliced: false, number: 2, beds: [made.beds![0]!, { number: 2, colours: [0], parts: ["Foot"] }] });
    const stop = vi.spyOn(api, "stopPreparing").mockResolvedValue({ state: "stopped" });
    card();
    await waitFor(() => expect(screen.getByText("Preparing")).toBeTruthy());
    await open();
    expect(screen.getByText(/Working out how long each bed takes: 1 of 2/)).toBeTruthy();
    expect(screen.getByText(/from version 2/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(stop).toHaveBeenCalledWith("box");
  });

  it("writes times and weights the way one says them", () => {
    expect([20, 5698, 3600, 90000, 86400].map(lasts)).toEqual(["1 min", "1 h 35 min", "1 h", "1 d 1 h", "1 d"]);
    expect([51.6, 999, 1051].map(weighs)).toEqual(["52 g", "999 g", "1.05 kg"]);
  });
});
