import os
from typing import Any
import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

# Directory where ChromaDB persists vectors on disk
CHROMA_DB_DIR = "chroma_db"
COLLECTION_NAME = "insurance_policy_docs"


def chunk_page_text(
    text: str,
    page_number: int,
    document_name: str,
    chunk_size: int = 400,
    chunk_overlap: int = 60,
) -> list[dict[str, Any]]:
    """
    Splits a single page's text into overlapping chunks while preserving
    exact document name and 1-based page number metadata.
    """
    cleaned = text.strip()
    if not cleaned:
        return []

    chunks: list[dict[str, Any]] = []
    start = 0
    chunk_index = 0
    text_length = len(cleaned)

    while start < text_length:
        end = min(start + chunk_size, text_length)

        # Avoid cutting a word in half if we are not at the end of the page
        if end < text_length:
            last_space = cleaned.rfind(" ", start, end)
            if last_space > start:
                end = last_space

        chunk_text = cleaned[start:end].strip()
        if chunk_text:
            chunks.append(
                {
                    "id": f"{document_name}__p{page_number}__c{chunk_index}",
                    "text": chunk_text,
                    "metadata": {
                        "document_name": document_name,
                        "page_number": page_number,
                        "chunk_index": chunk_index,
                    },
                }
            )
            chunk_index += 1

        if end >= text_length:
            break

        # Step forward with overlap so boundary context is preserved
        start = max(end - chunk_overlap, start + 1)

    return chunks


class InsuranceRAGService:
    """
    Manages document indexing and semantic evidence retrieval using
    ChromaDB and a local SentenceTransformer embedding model.
    """

    def __init__(self, persist_directory: str = CHROMA_DB_DIR):
        os.makedirs(persist_directory, exist_ok=True)
        self.client = chromadb.PersistentClient(path=persist_directory)
        self.embedding_fn = SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2",
            device="cpu",
        )
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

    def index_extracted_document(self, extraction_result: dict[str, Any]) -> dict[str, Any]:
        """
        Chunks every page of an extracted PDF and stores embeddings + metadata in ChromaDB.
        Uses upsert() so re-uploading the same PDF updates chunks cleanly without duplicates.
        """
        document_name = extraction_result["file_name"]
        pages = extraction_result.get("pages", [])

        all_chunks: list[dict[str, Any]] = []
        for page in pages:
            page_chunks = chunk_page_text(
                text=page["text"],
                page_number=page["page_number"],
                document_name=document_name,
            )
            all_chunks.extend(page_chunks)

        if not all_chunks:
            return {"document_name": document_name, "chunks_indexed": 0}

        self.collection.upsert(
            ids=[c["id"] for c in all_chunks],
            documents=[c["text"] for c in all_chunks],
            metadatas=[c["metadata"] for c in all_chunks],
        )

        return {
            "document_name": document_name,
            "chunks_indexed": len(all_chunks),
            "total_collection_chunks": self.collection.count(),
        }

    def retrieve_evidence(
        self,
        query: str,
        top_k: int = 3,
        document_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Performs semantic similarity search to retrieve supporting passages
        with document name, page number, and similarity score.
        """
        total_docs = self.collection.count()
        if total_docs == 0:
            return []

        where_filter = {"document_name": document_filter} if document_filter else None

        results = self.collection.query(
            query_texts=[query],
            n_results=min(top_k, total_docs),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        evidence_list: list[dict[str, Any]] = []
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for text, meta, distance in zip(documents, metadatas, distances):
            # Convert cosine distance (0 = identical) into a 0..1 similarity score
            similarity_score = round(max(0.0, 1.0 - float(distance)), 4)
            evidence_list.append(
                {
                    "document_name": meta.get("document_name"),
                    "page_number": meta.get("page_number"),
                    "chunk_index": meta.get("chunk_index"),
                    "similarity_score": similarity_score,
                    "text": text,
                }
            )

        return evidence_list