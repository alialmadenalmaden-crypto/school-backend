import os
import re
import json
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(CURRENT_DIR, "data")

_CACHED_DOCUMENTS: List[Dict[str, Any]] = []

def normalize_arabic(text: str) -> str:
    """Normalize Arabic text for high-precision keyword and semantic matching."""
    if not text:
        return ""
    text = text.lower()
    # Strip Arabic diacritics (tashkeel)
    text = re.sub(r'[\u064B-\u065F\u0670]', '', text)
    # Normalize Alef variants
    text = re.sub(r'[إأآا]', 'ا', text)
    # Normalize Taa Marbuta and Haa
    text = re.sub(r'ة', 'ه', text)
    # Normalize Yaa and Alef Maksura
    text = re.sub(r'[يى]', 'ي', text)
    # Remove punctuation / special symbols except spaces and alphanumerics
    text = re.sub(r'[^\w\s]', ' ', text)
    return " ".join(text.split())

def load_knowledge_base() -> List[Dict[str, Any]]:
    """Loads and caches all JSON knowledge base files from data directory."""
    global _CACHED_DOCUMENTS
    if _CACHED_DOCUMENTS:
        return _CACHED_DOCUMENTS

    docs = []
    if not os.path.exists(DATA_DIR):
        logger.warning(f"RAG data directory not found: {DATA_DIR}")
        return docs

    for fname in os.listdir(DATA_DIR):
        if fname.endswith(".json"):
            fpath = os.path.join(DATA_DIR, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    category = data.get("category", "general")
                    for doc in data.get("documents", []):
                        raw_title = doc.get("title", "")
                        raw_content = doc.get("content", "")
                        keywords = doc.get("keywords", [])
                        
                        # Pre-compute normalized fields for fast matching
                        normalized_title = normalize_arabic(raw_title)
                        normalized_content = normalize_arabic(raw_content)
                        normalized_keywords = [normalize_arabic(k) for k in keywords if k]

                        docs.append({
                            "id": doc.get("id", ""),
                            "category": category,
                            "title": raw_title,
                            "content": raw_content,
                            "keywords": keywords,
                            "norm_title": normalized_title,
                            "norm_content": normalized_content,
                            "norm_keywords": normalized_keywords,
                        })
            except Exception as e:
                logger.error(f"Error loading RAG file {fname}: {e}")

    _CACHED_DOCUMENTS = docs
    logger.info(f"Loaded {len(_CACHED_DOCUMENTS)} RAG knowledge documents from {DATA_DIR}")
    return _CACHED_DOCUMENTS

def reload_knowledge_base():
    """Forces cache refresh when knowledge files are updated."""
    global _CACHED_DOCUMENTS
    _CACHED_DOCUMENTS = []
    return load_knowledge_base()

def retrieve_relevant_snippets(query: str, top_k: int = 3, min_score: float = 1.8) -> List[Dict[str, Any]]:
    """
    Retrieves the most relevant knowledge base snippets for a given user query.
    Uses multi-tier weighted scoring: Title (3.0), Keywords (2.5), Content (1.0).
    """
    docs = load_knowledge_base()
    if not docs or not query:
        return []

    norm_query = normalize_arabic(query)
    tokens = [t for t in norm_query.split() if len(t) > 1]
    if not tokens:
        return []

    scored_docs = []
    for doc in docs:
        score = 0.0

        # Exact phrase bonus
        if norm_query in doc["norm_title"]:
            score += 6.0
        elif norm_query in doc["norm_content"]:
            score += 3.5

        # Check explicit keywords
        for kw in doc["norm_keywords"]:
            if kw and (kw in norm_query or any(t == kw for t in tokens)):
                score += 3.0

        # Token matches across title, keywords, content
        for t in tokens:
            if t in doc["norm_title"]:
                score += 2.0
            if any(t in kw for kw in doc["norm_keywords"]):
                score += 1.5
            if t in doc["norm_content"]:
                score += 0.6

        if score >= min_score:
            scored_docs.append({
                "id": doc["id"],
                "category": doc["category"],
                "title": doc["title"],
                "content": doc["content"],
                "score": score
            })

    # Sort descending by score
    scored_docs.sort(key=lambda x: x["score"], reverse=True)
    return scored_docs[:top_k]

def get_relevant_context(query: str, max_snippets: int = 3) -> str:
    """
    Formats retrieved snippets into clean, structured context to be injected into LLM prompt.
    Returns empty string if query does not match any knowledge documents.
    """
    snippets = retrieve_relevant_snippets(query, top_k=max_snippets)
    if not snippets:
        return ""

    lines = [
        "=== معلومات رسمية مسترجعة من قاعدة معرفة منصة خُطوة (RAG Knowledge Base) ===",
        "يرجى استخدام هذه الحقائق الموثوقة للإجابة على سؤال الطالب بدقة وموضوعية دون اختراع أي معلومات إضافية:"
    ]

    for idx, s in enumerate(snippets, start=1):
        lines.append(f"\n[معلومة {idx} - {s['title']}]:\n{s['content']}")

    lines.append("\n========================================================================\n")
    return "\n".join(lines)
