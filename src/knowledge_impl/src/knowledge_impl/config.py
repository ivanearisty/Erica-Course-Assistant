from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Neo4jConfig:
    uri: str
    user: str
    password: str
    database: str = "neo4j"


@dataclass(slots=True)
class MongoConfig:
    uri: str
    db_name: str = "erica"
    collection: str = "raw_documents"


@dataclass(slots=True)
class ChromaConfig:
    host: str = "localhost"
    port: int = 8000
    collection: str = "concepts"
