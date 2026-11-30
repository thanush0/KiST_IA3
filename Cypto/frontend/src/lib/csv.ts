import type { BulkRow } from "./types";

/**
 * Cell values are untrusted (they come from uploaded files). A cell that starts with
 * = + - @ or a tab/CR is executed as a formula by Excel and Sheets, so such cells are
 * prefixed with an apostrophe to force them to plain text.
 */
export function sanitizeCsvCell(value: unknown): string {
  let text = value === null || value === undefined ? "" : String(value);
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  if (/[",\n\r]/.test(text)) text = `"${text.replace(/"/g, '""')}"`;
  return text;
}

export function toCsv(rows: unknown[][]): string {
  return rows.map((row) => row.map(sanitizeCsvCell).join(",")).join("\r\n") + "\r\n";
}

export function bulkReportCsv(rows: BulkRow[]): string {
  return toCsv([
    ["row", "email", "status", "delivery", "detail"],
    ...rows.map((r) => [r.row, r.email ?? "", r.status, r.delivery ?? "", r.error ?? ""]),
  ]);
}

/** Header row plus one example line for a credential type's fields. */
export function csvTemplate(fields: { name: string; type: string }[]): string {
  const examples: Record<string, string> = {
    number: "1",
    date: "2005-01-31",
    boolean: "true",
    string: "Example",
  };
  return toCsv([
    ["email", "name", ...fields.map((f) => f.name)],
    ["student@example.edu", "Student Name", ...fields.map((f) => examples[f.type] ?? "")],
  ]);
}

export function downloadText(filename: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
