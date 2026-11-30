import { describe, expect, it } from "vitest";
import { bulkReportCsv, csvTemplate, sanitizeCsvCell, toCsv } from "./csv";

describe("sanitizeCsvCell", () => {
  it.each(["=1+1", "+SUM(A1)", "-2+3", "@cmd", "\t=1", "\r=1"])(
    "neutralises the formula trigger %j",
    (value) => {
      expect(sanitizeCsvCell(value).replace(/^"/, "").startsWith("'")).toBe(true);
    },
  );

  it("leaves ordinary text alone", () => {
    expect(sanitizeCsvCell("Alice")).toBe("Alice");
    expect(sanitizeCsvCell(42)).toBe("42");
    expect(sanitizeCsvCell(null)).toBe("");
    expect(sanitizeCsvCell(undefined)).toBe("");
    expect(sanitizeCsvCell("a=b")).toBe("a=b");
  });

  it("quotes cells containing separators, quotes or newlines", () => {
    expect(sanitizeCsvCell("a,b")).toBe('"a,b"');
    expect(sanitizeCsvCell('say "hi"')).toBe('"say ""hi"""');
    expect(sanitizeCsvCell("one\ntwo")).toBe('"one\ntwo"');
  });

  it("neutralises and quotes at the same time", () => {
    expect(sanitizeCsvCell('=HYPERLINK("http://x","y")')).toBe(
      "\"'=HYPERLINK(\"\"http://x\"\",\"\"y\"\")\"",
    );
  });
});

describe("reports", () => {
  it("builds a report whose hostile cells are inert", () => {
    const csv = bulkReportCsv([
      {
        row: 2,
        email: "a***@example.com",
        status: "invalid",
        error: "=cmd|' /C calc'!A0",
        credential_id: null,
        delivery: null,
      },
    ]);
    const [header, line] = csv.trim().split("\r\n");
    expect(header).toBe("row,email,status,delivery,detail");
    expect(line).toBe("2,a***@example.com,invalid,,'=cmd|' /C calc'!A0");
  });

  it("builds a template from the credential type", () => {
    const csv = csvTemplate([
      { name: "date_of_birth", type: "date" },
      { name: "tier", type: "number" },
    ]);
    expect(csv.split("\r\n")[0]).toBe("email,name,date_of_birth,tier");
    expect(toCsv([["a", "b"]])).toBe("a,b\r\n");
  });
});
