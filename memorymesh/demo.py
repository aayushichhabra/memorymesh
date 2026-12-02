#!/usr/bin/env python3
"""
MemoryMesh Demo Script - Runs the full demo scenario
"""
import requests
import time
import json

API_BASE = "http://localhost:8000"

DEMO_SCENARIOS = [
    {"text": "Server A uses Python 3.10", "source": "Config Doc v1"},
    {"text": "Server A migrated to Python 3.12", "source": "Migration Log"},
    {"text": "Refund policy allows 30 days", "source": "Policy Doc v1"},
    {"text": "Refund policy allows 60 days for premium users", "source": "Policy Update v2"},
    {"text": "User lives in NYC", "source": "Profile Import"},
    {"text": "User moved to San Francisco", "source": "Address Update"},
    {"text": "User travels to London", "source": "Travel Booking"},
]

def ingest_fact(text: str, source: str):
    response = requests.post(f"{API_BASE}/ingest", json={
        "text": text,
        "source_name": source,
        "source_type": "user_input"
    })
    return response.json()

def query_memory(query: str):
    response = requests.post(f"{API_BASE}/query", json={"query": query, "limit": 5})
    return response.json()

def get_stats():
    response = requests.get(f"{API_BASE}/stats")
    return response.json()

def get_graph():
    response = requests.get(f"{API_BASE}/graph/cytoscape")
    return response.json()

def main():
    print("=" * 60)
    print("MemoryMesh Demo - Conflict-Aware Long-Term AI Memory")
    print("=" * 60)
    
    # Clear database first
    print("\n📋 Running demo scenarios...")
    
    for i, scenario in enumerate(DEMO_SCENARIOS):
        print(f"\n{i+1}. Ingesting: '{scenario['text']}' (Source: {scenario['source']})")
        result = ingest_fact(scenario['text'], scenario['source'])
        print(f"   Action: {result['action'].upper()} - {result['message']}")
        if result['affected_nodes']:
            print(f"   Affected: {len(result['affected_nodes'])} node(s)")
        time.sleep(0.5)
    
    print("\n" + "=" * 60)
    print("📊 Final Stats:")
    stats = get_stats()
    for key, value in stats.items():
        print(f"   {key}: {value}")
    
    print("\n" + "=" * 60)
    print("🔍 Query Tests:")
    
    queries = [
        "What python version does Server A use?",
        "What is the refund policy?",
        "Where does the user live?",
    ]
    
    for query in queries:
        print(f"\nQuery: '{query}'")
        result = query_memory(query)
        print("  MemoryMesh Results:")
        for r in result['results'][:3]:
            status = r['node']['temporal']['status']
            fact = r['node']['fact']
            print(f"    [{status}] {fact}")
        print("  Naive RAG Results:")
        for r in result['naive_rag_results'][:3]:
            status = r['node']['temporal']['status']
            fact = r['node']['fact']
            print(f"    [{status}] {fact}")
    
    print("\n" + "=" * 60)
    print("✅ Demo complete!")
    print("🌐 Open http://localhost:5173 for the visual demo")
    print("=" * 60)

if __name__ == "__main__":
    main()