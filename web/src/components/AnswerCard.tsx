import { useState } from "react";
import { api } from "../api";
import type { AuditEvent, Question } from "../types";
import { ConfidenceBadge, StatusBadge } from "./Badges";

interface Props {
  question: Question;
  canEdit: boolean;
  canReview: boolean;
  onChanged: () => void;
  onError: (msg: string) => void;
}

const COMPONENT_LABELS: Record<string, string> = {
  retrieval_strength: "Retrieval strength",
  evidence_coverage: "Evidence coverage",
  control_match: "Control match",
  corroboration: "Corroboration",
};

export function AnswerCard({ question, canEdit, canReview, onChanged, onError }: Props) {
  const a = question.answer;
  const [expanded, setExpanded] = useState(false);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(a?.answer_text ?? "");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [audit, setAudit] = useState<AuditEvent[] | null>(null);

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      setNote("");
      onChanged();
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const ref = question.external_ref ?? `Q${question.position}`;
  const breakdown = a?.confidence_breakdown;

  return (
    <article className={`answer-card ${a?.insufficient_evidence ? "insufficient" : ""}`}>
      <header>
        <span className="ref">{ref}</span>
        {question.section && <span className="muted">{question.section}</span>}
        <span className="spacer" />
        {a && <ConfidenceBadge value={a.confidence} band={a.confidence_band} />}
        {a && <StatusBadge status={a.status} />}
      </header>
      <p className="question">{question.text}</p>

      {!a && <p className="muted">Not answered yet. Run “Generate answers”.</p>}

      {a && !editing && <p className="answer">{a.answer_text}</p>}
      {a && editing && (
        <div className="edit">
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={5} />
          <div className="row">
            <button
              className="primary"
              disabled={busy || !text.trim()}
              onClick={() => run(() => api.editAnswer(a.id, text).then(() => setEditing(false)))}
            >
              Save edit
            </button>
            <button onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </div>
      )}

      {a && (
        <>
          <div className="meta">
            {a.controls.length > 0 && <span>Controls: {a.controls.join(", ")}</span>}
            <span>Engine: {a.engine}</span>
            <span>v{a.version}</span>
            {a.reviewed_by && <span>Reviewed by {a.reviewed_by}</span>}
            <button className="link" onClick={() => setExpanded(!expanded)}>
              {expanded ? "Hide details" : `Evidence (${a.evidence.length}) and scoring`}
            </button>
          </div>
          {a.reviewer_notes && <p className="reviewer-note">Reviewer note: {a.reviewer_notes}</p>}

          {expanded && (
            <div className="details">
              {a.evidence.length === 0 ? (
                <p className="muted">No supporting evidence was found in the uploaded documentation.</p>
              ) : (
                <ol className="evidence">
                  {a.evidence.map((e) => (
                    <li key={e.id}>
                      <div>
                        <strong>[{e.label}]</strong> {e.document_title}
                        <span className="muted">
                          {" "}
                          · {e.document_type}
                          {e.section ? ` · ${e.section}` : ""}
                          {e.page ? ` · p.${e.page}` : ""} · score {e.score.toFixed(2)}
                        </span>
                      </div>
                      <blockquote>{e.excerpt}</blockquote>
                    </li>
                  ))}
                </ol>
              )}
              {breakdown?.components && (
                <div className="breakdown">
                  <h4>Why this confidence?</h4>
                  <ul>
                    {Object.entries(breakdown.components).map(([k, v]) => (
                      <li key={k}>
                        {COMPONENT_LABELS[k] ?? k}: {Math.round(v * 100)}%
                        {breakdown.weights?.[k] !== undefined && (
                          <span className="muted"> (weight {breakdown.weights[k]})</span>
                        )}
                      </li>
                    ))}
                  </ul>
                  <ul className="muted">
                    {[...(breakdown.explanation ?? []), ...(breakdown.engine_notes ?? [])].map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                  {breakdown.controls && breakdown.controls.length > 0 && (
                    <ul className="muted">
                      {breakdown.controls.map((c) => (
                        <li key={c.id}>
                          {c.id} {c.name}: SOC 2 {c.soc2.join(", ")} · ISO 27001 {c.iso27001.join(", ")}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
              <button className="link" onClick={() => api.answerAudit(a.id).then(setAudit).catch((e) => onError(e.message))}>
                Show audit trail
              </button>
              {audit && (
                <ul className="audit">
                  {audit.map((ev) => (
                    <li key={ev.id}>
                      {new Date(ev.created_at).toLocaleString()} · {ev.actor} · {ev.action}
                      {ev.to_status ? ` → ${ev.to_status}` : ""}
                      {ev.note ? ` · “${ev.note}”` : ""}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <div className="actions">
            {canEdit && ["draft", "needs_changes", "rejected"].includes(a.status) && !editing && (
              <button
                onClick={() => {
                  setText(a.answer_text);
                  setEditing(true);
                }}
              >
                Edit
              </button>
            )}
            {canEdit && ["draft", "needs_changes"].includes(a.status) && (
              <button disabled={busy} onClick={() => run(() => api.transition(a.id, "in_review"))}>
                Submit for review
              </button>
            )}
            {canReview && a.status === "in_review" && (
              <>
                <input
                  className="note"
                  placeholder="Reviewer note (required to reject or request changes)"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
                <button className="approve" disabled={busy} onClick={() => run(() => api.transition(a.id, "approved", note))}>
                  Approve
                </button>
                <button disabled={busy || !note.trim()} onClick={() => run(() => api.transition(a.id, "needs_changes", note))}>
                  Request changes
                </button>
                <button className="danger" disabled={busy || !note.trim()} onClick={() => run(() => api.transition(a.id, "rejected", note))}>
                  Reject
                </button>
              </>
            )}
            {canReview && a.status === "approved" && (
              <>
                <input
                  className="note"
                  placeholder="Reason for reopening"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
                <button disabled={busy || !note.trim()} onClick={() => run(() => api.transition(a.id, "needs_changes", note))}>
                  Reopen
                </button>
              </>
            )}
            {canEdit && a.status === "rejected" && (
              <button disabled={busy} onClick={() => run(() => api.transition(a.id, "draft"))}>
                Move back to draft
              </button>
            )}
          </div>
        </>
      )}
    </article>
  );
}
