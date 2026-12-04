from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
from datetime import datetime
from contextlib import asynccontextmanager

from models import (
    IngestionRequest, IngestionResponse,
    QueryRequest, QueryResponse, QueryResult,
    GraphResponse, MemoryNode, MemoryEdge,
    ValidityStatus
)
from graph import MemoryGraph
from embeddings import EmbeddingStore
from extractor import FactExtractor
from resolver import ConflictResolver
from storage import SQLiteStore


import os
from pathlib import Path

graph: MemoryGraph = None
embeddings: EmbeddingStore = None
extractor: FactExtractor = None
resolver: ConflictResolver = None
sqlite: SQLiteStore = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global graph, embeddings, extractor, resolver, sqlite
    graph = MemoryGraph()
    embeddings = EmbeddingStore()
    extractor = FactExtractor()
    sqlite = SQLiteStore()
    resolver = ConflictResolver(graph, embeddings, extractor)
    
    # Load from SQLite
    for node in sqlite.get_all_nodes():
        graph.add_node(node)
    for edge in sqlite.get_all_edges():
        graph.add_edge(edge)
    
    yield


app = FastAPI(title="MemoryMesh API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/ingest", response_model=IngestionResponse)
async def ingest(request: IngestionRequest):
    facts = extractor.extract_facts(
        request.text, request.source_name, request.source_type, request.context
    )
    new_nodes = extractor.create_nodes(facts, request.source_name, request.source_type, request.context)
    
    results = resolver.resolve(new_nodes, force=request.force)
    
    primary_node, action, affected = results[0]
    
    # Persist synchronously
    for node, action, affected in results:
        sqlite.save_node(node)
        for edge in graph.get_edges(node.id):
            sqlite.save_edge(edge)
        for aid in affected:
            affected_node = graph.get_node(aid)
            if affected_node:
                sqlite.save_node(affected_node)
    
    return IngestionResponse(
        node_id=primary_node.id,
        action=action,
        message=f"Fact '{primary_node.fact}' {action.value}d",
        affected_nodes=affected
    )


@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    where = {}
    
    results = embeddings.search(
        request.query,
        n_results=request.limit * 3,
        where=where if where else None,
        min_confidence=request.min_confidence
    )
    
    query_results = []
    for r in results:
        node = graph.get_node(r["id"])
        if node:
            # Time-travel filter: valid_from <= at_time AND (valid_until is None OR valid_until > at_time)
            if request.at_time:
                valid_from = node.temporal.valid_from
                valid_until = node.temporal.valid_until
                if valid_from > request.at_time:
                    continue
                if valid_until is not None and valid_until <= request.at_time:
                    continue
            query_results.append(QueryResult(
                node=node,
                relevance_score=r["similarity"],
                explanation=f"Semantic similarity: {r['similarity']:.2f}",
                effective_confidence=node.get_effective_confidence(request.at_time)
            ))
    
    query_results = query_results[:request.limit]
    
    naive_results = embeddings.search(request.query, n_results=request.limit * 3)
    naive_query_results = []
    for r in naive_results:
        node = graph.get_node(r["id"])
        if node:
            naive_query_results.append(QueryResult(
                node=node,
                relevance_score=r["similarity"],
                explanation=f"Naive vector search: {r['similarity']:.2f}",
                effective_confidence=node.get_effective_confidence(request.at_time)
            ))
    
    return QueryResponse(
        results=query_results,
        naive_rag_results=naive_query_results
    )


@app.get("/memory/{node_id}", response_model=MemoryNode)
async def get_memory(node_id: str):
    node = graph.get_node(node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    return node


@app.get("/history/{node_id}", response_model=List[MemoryNode])
async def get_history(node_id: str):
    return graph.get_history(node_id)


@app.get("/graph", response_model=GraphResponse)
async def get_graph(subject: Optional[str] = None):
    if subject:
        nodes = graph.get_related_nodes(subject)
    else:
        nodes = graph.get_all_nodes()
    edges = graph.get_all_edges()
    return GraphResponse(nodes=nodes, edges=edges)


@app.get("/graph/cytoscape")
async def get_cytoscape(subject: Optional[str] = None):
    if subject:
        subgraph = MemoryGraph()
        nodes = graph.get_related_nodes(subject)
        for n in nodes:
            subgraph.add_node(n)
        for n in nodes:
            for e in graph.get_edges(n.id):
                subgraph.add_edge(e)
        return subgraph.to_cytoscape()
    return graph.to_cytoscape()


@app.get("/provenance/{node_id}")
async def get_provenance(node_id: str):
    node = graph.get_node(node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    return {
        "node": node,
        "provenance": node.provenance,
        "history": graph.get_history(node_id),
        "edges": [e.model_dump() for e in graph.get_edges(node_id)]
    }


@app.get("/evidence/{node_id}")
async def get_evidence_chain(node_id: str):
    """Get the evidence chain for a node - supporting facts and sources."""
    node = graph.get_node(node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    
    evidence_chain = []
    for evidence_id in node.provenance.evidence_chain:
        evidence_node = graph.get_node(evidence_id)
        if evidence_node:
            evidence_chain.append({
                "id": evidence_node.id,
                "fact": evidence_node.fact,
                "subject": evidence_node.subject,
                "confidence": evidence_node.confidence,
                "status": evidence_node.temporal.status,
                "source": evidence_node.provenance.source_name,
                "extracted_at": evidence_node.provenance.extracted_at,
            })
    
    # Also get supporting edges
    supporting = []
    for edge in graph.get_edges(node_id):
        if edge.relation == "supports":
            supporting_node = graph.get_node(edge.source_id)
            if supporting_node:
                supporting.append({
                    "id": supporting_node.id,
                    "fact": supporting_node.fact,
                    "confidence": supporting_node.confidence,
                    "strength": edge.strength,
                })
    
    return {
        "node_id": node_id,
        "fact": node.fact,
        "effective_confidence": node.get_effective_confidence(),
        "source_reliability": node.provenance.source_reliability,
        "extractor_confidence": node.provenance.extractor_confidence,
        "evidence_chain": evidence_chain,
        "supporting_facts": supporting,
        "age_days": (datetime.utcnow() - node.created_at).total_seconds() / 86400,
        "half_life_days": 30,
    }


@app.get("/stats")
async def get_stats():
    all_nodes = graph.get_all_nodes()
    current = [n for n in all_nodes if n.temporal.status == ValidityStatus.CURRENTLY_VALID]
    superseded = [n for n in all_nodes if n.temporal.status == ValidityStatus.SUPERSEDED]
    contradicted = [n for n in all_nodes if n.temporal.status == ValidityStatus.CONTRADICTED]
    
    return {
        "total_nodes": len(all_nodes),
        "currently_valid": len(current),
        "superseded": len(superseded),
        "contradicted": len(contradicted),
        "subjects": len(graph.subject_index),
        "edges": graph.graph.number_of_edges()
    }


@app.delete("/memory")
async def delete_all_memory():
    global graph, embeddings, sqlite, resolver
    
    # Clear in-memory graph
    graph = MemoryGraph()
    
    # Clear ChromaDB - delete the directory
    chroma_path = Path("./chroma_db")
    if chroma_path.exists():
        import shutil
        shutil.rmtree(chroma_path)
    embeddings = EmbeddingStore()
    
    # Clear SQLite - delete the file
    sqlite_path = Path("./memorymesh.db")
    if sqlite_path.exists():
        sqlite_path.unlink()
    sqlite = SQLiteStore()
    
    # Re-initialize resolver with new instances
    resolver = ConflictResolver(graph, embeddings, extractor)
    
    return {"message": "All memory cleared", "deleted": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)