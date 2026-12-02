from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum
import uuid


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


class Provenance(BaseModel):
    source_id: str
    source_type: SourceType
    source_name: str
    extracted_at: datetime = Field(default_factory=datetime.utcnow)
    extractor_confidence: float = Field(ge=0.0, le=1.0)
    raw_text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TemporalValidity(BaseModel):
    valid_from: datetime = Field(default_factory=datetime.utcnow)
    valid_until: Optional[datetime] = None
    superseded_by: Optional[str] = None  # node_id that supersedes this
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


class QueryResponse(BaseModel):
    results: List[QueryResult]
    naive_rag_results: List[QueryResult] = Field(default_factory=list)


class GraphResponse(BaseModel):
    nodes: List[MemoryNode]
    edges: List[MemoryEdge]