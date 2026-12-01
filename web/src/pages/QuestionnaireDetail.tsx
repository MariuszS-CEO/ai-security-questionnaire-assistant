import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { AnswerCard } from "../components/AnswerCard";
import { Notice } from "../components/Notice";
import type { AnswerStatus, QuestionnaireDetail } from "../types";

type Filter = "all" | "low" | "insufficient" | AnswerStatus;

export default function QuestionnaireDetailPage({
  id,
  canEdit,
  canReview,
}: {
  id: string;
  canEdit: boolean;
  canReview: boolean;
}) {
  const [qn, setQn] = useState<QuestionnaireDetail | null>(null);
  const [message, setMessage] = useState<{ kind: "error" | "info" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState<Filter>("all");

  const load = useCallback(() => {
    api.questionnaire(id).then(setQn).catch((e) => setMessage({ kind: "error", text: e.message }));
  }, [id]);
  useEffect(load, [load]);

  const act = async (fn: () => Promise<string>) => {
    setBusy(true);
    try {
      setMessage({ kind: "success", text: await fn() });
    } catch (e) {
      setMessage({ kind: "error", text: (e as Error).message });
    } finally {
      setBusy(false);
      load();
    }
  };

  const questions = useMemo(() => {
    if (!qn) return [];
    return qn.questions.filter((q) => {
      const a = q.answer;
      if (filter === "all") return true;
      if (!a) return false;
      if (filter === "low") return a.confidence < 0.5;
      if (filter === "insufficient") return a.insufficient_evidence;
      return a.status === filter;
    });
  }, [qn, filter]);

  if (!qn) return message ? <Notice kind="error">{message.text}</Notice> : <p className="muted">Loading…</p>;

  const allApproved = qn.approved_count === qn.question_count && qn.question_count > 0;

  return (
    <div className="page">
      <a href="#/questionnaires" className="muted small">
        ← All questionnaires
      </a>
      <h1>{qn.name}</h1>
      <p className="muted">
        {qn.customer ? `${qn.customer} · ` : ""}
        {qn.source_filename} · {qn.question_count} questions · {qn.answered_count} answered · {qn.approved_count}{" "}
        approved · status {qn.status.replace("_", " ")}
      </p>

      <div className="toolbar card">
        {canEdit && (
          <button
            className="primary"
            disabled={busy}
            onClick={() =>
              act(async () => {
                const r = await api.generate(qn.id, qn.answered_count > 0);
                return `Generated ${r.generated} answers with ${r.engine} (${r.insufficient} need more evidence, ${r.skipped_locked} locked).`;
              })
            }
          >
            {qn.answered_count > 0 ? "Regenerate unlocked answers" : "Generate answers"}
          </button>
        )}
        {canEdit && (
          <button
            disabled={busy}
            onClick={() =>
              act(async () => {
                const r = await api.bulkTransition(qn.id, "in_review");
                return `Submitted ${r.updated.length} answers for review.`;
              })
            }
          >
            Submit all drafts for review
          </button>
        )}
        {canReview && (
          <button
            className="approve"
            disabled={busy}
            onClick={() =>
              act(async () => {
                const r = await api.bulkTransition(qn.id, "approved");
                const skipped = Object.keys(r.skipped).length;
                return `Approved ${r.updated.length} answers${skipped ? `, ${skipped} skipped` : ""}.`;
              })
            }
          >
            Approve all in review
          </button>
        )}
        <span className="spacer" />
        <button disabled={busy} onClick={() => act(async () => (await api.exportXlsx(qn.id, "draft"), "Draft exported."))}>
          Export draft (.xlsx)
        </button>
        <button
          className="primary"
          disabled={busy || !allApproved}
          title={allApproved ? "" : "Every answer must be approved before a final export"}
          onClick={() => act(async () => (await api.exportXlsx(qn.id, "final"), "Final questionnaire exported."))}
        >
          Export final (.xlsx)
        </button>
      </div>

      {message && <Notice kind={message.kind}>{message.text}</Notice>}

      <div className="filters">
        {(["all", "low", "insufficient", "draft", "in_review", "needs_changes", "rejected", "approved"] as Filter[]).map(
          (f) => (
            <button key={f} className={filter === f ? "chip active" : "chip"} onClick={() => setFilter(f)}>
              {f === "low" ? "low confidence" : f === "insufficient" ? "no evidence" : f.replace("_", " ")}
            </button>
          ),
        )}
      </div>

      {questions.map((q) => (
        <AnswerCard
          key={q.id + (q.answer?.version ?? 0) + (q.answer?.status ?? "")}
          question={q}
          canEdit={canEdit}
          canReview={canReview}
          onChanged={load}
          onError={(text) => setMessage({ kind: "error", text })}
        />
      ))}
      {questions.length === 0 && <p className="muted">No questions match this filter.</p>}
    </div>
  );
}
