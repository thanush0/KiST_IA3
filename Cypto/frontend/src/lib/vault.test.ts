import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cacheSecret,
  clearCachedSecrets,
  commitmentOf,
  decryptSecret,
  encryptSecret,
  generateSecret,
  loadCachedSecret,
} from "./vault";

// BN254 scalar field modulus: every secret must be a valid field element.
const FIELD = 21888242871839275222246405745257275088548364400416034343698204186575808495617n;

describe("generateSecret", () => {
  it("returns decimal strings below the field modulus", () => {
    for (let i = 0; i < 25; i++) {
      const secret = generateSecret();
      expect(secret).toMatch(/^[0-9]+$/);
      expect(BigInt(secret) < FIELD).toBe(true);
    }
  });

  it("does not repeat", () => {
    const seen = new Set(Array.from({ length: 50 }, () => generateSecret()));
    expect(seen.size).toBe(50);
  });
});

describe("commitmentOf", () => {
  it("is deterministic and differs per secret", () => {
    const a = generateSecret();
    const b = generateSecret();
    expect(commitmentOf(a)).toBe(commitmentOf(a));
    expect(commitmentOf(a)).not.toBe(commitmentOf(b));
    expect(commitmentOf(a)).not.toBe(a);
  });
});

describe("vault encryption", () => {
  it("round-trips with the right password", async () => {
    const secret = generateSecret();
    const vault = await encryptSecret(secret, "correct horse battery staple");
    expect(await decryptSecret(vault, "correct horse battery staple")).toBe(secret);
  });

  it("rejects the wrong password", async () => {
    const vault = await encryptSecret(generateSecret(), "right-password-1");
    await expect(decryptSecret(vault, "wrong-password-1")).rejects.toThrow("Incorrect password");
  });

  it("never stores the secret in the clear", async () => {
    const secret = generateSecret();
    const vault = await encryptSecret(secret, "right-password-1");
    expect(JSON.stringify(vault)).not.toContain(secret);
  });

  it("uses a fresh salt and iv each time", async () => {
    const secret = generateSecret();
    const a = await encryptSecret(secret, "same-password-1");
    const b = await encryptSecret(secret, "same-password-1");
    expect(a.salt).not.toBe(b.salt);
    expect(a.iv).not.toBe(b.iv);
    expect(a.ciphertext).not.toBe(b.ciphertext);
  });

  it("detects tampering with the ciphertext", async () => {
    const vault = await encryptSecret(generateSecret(), "right-password-1");
    const bytes = Uint8Array.from(atob(vault.ciphertext), (c) => c.charCodeAt(0));
    bytes[0] ^= 0xff;
    const tampered = { ...vault, ciphertext: btoa(String.fromCharCode(...bytes)) };
    await expect(decryptSecret(tampered, "right-password-1")).rejects.toThrow(
      "Incorrect password",
    );
  });
});

describe("secret cache", () => {
  const store = new Map<string, string>();

  beforeEach(() => {
    store.clear();
    // Object.keys(localStorage) must see the entries, like a real Storage.
    vi.stubGlobal(
      "localStorage",
      new Proxy(
        {
          getItem: (k: string) => store.get(k) ?? null,
          setItem: (k: string, v: string) => void store.set(k, v),
          removeItem: (k: string) => void store.delete(k),
        },
        {
          ownKeys: () => [...store.keys()],
          getOwnPropertyDescriptor: (_t, key) =>
            store.has(String(key))
              ? { enumerable: true, configurable: true, value: store.get(String(key)) }
              : undefined,
        },
      ),
    );
  });

  afterEach(() => vi.unstubAllGlobals());

  it("stores and loads per user", () => {
    cacheSecret("u1", "111");
    cacheSecret("u2", "222");
    expect(loadCachedSecret("u1")).toBe("111");
    expect(loadCachedSecret("u2")).toBe("222");
    expect(loadCachedSecret("u3")).toBeNull();
  });

  it("clears every cached secret but leaves other keys", () => {
    cacheSecret("u1", "111");
    cacheSecret("u2", "222");
    store.set("unrelated", "keep");
    clearCachedSecrets();
    expect(loadCachedSecret("u1")).toBeNull();
    expect(loadCachedSecret("u2")).toBeNull();
    expect(store.get("unrelated")).toBe("keep");
  });

  it("survives unavailable storage", () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
    });
    expect(() => cacheSecret("u1", "1")).not.toThrow();
    expect(loadCachedSecret("u1")).toBeNull();
    expect(() => clearCachedSecrets()).not.toThrow();
  });
});
