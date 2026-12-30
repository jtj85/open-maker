import type { Say } from "./say";

/** What a person reads or hears of an element besides its text. */
const SAID = ["aria-label", "data-hint", "data-more", "placeholder", "title", "alt", "aria-valuetext", "aria-description"];
/** What somebody typed, and what is a program. */
const NOT_IN = "script, style, textarea, code, pre, [contenteditable], [translate=no]";

interface Was { from: string; to: string }

let watching: MutationObserver | null = null;
const texts = new Map<Text, Was>();
const marks = new Map<Element, Map<string, Was>>();

function text(node: Text, say: Say) {
  const was = texts.get(node);
  if (was?.to === node.data) return; // our own word
  if (node.parentElement?.closest(NOT_IN)) return;
  const to = say(node.data);
  if (to === node.data) return void texts.delete(node);
  texts.set(node, { from: node.data, to });
  node.data = to;
}

function mark(element: Element, name: string, say: Say) {
  const now = element.getAttribute(name);
  const was = marks.get(element)?.get(name);
  if (now === null || was?.to === now) return;
  const to = say(now);
  if (to === now) return void marks.get(element)?.delete(name);
  if (!marks.has(element)) marks.set(element, new Map());
  marks.get(element)!.set(name, { from: now, to });
  element.setAttribute(name, to);
}

function all(root: Node, say: Say) {
  if (root instanceof Text) return text(root, say);
  if (!(root instanceof Element)) return;
  for (const name of SAID) if (root.hasAttribute(name)) mark(root, name, say);
  for (const element of root.querySelectorAll(SAID.map((name) => `[${name}]`).join(","))) for (const name of SAID) if (element.hasAttribute(name)) mark(element, name, say);
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walk.nextNode(); node; node = walk.nextNode()) text(node as Text, say);
}

/** The page as it is written, in English again. */
export function asWritten() {
  watching?.disconnect();
  watching = null;
  for (const [node, { from, to }] of texts) if (node.data === to) node.data = from;
  for (const [element, names] of marks) for (const [name, { from, to }] of names) if (element.getAttribute(name) === to) element.setAttribute(name, from);
  texts.clear();
  marks.clear();
}

/** Says all that stands on the page with other words, and all that comes later. React writes English, and never looks at what stands there. */
export function sayIt(say: Say) {
  asWritten();
  all(document.body, say);
  watching = new MutationObserver((changes) => {
    for (const change of changes) {
      if (change.type === "characterData") all(change.target, say);
      else if (change.type === "attributes" && change.attributeName) mark(change.target as Element, change.attributeName, say);
      else for (const node of change.addedNodes) all(node, say);
    }
    // What has left the page is forgotten.
    if (texts.size > 5000) for (const node of texts.keys()) if (!node.isConnected) texts.delete(node);
    if (marks.size > 5000) for (const element of marks.keys()) if (!element.isConnected) marks.delete(element);
  });
  watching.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: SAID });
}
