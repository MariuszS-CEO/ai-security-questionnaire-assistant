import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Notice } from "../components/Notice";
import { navigate } from "../router";
import type { QuestionnaireSummary } from "../types";

export default function QuestionnairesPage({ canEdit }: { canEdit: boolean }) {
  const [items, setItems] = useState<QuestionnaireSummary[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [customer, setCustomer] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.questionnaires().then(setItems).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    try {
      const q = await api.uploadQuestionnaire(file, name || undefined, customer || undefined);
      navigate(`/questionnaires/${q.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <h1>Questionnaires</h1>
      {canEdit && (
        <div className="card upload">
          <input placeholder="Name (optional)" value={name} onChange={(e) => setName(e.target.value)} />
          <input placeholder="Customer (optional)" value={customer} onChange={(e) => setCustomer(e.target.value)} />
          <input type="file" accept=".csv,.xlsx,.json" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <button className="primary" disabled={!file || busy} onClick={upload}>
            {busy ? "Uploading…" : "Upload questionnaire"}
          </button>
          <p className="muted small">
            CSV, XLSX or JSON. The question column is detected from headers such as “Question”; “ID” and “Section”
            columns are optional.
          </p>
        </div>
      )}
      {error && <Notice kind="error">{error}</Notice>}
      <table className="card">
        <thead>
          <tr>
            <th>Name</th>
            <th>Customer</th>
            <th>Status</th>
            <th>Answered</th>
            <th>Approved</th>
            <th>Uploaded</th>
          </tr>
        </thead>
        <tbody>
          {items.map((q) => (
            <tr key={q.id}>
              <td>
                <a href={`#/questionnaires/${q.id}`}>{q.name}</a>
              </td>
              <td>{q.customer ?? "–"}</td>
              <td>{q.status.replace("_", " ")}</td>
              <td>
                {q.answered_count}/{q.question_count}
              </td>
              <td>
                {q.approved_count}/{q.question_count}
              </td>
              <td className="muted">{new Date(q.created_at).toLocaleDateString()}</td>
            </tr>
          ))}
          {items.length === 0 && (
            <tr>
              <td colSpan={6} className="muted">
                No questionnaires yet.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
