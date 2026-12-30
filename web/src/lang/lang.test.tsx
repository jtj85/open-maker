import { act, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { asWritten, sayIt } from "./page";
import { sayer, type Words } from "./say";

const words: Words = {
  same: { Parts: "Pezzi", Version: "Versione", of: "di", parts: "pezzi", "Hide it": "Nascondilo", "That goes together well.": "Si incastrano bene.", up: "su" },
  like: { "{0} of {1}": "{0} di {1}", "Version {0}": "Versione {0}", "Show {0}": "Mostra {0}", "{0} mm of air on every side.": "{0} mm di gioco su ogni lato.", "It comes off {0}.": "Si toglie verso {0}." },
};

describe("another language", () => {
  const say = sayer(words);

  it("says a sentence, a piece of one, and one with values in it; what it doesn't know stays", () => {
    expect(say("Parts")).toBe("Pezzi");
    expect(say(" parts ")).toBe(" pezzi ");
    expect(say("Version 12")).toBe("Versione 12");
    expect(say("3 of 7")).toBe("3 di 7");
    expect(say("It comes off up.")).toBe("Si toglie verso su."); // a value that is a word of its own
    expect(say("0.3 mm of air on every side. That goes together well.")).toBe("0.3 mm di gioco su ogni lato. Si incastrano bene.");
    expect(say("Castello sulle nuvole")).toBe("Castello sulle nuvole");
    expect(say("12")).toBe("12");
  });

  it("says the page as it comes, what changes later too, and gives the English back", async () => {
    const Page = () => {
      const [count, setCount] = useState(1);
      return (
        <section aria-label="Parts">
          <button type="button" data-hint="Hide it" aria-label={`Show Roof ${count}`} onClick={() => setCount(count + 1)}>Version {count}</button>
          <p>{count} of 7</p>
          <textarea defaultValue="Parts" />
          <code>Parts</code>
        </section>
      );
    };
    render(<Page />);
    act(() => sayIt(say));
    const button = screen.getByRole("button");
    expect(screen.getByRole("region")).toHaveAttribute("aria-label", "Pezzi");
    expect(button).toHaveAttribute("data-hint", "Nascondilo");
    expect(button).toHaveAttribute("aria-label", "Mostra Roof 1");
    expect(button).toHaveTextContent("Versione 1");
    expect(document.querySelector("code")).toHaveTextContent("Parts"); // a program stays as it is written
    expect(screen.getByRole("textbox")).toHaveValue("Parts");
    act(() => button.click());
    await waitFor(() => expect(button).toHaveAttribute("aria-label", "Mostra Roof 2"));
    expect(button).toHaveTextContent("Versione 2");
    act(() => asWritten());
    expect(button).toHaveAttribute("aria-label", "Show Roof 2");
    expect(button).toHaveTextContent("Version 2");
    expect(screen.getByRole("region")).toHaveAttribute("aria-label", "Parts");
  });
});
