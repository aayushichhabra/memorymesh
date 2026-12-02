# MemoryMesh: Conflict-Aware Long-Term AI Memory

> **SpectoV National Hackathon 2026 (SNH-AI-03)** — A memory system that doesn't just store facts, but *understands* them.

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green.svg)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## The Problem

Conventional agent memory treats storage as a simple pipeline: **Store → Retrieve → Generate**. But in the real world, information:

- **Becomes outdated** — "Server A uses Python 3.10" → later "Server A migrated to Python 3.12"
- **Contradicts itself** — "Refund policy: 30 days" vs "Refund policy: 60 days for premium"
- **Depends on context** — "User lives in NYC" → "User moved to SF" → "User travels to London"
- **Varies in reliability** — Some sources are more trustworthy than others

Naive RAG systems return *all* matching vectors, leaving the LLM to sort out contradictions. MemoryMesh solves this at the **memory layer**.

---

## The Solution

MemoryMesh is a **conflict-aware, temporally-grounded memory engine** that decides whether new information should **replace, modify, coexist with, or reject** existing memory.

### Core Capabilities

| Capability | Description |
|------------|-------------|
| **Temporal Validity** | Every fact has `valid_from` / `valid_until` / `superseded_by` — query memory *as of any point in time* |
| **Contradiction Engine** | Detects semantic conflicts (not just string matching) — "migrated to" supersedes "uses", "travels to" ≠ "lives in" |
| **Provenance Tracking** | Full audit trail: source → extraction → fact → updates → current state |
| **Confidence Scoring** | Source reliability + extractor confidence + time decay |
| **Context-Aware Retrieval** | Filter by time, source, confidence, subject |
| **Naive RAG Baseline** | Built-in comparison to show *why* MemoryMesh wins |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        MemoryMesh API                            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │   Ingestion  │  │    Query     │  │     Graph/History    │  │
│  │   Pipeline   │  │   Engine     │  │      Endpoints       │  │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬───────────┘  │
│         │                 │                      │              │
│         ▼                 ▼                      ▼              │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                  Conflict Resolver                        │  │
│  │  ┌─────────┐ ┌──────────┐ ┌──────────┐ ┌─────────────┐  │  │
│  │  │ Similar │ │Supersede │ │Contra-   │ │  Resolution │  │  │
│  │  │ Match   │ │ Detect   │ │diction   │ │  Strategies │  │  │
│  │  └─────────┘ └──────────┘ └──────────┘ └─────────────┘  │  │
│  └──────────────────────────┬────────────────────────────────┘  │
│                             │                                    │
│         ┌───────────────────┼───────────────────┐               │
│         ▼                   ▼                   ▼               │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐        │
│  │ NetworkX    │    │  ChromaDB   │    │   SQLite    │        │
│  │ Graph Store │    │  Vectors    │    │  Metadata   │        │
│  └─────────────┘    └─────────────┘    └─────────────┘        │
└─────────────────────────────────────────────────────────────────┘
```

### Resolution Strategies

| Strategy | When Applied | Example |
|----------|--------------|---------|
| **REPLACE** | New fact supersedes old (higher confidence, explicit migration) | "migrated to 3.12" replaces "uses 3.10" |
| **MODIFY** | Same fact, higher confidence | Updated confidence score |
| **COEXIST** | Non-contradictory, different aspects | "30 days" + "60 days for premium" |
| **REJECT** | Contradicts higher-confidence existing fact | Low-confidence claim vs established fact |

---

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- (Optional) OpenAI API key for LLM-based extraction

### Backend
```bash
cd memorymesh
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Set your OpenAI key (optional - uses mock extractor without it)
echo "OPENAI_API_KEY=your_key" > .env

python3 -m uvicorn main:app --host 0.0.0.0 --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 — you'll see the split-screen demo.

---

## Demo Walkthrough

### 1. Run the Full Demo
```bash
cd memorymesh
python3 demo.py
```

This ingests 7 facts demonstrating all resolution strategies:
1. **Server A uses Python 3.10** → `REPLACE` (first fact)
2. **Server A migrated to Python 3.12** → `REPLACE` (supersedes #1)
3. **Refund policy: 30 days** → `REPLACE`
4. **Refund policy: 60 days for premium** → `COEXIST` (different context)
5. **User lives in NYC** → `REPLACE`
6. **User moved to San Francisco** → `COEXIST` (contradicts #5)
7. **User travels to London** → `REPLACE` (different predicate)

### 2. Visual Demo (Frontend)
- **Left Panel**: Ingestion feed with real-time action badges
- **Right Panel**: Interactive Cytoscape.js graph — nodes colored by validity
  - 🟢 Currently Valid
  - 🟡 Historically Valid / Superseded
  - 🔴 Contradicted
  - ⚫ Rejected
- **Bottom Panels**: Side-by-side MemoryMesh vs Naive RAG query results

### 3. Query Examples
```bash
# What does MemoryMesh know about Server A's Python version?
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What python version does Server A use?"}'

# Returns: "Server A migrated to Python 3.12" (currently_valid)
# Naive RAG returns BOTH 3.10 and 3.12 — can't tell which is current!
```

---

## API Reference

### Ingest Fact
```http
POST /ingest
Content-Type: application/json

{
  "text": "Server A migrated to Python 3.12",
  "source_name": "Migration Log",
  "source_type": "user_input",
  "context": {"environment": "production"}
}
```

Response:
```json
{
  "node_id": "uuid",
  "action": "replace",
  "message": "Fact 'Server A migrated to Python 3.12' replaced",
  "affected_nodes": ["old-node-uuid"]
}
```

### Query Memory
```http
POST /query
Content-Type: application/json

{
  "query": "What python version does Server A use?",
  "at_time": "2024-01-01T00:00:00Z",  // Optional: query as of specific time
  "context": {},
  "limit": 10,
  "min_confidence": 0.5
}
```

### Get Graph (Cytoscape.js format)
```http
GET /graph/cytoscape?subject=Server%20A
```

### Get Node History
```http
GET /history/{node_id}
```

### Get Provenance
```http
GET /provenance/{node_id}
```

### Stats
```http
GET /stats
```

---

## Project Structure

```
memorymesh/
├── main.py           # FastAPI app + routes
├── models.py         # Pydantic models (Node, Edge, Provenance, etc.)
├── graph.py          # NetworkX wrapper + Cytoscape export
├── embeddings.py     # ChromaDB vector store
├── extractor.py      # LLM fact extraction (OpenAI + mock fallback)
├── resolver.py       # Conflict resolution engine
├── storage.py        # SQLite persistence
├── demo.py           # Demo script
├── requirements.txt
└── BUILD_PLAN.md     # 5-day hackathon plan

frontend/
├── src/
│   ├── App.tsx       # Main React app (split-screen demo)
│   ├── index.css     # Tailwind v4 styles
│   └── main.tsx      # Entry point
├── package.json
├── vite.config.ts
└── tailwind.config.js
```

---

## Key Design Decisions

### 1. Why NetworkX + ChromaDB + SQLite?
- **NetworkX**: Native graph operations (traversal, history chains, supersession paths)
- **ChromaDB**: Fast vector similarity for semantic search
- **SQLite**: ACID persistence for metadata, provenance, temporal fields

### 2. Mock Extractor by Default
No API key? No problem. The mock extractor handles the demo scenarios deterministically. Swap in OpenAI/Anthropic for production.

### 3. Supersession ≠ Contradiction
"Migrated to" **supersedes** "uses" — it's a temporal replacement, not a conflict. "Travels to" **coexists** with "lives in" — different predicates.

### 4. Time-Travel Queries
Pass `at_time` to query the memory state at any historical point. Perfect for audits.

---

## Hackathon Context

**Built for**: SpectoV National Hackathon 2026 — SNH-AI-03  
**Track**: AI Track — "MemoryMesh: Conflict-Aware Long-Term AI Memory"  
**Timeline**: 5-day solo sprint (Dec 1–6, 2026)

### Judging Criteria Alignment

| Criterion (Weight) | How MemoryMesh Scores |
|--------------------|----------------------|
| Technical Implementation (25%) | Graph + vector + SQL, conflict resolution, temporal queries |
| Innovation & Originality (20%) | First memory system with explicit contradiction handling |
| Problem Solving & Impact (20%) | Solves real agent memory rot — not just another RAG |
| User Experience (15%) | Live split-screen demo, visual graph, naive RAG comparison |
| Scalability & Feasibility (10%) | Solo-built in 3 days, stateless API, horizontal scaling ready |
| Presentation & Demo (10%) | One-command demo, visual output, clear narrative |

---

## Future Work

- [ ] LLM-based contradiction detection (beyond rule-based)
- [ ] Confidence decay over time
- [ ] Multi-hop reasoning over memory graph
- [ ] Webhook notifications on fact changes
- [ ] Vector quantization for 10M+ facts
- [ ] Distributed deployment (Redis + PostgreSQL)

---

## License

MIT License — feel free to use, modify, and distribute.

---

## Acknowledgments

- **SpectoV** for the hackathon platform
- **NetworkX**, **ChromaDB**, **FastAPI**, **React**, **Cytoscape.js** — excellent open-source foundations
- The SNH-AI-03 problem statement authors for a genuinely novel challenge

---

**Built by AAYUSHI for SNH '26**