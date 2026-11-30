import type { AttrValue, SchemaField } from "./types";

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "-";
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatExpiry(unixSeconds: number | null): string {
  if (unixSeconds === null) return "Never expires";
  const date = new Date(unixSeconds * 1000);
  const text = date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
  return date.getTime() < Date.now() ? `Expired ${text}` : `Valid until ${text}`;
}

export function formatAttr(field: SchemaField, value: AttrValue | undefined): string {
  if (value === undefined) return "-";
  if (field.type === "boolean") return value ? "Yes" : "No";
  if (field.type === "date" && typeof value === "string") return formatDate(`${value}T00:00:00`);
  return String(value);
}

export function shorten(value: string, head = 8, tail = 6): string {
  return value.length <= head + tail + 1 ? value : `${value.slice(0, head)}…${value.slice(-tail)}`;
}

export function verifyLink(requestId: string): string {
  return `${window.location.origin}/verify/${requestId}`;
}
