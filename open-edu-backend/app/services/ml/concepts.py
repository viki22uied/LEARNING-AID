import asyncio
import threading
from dataclasses import dataclass
from typing import List

import spacy
from keybert import KeyBERT

from app.services.ml.embeddings import embeddings_service


@dataclass
class Concept:
    term: str
    category: str
    relevance: float


ENTITY_CATEGORIES = {
    "PERSON": "Person",
    "ORG": "Organisation",
    "GPE": "Place",
    "LOC": "Place",
    "EVENT": "Event",
    "WORK_OF_ART": "Work",
    "LAW": "Law",
}


class ConceptExtractor:
    """spaCy proposes noun phrases and names; KeyBERT ranks them against the whole text."""

    def __init__(self) -> None:
        self.nlp = None
        self._keybert = None
        self._lock = threading.Lock()

    def load(self) -> None:
        self.nlp = spacy.load("en_core_web_sm")
        self._keybert = KeyBERT(model=embeddings_service.model)

    def _extract(self, text: str, limit: int) -> List[Concept]:
        text = text[:20_000]
        with self._lock:
            doc = self.nlp(text)
        candidates = {}
        for entity in doc.ents:
            if entity.label_ in ENTITY_CATEGORIES:
                candidates[entity.text.lower()] = ENTITY_CATEGORIES[entity.label_]
        for phrase in doc.noun_chunks:
            tokens = [t for t in phrase if not t.is_space]
            while tokens and (tokens[0].is_stop or tokens[0].is_punct):
                tokens.pop(0)
            term = " ".join(t.text for t in tokens).lower()
            if 1 <= len(tokens) <= 4 and len(term) > 2 and any(t.is_alpha for t in tokens):
                candidates.setdefault(term, "Concept")
        if not candidates:
            return []
        with self._lock:
            ranked = self._keybert.extract_keywords(
                text,
                candidates=list(candidates),
                keyphrase_ngram_range=(1, 4),
                stop_words=None,
                top_n=limit * 3,
            )
        kept: List[Concept] = []
        for term, score in ranked:
            words = set(term.split())
            if score <= 0 or any(words <= set(k.term.split()) for k in kept):
                continue
            kept.append(Concept(term, candidates[term], round(float(score), 3)))
            if len(kept) == limit:
                break
        return kept

    async def extract(self, text: str, limit: int = 8) -> List[Concept]:
        return await asyncio.to_thread(self._extract, text, limit) if text.strip() else []


concept_extractor = ConceptExtractor()
