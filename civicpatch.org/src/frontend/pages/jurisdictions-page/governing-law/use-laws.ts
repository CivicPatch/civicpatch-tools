// The laws pane's state: the page's laws and reads, the place's documents, one write per row at a time.

import { useEffect, useState } from "haunted";
import { removeLaw, saveLaw } from "../../../api.js";
import { addDocument, fetchDocuments, removeDocument } from "../../../api-documents.js";
import type { LawKind, LawRead, SavedLaw } from "../../../schemas/governing-law.js";
import type { Document, ObtainedHow } from "../../../schemas/documents.js";
import { linkChange, textDescription, withSaved, without } from "./laws-model.js";

export interface Upload {
  file: File;
  obtainedHow: ObtainedHow;
}

export interface LawsHandlers {
  onSave: (kind: LawKind, law: SavedLaw | null, url: string, upload: Upload | null) => void;
  onRemoveText: (kind: LawKind, document: Document) => void;
  onRemoveLaw: (kind: LawKind, law: SavedLaw) => void;
}

export interface LawsState {
  laws: SavedLaw[];
  reads: LawRead[];
  // Null until loaded, and for anyone but a maintainer.
  documents: Document[] | null;
  documentsError: string | null;
  saving: LawKind[];
  errors: Partial<Record<LawKind, string>>;
  handlers: LawsHandlers;
}

export function useLaws(
  jurisdictionOcdid: string,
  initialLaws: SavedLaw[],
  initialReads: LawRead[],
  canEdit: boolean,
): LawsState {
  const [laws, setLaws] = useState<SavedLaw[]>(initialLaws);
  const [reads, setReads] = useState<LawRead[]>(initialReads);
  const [documents, setDocuments] = useState<Document[] | null>(null);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [saving, setSaving] = useState<LawKind[]>([]);
  const [errors, setErrors] = useState<Partial<Record<LawKind, string>>>({});

  // Documents are private to maintainers. Reloaded after a link changes: the server decides which texts still stand for a law.
  const loadDocuments = () =>
    fetchDocuments(jurisdictionOcdid).then(setDocuments, (err: Error) =>
      setDocumentsError(`Couldn't load the uploaded texts: ${err.message}`),
    );
  useEffect(() => {
    if (!canEdit) return;
    loadDocuments();
  }, [jurisdictionOcdid, canEdit]);

  const runWrite = async (kind: LawKind, write: () => Promise<void>) => {
    setErrors((current: Partial<Record<LawKind, string>>) => ({ ...current, [kind]: undefined }));
    setSaving((current: LawKind[]) => [...current, kind]);
    try {
      await write();
    } catch (err: any) {
      setErrors((current: Partial<Record<LawKind, string>>) => ({ ...current, [kind]: err.message }));
    } finally {
      setSaving((current: LawKind[]) => current.filter((each) => each !== kind));
    }
  };

  // A new link's last read was of the old one, so the row waits for the next run.
  const saveLink = async (kind: LawKind, law: SavedLaw | null, url: string): Promise<SavedLaw> => {
    const saved: SavedLaw = await saveLaw(jurisdictionOcdid, linkChange(kind, law, url));
    setLaws((current: SavedLaw[]) => withSaved(current, saved));
    setReads((current: LawRead[]) => current.filter((read) => read.law_id !== saved.id));
    await loadDocuments();
    return saved;
  };

  const handlers: LawsHandlers = {
    onSave: (kind, law, url, upload) =>
      runWrite(kind, async () => {
        const saved = law && law.url === url ? law : await saveLink(kind, law, url);
        if (!upload) return;
        const added = await addDocument(jurisdictionOcdid, upload.file, textDescription(saved, upload.obtainedHow));
        setDocuments((current: Document[] | null) => [added.document, ...(current ?? [])]);
      }),
    onRemoveText: (kind, document) =>
      runWrite(kind, async () => {
        await removeDocument(jurisdictionOcdid, document.id);
        setDocuments((current: Document[] | null) => (current ?? []).filter((each) => each.id !== document.id));
      }),
    onRemoveLaw: (kind, law) =>
      runWrite(kind, async () => {
        await removeLaw(jurisdictionOcdid, law.id);
        setLaws((current: SavedLaw[]) => without(current, law.id));
        setReads((current: LawRead[]) => current.filter((read) => read.law_id !== law.id));
        await loadDocuments();
      }),
  };

  return { laws, reads, documents, documentsError, saving, errors, handlers };
}
