import json
from typing import List, Dict, Any, Optional
from datetime import datetime
import os

from models import MemoryNode, Provenance, TemporalValidity, SourceType, SOURCE_RELIABILITY
from graph import MemoryGraph


class FactExtractor:
    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4o-mini"):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model
        self._client = None

    @property
    def client(self):
        if self._client is None and self.api_key:
            from openai import OpenAI
            self._client = OpenAI(api_key=self.api_key)
        return self._client

    def extract_facts(self, text: str, source_name: str, source_type: SourceType, context: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        if not self.client:
            return self._mock_extract(text, source_name, source_type, context)
        
        prompt = f"""Extract structured facts from the following text. Return a JSON array of facts.
Each fact should have: subject, predicate, object, fact (natural language), confidence (0-1), tags.

Text: {text}
Context: {json.dumps(context or {})}

Example output:
[
  {{"subject": "Server A", "predicate": "uses", "object": "Python 3.10", "fact": "Server A uses Python 3.10", "confidence": 0.95, "tags": ["server", "python", "version"]}},
  {{"subject": "Server A", "predicate": "migrated to", "object": "Python 3.12", "fact": "Server A migrated to Python 3.12", "confidence": 0.9, "tags": ["server", "python", "migration"]}}
]"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a fact extraction engine. Extract atomic, verifiable facts as structured triples. Return only valid JSON array."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            result = json.loads(response.choices[0].message.content)
            return result.get("facts", result) if isinstance(result, dict) else result
        except Exception as e:
            print(f"Extraction error: {e}")
            return self._mock_extract(text, source_name, source_type, context)

    def _mock_extract(self, text: str, source_name: str, source_type: SourceType, context: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        facts = []
        text_lower = text.lower()
        
        if "server a" in text_lower and "python" in text_lower:
            if "3.10" in text:
                facts.append({
                    "subject": "Server A",
                    "predicate": "uses",
                    "object": "Python 3.10",
                    "fact": "Server A uses Python 3.10",
                    "confidence": 0.95,
                    "tags": ["server", "python", "version"]
                })
            if "3.12" in text:
                if "migrated" in text_lower:
                    facts.append({
                        "subject": "Server A",
                        "predicate": "migrated to",
                        "object": "Python 3.12",
                        "fact": "Server A migrated to Python 3.12",
                        "confidence": 0.95,
                        "tags": ["server", "python", "migration"]
                    })
                else:
                    facts.append({
                        "subject": "Server A",
                        "predicate": "uses",
                        "object": "Python 3.12",
                        "fact": "Server A uses Python 3.12",
                        "confidence": 0.9,
                        "tags": ["server", "python", "version"]
                    })
        
        if "refund policy" in text_lower:
            if "30" in text:
                facts.append({
                    "subject": "Refund Policy",
                    "predicate": "allows",
                    "object": "30 days",
                    "fact": "Refund policy allows 30 days",
                    "confidence": 0.9,
                    "tags": ["policy", "refund"]
                })
            if "60" in text and "premium" in text_lower:
                facts.append({
                    "subject": "Refund Policy",
                    "predicate": "allows",
                    "object": "60 days for premium users",
                    "fact": "Refund policy allows 60 days for premium users",
                    "confidence": 0.9,
                    "tags": ["policy", "refund", "premium"]
                })
        
        if "user" in text_lower and ("lives" in text_lower or "moved" in text_lower or "in" in text_lower):
            if "nyc" in text_lower or "new york" in text_lower:
                facts.append({
                    "subject": "User",
                    "predicate": "lives in",
                    "object": "NYC",
                    "fact": "User lives in NYC",
                    "confidence": 0.85,
                    "tags": ["user", "location"]
                })
            if "sf" in text_lower or "san francisco" in text_lower:
                facts.append({
                    "subject": "User",
                    "predicate": "lives in",
                    "object": "San Francisco",
                    "fact": "User lives in San Francisco",
                    "confidence": 0.85,
                    "tags": ["user", "location", "moved"]
                })
            if "london" in text_lower:
                facts.append({
                    "subject": "User",
                    "predicate": "travels to",
                    "object": "London",
                    "fact": "User travels to London",
                    "confidence": 0.8,
                    "tags": ["user", "location", "travel"]
                })
        
        if not facts:
            facts.append({
                "subject": "General",
                "predicate": "states",
                "object": text[:100],
                "fact": text,
                "confidence": 0.5,
                "tags": ["raw"]
            })
        
        return facts

    def create_nodes(self, facts: List[Dict[str, Any]], source_name: str, source_type: SourceType, context: Dict[str, Any] = None) -> List[MemoryNode]:
        nodes = []
        for fact in facts:
            provenance = Provenance(
                source_id=str(hash(source_name + fact.get("fact", ""))),
                source_type=source_type,
                source_name=source_name,
                extractor_confidence=fact.get("confidence", 0.8),
                raw_text=fact.get("fact", ""),
                metadata=context or {},
                source_reliability=SOURCE_RELIABILITY.get(source_type, 0.85),
                evidence_chain=[]
            )
            temporal = TemporalValidity()
            node = MemoryNode(
                fact=fact.get("fact", ""),
                subject=fact.get("subject", "Unknown"),
                predicate=fact.get("predicate", "relates to"),
                object=fact.get("object", ""),
                confidence=fact.get("confidence", 0.8),
                provenance=provenance,
                temporal=temporal,
                context=context or {},
                tags=fact.get("tags", [])
            )
            nodes.append(node)
        return nodes