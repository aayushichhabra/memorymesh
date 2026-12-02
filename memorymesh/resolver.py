from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import json

from models import (
    MemoryNode, MemoryEdge, ResolutionStrategy, ValidityStatus,
    Provenance, TemporalValidity, SourceType
)
from graph import MemoryGraph
from embeddings import EmbeddingStore
from extractor import FactExtractor


class ConflictResolver:
    def __init__(
        self,
        graph: MemoryGraph,
        embeddings: EmbeddingStore,
        extractor: FactExtractor,
        similarity_threshold: float = 0.85,
        contradiction_threshold: float = 0.8,
    ):
        self.graph = graph
        self.embeddings = embeddings
        self.extractor = extractor
        self.similarity_threshold = similarity_threshold
        self.contradiction_threshold = contradiction_threshold

    def resolve(self, new_nodes: List[MemoryNode], force: bool = False) -> List[Tuple[MemoryNode, ResolutionStrategy, List[str]]]:
        results = []
        for node in new_nodes:
            result = self._resolve_single(node, force)
            results.append(result)
        return results

    def _resolve_single(self, new_node: MemoryNode, force: bool) -> Tuple[MemoryNode, ResolutionStrategy, List[str]]:
        existing_nodes = self.graph.get_related_nodes(new_node.subject)
        current_nodes = [n for n in existing_nodes if n.temporal.status == ValidityStatus.CURRENTLY_VALID]
        
        if not current_nodes:
            return self._add_new(node=new_node, action=ResolutionStrategy.REPLACE, affected=[])

        # Check for explicit superseding: "migrated to" replaces "uses"
        superseded = self._detect_superseding(new_node, current_nodes)
        if superseded:
            return self._handle_superseding(new_node, superseded)

        best_match, similarity = self._find_best_match(new_node, current_nodes)
        
        if similarity >= self.similarity_threshold:
            return self._handle_similar(new_node, best_match, similarity, force)
        
        contradictions = self._detect_contradictions(new_node, current_nodes)
        if contradictions:
            return self._handle_contradiction(new_node, contradictions, force)
        
        return self._add_new(node=new_node, action=ResolutionStrategy.COEXIST, affected=[])

    def _detect_superseding(self, new_node: MemoryNode, current_nodes: List[MemoryNode]) -> List[MemoryNode]:
        """Detect if new_node should supersede existing nodes (e.g., 'migrated to' supersedes 'uses')"""
        superseded = []
        if new_node.predicate.lower() == "migrated to":
            for node in current_nodes:
                if node.predicate.lower() == "uses" and node.subject == new_node.subject:
                    superseded.append(node)
        return superseded

    def _handle_superseding(self, new_node: MemoryNode, old_nodes: List[MemoryNode]) -> Tuple[MemoryNode, ResolutionStrategy, List[str]]:
        affected = []
        for old_node in old_nodes:
            self._supersede(old_node, new_node)
            affected.append(old_node.id)
        
        new_node.temporal.valid_from = datetime.utcnow()
        new_node.temporal.status = ValidityStatus.CURRENTLY_VALID
        self.graph.add_node(new_node)
        self.embeddings.add_node(new_node)
        
        return new_node, ResolutionStrategy.REPLACE, affected

    def _find_best_match(self, new_node: MemoryNode, candidates: List[MemoryNode]) -> Tuple[Optional[MemoryNode], float]:
        if not candidates:
            return None, 0.0
        
        best_node = None
        best_score = 0.0
        
        for candidate in candidates:
            score = self._semantic_similarity(new_node.fact, candidate.fact)
            if score > best_score:
                best_score = score
                best_node = candidate
        
        return best_node, best_score

    def _semantic_similarity(self, text1: str, text2: str) -> float:
        results = self.embeddings.search(text1, n_results=1)
        for r in results:
            if text2.lower() in r["document"].lower() or r["document"].lower() in text2.lower():
                return r["similarity"]
        return 0.0

    def _detect_contradictions(self, new_node: MemoryNode, current_nodes: List[MemoryNode]) -> List[MemoryNode]:
        contradictions = []
        for node in current_nodes:
            if self._are_contradictory(new_node, node):
                contradictions.append(node)
        return contradictions

    def _are_contradictory(self, node1: MemoryNode, node2: MemoryNode) -> bool:
        if node1.subject != node2.subject:
            return False
        
        obj1 = node1.object.lower()
        obj2 = node2.object.lower()
        
        if obj1 == obj2:
            return False
        
        # "migrated to" supersedes "uses" - not a contradiction, but a replacement
        if (node1.predicate.lower() == "migrated to" and node2.predicate.lower() == "uses") or \
           (node2.predicate.lower() == "migrated to" and node1.predicate.lower() == "uses"):
            return False  # Will be handled as superseding, not contradiction
        
        # "travels to" does not contradict "lives in" - they are different relations
        if (node1.predicate.lower() == "travels to" and node2.predicate.lower() == "lives in") or \
           (node2.predicate.lower() == "travels to" and node1.predicate.lower() == "lives in"):
            return False
        
        version_keywords = ["version", "v", "python", "java", "node", "release"]
        if any(kw in node1.predicate.lower() for kw in version_keywords):
            return True
        
        if "migrated" in node1.fact.lower() or "migrated" in node2.fact.lower():
            return True
        
        if "policy" in node1.subject.lower() and node1.predicate == node2.predicate:
            return True
        
        if "lives in" in node1.predicate.lower() and "lives in" in node2.predicate.lower():
            return True
        
        return False

    def _handle_similar(
        self, new_node: MemoryNode, existing: MemoryNode, similarity: float, force: bool
    ) -> Tuple[MemoryNode, ResolutionStrategy, List[str]]:
        if new_node.confidence > existing.confidence + 0.1 or force:
            return self._replace(existing, new_node)
        elif new_node.confidence > existing.confidence:
            return self._modify(existing, new_node)
        else:
            return self._reject(new_node, existing)

    def _handle_contradiction(
        self, new_node: MemoryNode, contradictions: List[MemoryNode], force: bool
    ) -> Tuple[MemoryNode, ResolutionStrategy, List[str]]:
        affected = []
        
        for old_node in contradictions:
            if new_node.confidence > old_node.confidence + 0.05 or force:
                self._supersede(old_node, new_node)
                affected.append(old_node.id)
            else:
                edge = MemoryEdge(
                    source_id=new_node.id,
                    target_id=old_node.id,
                    relation="contradicts",
                    strength=0.9
                )
                self.graph.add_edge(edge)
                old_node.temporal.status = ValidityStatus.CONTRADICTED
                self.graph.update_node(old_node)
                affected.append(old_node.id)
        
        if not affected or force:
            return self._add_new(new_node, ResolutionStrategy.REPLACE, affected)
        else:
            new_node.temporal.status = ValidityStatus.CONTRADICTED
            return self._add_new(new_node, ResolutionStrategy.COEXIST, affected)

    def _replace(self, old_node: MemoryNode, new_node: MemoryNode) -> Tuple[MemoryNode, ResolutionStrategy, List[str]]:
        old_node.temporal.status = ValidityStatus.SUPERSEDED
        old_node.temporal.valid_until = datetime.utcnow()
        old_node.temporal.superseded_by = new_node.id
        self.graph.update_node(old_node)
        self.embeddings.update_node(old_node)
        
        new_node.temporal.valid_from = datetime.utcnow()
        new_node.temporal.status = ValidityStatus.CURRENTLY_VALID
        
        edge = MemoryEdge(
            source_id=new_node.id,
            target_id=old_node.id,
            relation="supersedes",
            strength=0.95
        )
        self.graph.add_node(new_node)
        self.graph.add_edge(edge)
        self.embeddings.add_node(new_node)
        
        return new_node, ResolutionStrategy.REPLACE, [old_node.id]

    def _modify(self, old_node: MemoryNode, new_node: MemoryNode) -> Tuple[MemoryNode, ResolutionStrategy, List[str]]:
        old_node.fact = new_node.fact
        old_node.object = new_node.object
        old_node.confidence = max(old_node.confidence, new_node.confidence)
        old_node.updated_at = datetime.utcnow()
        old_node.provenance = new_node.provenance
        self.graph.update_node(old_node)
        self.embeddings.update_node(old_node)
        
        return old_node, ResolutionStrategy.MODIFY, [old_node.id]

    def _supersede(self, old_node: MemoryNode, new_node: MemoryNode) -> None:
        old_node.temporal.status = ValidityStatus.SUPERSEDED
        old_node.temporal.valid_until = datetime.utcnow()
        old_node.temporal.superseded_by = new_node.id
        self.graph.update_node(old_node)
        self.embeddings.update_node(old_node)
        
        edge = MemoryEdge(
            source_id=new_node.id,
            target_id=old_node.id,
            relation="supersedes",
            strength=0.9
        )
        self.graph.add_edge(edge)

    def _reject(self, new_node: MemoryNode, existing: MemoryNode) -> Tuple[MemoryNode, ResolutionStrategy, List[str]]:
        new_node.temporal.status = ValidityStatus.REJECTED
        edge = MemoryEdge(
            source_id=new_node.id,
            target_id=existing.id,
            relation="contradicts",
            strength=0.5
        )
        self.graph.add_node(new_node)
        self.graph.add_edge(edge)
        self.embeddings.add_node(new_node)
        return new_node, ResolutionStrategy.REJECT, [existing.id]

    def _add_new(
        self, node: MemoryNode, action: ResolutionStrategy, affected: List[str]
    ) -> Tuple[MemoryNode, ResolutionStrategy, List[str]]:
        node.temporal.status = ValidityStatus.CURRENTLY_VALID
        node.temporal.valid_from = datetime.utcnow()
        self.graph.add_node(node)
        self.embeddings.add_node(node)
        return node, action, affected