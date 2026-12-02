import sqlite3
import json
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path

from models import MemoryNode, MemoryEdge, Provenance, TemporalValidity, ValidityStatus, SourceType


class SQLiteStore:
    def __init__(self, db_path: str = "./memorymesh.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS nodes (
                    id TEXT PRIMARY KEY,
                    fact TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    predicate TEXT NOT NULL,
                    object TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    provenance TEXT NOT NULL,
                    temporal TEXT NOT NULL,
                    context TEXT NOT NULL,
                    tags TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS edges (
                    id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    strength REAL NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_subject ON nodes(subject)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_id)")

    def save_node(self, node: MemoryNode) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO nodes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                node.id,
                node.fact,
                node.subject,
                node.predicate,
                node.object,
                node.confidence,
                node.provenance.model_dump_json(),
                node.temporal.model_dump_json(),
                json.dumps(node.context),
                json.dumps(node.tags),
                node.created_at.isoformat(),
                node.updated_at.isoformat(),
            ))

    def save_edge(self, edge: MemoryEdge) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO edges VALUES (?, ?, ?, ?, ?, ?)
            """, (
                edge.id,
                edge.source_id,
                edge.target_id,
                edge.relation,
                edge.strength,
                edge.created_at.isoformat(),
            ))

    def get_node(self, node_id: str) -> Optional[MemoryNode]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
            if row:
                return self._row_to_node(row)
        return None

    def get_nodes_by_subject(self, subject: str) -> List[MemoryNode]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM nodes WHERE subject = ?", (subject,)).fetchall()
            return [self._row_to_node(row) for row in rows]

    def get_all_nodes(self) -> List[MemoryNode]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM nodes").fetchall()
            return [self._row_to_node(row) for row in rows]

    def get_edges(self, node_id: str) -> List[MemoryEdge]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM edges WHERE source_id = ? OR target_id = ?", 
                (node_id, node_id)
            ).fetchall()
            return [self._row_to_edge(row) for row in rows]

    def get_all_edges(self) -> List[MemoryEdge]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM edges").fetchall()
            return [self._row_to_edge(row) for row in rows]

    def _row_to_node(self, row: sqlite3.Row) -> MemoryNode:
        return MemoryNode(
            id=row["id"],
            fact=row["fact"],
            subject=row["subject"],
            predicate=row["predicate"],
            object=row["object"],
            confidence=row["confidence"],
            provenance=Provenance.model_validate_json(row["provenance"]),
            temporal=TemporalValidity.model_validate_json(row["temporal"]),
            context=json.loads(row["context"]),
            tags=json.loads(row["tags"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def _row_to_edge(self, row: sqlite3.Row) -> MemoryEdge:
        return MemoryEdge(
            id=row["id"],
            source_id=row["source_id"],
            target_id=row["target_id"],
            relation=row["relation"],
            strength=row["strength"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )