import type { AnswerStatus } from "../types";

const STATUS_LABEL: Record<AnswerStatus, string> = {
  draft: "Draft",
  in_review: "In review",
  approved: "Approved",
  rejected: "Rejected",
  needs_changes: "Needs changes",
};

export function StatusBadge({ status }: { status: AnswerStatus }) {
  return <span className={`badge status-${status}`}>{STATUS_LABEL[status] ?? status}</span>;
}

export function ConfidenceBadge({ value, band }: { value: number; band: string }) {
  return (
    <span className={`badge conf-${band}`} title={`Confidence ${Math.round(value * 100)}% (${band})`}>
      {Math.round(value * 100)}% {band}
    </span>
  );
}
