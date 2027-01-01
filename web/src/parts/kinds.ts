/** Parts of one kind stand together in the list: those whose names begin with the same word. "Wall left" and "Wall 2" are walls. */
export interface Kind {
  name: string;
  /** Where its parts stand among all of them. */
  at: number[];
  /** The sorts of it, by the next word, where there are many: "Pins double 1" and "Pins half 2". Those without a sort of their own are kinds of one. */
  sorts?: Kind[];
}

/** So many of a kind are still seen at a glance. */
const GLANCE = 6;

const wordsOf = (name: string) => name.trim().split(/[\s_\-.,:;()]+/).filter(Boolean);

/** In the order in which each kind comes first. A part that is the only one of its kind is a kind of one. */
export function kinds(names: readonly string[]): Kind[] {
  return by(names, names.map((_, at) => at), 0).map((kind) => {
    if (kind.at.length <= GLANCE) return kind;
    const sorts = by(names, kind.at, 1);
    // one sort alone would only be the same line twice
    return sorts.filter((sort) => sort.at.length > 1).length > 1 ? { ...kind, sorts: sorts.map((sort) => ({ ...sort, name: `${kind.name} ${sort.name}` })) } : kind;
  });
}

/** Sorted by one word of their names. */
function by(names: readonly string[], some: readonly number[], which: number): Kind[] {
  const found = new Map<string, Kind>();
  some.forEach((at) => {
    const word = wordsOf(names[at]!)[which] ?? (which ? "" : names[at]!);
    const key = word.toLowerCase();
    const kind = found.get(key) ?? { name: word, at: [] };
    kind.at.push(at);
    found.set(key, kind);
  });
  return [...found.values()];
}
