# MemoryMesh: Conflict-Aware Long-Term AI Memory - 5-Day Build Plan

## Tech Stack
- **Core**: Python 3.11+, FastAPI, NetworkX (graph), ChromaDB (vector store)
- **LLM**: OpenAI GPT-4o-mini / Anthropic Claude Haiku (structured outputs)
- **Frontend**: React + Vite + Cytoscape.js (graph viz) + Tailwind
- **Database**: SQLite (metadata) + ChromaDB (embeddings)
- **Deployment**: Docker Compose for local demo

---

## Day 1 (Dec 2) - Core Memory Engine & Graph Model
**Goal**: Ingest → Extract → Store with provenance + temporal validity

### Tasks
- [ ] Project setup: FastAPI + SQLite + ChromaDB + NetworkX
- [ ] Define data models: `MemoryNode`, `MemoryEdge`, `Provenance`, `TemporalValidity`
- [ ] Build ingestion pipeline: text → LLM extraction → structured facts
- [ ] Implement conflict detection: new fact vs existing graph
- [ ] Resolution strategies: REPLACE, MODIFY, COEXIST, REJECT
- [ ] Basic API: `POST /ingest`, `GET /memory/{id}`, `GET /graph`

### Key Files
```
memorymesh/
├── models.py          # Pydantic models
├── graph.py           # NetworkX wrapper
├── embeddings.py      # ChromaDB wrapper
├── extractor.py       # LLM fact extraction
├── resolver.py        # Conflict resolution engine
├── api.py             # FastAPI routes
└── main.py            # App entry
```

---

## Day 2 (Dec 3) - Contradiction Engine & Temporal Reasoning
**Goal**: Detect contradictions, maintain history, query with time awareness

### Tasks
- [ ] Contradiction detection: semantic similarity + logical opposition
- [ ] Temporal validity: `valid_from`, `valid_until`, `superseded_by`
- [ ] Versioned nodes: track history of each fact
- [ ] Context-aware retrieval: filter by time, source, confidence
- [ ] API: `GET /query?q=...&at=2024-01-01`, `GET /history/{node_id}`

---

## Day 3 (Dec 4) - Provenance Tracker & Confidence Scoring
**Goal**: Source tracking, confidence decay, evidence chains

### Tasks
- [ ] Provenance graph: source → extraction → fact → updates
- [ ] Confidence scoring: source reliability + extraction confidence + time decay
- [ ] Evidence chains: show why a fact is believed
- [ ] API: `GET /provenance/{node_id}`, `GET /confidence/{node_id}`

---

## Day 4 (Dec 5) - Frontend Demo & Naive RAG Baseline
**Goal**: Visual split-screen demo that judges can interact with live

### Tasks
- [ ] React + Vite + Tailwind setup
- [ ] Cytoscape.js graph visualization: nodes colored by validity
- [ ] Left panel: Chat/ingestion feed (inject contradictions)
- [ ] Right panel: Live memory graph + fact inspector
- [ ] Naive RAG baseline: simple vector search (shows wrong answers)
- [ ] Demo scenarios: server configs, company policies, user profiles

---

## Day 5 (Dec 6) - Polish, Test, Record Demo
**Goal**: Production-ready demo, edge cases handled, video recorded

### Tasks
- [ ] End-to-end integration tests
- [ ] Stress test: 1000+ facts, concurrent ingestion
- [ ] Polish UI: animations, tooltips, legend
- [ ] Record 3-min demo video
- [ ] Prepare submission: repo, README, architecture diagram
- [ ] Submit before deadline!

---

## Demo Scenarios (Prepare These)
1. **Server Migration**: "Server A uses Python 3.10" → "Server A migrated to Python 3.12"
2. **Policy Change**: "Refund policy: 30 days" → "Refund policy: 60 days for premium users"
3. **User Profile**: "User lives in NYC" → "User moved to SF" → "User travels to London"
4. **Conflicting Sources**: Source A says "X", Source B says "not X"