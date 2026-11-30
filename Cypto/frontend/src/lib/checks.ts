import type { CheckStatus, DeclineReason, Eligibility } from "./types";

/** What a student is told about a settled check. Deliberately generic. */
const STUDENT_TEXT: Record<string, string> = {
  invalid_proof: "The proof could not be verified, so eligibility was not confirmed.",
  mismatch: "The proof did not match this request, so eligibility was not confirmed.",
  malformed: "The proof was malformed, so eligibility was not confirmed.",
  outdated_registry: "The credential registry changed and the proof was out of date.",
  issuer_unavailable: "The issuing college is not currently trusted.",
  already_used: "This credential was already used for this offer.",
  request_expired: "This request expired before a proof was received.",
  request_cancelled: "The merchant cancelled this request.",
  no_matching_credential: "You do not have a matching credential.",
  credential_expired: "Your credential has expired.",
  credential_revoked: "Your credential has been revoked.",
  conditions_not_met: "Your credential does not meet the conditions of this request.",
  declined: "You chose not to share a proof.",
};

export function studentReasonText(reason: string | null): string {
  return (reason && STUDENT_TEXT[reason]) || "Eligibility could not be confirmed.";
}

export const DECLINE_REASONS: readonly DeclineReason[] = [
  "no_matching_credential",
  "credential_expired",
  "credential_revoked",
  "conditions_not_met",
  "declined",
];

export function resultLabel(eligibility: Eligibility | null): string {
  if (eligibility === "ELIGIBLE") return "Eligible";
  if (eligibility === "NOT_ELIGIBLE") return "Not eligible";
  return "Pending";
}

export const STATUS_LABELS: Record<CheckStatus, string> = {
  PENDING: "Waiting for student",
  ELIGIBLE: "Eligible",
  NOT_ELIGIBLE: "Not eligible",
  CANCELLED: "Cancelled",
  EXPIRED: "Expired",
};

/** Seconds left before `expiresAt`, never negative. */
export function secondsLeft(expiresAt: string, now: number = Date.now()): number {
  return Math.max(0, Math.floor((new Date(expiresAt).getTime() - now) / 1000));
}

export function formatCountdown(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function checkLink(id: string): string {
  return `${window.location.origin}/check/${id}`;
}
