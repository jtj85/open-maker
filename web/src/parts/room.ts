import { useState } from "react";
import { keep, kept } from "../lib/kept";
import { size } from "../lib/sizes";
import type { Room } from "../viewer/View";

/** So much of the picture the design needs beside the card, on a laptop. With less, the card begins folded, and lies on it when it is opened. */
const ENOUGH = 620;

/** The card with more colours stands on the picture. From this width on the design moves aside for it. */
export const roomToPick = (picking: boolean, width: number) => (picking && width >= 1280 ? 360 : 0);

/** However wide the card is drawn, so much of the picture stays. */
const STAYS = 380;
const WIDTH = "open-maker.parts-width";

/** How wide somebody drew the card: kept as a share of what is usual on this kind of screen, as the panels are (lib/widths.ts). */
export function useCardWidth(): [number, (width: number | null) => void] {
  const [share, setShare] = useState(() => {
    const found = kept(WIDTH);
    return typeof found === "number" && found >= 1 && found < 5 ? found : 1;
  });
  const usual = size("--side-least");
  return [Math.round(usual * share), (width) => {
    const now = width === null ? 1 : Math.max(1, width / usual);
    setShare(now);
    keep(WIDTH, now);
  }];
}

/** Where the card stands, and what is left of the room for the design beside it. `drawn`: how wide somebody made the card. */
export function roomBeside(room: Room, width: number, shown: boolean, drawn = 0): { room: Room; left: number; card: number; most: number; narrow: boolean; none: boolean } {
  const [least, gap] = [size("--side-least"), size("--x12")];
  const free = width - room.left - room.right;
  const most = Math.max(least, Math.min(size("--side-most"), free - STAYS));
  const card = Math.min(most, Math.max(least, drawn));
  const narrow = free < ENOUGH || room.held !== undefined;
  const left = room.left || size("--gap"); // under "Adjust", when that is folded
  return { room: shown && !narrow ? { ...room, left: left + card + gap } : room, left, card, most, narrow, none: free < least + 2 * gap };
}
