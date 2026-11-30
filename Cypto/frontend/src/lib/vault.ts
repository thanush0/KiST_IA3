// The holder secret is the root of a wallet: credentials are bound to
// Poseidon(secret) and every proof needs the secret itself.
//
// It is generated in the browser and only ever leaves it encrypted with a key
// derived from the account password (PBKDF2 -> AES-GCM), so it can be restored
// on another device after signing in.
import { poseidon1 } from "poseidon-lite";
import type { Vault } from "./types";

const PBKDF2_ITERATIONS = 310_000;

function toBase64(bytes: Uint8Array): string {
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary);
}

function fromBase64(text: string): Uint8Array<ArrayBuffer> {
  const binary = atob(text);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

async function deriveKey(password: string, salt: Uint8Array<ArrayBuffer>): Promise<CryptoKey> {
  const material = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(password),
    "PBKDF2",
    false,
    ["deriveKey"],
  );
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", salt, iterations: PBKDF2_ITERATIONS, hash: "SHA-256" },
    material,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}

/** A fresh 248-bit secret (always a valid field element), as a decimal string. */
export function generateSecret(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(31));
  let value = 0n;
  for (const b of bytes) value = (value << 8n) | BigInt(b);
  return value.toString();
}

export function commitmentOf(secret: string): string {
  return poseidon1([BigInt(secret)]).toString();
}

export async function encryptSecret(secret: string, password: string): Promise<Vault> {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await deriveKey(password, salt);
  const sealed = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv },
    key,
    new TextEncoder().encode(secret),
  );
  return { salt: toBase64(salt), iv: toBase64(iv), ciphertext: toBase64(new Uint8Array(sealed)) };
}

export async function decryptSecret(vault: Vault, password: string): Promise<string> {
  const key = await deriveKey(password, fromBase64(vault.salt));
  try {
    const plain = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: fromBase64(vault.iv) },
      key,
      fromBase64(vault.ciphertext),
    );
    return new TextDecoder().decode(plain);
  } catch {
    throw new Error("Incorrect password");
  }
}

// The decrypted secret is kept for the browser session so proofs can be made
// without re-entering the password; it is removed on sign out.
const storageKey = (userId: string) => `proofpass.secret.${userId}`;

export function loadCachedSecret(userId: string): string | null {
  try {
    return localStorage.getItem(storageKey(userId));
  } catch {
    return null;
  }
}

export function cacheSecret(userId: string, secret: string) {
  try {
    localStorage.setItem(storageKey(userId), secret);
  } catch {
    /* storage unavailable: the wallet stays unlocked for this page only */
  }
}

export function clearCachedSecrets() {
  try {
    for (const key of Object.keys(localStorage)) {
      if (key.startsWith("proofpass.secret.")) localStorage.removeItem(key);
    }
  } catch {
    /* nothing to clear */
  }
}
