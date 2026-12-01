import { useEffect, useState } from "react";
import { api } from "../api";
import { BarChart } from "../components/BarChart";
import { StatusBadge } from "../components/Badges";
import { Notice } from "../components/Notice";
import type { AnswerStatus, Dashboard } from "../types";

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.dashboard().then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <Notice kind="error">{error}</Notice>;
  if (!data) return <p className="muted">Loading dashboard…</p>;

  const t = data.totals;
  const kpis = [
    { label: "Questionnaires", value: t.questionnaires },
    { label: "Questions answered", value: `${t.answered} / ${t.questions}` },
    { label: "Approved", value: t.approved },
    { label: "Average confidence", value: pct(t.average_confidence) },
    { label: "Insufficient evidence", value: t.insufficient_evidence },
    { label: "Evidence documents", value: t.documents },
  ];

  return (
    <div className="page">
      <h1>Executive dashboard</h1>
      <section className="kpis">
        {kpis.map((k) => (
          <div className="card kpi" key={k.label}>
            <div className="kpi-value">{k.value}</div>
            <div className="kpi-label">{k.label}</div>
          </div>
        ))}
      </section>

      <section className="grid-2">
        <div className="card">
          <h2>Answers by review status</h2>
          <BarChart
            bars={(Object.entries(data.answers_by_status) as [AnswerStatus, number][]).map(([s, n]) => ({
              label: s.replace("_", " "),
              value: n,
              className: `fill-${s}`,
            }))}
          />
        </div>
        <div className="card">
          <h2>Confidence distribution</h2>
          <BarChart
            bars={data.confidence_distribution.map((b, i) => ({
              label: b.bucket,
              value: b.count,
              className: ["fill-low", "fill-low", "fill-medium", "fill-high"][i],
            }))}
          />
        </div>
      </section>

      <section className="grid-2">
        <div className="card">
          <h2>Framework coverage</h2>
          <p className="muted">
            SOC 2 criteria and ISO 27001 controls touched by questions that are backed by cited evidence.
          </p>
          <BarChart
            bars={data.framework_coverage.map((f) => ({ label: f.framework, value: f.coverage, className: "fill-high" }))}
            format={pct}
          />
          {data.framework_coverage.map((f) => (
            <p key={f.framework} className="small">
              <strong>{f.framework}:</strong> {f.requirements_evidenced}/{f.requirements_in_scope} evidenced
              {f.gaps.length > 0 && <span className="muted"> · gaps: {f.gaps.join(", ")}</span>}
            </p>
          ))}
        </div>
        <div className="card">
          <h2>Evidence library</h2>
          <BarChart
            bars={Object.entries(data.documents_by_type).map(([k, v]) => ({ label: k.replace("_", " "), value: v }))}
          />
        </div>
      </section>

      <section className="card">
        <h2>Needs attention</h2>
        <p className="muted">Low-confidence answers and questions without supporting evidence.</p>
        {data.needs_attention.length === 0 ? (
          <p>Nothing outstanding.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Ref</th>
                <th>Question</th>
                <th>Questionnaire</th>
                <th>Confidence</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {data.needs_attention.map((n) => (
                <tr key={n.answer_id}>
                  <td>{n.ref}</td>
                  <td>
                    <a href={`#/questionnaires/${n.questionnaire_id}`}>{n.question}</a>
                    {n.insufficient_evidence && <span className="badge conf-low">no evidence</span>}
                  </td>
                  <td>{n.questionnaire}</td>
                  <td>{pct(n.confidence)}</td>
                  <td>
                    <StatusBadge status={n.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card">
        <h2>Questionnaire progress</h2>
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Customer</th>
              <th>Status</th>
              <th>Answered</th>
              <th>Approved</th>
              <th>Avg confidence</th>
            </tr>
          </thead>
          <tbody>
            {data.questionnaires.map((q) => (
              <tr key={q.id}>
                <td>
                  <a href={`#/questionnaires/${q.id}`}>{q.name}</a>
                </td>
                <td>{q.customer ?? "–"}</td>
                <td>{q.status.replace("_", " ")}</td>
                <td>
                  {q.answered}/{q.questions}
                </td>
                <td>
                  {q.approved}/{q.questions}
                </td>
                <td>{pct(q.avg_confidence)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
