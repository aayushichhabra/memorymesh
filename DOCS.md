# MemoryMesh — Technical Documentation

## Table of Contents
1. [System Overview](#system-overview)
2. [Data Models](#data-models)
3. [Ingestion Pipeline](#ingestion-pipeline)
4. [Conflict Resolution](#conflict-resolution)
5. [Query Engine](#query-engine)
6. [API Reference](#api-reference)
7. [Deployment](#deployment)
8. [Testing](#testing)

---

## System Overview

MemoryMesh is a **conflict-aware long-term memory system** for AI agents. Unlike traditional RAG systems that treat memory as a flat vector store, MemoryMesh maintains a **temporal knowledge graph** where every fact has:

- **Provenance**: Who said it, when, and how confident they were
- **Validity Window**: When the fact was true (`valid_from` to `valid_until`)
- **Relationships**: How facts relate (supersedes, contradicts, supports, depends_on)
- **Status**: Currently valid, historically valid, superseded, contradicted, or rejected

### Core Components

| Component | Technology | Responsibility |
|-----------|------------|----------------|
| `MemoryGraph` | NetworkX | Graph operations, traversal, Cytoscape export |
| `EmbeddingStore` | ChromaDB | Vector similarity search |
| `FactExtractor` | OpenAI / Mock | Structured fact extraction from text |
| `ConflictResolver` | Custom logic | REPLACE/MODIFY/COEXIST/REJECT decisions |
| `SQLiteStore` | SQLite | ACID persistence for metadata |

---

## Data Models

### MemoryNode
```python
class MemoryNode(BaseModel):
    id: str                          # UUID
    fact: str                        # Natural language fact
    subject: str                     # Entity (e.g., "Server A")
    predicate: str                   # Relation (e.g., "uses", "migrated to")
    object: str                      # Value (e.g., "Python 3.12")
    confidence: float                # 0.0 - 1.0
    provenance: Provenance           # Source tracking
    temporal: TemporalValidity       # Time window + status
    context: Dict[str, Any]          # Additional metadata
    tags: List[str]                  # Categorization
    created_at: datetime
    updated_at: datetime
```

### Provenance
```python
class Provenance(BaseModel):
    source_id: str                   # Unique source identifier
    source_type: SourceType          # user_input, document, api, inference, system
    source_name: str                 # Human-readable name
    extracted_at: datetime
    extractor_confidence: float      # LLM extractor confidence
    raw_text: str                    # Original text
    metadata: Dict[str, Any]
```

### TemporalValidity
```python
class TemporalValidity(BaseModel):
    valid_from: datetime             # When fact became true
    valid_until: Optional[datetime]  # When fact stopped being true
    superseded_by: Optional[str]     # Node ID that replaced this
    status: ValidityStatus           # currently_valid, historically_valid, superseded, contradicted, rejected
```

### MemoryEdge
```python
class MemoryEdge(BaseModel):
    id: str
    source_id: str
    target_id: str
    relation: Literal["contradicts", "supersedes", "supports", "depends_on", "related_to"]
    strength: float                  # 0.0 - 1.0
    created_at: datetime
```

---

## Ingestion Pipeline

```
Text Input
    │
    ▼
┌─────────────────────────────────────┐
│ FactExtractor.extract_facts()       │
│  • LLM (OpenAI) or mock extractor   │
│  • Returns structured facts         │
└─────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────┐
│ FactExtractor.create_nodes()        │
│  • Wraps facts in MemoryNode        │
│  • Adds provenance + temporal       │
└─────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────┐
│ ConflictResolver.resolve()          │
│  • For each new node:               │
│    1. Find existing nodes by subject│
│    2. Check for supersession        │
│    3. Check for similarity          │
│    4. Check for contradictions      │
│    5. Apply resolution strategy     │
└─────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────┐
│ Persistence (background task)       │
│  • SQLite: nodes + edges            │
│  • ChromaDB: vector embeddings      │
│  • NetworkX: in-memory graph        │
└─────────────────────────────────────┘
```

### Extraction Output Format
```json
[
  {
    "subject": "Server A",
    "predicate": "uses",
    "object": "Python 3.10",
    "fact": "Server A uses Python 3.10",
    "confidence": 0.95,
    "tags": ["server", "python", "version"]
  }
]
```

---

## Conflict Resolution

The resolver implements four strategies:

### 1. REPLACE — Supersession
**Trigger**: New fact explicitly supersedes old (e.g., "migrated to" vs "uses")
```python
# "Server A migrated to Python 3.12" supersedes "Server A uses Python 3.10"
# Old node: status=superseded, valid_until=now, superseded_by=new_id
# New node: status=currently_valid, valid_from=now
# Edge: new --supersedes--> old (strength=0.9)
```

### 2. MODIFY — Confidence Update
**Trigger**: Same fact, higher confidence
```python
# Update fact text, object, confidence, provenance
# Preserve node ID and history
```

### 3. COEXIST — Non-Contradictory
**Trigger**: Different aspects, no conflict
```python
# "Refund: 30 days" + "Refund: 60 days for premium"
# Both currently_valid, edge: contradicts (strength=0.9)
# Query returns both with context
```

### 4. REJECT — Contradiction Loser
**Trigger**: Contradicts higher-confidence fact
```python
# New node: status=rejected
# Edge: new --contradicts--> existing (strength=0.5)
# Stored for audit trail but not returned in normal queries
```

### Resolution Algorithm
```python
def _resolve_single(new_node, force=False):
    current_nodes = graph.get_currently_valid(subject)
    
    if not current_nodes:
        return _add_new(new_node, REPLACE)
    
    # 1. Check supersession (explicit temporal replacement)
    superseded = _detect_superseding(new_node, current_nodes)
    if superseded:
        return _handle_superseding(new_node, superseded)
    
    # 2. Check similarity (same fact, different wording)
    best_match, similarity = _find_best_match(new_node, current_nodes)
    if similarity >= threshold:
        return _handle_similar(new_node, best_match, force)
    
    # 3. Check contradictions
    contradictions = _detect_contradictions(new_node, current_nodes)
    if contradictions:
        return _handle_contradiction(new_node, contradictions, force)
    
    # 4. No conflict → coexist
    return _add_new(new_node, COEXIST)
```

### Contradiction Detection Rules
```python
def _are_contradictory(node1, node2):
    if node1.subject != node2.subject:
        return False
    if node1.object == node2.object:
        return False
    
    # "migrated to" supersedes "uses" — NOT a contradiction
    if (node1.predicate == "migrated to" and node2.predicate == "uses") or \
       (node2.predicate == "migrated to" and node1.predicate == "uses"):
        return False
    
    # "travels to" ≠ "lives in" — different predicates
    if (node1.predicate == "travels to" and node2.predicate == "lives in") or \
       (node2.predicate == "travels to" and node1.predicate == "lives in"):
        return False
    
    # Version changes = contradiction
    if version_keyword in node1.predicate:
        return True
    
    # Same predicate, different object = contradiction
    if "policy" in node1.subject and node1.predicate == node2.predicate:
        return True
    
    # Location changes = contradiction
    if "lives in" in node1.predicate and "lives in" in node2.predicate:
        return True
    
    return False
```

---

## Query Engine

### Query Flow
```
Query String
    │
    ▼
┌─────────────────────────────────────┐
│ ChromaDB Vector Search              │
│  • Semantic similarity              │
│  • Filters: confidence, time, etc.  │
└─────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────┐
│ Graph Lookup                        │
│  • Hydrate full MemoryNode objects  │
│  • Check temporal status            │
└─────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────┐
│ Naive RAG Baseline (parallel)       │
│  • Same vector search               │
│  • No temporal/conflict filtering   │
└─────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────┐
│ Response                            │
│  • MemoryMesh results (filtered)    │
│  • Naive RAG results (unfiltered)   │
│  • Relevance scores + explanations  │
└─────────────────────────────────────┘
```

### Time-Travel Queries
Pass `at_time` to query historical state:
```json
{
  "query": "What python version does Server A use?",
  "at_time": "2024-06-01T00:00:00Z"
}
```
Returns facts where `valid_from <= at_time < valid_until` (or `valid_until` is null).

---

## API Reference

### POST /ingest
Ingest new information.

**Request:**
```json
{
  "text": "string",
  "source_name": "string",
  "source_type": "user_input|document|api|inference|system",
  "context": {},
  "force": false
}
```

**Response:**
```json
{
  "node_id": "uuid",
  "action": "replace|modify|coexist|reject",
  "message": "string",
  "affected_nodes": ["uuid"]
}
```

### POST /query
Query memory with conflict-aware retrieval.

**Request:**
```json
{
  "query": "string",
  "at_time": "ISO8601 datetime (optional)",
  "context": {},
  "limit": 10,
  "min_confidence": 0.5
}
```

**Response:**
```json
{
  "results": [
    {
      "node": MemoryNode,
      "relevance_score": 0.85,
      "explanation": "Semantic similarity: 0.85"
    }
  ],
  "naive_rag_results": [
    {
      "node": MemoryNode,
      "relevance_score": 0.85,
      "explanation": "Naive vector search: 0.85"
    }
  ]
}
```

### GET /graph/cytoscape
Get graph in Cytoscape.js format for visualization.

**Query Params:** `subject` (optional)

**Response:**
```json
{
  "elements": [
    {"data": {"id": "uuid", "label": "...", "color": "#10B981", ...}},
    {"data": {"id": "edge-uuid", "source": "...", "target": "...", "relation": "supersedes", "color": "#F59E0B"}}
  ]
}
```

### GET /memory/{node_id}
Get single node by ID.

### GET /history/{node_id}
Get temporal history chain (node → superseded_by → superseded_by...).

### GET /provenance/{node_id}
Get full provenance + edges for a node.

### GET /stats
```json
{
  "total_nodes": 42,
  "currently_valid": 30,
  "superseded": 8,
  "contradicted": 4,
  "subjects": 12,
  "edges": 35
}
```

---

## Deployment

### Docker (Recommended)
```dockerfile
# Backend
FROM python:3.11-slim
WORKDIR /app
COPY memorymesh/requirements.txt .
RUN pip install -r requirements.txt
COPY memorymesh/ .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

# Frontend
FROM node:18-alpine
WORKDIR /app
COPY frontend/package*.json .
RUN npm ci
COPY frontend/ .
RUN npm run build
CMD ["npx", "serve", "-s", "dist", "-l", "5173"]
```

### Environment Variables
| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | OpenAI API key for extraction | None (uses mock) |
| `CHROMA_DIR` | ChromaDB persistence directory | `./chroma_db` |
| `SQLITE_PATH` | SQLite database path | `./memorymesh.db` |
| `LOG_LEVEL` | Logging level | `INFO` |

### Scaling Considerations
- **Stateless API**: Run multiple replicas behind load balancer
- **ChromaDB**: Use ChromaDB server mode for shared vector store
- **SQLite**: Replace with PostgreSQL for production
- **Graph**: Consider Neo4j for large-scale graph operations

---

## Testing

### Run Demo Script
```bash
cd memorymesh
python3 demo.py
```

### Manual API Testing
```bash
# Start server
uvicorn main:app --port 8000

# Test ingestion
curl -X POST localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -d '{"text": "Test fact", "source_name": "Test", "source_type": "user_input"}'

# Test query
curl -X POST localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "test fact"}'

# Test graph
curl localhost:8000/graph/cytoscape
```

### Unit Tests (to be added)
```bash
# pytest tests/
```

---

## Contributing

1. Fork the repository
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Commit changes: `git commit -m 'Add amazing feature'`
4. Push to branch: `git push origin feature/amazing-feature`
5. Open Pull Request

---

## License

MIT License — see [LICENSE](LICENSE) for details.