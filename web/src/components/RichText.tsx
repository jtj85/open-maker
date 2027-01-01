import { Fragment, type ReactNode } from "react";

/** The assistant's light markdown, rendered as React nodes: paragraphs, "- " lists, tables and **bold**. Never HTML. */
export function RichText({ text, className }: { text: string; className?: string }) {
  const blocks = text.replace(/\r\n/g, "\n").split(/\n{2,}/);
  return (
    <div className={className}>
      {blocks.map((block, index) => {
        const lines = block.split("\n").filter((line) => line.trim() !== "");
        if (lines.length && lines.every((line) => /^\s*[-*•]\s+/.test(line))) {
          return (
            <ul key={index}>
              {lines.map((line, item) => (
                <li key={item}>{inline(line.replace(/^\s*[-*•]\s+/, ""))}</li>
              ))}
            </ul>
          );
        }
        const from = lines.findIndex((line, at) => isRow(line) && isRule(lines[at + 1]));
        if (from >= 0) {
          const after = lines.findIndex((line, at) => at > from && !isRow(line));
          const end = after < 0 ? lines.length : after;
          return (
            <Fragment key={index}>
              {from ? <p>{broken(lines.slice(0, from))}</p> : null}
              <Table head={cells(lines[from]!)} rows={lines.slice(from + 2, end).map(cells)} />
              {end < lines.length ? <p>{broken(lines.slice(end))}</p> : null}
            </Fragment>
          );
        }
        return <p key={index}>{broken(lines)}</p>;
      })}
    </div>
  );
}

const isRow = (line: string) => /^\s*\|.*\|\s*$/.test(line);
const isRule = (line = "") => isRow(line) && /^[\s|:-]+$/.test(line) && line.includes("-");
const cells = (line: string) => line.trim().slice(1, -1).split("|").map((cell) => cell.trim());
const broken = (lines: string[]) => lines.map((line, item) => (item ? [<br key={`b${item}`} />, inline(line)] : inline(line)));

function Table({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <div className="its-table">
      <table>
        <thead><tr>{head.map((cell, at) => <th key={at} scope="col">{inline(cell)}</th>)}</tr></thead>
        <tbody>{rows.map((row, at) => <tr key={at}>{head.map((_, column) => <td key={column}>{inline(row[column] ?? "")}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

/** The same as one line of words. */
export const plain = (text: string) => text.replace(/^[ \t]*\|[ \t|:-]+\|[ \t]*$/gm, "").replace(/^[ \t]*\|(.*)\|[ \t]*$/gm, (_, row: string) => `${row.split("|").map((cell) => cell.trim()).join(", ")}.`).replace(/\*\*([^*]+)\*\*/g, "$1").replace(/^\s*[-*•]\s+/gm, "").replace(/\s+/g, " ").trim();

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? <strong key={index}>{part.slice(2, -2)}</strong> : part,
  );
}
