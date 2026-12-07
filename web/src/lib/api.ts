import { supabase } from "./supabase";

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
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
    throw new ApiError(0, "Can't reach the backend. Is it running? (see web/README.md)");
  }
  if (!res.ok) {
    let message = `Something went wrong (${res.status}).`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join(" ");
    } catch {}
    throw new ApiError(res.status, message);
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

export async function openDocument(id: string) {
  const { url } = await api<{ url: string }>(`/api/documents/${id}/file`);
  window.open(url, "_blank", "noopener");
}
