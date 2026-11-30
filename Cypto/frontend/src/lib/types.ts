export type FieldType = "number" | "date" | "boolean" | "string";
export type AttrValue = string | number | boolean;

export type Role = "student" | "college" | "merchant" | "admin";

export interface User {
  id: string;
  role: Role;
  email: string;
  name: string;
  issuer_id: string | null;
  college: { id: string; name: string } | null;
  email_verified: boolean;
  has_identity: boolean;
  created_at: string;
}

export interface SchemaField {
  name: string;
  label: string;
  type: FieldType;
}

export interface IssuerPublic {
  id: string;
  name: string;
  description: string;
  website: string;
  pubkey: { ax: string; ay: string };
}

export type CollegeStatus =
  | "PENDING_VERIFICATION"
  | "UNDER_REVIEW"
  | "APPROVED"
  | "REJECTED"
  | "SUSPENDED";

export interface IssuerProfile extends IssuerPublic {
  status: CollegeStatus;
  status_reason: string | null;
  tree_root: string;
  created_at: string;
  email_domains: {
    id: string;
    domain: string;
    status: "PENDING" | "APPROVED" | "REJECTED";
    status_reason: string | null;
    created_at: string;
    reviewed_at: string | null;
  }[];
  stats: { offered: number; active: number; revoked: number };
}

export interface Schema {
  id: string;
  name: string;
  description: string;
  fields: SchemaField[];
  schema_hash: string;
  created_at: string;
  issuer?: IssuerPublic;
}

export type CredentialStatus = "offered" | "active" | "revoked";

export type InvitationStatus = "pending" | "claimed" | "cancelled" | "expired";

/** What an issuer may see about an invitation: never the token or its hash. */
export interface Invitation {
  id: string;
  status: InvitationStatus;
  invited_email: string;
  expires_at: string;
  created_at: string;
  claimed_at: string | null;
  cancelled_at: string | null;
  delivery_status: "pending" | "sent" | "failed";
}

export interface IssuedCredential {
  id: string;
  schema: { id: string; name: string; fields: SchemaField[] };
  recipient: string;
  status: CredentialStatus;
  invitation: Invitation | null;
  attributes: Record<string, AttrValue>;
  expires_at: number | null;
  created_at: string;
  claimed_at: string | null;
  revoked_at: string | null;
  revocation_reason: string | null;
}

export type CredentialSchema = Schema;

export interface WalletCredential {
  id: string;
  status: CredentialStatus;
  issuer: IssuerPublic;
  schema: Schema;
  attributes: Record<string, AttrValue>;
  attr_values: string[];
  expiry: number;
  expires_at: number | null;
  salt: string;
  signature: { r8x: string; r8y: string; s: string };
  leaf_index: number;
  claimed_at: string | null;
  revoked_at: string | null;
  revocation_reason: string | null;
}

export interface OfferPreview {
  issuer: IssuerPublic;
  schema: Schema;
  attributes: Record<string, AttrValue>;
  expires_at: number | null;
  invitation_expires_at: string;
}

export type LookupResult =
  | { state: "invalid" | "claimed" | "cancelled" | "expired" }
  | { state: "pending"; college: string; invited_email_hint: string; expires_at: string };

export interface BulkRow {
  row: number;
  email: string | null;
  status: "issued" | "invalid" | "duplicate" | "failed";
  error: string | null;
  credential_id: string | null;
  delivery: "sent" | "failed" | "pending" | null;
}

export interface BulkResult {
  summary: { total: number; issued: number; invalid: number; duplicate: number; failed: number };
  rows: BulkRow[];
}

export interface Predicate {
  field: string;
  op: "eq" | "gte" | "lte" | "between" | "age_gte";
  value: AttrValue;
  value2?: AttrValue;
}

export interface VerificationRequest {
  id: string;
  name: string;
  description: string;
  verifier: string;
  schema: Schema & { issuer: IssuerPublic };
  predicates: Predicate[];
  conditions: string[];
  single_use: boolean;
  active: boolean;
  created_at: string;
  presentation_count?: number;
}

export interface Presentation {
  id: string;
  receipt_code: string;
  verified_at: string;
  nullifier: string;
}

export interface Challenge {
  challenge: string;
  current_time: string;
  lower: string[];
  upper: string[];
  scope: string;
  schema_hash: string;
  issuer: IssuerPublic;
  root: string;
  expires_at: string;
}

export interface Receipt {
  receipt_code: string;
  verified_at: string;
  request: {
    name: string;
    verifier: string;
    credential_type: string;
    issuer: string;
    conditions: string[];
  };
}

export interface Vault {
  salt: string;
  iv: string;
  ciphertext: string;
}

export type MerchantStatus = CollegeStatus;

export interface MerchantProfile {
  id: string;
  business_name: string;
  description: string;
  email: string;
  website: string;
  category: string;
  status: MerchantStatus;
  status_reason: string | null;
  owner: { name: string; email: string };
  shop_rule_id: string | null;
  student_discount_percent: number;
  created_at: string;
  updated_at: string;
  reviewed_at: string | null;
}

/** Everything the admin review screen gets. Counts only: never which students were checked. */
export interface AdminMerchant {
  id: string;
  business_name: string;
  description: string;
  email: string;
  website: string;
  category: string;
  owner: { name: string; email: string };
  status: MerchantStatus;
  status_reason: string | null;
  created_at: string;
  reviewed_at: string | null;
  rules: number;
  checks: number;
}

export type CheckStatus = "PENDING" | "ELIGIBLE" | "NOT_ELIGIBLE" | "CANCELLED" | "EXPIRED";
export type Eligibility = "ELIGIBLE" | "NOT_ELIGIBLE";

/** A merchant's view of one check: an outcome and timing, nothing about the student. */
export interface MerchantCheck {
  id: string;
  rule: { id: string | null; name: string };
  reference: string | null;
  status: CheckStatus;
  eligibility: Eligibility | null;
  reason: string | null;
  reason_label: string | null;
  attempts: number;
  created_at: string;
  expires_at: string;
  completed_at: string | null;
}

/** What the student (and the demo shop page) may see about a check. */
export interface PublicCheck {
  id: string;
  merchant: { name: string; website: string };
  expires_at: string;
  status: CheckStatus;
  eligibility: Eligibility | null;
  reason: string | null;
  reason_label: string | null;
  rule: {
    name: string;
    description: string;
    conditions: string[];
    single_use: boolean;
    schema: { id: string; name: string };
    issuer: string;
  } | null;
}

export type DeclineReason =
  | "no_matching_credential"
  | "credential_expired"
  | "credential_revoked"
  | "conditions_not_met"
  | "declined";

export interface CheckAnswer {
  result: Eligibility;
  reason: string | null;
  retry: boolean;
  receipt_code?: string;
  check: PublicCheck;
}

export interface ShopInfo {
  merchant_id: string;
  name: string;
  description: string;
  website: string;
  category: string;
  discount_percent: number;
  discount_available: boolean;
  claim: { name: string; conditions: string[]; credential_type: string; issuer: string } | null;
}

export interface DashboardStats {
  wallet_credentials: number;
  is_issuer: boolean;
  issued_credentials: number;
  pending_offers: number;
  verification_requests: number;
  verified_presentations: number;
}
