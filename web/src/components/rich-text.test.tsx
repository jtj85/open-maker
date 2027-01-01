import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import { plain, RichText } from "./RichText";

const TABLE = "Sorted:\n| Sort | How many |\n|---|:-:|\n| **Double** | 99 |\n| Half |\nThat is all.";

it("shows a table as one, with the words around it, and a short row with an empty cell", () => {
  const { container } = render(<RichText text={`${TABLE}\n\nA | b stays as it is.`} />);
  const table = within(screen.getByRole("table"));
  expect(table.getAllByRole("columnheader").map((one) => one.textContent)).toEqual(["Sort", "How many"]);
  expect(table.getAllByRole("cell").map((one) => one.textContent)).toEqual(["Double", "99", "Half", ""]);
  expect(table.getByText("Double").tagName).toBe("STRONG");
  expect([...container.querySelectorAll("p")].map((one) => one.textContent)).toEqual(["Sorted:", "That is all.", "A | b stays as it is."]);
});

it("says it in one line without its strokes", () => {
  expect(plain(TABLE)).toBe("Sorted: Sort, How many. Double, 99. Half. That is all.");
});
