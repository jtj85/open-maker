import { useSyncExternalStore } from "react";
import { keep, kept } from "../lib/kept";
import { asWritten, sayIt } from "./page";
import { sayer, type Say, type Words } from "./say";

/** The page is written in English. Another language is its words, looked up as they come onto the screen. */
export type Language = "en" | "it";
export const LANGUAGES: [Language, string][] = [["en", "English"], ["it", "Italiano"]];

const KEY = "open-maker.language";
const WORDS: Record<Exclude<Language, "en">, () => Promise<{ default: Words }>> = { it: () => import("./it") };

const chosen = (): Language => (LANGUAGES.some(([one]) => one === kept(KEY)) ? (kept(KEY) as Language) : "en");
let now: Language = "en";
let say: Say = (text) => text;
const told = new Set<() => void>();

async function put(language: Language) {
  now = language;
  told.forEach((tell) => tell());
  document.documentElement.lang = language;
  say = (text) => text;
  if (language === "en") return asWritten();
  const words = (await WORDS[language]()).default;
  if (now !== language) return;
  say = sayer(words);
  sayIt(say);
}

/** For what never stands on the page, as a notice of the computer. */
export const inWords: Say = (text) => say(text);

/** At the start of the page: the language that was chosen here the last time. */
export const startLanguage = () => (chosen() === "en" ? undefined : void put(chosen()));

export function chooseLanguage(language: Language) {
  keep(KEY, language);
  void put(language);
}

export const useLanguage = () => useSyncExternalStore((tell) => (told.add(tell), () => void told.delete(tell)), () => now);
