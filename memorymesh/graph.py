import networkx as nx
from typing import List, Dict, Any, Optional, Set
from datetime import datetime
import json

from models import MemoryNode, MemoryEdge, ValidityStatus, ResolutionStrategy


class MemoryGraph:
    def __init__(self):
        self.graph = nx.MultiDiGraph()
        self.node_index: Dict[str, MemoryNode] = {}
        self.subject_index: Dict[str, Set[str]] = {}  # subject -> node_ids

    def add_node(self, node: MemoryNode) -> None:
        self.graph.add_node(node.id, data=node.model_dump())
        self.node_index[node.id] = node
        
        if node.subject not in self.subject_index:
            self.subject_index[node.subject] = set()
        self.subject_index[node.subject].add(node.id)

    def get_node(self, node_id: str) -> Optional[MemoryNode]:
        return self.node_index.get(node_id)

    def update_node(self, node: MemoryNode) -> None:
        self.graph.nodes[node.id]['data'] = node.model_dump()
        self.node_index[node.id] = node
        node.updated_at = datetime.utcnow()

    def add_edge(self, edge: MemoryEdge) -> None:
        self.graph.add_edge(edge.source_id, edge.target_id, key=edge.id, data=edge.model_dump())

    def get_edges(self, node_id: str, relation: Optional[str] = None) -> List[MemoryEdge]:
        edges = []
        for _, target, key, data in self.graph.edges(node_id, data=True, keys=True):
            edge_data = data.get('data')
            if edge_data:
                edge = MemoryEdge(**edge_data)
                if relation is None or edge.relation == relation:
                    edges.append(edge)
        for source, _, key, data in self.graph.in_edges(node_id, data=True, keys=True):
            edge_data = data.get('data')
            if edge_data:
                edge = MemoryEdge(**edge_data)
                if relation is None or edge.relation == relation:
                    edges.append(edge)
        return edges

    def get_contradictions(self, node_id: str) -> List[MemoryEdge]:
        return self.get_edges(node_id, "contradicts")

    def get_superseded_by(self, node_id: str) -> List[MemoryEdge]:
        return self.get_edges(node_id, "supersedes")

    def get_supports(self, node_id: str) -> List[MemoryEdge]:
        return self.get_edges(node_id, "supports")

    def get_related_nodes(self, subject: str) -> List[MemoryNode]:
        node_ids = self.subject_index.get(subject, set())
        return [self.node_index[nid] for nid in node_ids if nid in self.node_index]

    def get_all_nodes(self) -> List[MemoryNode]:
        return list(self.node_index.values())

    def get_currently_valid_nodes(self, subject: Optional[str] = None) -> List[MemoryNode]:
        nodes = self.get_all_nodes() if subject is None else self.get_related_nodes(subject)
        return [n for n in nodes if n.temporal.status == ValidityStatus.CURRENTLY_VALID]

    def get_history(self, node_id: str) -> List[MemoryNode]:
        node = self.get_node(node_id)
        if not node:
            return []
        
        history = [node]
        current = node
        while current.temporal.superseded_by:
            superseded = self.get_node(current.temporal.superseded_by)
            if superseded:
                history.append(superseded)
                current = superseded
            else:
                break
        return history

    def to_cytoscape(self) -> Dict[str, Any]:
        elements = []
        
        for node_id, node in self.node_index.items():
            color_map = {
                ValidityStatus.CURRENTLY_VALID: "#10B981",
                ValidityStatus.HISTORICALLY_VALID: "#F59E0B",
                ValidityStatus.SUPERSEDED: "#6B7280",
                ValidityStatus.CONTRADICTED: "#EF4444",
                ValidityStatus.REJECTED: "#9CA3AF",
            }
            elements.append({
                "data": {
                    "id": node_id,
                    "label": node.fact[:50] + "..." if len(node.fact) > 50 else node.fact,
                    "fact": node.fact,
                    "subject": node.subject,
                    "confidence": node.confidence,
                    "status": node.temporal.status.value,
                    "color": color_map.get(node.temporal.status, "#6B7280"),
                }
            })
        
        for source, target, key, data in self.graph.edges(data=True, keys=True):
            edge_data = data.get('data')
            if edge_data:
                edge = MemoryEdge(**edge_data)
                color_map = {
                    "contradicts": "#EF4444",
                    "supersedes": "#F59E0B",
                    "supports": "#10B981",
                    "depends_on": "#3B82F6",
                    "related_to": "#8B5CF6",
                }
                elements.append({
                    "data": {
                        "id": edge.id,
                        "source": edge.source_id,
                        "target": edge.target_id,
                        "relation": edge.relation,
                        "strength": edge.strength,
                        "color": color_map.get(edge.relation, "#6B7280"),
                    }
                })
        
        return {"elements": elements}