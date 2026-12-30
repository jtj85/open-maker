/** Parts of one kind stand together in the list: those whose names begin with the same word. "Wall left" and "Wall 2" are walls. */
export interface Kind {
  name: string;
  /** Where its parts stand among all of them. */
  at: number[];
}

const firstWord = (name: string) => name.trim().split(/[\s_\-.,:;()]+/)[0] || name;

/** In the order in which each kind comes first. A part that is the only one of its kind is a kind of one. */
export function kinds(names: readonly string[]): Kind[] {
  const found = new Map<string, Kind>();
  names.forEach((name, at) => {
    const word = firstWord(name);
    const key = word.toLowerCase();
    const kind = found.get(key) ?? { name: word, at: [] };
    kind.at.push(at);
    found.set(key, kind);
  });
  return [...found.values()];
}
