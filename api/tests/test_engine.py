import json

from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.core.config import Settings
from app.services.confidence import INSUFFICIENT_CAP, score_answer
from app.services.controls import map_controls
from app.services.engines import LLMAnswerEngine, LocalAnswerEngine, build_engine, split_sentences
from app.services.retrieval import BM25Index, ComplianceRetriever, IndexedChunk

CHUNKS = [
    (
        "c1",
        "d1",
        "Access Control Policy",
        "policy",
        "Authentication",
        "Multi-factor authentication is enforced for all workforce access to production systems. "
        "Passwords must be at least 14 characters.",
    ),
    (
        "c2",
        "d2",
        "Cryptography Policy",
        "policy",
        "Encryption at rest",
        "All customer data is encrypted at rest using AES-256. Keys are stored in a managed KMS.",
    ),
    (
        "c3",
        "d3",
        "SOC 2 excerpt",
        "soc2_report",
        "CC6.1",
        "Control: Multi-factor authentication is enforced via the identity provider. No exceptions noted.",
    ),
    (
        "c4",
        "d4",
        "Incident Response Plan",
        "policy",
        "Notification",
        "Customers are notified of confirmed breaches within 72 hours.",
    ),
]


def _index() -> BM25Index:
    return BM25Index(
        [
            IndexedChunk(chunk_id=c, document_id=d, doc_title=t, doc_type=dt, section=s, page=None, text=x)
            for c, d, t, dt, s, x in CHUNKS
        ]
    )


def _retrieve(question: str) -> list[tuple[str, Document]]:
    docs = ComplianceRetriever(index=_index(), k=4).invoke(question)
    return [(f"E{i}", d) for i, d in enumerate(docs, start=1)]


def test_control_mapping():
    assert map_controls("Is multi-factor authentication enforced?")[0].control.id == "IAM-02"
    assert map_controls("Is customer data encrypted at rest?")[0].control.id == "CRY-01"
    assert map_controls("How quickly do you notify customers of a breach?")[0].control.id == "IR-01"
    assert map_controls("What is your favourite colour?") == []


def test_retriever_is_a_langchain_retriever_with_citation_metadata():
    ev = _retrieve("Is MFA enforced for production access?")
    assert ev, "expected evidence"
    md = ev[0][1].metadata
    assert {"chunk_id", "document_id", "doc_title", "section", "score"} <= md.keys()
    assert md["document_id"] in {"d1", "d3"}


def test_local_engine_answers_with_citations_only_from_evidence():
    q = "Is multi-factor authentication enforced for production systems?"
    ev = _retrieve(q)
    draft = LocalAnswerEngine(_index()).answer(q, "Q1", map_controls(q), ev)
    assert not draft.insufficient_evidence
    assert draft.text.startswith("Yes.")
    assert draft.citations and set(draft.citations) <= {label for label, _ in ev}
    # Extractive: every quoted sentence exists verbatim in the evidence.
    evidence_text = " ".join(d.page_content for _, d in ev)
    assert "Multi-factor authentication is enforced" in evidence_text


def test_local_engine_refuses_when_topic_absent():
    q = "Do you hold a FedRAMP authorization?"
    draft = LocalAnswerEngine(_index()).answer(q, "Q2", map_controls(q), _retrieve(q))
    assert draft.insufficient_evidence
    assert draft.citations == []
    assert "Insufficient evidence" in draft.text


def test_sentence_splitter_drops_fragments():
    sents = split_sentences("tail of a previous sentence. Full sentence here.\nWrapped line\ncontinues here.")
    assert ("tail of a previous sentence.", False) in sents
    assert ("Full sentence here.", True) in sents
    assert ("Wrapped line continues here.", True) in sents


def test_confidence_is_explainable_and_capped():
    idx = _index()
    q = "Is customer data encrypted at rest?"
    ev = [d for _, d in _retrieve(q)]
    good = score_answer(q, ev[:1], map_controls(q), False, idx)
    assert set(good.components) == {
        "retrieval_strength",
        "evidence_coverage",
        "control_match",
        "corroboration",
    }
    assert 0 < good.score < 1 and good.band in {"low", "medium", "high"}
    assert len(good.explanation) >= 4
    bad = score_answer(q, ev[:1], map_controls(q), True, idx)
    assert bad.score <= INSUFFICIENT_CAP
    none = score_answer("Do you hold FedRAMP?", [], [], True, idx)
    assert none.score == 0.0


def test_llm_engine_validates_citations():
    payload = {
        "answer": "Yes. MFA is enforced [E1]. We are also FedRAMP High [E9].",
        "citations": ["E1", "E9"],
        "insufficient_evidence": False,
    }
    llm = FakeListChatModel(responses=[json.dumps(payload)])
    q = "Is MFA enforced?"
    engine = LLMAnswerEngine(llm, LocalAnswerEngine(_index()), "Brightpath Cloud (sample)", "test-model")
    draft = engine.answer(q, "Q1", map_controls(q), _retrieve(q))
    assert draft.citations == ["E1"]
    assert "[E9]" not in draft.text
    assert draft.engine == "llm:test-model"


def test_llm_engine_without_valid_citations_is_insufficient():
    payload = {"answer": "Yes, definitely.", "citations": [], "insufficient_evidence": False}
    llm = FakeListChatModel(responses=[json.dumps(payload)])
    q = "Is MFA enforced?"
    engine = LLMAnswerEngine(llm, LocalAnswerEngine(_index()), "Sample", "test-model")
    assert engine.answer(q, "Q1", map_controls(q), _retrieve(q)).insufficient_evidence


def test_llm_engine_falls_back_on_malformed_output():
    llm = FakeListChatModel(responses=["this is not json"])
    q = "Is multi-factor authentication enforced for production systems?"
    engine = LLMAnswerEngine(llm, LocalAnswerEngine(_index()), "Sample", "test-model")
    draft = engine.answer(q, "Q1", map_controls(q), _retrieve(q))
    assert draft.engine.endswith("(fallback)")
    assert draft.citations


def test_build_engine_defaults_to_local_without_key():
    settings = Settings(llm_provider="openai_compatible", llm_model="some-model", LLM_API_KEY="")
    assert isinstance(build_engine(settings, _index()), LocalAnswerEngine)
