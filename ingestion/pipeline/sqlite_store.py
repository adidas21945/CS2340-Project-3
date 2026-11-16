"""Small persistent exact cosine index; no model download or native dependencies.

OpenAI mode retains semantic embeddings. Lexical mode is an explicit, weaker
offline alternative. Separate files/modes prevent accidentally mixing vectors.
"""
import json
import math
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing

from .store import _hit


class SQLiteStore:
    def __init__(self, path, mode="openai"):
        if mode not in {"openai", "lexical"}:
            raise ValueError("SQLITE_EMBEDDING_MODE must be openai or lexical")
        self.path = str(path)
        self.mode = mode
        self.model_name = "openai/text-embedding-3-small" if mode == "openai" else "lexical/count-v1"
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS config (model TEXT NOT NULL)")
            saved = db.execute("SELECT model FROM config").fetchone()
            if saved and saved[0] != self.model_name:
                raise ValueError("Embedding mode differs from saved index; use a separate index file.")
            if not saved:
                db.execute("INSERT INTO config VALUES (?)", (self.model_name,))
            db.execute("""CREATE TABLE IF NOT EXISTS vectors (
                chunk_id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL,
                text TEXT NOT NULL, metadata TEXT NOT NULL, vector TEXT NOT NULL)""")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=30)

    def _embed(self, texts):
        if self.mode == "lexical":
            return [dict(Counter(re.findall(r"[a-z0-9]+", text.lower()))) for text in texts]
        if not os.environ.get("OPENAI_API_KEY"):
            raise RuntimeError("OpenAI retrieval requires OPENAI_API_KEY; lexical mode needs a separate rebuilt index.")
        from openai import OpenAI
        result = []
        with OpenAI(timeout=30, max_retries=1) as client:
            for start in range(0, len(texts), 64):
                response = client.embeddings.create(model="text-embedding-3-small", input=texts[start:start + 64])
                result.extend(row.embedding for row in sorted(response.data, key=lambda row: row.index))
        return result

    def add(self, records):
        if not records:
            return
        vectors = self._embed([record.embed_text for record in records])
        if len(vectors) != len(records):
            raise ValueError("Embedding response length mismatch")
        with closing(self._connect()) as db, db:
            db.executemany("INSERT OR REPLACE INTO vectors VALUES (?, ?, ?, ?, ?)", [
                (r.chunk_id, r.document_id, r.text,
                 json.dumps({**r.metadata, "document_id": r.document_id}), json.dumps(v))
                for r, v in zip(records, vectors)
            ])

    def search(self, query, k=5, where=None):
        if k <= 0 or not self.count():
            return []
        query_vector = self._embed([query])[0]
        hits = []
        with closing(self._connect()) as db:
            for cid, _, text, meta, vector in db.execute("SELECT * FROM vectors"):
                meta, vector = json.loads(meta), json.loads(vector)
                if where and any(meta.get(key) != value for key, value in where.items()):
                    continue
                if self.mode == "lexical":
                    dot = sum(value * vector.get(key, 0) for key, value in query_vector.items())
                    norm = math.sqrt(sum(v*v for v in vector.values()) * sum(v*v for v in query_vector.values()))
                else:
                    if len(query_vector) != len(vector):
                        raise ValueError("Embedding dimension mismatch")
                    dot = sum(a*b for a, b in zip(query_vector, vector))
                    norm = math.sqrt(sum(v*v for v in vector) * sum(v*v for v in query_vector))
                distance = 1 - dot / norm if norm else 1.0
                hits.append(_hit(cid, text, distance, meta))
        return sorted(hits, key=lambda hit: (hit.score, hit.chunk_id))[:k]

    def delete_document(self, document_id):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM vectors WHERE document_id = ?", (document_id,))

    def clear(self):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM vectors")

    def count(self):
        with closing(self._connect()) as db:
            return db.execute("SELECT COUNT(*) FROM vectors").fetchone()[0]
