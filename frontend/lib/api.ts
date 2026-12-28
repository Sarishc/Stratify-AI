"use client";
import useSWR, { type SWRConfiguration } from "swr";
import type { components } from "./api-types";

type S = components["schemas"];
export type Me = S["Me"];
export type Org = S["OrgOut"];
export type Role = S["OrgSummary"]["role"];
export type Doc = S["DocumentOut"];
export type DocRow = S["DocumentRow"];
export type Field = S["FieldOut"];
export type Line = S["LineOut"];
export type HistoryItem = S["HistoryItem"];
export type Metrics = S["Metrics"];
export type ValueReport = S["ValueReport"];
export type Answer = S["Answer"];
export type Vendor = S["VendorOut"];
export type Member = S["MemberOut"];
export type Invite = S["InviteOut"];
export type InvitePreview = S["InvitePreview"];
export type UploadResult = S["UploadResult"];
export type Billing = S["BillingOut"];
export type Plans = S["PlansOut"];
export type ApiKey = S["KeyOut"];
export type NewKey = S["NewKey"];
export type Endpoint = S["EndpointOut"];
export type NewEndpoint = S["NewEndpoint"];
export type Delivery = S["DeliveryOut"];
export type CustomField = S["CustomFieldOut"];
export type Connection = S["ConnectionOut"];
export type ConnectionOptions = S["OptionsOut"];
export type Sync = S["SyncOut"];
export type DocumentSync = S["DocumentSyncOut"];
export type AuditPage = S["AuditPage"];
export type TwoFactorSetup = S["TwoFactorSetup"];
export type RecoveryCodes = S["RecoveryCodes"];
export type Page<T> = { items: T[]; total: number };

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public fields: Record<string, string> = {}) {
    super(message);
  }
}

const ORG = "stratify.org";
export const getOrg = () => (typeof window === "undefined" ? null : localStorage.getItem(ORG));
export const setOrg = (id: string) => localStorage.setItem(ORG, id);

/** For links and images, which cannot send a header. */
export function apiUrl(path: string, params: Record<string, string> = {}) {
  const q = new URLSearchParams(params);
  q.set("org", getOrg() ?? "");
  return `/api/v1${path}?${q}`;
}

type Options = { method?: string; body?: unknown; form?: FormData; signal?: AbortSignal; keepalive?: boolean };

export async function api<T = void>(path: string, { method, body, form, signal, keepalive }: Options = {}): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "stratify" };
  const org = getOrg();
  if (org) headers["X-Org-Id"] = org;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method: method ?? (body !== undefined || form ? "POST" : "GET"),
      headers, signal, keepalive, body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch (cause) {
    if (signal?.aborted) throw cause;
    throw new ApiError(0, "offline", "Stratify could not be reached. Check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const e = data?.error;
    throw new ApiError(response.status, e?.code ?? "unavailable", e?.message ?? "Stratify is not responding right now. Try again in a minute.", e?.fields);
  }
  return data as T;
}

/** Cached reads. The organization is part of the key, so switching never shows another organization's data. */
export function useApi<T>(path: string | null, config?: SWRConfiguration<T, ApiError>) {
  return useSWR<T, ApiError>(path && [getOrg(), path], ([, p]: [string, string]) => api<T>(p), {
    shouldRetryOnError: (e: ApiError) => e.status === 0 || e.status >= 500, errorRetryCount: 3, ...config,
  });
}

export const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something unexpected happened. Reload the page and try again.");

const RANK: Record<Role, number> = { viewer: 0, reviewer: 1, admin: 2, owner: 3 };
export const can = (role: Role | undefined, needed: Role) => role !== undefined && RANK[role] >= RANK[needed];
