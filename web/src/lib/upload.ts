import { ApiError, API_URL, errorMessage, type UploadResult } from "./api";
import { supabase } from "./supabase";

/**
 * POST /api/documents, like api() but with upload progress (fetch can't
 * report it). Same token, same error messages, same form fields.
 * onProgress gets 0-100 while the file is sent; after 100 the server is
 * reading and indexing it.
 */
export async function uploadDocument(form: FormData, onProgress: (percent: number) => void): Promise<UploadResult> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}/api/documents`);
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.upload.onload = () => onProgress(100);
    xhr.onerror = () => reject(new ApiError(0, "Corbel can't reach the server. Check your connection and try again in a moment."));
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {}
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as UploadResult);
      else reject(new ApiError(xhr.status, errorMessage(xhr.status, body)));
    };
    xhr.send(form);
  });
}
