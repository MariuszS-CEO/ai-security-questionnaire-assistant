import { useCallback, useEffect, useState } from "react";
import { api, tokenStore } from "./api";
import { navigate, useRoute } from "./router";
import type { EngineInfo, Me } from "./types";
import DashboardPage from "./pages/Dashboard";
import DocumentsPage from "./pages/Documents";
import QuestionnairesPage from "./pages/Questionnaires";
import QuestionnaireDetailPage from "./pages/QuestionnaireDetail";

export default function App() {
  const route = useRoute();
  const [me, setMe] = useState<Me | null>(null);
  const [engine, setEngine] = useState<EngineInfo | null>(null);
  const [tokenInput, setTokenInput] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);

  const connect = useCallback(async () => {
    try {
      const [who, eng] = await Promise.all([api.me(), api.engine()]);
      setMe(who);
      setEngine(eng);
      setAuthError(null);
    } catch (e) {
      setMe(null);
      if (tokenStore.get()) setAuthError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    if (tokenStore.get()) void connect();
  }, [connect]);

  if (!me) {
    return (
      <div className="signin">
        <form
          className="card signin-card"
          onSubmit={(e) => {
            e.preventDefault();
            tokenStore.set(tokenInput);
            void connect();
          }}
        >
          <h1>AI Security Questionnaire Assistant</h1>
          <p className="muted">Enter an API token issued by your administrator (see ASQA_API_TOKENS).</p>
          <input
            type="password"
            autoComplete="off"
            placeholder="API token"
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            aria-label="API token"
          />
          <button type="submit" className="primary" disabled={!tokenInput}>
            Sign in
          </button>
          {authError && <p className="error">{authError}</p>}
        </form>
      </div>
    );
  }

  const canEdit = me.role !== "viewer";
  const canReview = me.role === "reviewer" || me.role === "admin";

  return (
    <div className="layout">
      <header className="topbar">
        <div className="brand" onClick={() => navigate("/")}>
          <img src="/shield.svg" alt="" width={22} height={22} />
          <span>Security Questionnaire Assistant</span>
        </div>
        <nav>
          <a className={route.name === "dashboard" ? "active" : ""} href="#/">
            Dashboard
          </a>
          <a className={route.name.startsWith("questionnaire") ? "active" : ""} href="#/questionnaires">
            Questionnaires
          </a>
          <a className={route.name === "documents" ? "active" : ""} href="#/documents">
            Evidence library
          </a>
        </nav>
        <div className="session">
          {engine && (
            <span className="pill" title={engine.company_name}>
              {engine.llm_enabled ? `LLM: ${engine.model}` : "Local engine"}
            </span>
          )}
          <span className="muted">
            {me.subject} · {me.role}
          </span>
          <button
            onClick={() => {
              tokenStore.clear();
              setMe(null);
            }}
          >
            Sign out
          </button>
        </div>
      </header>
      <main>
        {route.name === "dashboard" && <DashboardPage />}
        {route.name === "documents" && <DocumentsPage canEdit={canEdit} isAdmin={me.role === "admin"} />}
        {route.name === "questionnaires" && <QuestionnairesPage canEdit={canEdit} />}
        {route.name === "questionnaire" && (
          <QuestionnaireDetailPage id={route.id} canEdit={canEdit} canReview={canReview} />
        )}
      </main>
    </div>
  );
}
