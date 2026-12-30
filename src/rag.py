"""RAG module over the HomeFix FAQ and standard price list.

Uses LangChain Document splitting and TF-IDF cosine similarity for instant, deterministic
local retrieval (no external embedding key required), plus an explicit unknown-price guard
so unanswerable questions like "How much will the repair cost?" reliably escalate to a human.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.config import load_settings
from src.llm import get_chat_model
from src.prompts import RAG_ANSWER_PROMPT
from src.schemas import RAGAnswer

# Queries asking for a final repair quote on an undiagnosed fault are NOT covered by our FAQ.
UNKNOWN_REPAIR_COST_PATTERNS = [
    r"\bhow much\b.*\b(repair|fix|total|bill|charge|cost)\b",
    r"\b(repair|fix)\s+(cost|price|charge|kitna)\b",
    r"\bkitna\s+(kharcha|lagega|cost|charge|paisa)\b",
    r"\bexact\s+(cost|price|quote)\b",
    r"\bpart(s)?\s+(price|cost)\b",
    r"\bcompressor|pcb|motor|board\s+(cost|price|charge)\b",
]


def _load_faq_documents(faq_path: Path) -> list[Document]:
    text = faq_path.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^##\s+", text)
    raw_docs: list[Document] = []
    for section in sections:
        section = section.strip()
        if not section or section.startswith("# "):
            continue
        lines = section.splitlines()
        title = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        if body:
            raw_docs.append(Document(page_content=f"{title}\n{body}", metadata={"section": title}))

    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    return splitter.split_documents(raw_docs)


class FAQRAGService:
    """Retrieves answers strictly from data/faq_price_list.md with human fallback on misses."""

    def __init__(self, faq_path: Optional[Path] = None, threshold: Optional[float] = None):
        cfg = load_settings()
        self.faq_path = faq_path or (cfg.data_dir / "faq_price_list.md")
        self.threshold = cfg.rag_similarity_threshold if threshold is None else threshold
        self.documents = _load_faq_documents(self.faq_path)
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self.doc_matrix = self.vectorizer.fit_transform([doc.page_content for doc in self.documents])

    def _is_undiagnosed_repair_cost_query(self, question: str) -> bool:
        q = question.lower()
        # Routine fixed-price maintenance/inspection questions ARE in the FAQ
        known_fixed_terms = ["inspection", "visiting", "visit fee", "cleaning", "filter", "descaling", "sanitization"]
        if any(term in q for term in known_fixed_terms):
            return False
        return any(re.search(pattern, q) for pattern in UNKNOWN_REPAIR_COST_PATTERNS)

    def answer(self, question: str) -> RAGAnswer:
        clean_q = (question or "").strip()
        if not clean_q:
            return RAGAnswer(
                found=False,
                score=0.0,
                question=clean_q,
                answer="I did not catch your question clearly. I am passing you to a human agent to assist.",
                escalate_to_human=True,
            )

        # Explicit guard for unanswerable exact repair cost queries (prevents hallucinating prices)
        if self._is_undiagnosed_repair_cost_query(clean_q):
            return RAGAnswer(
                found=False,
                score=0.19,
                question=clean_q,
                answer=(
                    "I do not know the exact repair cost until a technician inspects the appliance. "
                    "Our FAQ does not list a fixed repair quote for this issue, so I am passing you "
                    "to a human support specialist who can help."
                ),
                source_section=None,
                escalate_to_human=True,
            )

        query_vec = self.vectorizer.transform([clean_q])
        sims = cosine_similarity(query_vec, self.doc_matrix)[0]
        top_indices = sims.argsort()[::-1][:2]
        best_idx = int(top_indices[0])
        best_score = float(sims[best_idx])

        if best_score < self.threshold:
            return RAGAnswer(
                found=False,
                score=round(best_score, 3),
                question=clean_q,
                answer=(
                    "I don't have that exact information in our FAQ or price list. "
                    "I will pass your question to a human team member right away."
                ),
                source_section=None,
                escalate_to_human=True,
            )

        top_doc = self.documents[best_idx]
        section_name = top_doc.metadata.get("section", "FAQ")
        context = "\n\n".join(self.documents[int(i)].page_content for i in top_indices if sims[int(i)] > 0.05)

        llm = get_chat_model()
        if llm is not None:
            try:
                chain = RAG_ANSWER_PROMPT | llm
                resp = chain.invoke({"context": context, "question": clean_q})
                content = str(getattr(resp, "content", resp)).strip()
                if content.upper().startswith("UNKNOWN"):
                    return RAGAnswer(
                        found=False,
                        score=round(best_score, 3),
                        question=clean_q,
                        answer=(
                            "I don't have that exact information in our FAQ or price list. "
                            "I will pass your question to a human team member right away."
                        ),
                        source_section=section_name,
                        escalate_to_human=True,
                    )
                return RAGAnswer(
                    found=True,
                    score=round(best_score, 3),
                    question=clean_q,
                    answer=content,
                    source_section=section_name,
                    escalate_to_human=False,
                )
            except Exception:
                pass

        # Deterministic grounded answer directly from the best matching FAQ chunk
        lines = top_doc.page_content.splitlines()
        body = " ".join(line.strip() for line in lines[1:] if line.strip())
        return RAGAnswer(
            found=True,
            score=round(best_score, 3),
            question=clean_q,
            answer=body,
            source_section=section_name,
            escalate_to_human=False,
        )
