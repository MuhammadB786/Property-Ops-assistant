import { supabase } from "./supabase";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** The message to show for a failed call: the API's own "detail" when it has one. */
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d: { msg: string }) => d.msg).join(" ");
  return `Something went wrong (${status}).`;
}

/** Calls the FastAPI backend as the logged-in person (their access token). */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { ...(init.headers ?? {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    });
  } catch {
    throw new ApiError(0, "Corbel can't reach the server. Check your connection and try again in a moment.");
  }
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {}
    throw new ApiError(res.status, errorMessage(res.status, body));
  }
  return res.json() as Promise<T>;
}

export type Property = { id: string; name: string };

export type Me = {
  id: string;
  email: string;
  full_name: string | null;
  role: "staff" | "manager" | "admin";
  properties: Property[];
  can_upload: boolean;
  can_upload_company_wide: boolean;
};

export type DocumentRow = {
  id: string;
  title: string;
  doc_type: string;
  audience: string;
  min_role: string;
  version: number;
  is_current: boolean;
  effective_date: string | null;
  status: "processing" | "ready" | "needs_ocr" | "failed";
  mime_type: string | null;
  page_count: number | null;
  created_at: string;
  property_id: string | null;
  property_name: string | null;
  chunk_count: number;
};

export type Hit = {
  chunk_id: number;
  source_id: string;
  citation: string;
  document_id: string;
  document_title: string;
  document_version: number;
  effective_date: string | null;
  property_name: string | null;
  section_path: string;
  pages: string;
  content: string;
  similarity: number;
  all_words_match: boolean;
};

export type SearchResponse = { question: string; strong: boolean; hits: Hit[] };

export type UploadResult = {
  status: "added" | "duplicate" | "needs_ocr";
  title: string;
  version: number | null;
  document_id: string | null;
  replaced: string | null;
  chunks: number;
  pages: number | null;
  warnings: string[];
};

/**
 * Opens a document's original file in a new tab. The tab is opened during the
 * click (browsers such as Safari block tabs opened after an await) and pointed
 * at the signed link once it arrives. For PDFs, `page` jumps to that page.
 */
export async function openDocument(id: string, page?: number | null) {
  const tab = window.open("", "_blank");
  try {
    const { url } = await api<{ url: string }>(`/api/documents/${id}/file`);
    const target = page ? `${url}#page=${page}` : url;
    if (tab) {
      tab.opener = null;
      tab.location.href = target;
    } else {
      window.open(target, "_blank", "noopener");
    }
  } catch (e) {
    tab?.close();
    throw e;
  }
}

export type WorkOrderStatus = "new" | "pending_review" | "approved" | "assigned" | "completed" | "rejected";

export type WorkOrderEvent = {
  from_status: WorkOrderStatus | null;
  to_status: WorkOrderStatus;
  actor_label: string;
  note: string | null;
  created_at: string;
};

export type WorkOrder = {
  id: string;
  number: number;
  label: string;
  status: WorkOrderStatus;
  urgency: "emergency" | "urgent" | "routine";
  category: string | null;
  description: string;
  source: "web_form" | "email" | "phone" | "claude" | "staff";
  matched_rule: string | null;
  rule_section: string | null;
  rule_source_id: string | null;
  respond_by: string;
  on_site_by: string;
  decision_note: string | null;
  decided_at: string | null;
  created_at: string;
  property_id: string;
  property_name: string | null;
  unit_number: string | null;
  tenant_name: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  overdue_reason: string | null;
  events: WorkOrderEvent[];
};

export type WorkOrderQueue = {
  available: boolean;
  status: string;
  can_decide: boolean;
  counts: Record<WorkOrderStatus, number>;
  work_orders: WorkOrder[];
};
