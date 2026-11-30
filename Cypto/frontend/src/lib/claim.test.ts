import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  captureToken,
  clearStashedToken,
  extractToken,
  readStashedToken,
  stashToken,
} from "./claim";

const token = "Abc_123-defGHI456jklMNO789pqrSTU0123456789x";

function fakeStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
  };
}

beforeEach(() => vi.stubGlobal("sessionStorage", fakeStorage()));
afterEach(() => vi.unstubAllGlobals());

describe("extractToken", () => {
  it("reads a fragment, a full link or a bare token", () => {
    expect(extractToken(`#t=${token}`)).toBe(token);
    expect(extractToken(`https://proofpass.example/claim#t=${token}`)).toBe(token);
    expect(extractToken(`  ${token}\n`)).toBe(token);
  });

  it("rejects anything that is not a token", () => {
    expect(extractToken("")).toBeNull();
    expect(extractToken("#t=short")).toBeNull();
    expect(extractToken("https://proofpass.example/claim")).toBeNull();
    expect(extractToken(`${token}<script>`)).toBeNull();
    expect(extractToken("a".repeat(65))).toBeNull();
  });
});

describe("captureToken", () => {
  it("stores the token and removes the fragment from the address bar", () => {
    const replaceState = vi.fn();
    const found = captureToken(
      { hash: `#t=${token}`, pathname: "/claim", search: "" },
      { replaceState },
    );
    expect(found).toBe(token);
    expect(replaceState).toHaveBeenCalledWith(null, "", "/claim");
    expect(readStashedToken()).toBe(token);
  });

  it("falls back to the stored token after a login redirect", () => {
    stashToken(token);
    const replaceState = vi.fn();
    expect(captureToken({ hash: "", pathname: "/claim", search: "" }, { replaceState })).toBe(token);
    expect(replaceState).not.toHaveBeenCalled();
  });

  it("returns null when there is nothing valid, and ignores a tampered stored value", () => {
    const history = { replaceState: vi.fn() };
    expect(captureToken({ hash: "#t=nope", pathname: "/claim", search: "" }, history)).toBeNull();
    sessionStorage.setItem("proofpass.pending-claim", "<b>x</b>");
    expect(readStashedToken()).toBeNull();
  });

  it("clears the stored token", () => {
    stashToken(token);
    clearStashedToken();
    expect(readStashedToken()).toBeNull();
  });

  it("survives storage that throws", () => {
    vi.stubGlobal("sessionStorage", {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
      removeItem: () => {
        throw new Error("blocked");
      },
    });
    expect(() => stashToken(token)).not.toThrow();
    expect(readStashedToken()).toBeNull();
    expect(() => clearStashedToken()).not.toThrow();
  });
});
