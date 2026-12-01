import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Notice } from "../components/Notice";
import type { DocType, DocumentInfo } from "../types";

const TYPES: { value: DocType; label: string }[] = [
  { value: "policy", label: "Company policy" },
  { value: "soc2_report", label: "SOC 2 report" },
  { value: "iso27001", label: "ISO 27001 documentation" },
  { value: "other", label: "Other evidence" },
];

export default function DocumentsPage({ canEdit, isAdmin }: { canEdit: boolean; isAdmin: boolean }) {
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [docType, setDocType] = useState<DocType>("policy");
  const [files, setFiles] = useState<FileList | null>(null);
  const [message, setMessage] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.documents().then(setDocs).catch((e) => setMessage({ kind: "error", text: e.message }));
  }, []);
  useEffect(load, [load]);

  const upload = async () => {
    if (!files) return;
    setBusy(true);
    const results: string[] = [];
    try {
      for (const f of Array.from(files)) {
        const r = await api.uploadDocument(f, docType);
        results.push(`${r.document.title}${r.created ? "" : " (already uploaded)"}`);
      }
      setMessage({ kind: "success", text: `Uploaded: ${results.join(", ")}` });
    } catch (e) {
      setMessage({ kind: "error", text: (e as Error).message });
    } finally {
      setBusy(false);
      load();
    }
  };

  return (
    <div className="page">
      <h1>Evidence library</h1>
      <p className="muted">
        Policies, SOC 2 reports and ISO 27001 documentation used as the only source of truth for answers. Markdown,
        text and PDF up to the configured size limit.
      </p>
      {canEdit && (
        <div className="card upload">
          <select value={docType} onChange={(e) => setDocType(e.target.value as DocType)} aria-label="Document type">
            {TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
          <input type="file" multiple accept=".md,.markdown,.txt,.pdf" onChange={(e) => setFiles(e.target.files)} />
          <button className="primary" disabled={!files || busy} onClick={upload}>
            {busy ? "Uploading…" : "Upload"}
          </button>
        </div>
      )}
      {message && <Notice kind={message.kind}>{message.text}</Notice>}
      <table className="card">
        <thead>
          <tr>
            <th>Title</th>
            <th>Type</th>
            <th>File</th>
            <th>Chunks</th>
            <th>Uploaded</th>
            {isAdmin && <th />}
          </tr>
        </thead>
        <tbody>
          {docs.map((d) => (
            <tr key={d.id}>
              <td>{d.title}</td>
              <td>{TYPES.find((t) => t.value === d.doc_type)?.label ?? d.doc_type}</td>
              <td className="muted">
                {d.filename} · {(d.size_bytes / 1024).toFixed(1)} KB{d.page_count ? ` · ${d.page_count} pages` : ""}
              </td>
              <td>{d.chunk_count}</td>
              <td className="muted">{new Date(d.created_at).toLocaleDateString()}</td>
              {isAdmin && (
                <td>
                  <button
                    className="danger"
                    onClick={() =>
                      api
                        .deleteDocument(d.id)
                        .then(load)
                        .catch((e) => setMessage({ kind: "error", text: e.message }))
                    }
                  >
                    Delete
                  </button>
                </td>
              )}
            </tr>
          ))}
          {docs.length === 0 && (
            <tr>
              <td colSpan={6} className="muted">
                No documents yet. Upload policies and audit reports, or load the sample dataset.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
