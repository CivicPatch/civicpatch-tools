// A place's documents, maintainers only: the list newest first; an add answers the document and the run it started.

import { getCsrfCookie } from "./api-csrf.js";
import { parseSaveError } from "./api-errors.js";
import type { Document, DocumentDescription } from "./schemas/documents.js";

export interface AddedDocument {
  document: Document;
  pipeline_run_id: string | null;
}

const documentsUrl = (jurisdictionOcdid: string, path: string) =>
  `/api/v1/jurisdictions/${jurisdictionOcdid}/documents${path}`;

async function answer<T>(res: Response): Promise<T> {
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseSaveError(body, res.status));
  return body.data;
}

export const fetchDocuments = async (jurisdictionOcdid: string): Promise<Document[]> =>
  answer(await fetch(documentsUrl(jurisdictionOcdid, ""), { credentials: "include" }));

export async function addDocument(
  jurisdictionOcdid: string,
  file: File,
  description: DocumentDescription,
): Promise<AddedDocument> {
  const form = new FormData();
  form.append("file", file);
  form.append("description", JSON.stringify(description));
  return answer(
    await fetch(documentsUrl(jurisdictionOcdid, ""), {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": getCsrfCookie() },
      body: form,
    }),
  );
}

export const removeDocument = async (jurisdictionOcdid: string, documentId: string): Promise<null> =>
  answer(
    await fetch(documentsUrl(jurisdictionOcdid, `/${documentId}`), {
      method: "DELETE",
      credentials: "include",
      headers: { "X-CSRF-Token": getCsrfCookie() },
    }),
  );
