import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { read } from "../src/kept.ts";
import { inWords, menuInWords } from "../src/say.ts";

test("the window says it in the language of the page, and in English as it is written", () => {
  assert.equal(inWords("en", "“A castle” isn’t finished."), "“A castle” isn’t finished.");
  assert.equal(inWords("it", "“Castello 2” isn’t finished."), "“Castello 2” non è finito.");
  assert.equal(inWords("it", "If you quit now, it stops. Every finished version stays."), "Se esci adesso, si ferma. Ogni versione finita resta.");
});

test("every sentence of the page before the page is known", () => {
  const page = readFileSync(new URL("../src/start.html", import.meta.url), "utf8").split("<body>")[1];
  const said = [...page.matchAll(/<(?:p|b|a)\b[^>]*>([^<]+)</g)].map(([, text]) => text);
  assert.ok(said.length > 12);
  for (const text of said) assert.notEqual(inWords("it", text), text, text);
});

test("the menus too, with those of the system", () => {
  const click = () => undefined;
  const [file, edit] = menuInWords("it", [{ label: "View", submenu: [{ label: "Zoom in", click }, { type: "separator" }, { role: "quit" }] }, { role: "editMenu" }]);
  assert.equal(file.label, "Visualizza");
  assert.deepEqual(file.submenu, [{ label: "Ingrandisci", click }, { type: "separator" }, { role: "quit", label: "Esci" }]);
  assert.equal(edit.label, "Modifica");
  assert.equal(edit.submenu[0].label, "Annulla");
});

test("the language is remembered, and nonsense is English", () => {
  assert.equal(read('{"language":"it"}').language, "it");
  assert.equal(read('{"language":"xx"}').language, undefined);
});
