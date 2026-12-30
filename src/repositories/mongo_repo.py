"""Document repository supporting MongoDB (primary) and local JSONL mirror (offline demo).

Stores unstructured / evolving documents:
- Full call transcripts
- Extracted Hindi/English JSON payloads
- Agent decision logs & human handoff packets
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from src.config import load_settings

logger = logging.getLogger(__name__)


class CallLogRepository:
    """Persists transcripts, extracted JSON, and decision logs."""

    def __init__(self, jsonl_path: Optional[Path] = None, force_local: bool = False):
        cfg = load_settings()
        self.backend = "local_jsonl"
        self.client: Any = None
        self.collection: Any = None
        self.jsonl_path = jsonl_path or (cfg.output_dir / "mongo_call_logs.jsonl")

        if not force_local and not cfg.use_local_db:
            try:
                from pymongo import MongoClient

                client = MongoClient(cfg.mongodb_url, serverSelectionTimeoutMS=1500)
                client.admin.command("ping")
                self.client = client
                self.collection = client[cfg.mongodb_db]["call_logs"]
                self.backend = "mongodb"
                logger.info("Connected to MongoDB at %s/%s", cfg.mongodb_url, cfg.mongodb_db)
            except Exception as exc:
                logger.info("MongoDB unavailable (%s); using local JSONL store at %s", exc, self.jsonl_path)

        if self.backend == "local_jsonl":
            self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)

    def reset(self) -> None:
        if self.backend == "mongodb":
            self.collection.delete_many({})
        elif self.jsonl_path.exists():
            self.jsonl_path.unlink()

    def close(self) -> None:
        if self.client is not None:
            self.client.close()

    def insert_call_log(self, doc: dict[str, Any]) -> str:
        payload = dict(doc)
        payload.setdefault("created_at", datetime.now(timezone.utc).isoformat())

        if self.backend == "mongodb":
            res = self.collection.insert_one(payload)
            return str(res.inserted_id)

        doc_id = str(uuid4())
        payload["_id"] = doc_id
        with self.jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        return doc_id

    def find_human_handoffs(self) -> list[dict[str, Any]]:
        """Equivalent to db.call_logs.find({ sent_to_human: true }).sort({ created_at: -1 })."""
        if self.backend == "mongodb":
            docs = list(self.collection.find({"sent_to_human": True}).sort("created_at", -1))
            for d in docs:
                d["_id"] = str(d["_id"])
            return docs

        if not self.jsonl_path.exists():
            return []
        results: list[dict[str, Any]] = []
        with self.jsonl_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if obj.get("sent_to_human") is True:
                    results.append(obj)
        results.sort(key=lambda d: d.get("created_at", ""), reverse=True)
        return results

    def get_all_logs(self) -> list[dict[str, Any]]:
        if self.backend == "mongodb":
            docs = list(self.collection.find())
            for d in docs:
                d["_id"] = str(d["_id"])
            return docs
        if not self.jsonl_path.exists():
            return []
        with self.jsonl_path.open("r", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
