from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime, timedelta
from enum import Enum
import uuid
import math


class ResolutionStrategy(str, Enum):
    REPLACE = "replace"
    MODIFY = "modify"
    COEXIST = "coexist"
    REJECT = "reject"


class ValidityStatus(str, Enum):
    CURRENTLY_VALID = "currently_valid"
    HISTORICALLY_VALID = "historically_valid"
    SUPERSEDED = "superseded"
    CONTRADICTED = "contradicted"
    REJECTED = "rejected"


class SourceType(str, Enum):
    USER_INPUT = "user_input"
    DOCUMENT = "document"
    API = "api"
    INFERENCE = "inference"
    SYSTEM = "system"


SOURCE_RELIABILITY = {
    SourceType.SYSTEM: 1.0,
    SourceType.DOCUMENT: 0.95,
    SourceType.API: 0.9,
    SourceType.USER_INPUT: 0.85,
    SourceType.INFERENCE: 0.7,
}

CONFIDENCE_HALF_LIFE_DAYS = 30


class Provenance(BaseModel):
    source_id: str
    source_type: SourceType
    source_name: str
    extracted_at: datetime = Field(default_factory=datetime.utcnow)
    extractor_confidence: float = Field(ge=0.0, le=1.0)
    raw_text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    source_reliability: float = Field(default=0.85, ge=0.0, le=1.0)
    evidence_chain: List[str] = Field(default_factory=list)  # node_ids that support this fact


class TemporalValidity(BaseModel):
    valid_from: datetime = Field(default_factory=datetime.utcnow)
    valid_until: Optional[datetime] = None
    superseded_by: Optional[str] = None
    status: ValidityStatus = ValidityStatus.CURRENTLY_VALID


class MemoryNode(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    fact: str
    subject: str
    predicate: str
    object: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.8)
    provenance: Provenance
    temporal: TemporalValidity
    context: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    def get_decayed_confidence(self, at_time: Optional[datetime] = None) -> float:
        """Calculate confidence with time decay (exponential decay)."""
        reference_time = at_time or datetime.utcnow()
        age_days = (reference_time - self.created_at).total_seconds() / 86400
        if age_days <= 0:
            return self.confidence
        decay_factor = math.exp(-math.log(2) * age_days / CONFIDENCE_HALF_LIFE_DAYS)
        source_rel = self.provenance.source_reliability
        extractor_conf = self.provenance.extractor_confidence
        base_confidence = self.confidence * source_rel * extractor_conf
        return min(1.0, base_confidence * decay_factor)
    
    def get_effective_confidence(self, at_time: Optional[datetime] = None) -> float:
        """Get effective confidence considering status and decay."""
        if self.temporal.status in (ValidityStatus.SUPERSEDED, ValidityStatus.REJECTED):
            return 0.0
        if self.temporal.status == ValidityStatus.CONTRADICTED:
            return self.get_decayed_confidence(at_time) * 0.3
        if self.temporal.status == ValidityStatus.HISTORICALLY_VALID:
            return self.get_decayed_confidence(at_time) * 0.5
        return self.get_decayed_confidence(at_time)


class MemoryEdge(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source_id: str
    target_id: str
    relation: Literal["contradicts", "supersedes", "supports", "depends_on", "related_to"]
    strength: float = Field(ge=0.0, le=1.0, default=1.0)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class IngestionRequest(BaseModel):
    text: str
    source_name: str
    source_type: SourceType = SourceType.USER_INPUT
    context: Dict[str, Any] = Field(default_factory=dict)
    force: bool = False


class IngestionResponse(BaseModel):
    node_id: str
    action: ResolutionStrategy
    message: str
    affected_nodes: List[str] = Field(default_factory=list)


class QueryRequest(BaseModel):
    query: str
    at_time: Optional[datetime] = None
    context: Dict[str, Any] = Field(default_factory=dict)
    limit: int = 10
    min_confidence: float = 0.5


class QueryResult(BaseModel):
    node: MemoryNode
    relevance_score: float
    explanation: str
    effective_confidence: float = 0.0


class QueryResponse(BaseModel):
    results: List[QueryResult]
    naive_rag_results: List[QueryResult] = Field(default_factory=list)


class GraphResponse(BaseModel):
    nodes: List[MemoryNode]
    edges: List[MemoryEdge]