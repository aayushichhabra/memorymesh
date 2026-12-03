import chromadb
from chromadb.config import Settings
from typing import List, Dict, Any, Optional
import uuid
from datetime import datetime

from models import MemoryNode


class EmbeddingStore:
    def __init__(self, persist_directory: str = "./chroma_db"):
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(anonymized_telemetry=False)
        )
        self.collection = self.client.get_or_create_collection(
            name="memory_facts",
            metadata={"hnsw:space": "cosine"}
        )

    def add_node(self, node: MemoryNode) -> None:
        embedding_text = f"{node.subject} {node.predicate} {node.object}. {node.fact}"
        
        self.collection.add(
            ids=[node.id],
            documents=[embedding_text],
            metadatas=[{
                "subject": node.subject,
                "predicate": node.predicate,
                "object": node.object,
                "fact": node.fact,
                "confidence": node.confidence,
                "status": node.temporal.status.value,
                "valid_from": node.temporal.valid_from.isoformat(),
                "valid_until": node.temporal.valid_until.isoformat() if node.temporal.valid_until else "",
                "source_name": node.provenance.source_name,
                "source_type": node.provenance.source_type.value,
                "created_at": node.created_at.isoformat(),
            }],
        )

    def update_node(self, node: MemoryNode) -> None:
        self.add_node(node)

    def delete_node(self, node_id: str) -> None:
        try:
            self.collection.delete(ids=[node_id])
        except Exception:
            pass

    def search(
        self,
        query: str,
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
        min_confidence: float = 0.0
    ) -> List[Dict[str, Any]]:
        conditions = []
        if where:
            for key, val in where.items():
                conditions.append({key: val})
        if min_confidence > 0:
            conditions.append({"confidence": {"$gte": min_confidence}})
        
        where_clause = None
        if len(conditions) == 1:
            where_clause = conditions[0]
        elif len(conditions) > 1:
            where_clause = {"$and": conditions}
        
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_clause,
            include=["documents", "metadatas", "distances"]
        )
        
        formatted = []
        if results["ids"] and results["ids"][0]:
            for i, node_id in enumerate(results["ids"][0]):
                formatted.append({
                    "id": node_id,
                    "document": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "distance": results["distances"][0][i],
                    "similarity": 1 - results["distances"][0][i],
                })
        return formatted

    def search_by_subject(self, subject: str, n_results: int = 20) -> List[Dict[str, Any]]:
        return self.search(query=subject, n_results=n_results, where={"subject": subject})

    def get_all(self) -> List[Dict[str, Any]]:
        results = self.collection.get(include=["documents", "metadatas"])
        formatted = []
        if results["ids"]:
            for i, node_id in enumerate(results["ids"]):
                formatted.append({
                    "id": node_id,
                    "document": results["documents"][i],
                    "metadata": results["metadatas"][i],
                })
        return formatted