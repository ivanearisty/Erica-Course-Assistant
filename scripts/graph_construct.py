from __future__ import annotations

import argparse
import logging
import os
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from typing import Iterable

from knowledge_api import EmbeddingRecord, GraphNode, KnowledgeGraph, Relation, RawDocument
from knowledge_impl import (
    ChromaConfig,
    ChromaVectorStore,
    MongoConfig,
    MongoDocumentStore,
    Neo4jConfig,
    Neo4jGraphStore,
)
from llm_service import OpenRouterClient
from ingestion_impl import chunk_text


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the knowledge graph from ingested documents.")
    parser.add_argument("--limit", type=int, default=int(os.getenv("GRAPH_BUILD_LIMIT", "500")), help="Number of raw docs to process")
    parser.add_argument("--max-tokens", type=int, default=512, help="Chunk size (tokens approximated by words)")
    parser.add_argument("--overlap", type=int, default=64, help="Chunk overlap")
    parser.add_argument("--workers", type=int, default=int(os.getenv("GRAPH_BUILD_WORKERS", "2")), help="Parallel LLM workers")
    parser.add_argument("--batch-size", type=int, default=int(os.getenv("GRAPH_BATCH_SIZE", "50")), help="Batch size for writes to stores")
    return parser.parse_args()


def init_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def init_clients() -> tuple[MongoDocumentStore, Neo4jGraphStore, ChromaVectorStore, OpenRouterClient]:
    api_key = os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        msg = "OPENROUTER_API_KEY is missing; set it before running graph construction."
        raise SystemExit(msg)

    mongo = MongoDocumentStore(
        MongoConfig(
            uri=os.getenv("MONGO_URI", "mongodb://localhost:27017"),
            db_name=os.getenv("MONGO_DB", "erica"),
            collection=os.getenv("MONGO_COLLECTION", "raw_documents"),
        )
    )
    graph = Neo4jGraphStore(
        Neo4jConfig(
            uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            user=os.getenv("NEO4J_USER", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", "please_change_me"),
        )
    )
    vectors = ChromaVectorStore(
        ChromaConfig(
            host=os.getenv("CHROMA_HOST", "localhost"),
            port=int(os.getenv("CHROMA_PORT", "8000")),
            collection=os.getenv("CHROMA_COLLECTION", "concepts"),
        )
    )
    llm = OpenRouterClient(
        api_key=api_key,
        model=os.getenv("OPENROUTER_MODEL", "qwen/qwen-2.5-72b-instruct"),
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        referer=os.getenv("OPENROUTER_REFERRER", "https://erica.local"),
        title=os.getenv("OPENROUTER_TITLE", "Erica Assistant"),
    )
    return mongo, graph, vectors, llm


def process_chunks(llm: OpenRouterClient, doc_id: str, chunks: Iterable[str], workers: int) -> Iterable[KnowledgeGraph]:
    if workers <= 1:
        for chunk in chunks:
            try:
                yield llm.extract_knowledge(chunk)
                progress_msg = f"[llm] doc={doc_id} chunk processed"
                logging.info(progress_msg)
            except Exception as exc:  # noqa: BLE001
                logging.error("[llm] doc=%s extraction failed: %s", doc_id, exc)
        return

    with ThreadPoolExecutor(max_workers=workers) as executor:
        running = set()

        def drain(done_set: set) -> Iterable[KnowledgeGraph]:
            for fut in done_set:
                try:
                    yield fut.result()
                except Exception as exc:  # noqa: BLE001
                    logging.error("[llm] doc=%s extraction failed: %s", doc_id, exc)

        for chunk in chunks:
            running.add(executor.submit(llm.extract_knowledge, chunk))
            if len(running) >= workers:
                done, running = wait(running, return_when=FIRST_COMPLETED)
                yield from drain(done)

        if running:
            done, _ = wait(running)
            yield from drain(done)


def rebase_graph_ids(kg: KnowledgeGraph, prefix: str) -> KnowledgeGraph:
    """Ensure ids are unique per document/chunk to avoid store-level collisions."""
    concept_map: dict[str, str] = {}
    resource_map: dict[str, str] = {}
    example_map: dict[str, str] = {}

    for idx, concept in enumerate(kg.concepts):
        orig = concept.id or f"concept-{idx}"
        new_id = f"{prefix}-{orig}"
        concept_map[orig] = new_id
        concept.id = new_id

    for idx, resource in enumerate(kg.resources):
        orig = resource.id or f"resource-{idx}"
        new_id = f"{prefix}-{orig}"
        resource_map[orig] = new_id
        resource.id = new_id

    for idx, example in enumerate(kg.examples):
        orig = example.id or f"example-{idx}"
        new_id = f"{prefix}-{orig}"
        example_map[orig] = new_id
        example.id = new_id
        if example.concept_id in concept_map:
            example.concept_id = concept_map[example.concept_id]

    for relation in kg.relations:
        if relation.source in concept_map:
            relation.source = concept_map[relation.source]
        elif relation.source in resource_map:
            relation.source = resource_map[relation.source]

        if relation.target in concept_map:
            relation.target = concept_map[relation.target]
        elif relation.target in resource_map:
            relation.target = resource_map[relation.target]

    return kg


if __name__ == "__main__":
    args = parse_args()
    init_logging()
    mongo, graph, vectors, llm = init_clients()

    key = os.getenv("OPENROUTER_API_KEY", "")
    masked_key = f"{key[:4]}...{key[-4:]}" if len(key) > 8 else "****"
    logging.info(
        "[config] model=%s workers=%d limit=%d base_url=%s api_key=%s",
        os.getenv("OPENROUTER_MODEL", "qwen/qwen-2.5-72b-instruct"),
        args.workers,
        args.limit,
        os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        masked_key,
    )

    try:
        total = mongo._collection.count_documents({"processed": False})
    except Exception:
        total = 0
    if total is not None:
        logging.info("[start] preparing to construct graph from %d documents", total)
    else:
        logging.info("[start] preparing to construct graph (unknown total)")

    batch_size = max(1, args.batch_size)
    concept_batch: list[GraphNode] = []
    embedding_batch: list[EmbeddingRecord] = []
    resource_batch: list[GraphNode] = []
    example_batch: list[GraphNode] = []
    relation_batch: list[Relation] = []

    def flush_batches() -> None:
        if concept_batch:
            graph.add_nodes_batch(concept_batch)
            vectors.add_embeddings_batch(embedding_batch)
            concept_batch.clear()
            embedding_batch.clear()
        if example_batch:
            graph.add_nodes_batch(example_batch)
            example_batch.clear()
        if resource_batch:
            graph.add_nodes_batch(resource_batch)
            resource_batch.clear()
        if relation_batch:
            graph.add_edges_batch(relation_batch)
            relation_batch.clear()

    processed = 0
    for raw in mongo.get_unprocessed_chunks(limit=args.limit):
        logging.info("[ingest] raw doc %s len=%s", raw.id, len(raw.content))
        chunks = chunk_text(raw.content, max_tokens=args.max_tokens, overlap=args.overlap)
        for chunk_idx, kg in enumerate(process_chunks(llm, raw.id or "", chunks, workers=args.workers)):
            prefix = f"{raw.id or 'doc'}-chunk{chunk_idx}"
            kg = rebase_graph_ids(kg, prefix)
            for concept in kg.concepts:
                concept_batch.append(concept)
                embedding_batch.append(
                    EmbeddingRecord(id=concept.id, text=" ".join(concept.definitions), metadata={"concept_id": concept.id})
                )
                if len(concept_batch) >= batch_size:
                    flush_batches()

            for resource in kg.resources:
                resource_batch.append(resource)
                if len(resource_batch) >= batch_size:
                    flush_batches()

            for example in kg.examples:
                example_batch.append(example)
                if len(example_batch) >= batch_size:
                    flush_batches()

            for relation in kg.relations:
                relation_batch.append(Relation(**relation.model_dump()))
                if len(relation_batch) >= batch_size:
                    flush_batches()

        if raw.id:
            mongo.mark_processed(raw.id)
        processed += 1
        flush_batches()
        if processed % 10 == 0 or (total and processed == total):
            if total:
                logging.info("[progress] processed %d/%d docs", processed, total)
            else:
                logging.info("[progress] processed %d docs so far", processed)

    flush_batches()
    if processed == 0:
        logging.info("[done] no unprocessed documents found; exiting")
        raise SystemExit(1)

    logging.info("[done] graph construction complete, processed %d docs", processed)
