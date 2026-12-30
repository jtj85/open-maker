/** The words of another language. The page is written in English, and each of its sentences is looked up here as it stands. */
export interface Words {
  /** A sentence, a label, or the piece of a sentence that stands between two values. */
  same: Record<string, string>;
  /** A sentence with values in it: "{0} of {1}". The values are put into the other one at the same numbers. */
  like: Record<string, string>;
}

export type Say = (text: string) => string;

const SAYS_LITTLE = 8;
const SHORT = 40;
const VALUE = /\{(\d+)\}/g;
const quoted = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** How a text is said with these words. What isn't known stays as it is, so that half a translation still says everything. */
export function sayer(words: Words): Say {
  const like = Object.entries(words.like)
    .map(([from, to]) => {
      const numbers = [...from.matchAll(VALUE)].map((found) => Number(found[1]));
      const fixed = from.replace(VALUE, "").length;
      return { fixed, numbers, to, found: new RegExp(`^${from.split(VALUE).map((piece, at) => (at % 2 ? "([\\s\\S]+?)" : quoted(piece))).join("")}$`) };
    })
    .filter(({ fixed }) => fixed > 1)
    .sort((one, other) => other.fixed - one.fixed); // the one that says most by itself is tried first
  const known = new Map<string, string | null>();

  const whole = (text: string): string | null => {
    if (Object.hasOwn(words.same, text)) return words.same[text]!;
    for (const { found, numbers, to, fixed } of like) {
      const values = found.exec(text);
      // A pattern that says little by itself, as "{0} of {1}", is meant for short values and not for whole sentences around an "of".
      if (!values || (fixed < SAYS_LITTLE && values.slice(1).some((value) => value.length > SHORT))) continue;
      return to.replace(VALUE, (_, number: string) => {
        const value = values[numbers.indexOf(Number(number)) + 1] ?? "";
        const inside = value.trim();
        return Object.hasOwn(words.same, inside) ? value.replace(inside, words.same[inside]!) : value;
      });
    }
    return null;
  };

  /** What the computer says is often two sentences put together. Each is looked up by itself. */
  const pieces = (text: string) => text.split(/(?<=[.!?:])\s+(?=[A-Z“\d])/);

  return (text) => {
    const inside = text.replace(/\s+/g, " ").trim();
    if (inside.length < 2 || !/[A-Za-z]{2}/.test(inside)) return text;
    let said = known.get(inside);
    if (said === undefined) {
      const some = pieces(inside);
      const each = some.length > 1 ? some.map(whole) : [];
      said = each.length && each.every((one) => one !== null) ? each.join(" ") : (whole(inside) ?? (each.some((one) => one !== null) ? some.map((piece, at) => each[at] ?? piece).join(" ") : null));
      if (known.size > 20_000) known.clear();
      known.set(inside, said);
    }
    if (said === null) return text;
    return (/^\s*/.exec(text)?.[0] ?? "") + said + (/\s*$/.exec(text)?.[0] ?? "");
  };
}
