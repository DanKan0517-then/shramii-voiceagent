"""Small RAG: split faq.md into entries, find the closest ones, answer only from them."""
import math
import re
from collections import Counter

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.runnables import RunnableLambda
from langchain_core.vectorstores import InMemoryVectorStore

from .db import ROOT
from .llm import FAQ_PROMPT, FaqAnswer, groq, has_key, note_backup

STOP_WORDS = "the is a of what how do you your will for on in to i can my there".split()


def words(text):
    return [w for w in re.findall(r"[\w\u0900-\u097F]+", text.lower()) if w not in STOP_WORDS]


class TfidfEmbeddings(Embeddings):
    """TF-IDF vectors. Enough for a 9-entry FAQ and needs no model download.
    For a bigger FAQ, swap this class for a multilingual embedding model."""

    def embed_documents(self, texts):
        """Learn how rare each word is. Rare words count more."""
        docs = [set(words(t)) for t in texts]
        counts = Counter(w for doc in docs for w in doc)
        self.idf = {w: math.log((1 + len(docs)) / (1 + n)) + 1 for w, n in counts.items()}
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text):
        counts = Counter(words(text))
        return [counts[w] * idf for w, idf in self.idf.items()]


def load_faq():
    docs = []
    for block in (ROOT / "data/faq.md").read_text(encoding="utf-8").split("\n## ")[1:]:
        question, answer = block.strip().split("\n", 1)
        docs.append(Document(page_content=block.strip(), metadata={"question": question, "answer": answer.strip()}))
    return docs


store = InMemoryVectorStore.from_documents(load_faq(), TfidfEmbeddings())


def answer(question, language="en"):
    """Returns {"found": bool, "answer": str}."""
    if not any(store.embeddings.embed_query(question)):  # shares no word with the FAQ
        return {"found": False, "answer": ""}
    hits = store.similarity_search_with_score(question, k=3)
    context = "\n\n".join(doc.page_content for doc, _ in hits)

    def backup(x):  # no LLM: only trust a strong match
        note_backup(x.get("error"))
        doc, score = hits[0]
        return FaqAnswer(found=score >= 0.5, answer=doc.metadata["answer"] if score >= 0.5 else "")

    chain = RunnableLambda(backup, name="best_match_backup")
    if has_key():
        chain = (FAQ_PROMPT | groq(FaqAnswer)).with_fallbacks([chain], exception_key="error")
    return chain.invoke({"question": question, "context": context, "language": language}).model_dump()
