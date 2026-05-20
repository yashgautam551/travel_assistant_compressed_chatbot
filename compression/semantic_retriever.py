"""
Semantic Retriever
==================
Finds relevant past context using sentence embeddings.
Uses scikit-learn cosine similarity instead of FAISS.

When the agent needs to answer about hotels on the Amalfi Coast,
this retrieves the turn where the user said their budget was $2500,
even if that was 15 turns ago.
"""

import numpy as np
from typing import Optional
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from rich.console import Console

console = Console()


class SemanticRetriever:
    """
    Maintains an index of conversation chunks.
    Retrieves most relevant chunks for current query.
    Uses all-MiniLM-L6-v2 - small, fast, runs on CPU.
    """

    MODEL_NAME = "all-MiniLM-L6-v2"  # 80MB, fast, high quality

    def __init__(self):
        console.print("  [dim]Loading semantic model (first run downloads ~80MB)...[/dim]")
        try:
            self.model = SentenceTransformer(self.MODEL_NAME)
            console.print("  [green]✓ Semantic retriever ready[/green]")
        except Exception as e:
            console.print(f"  [yellow]⚠ Semantic model failed: {e}. Using keyword fallback.[/yellow]")
            self.model = None

        self.chunks: list[str] = []
        self.embeddings: Optional[np.ndarray] = None
        self.chunk_metadata: list[dict] = []

    def add_chunk(self, text: str, metadata: dict = None) -> None:
        """Add a text chunk to the retrieval index."""
        if not text.strip():
            return

        self.chunks.append(text)
        self.chunk_metadata.append(metadata or {})

        # Recompute embeddings incrementally
        if self.model:
            try:
                new_embedding = self.model.encode([text], show_progress_bar=False)
                if self.embeddings is None:
                    self.embeddings = new_embedding
                else:
                    self.embeddings = np.vstack([self.embeddings, new_embedding])
            except Exception as e:
                console.print(f"  [dim]Embedding error: {e}[/dim]")

    def add_turn(self, role: str, content: str, turn_number: int) -> None:
        """Index a conversation turn."""
        # Only index substantial content
        if len(content.strip()) < 20:
            return

        # Split long content into chunks
        if len(content) > 500:
            chunks = self._split_into_chunks(content, chunk_size=400)
            for i, chunk in enumerate(chunks):
                self.add_chunk(
                    f"[Turn {turn_number}, {role}] {chunk}",
                    {"turn": turn_number, "role": role, "chunk_index": i}
                )
        else:
            self.add_chunk(
                f"[Turn {turn_number}, {role}] {content}",
                {"turn": turn_number, "role": role}
            )

    def retrieve(self, query: str, top_k: int = 3, min_score: float = 0.3) -> list[str]:
        """
        Retrieve most relevant chunks for a query.
        Returns: list of relevant text chunks.
        """
        if not self.chunks:
            return []

        if self.model and self.embeddings is not None:
            return self._semantic_retrieve(query, top_k, min_score)
        else:
            return self._keyword_retrieve(query, top_k)

    def _semantic_retrieve(self, query: str, top_k: int, min_score: float) -> list[str]:
        """Retrieve using cosine similarity of embeddings."""
        try:
            query_embedding = self.model.encode([query], show_progress_bar=False)
            scores = cosine_similarity(query_embedding, self.embeddings)[0]

            # Get top_k indices above threshold
            top_indices = np.argsort(scores)[::-1][:top_k * 2]  # Get more, filter below

            results = []
            seen_turns = set()

            for idx in top_indices:
                if scores[idx] < min_score:
                    continue

                turn = self.chunk_metadata[idx].get("turn", -1)
                if turn in seen_turns:
                    continue

                seen_turns.add(turn)
                results.append(self.chunks[idx])

                if len(results) >= top_k:
                    break

            return results

        except Exception as e:
            console.print(f"  [dim]Semantic retrieval error: {e}, falling back to keyword[/dim]")
            return self._keyword_retrieve(query, top_k)

    def _keyword_retrieve(self, query: str, top_k: int) -> list[str]:
        """Fallback keyword-based retrieval."""
        query_words = set(query.lower().split())
        scored = []

        for i, chunk in enumerate(self.chunks):
            chunk_words = set(chunk.lower().split())
            overlap = len(query_words & chunk_words)
            if overlap > 0:
                scored.append((overlap, i))

        scored.sort(reverse=True)
        return [self.chunks[i] for _, i in scored[:top_k]]

    def _split_into_chunks(self, text: str, chunk_size: int = 400) -> list[str]:
        """Split long text into overlapping chunks."""
        words = text.split()
        chunks = []
        overlap = 50

        for i in range(0, len(words), chunk_size - overlap):
            chunk = " ".join(words[i: i + chunk_size])
            if chunk:
                chunks.append(chunk)

        return chunks

    def clear(self) -> None:
        """Clear the retrieval index."""
        self.chunks = []
        self.embeddings = None
        self.chunk_metadata = []

    def get_index_size(self) -> int:
        return len(self.chunks)