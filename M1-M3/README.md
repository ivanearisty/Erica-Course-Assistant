# Milestones M1–M3 (Current State)

## M1: Environment / Compose
- Docker Compose provides MongoDB (raw docs), Neo4j (graph), Chroma (embeddings), erica-api (FastAPI), and OpenWebUI (chat UI).
- Defaults: `NEO4J_URI=bolt://localhost:7687`, `MONGO_URI=mongodb://localhost:27017`, `CHROMA_HOST=localhost`, `OPENROUTER_MODEL=qwen/qwen-2.5-72b-instruct`.

## M2: Ingestion
- Raw documents (web/slides/video text) stored in Mongo `raw_documents`.
- Ingestion notebook/steps list ingested URLs; `processed=false` marks items ready for graph build.

## M3: GraphRAG Construction
- **LLM extraction**: `OpenRouterClient.extract_knowledge` with a schema prompt for concepts/resources/examples/relations; normalization ensures enum/difficulty validity.
- **Nodes**:
  - `Concept {id, title, difficulty, aliases, definitions, summary?}` → Neo4j, embeddings to Chroma (`concept_id` metadata).
  - `Resource {type∈{pdf, slide, video, web}, url, span?, timecodes, content?, title?}` → Neo4j.
  - `Example {id, concept_id, text, span?, metadata}` → Neo4j.
- **Edges**:
  - `PREREQ_OF (u→v)` between concepts,
  - `EXPLAINS (resource→concept)`,
  - `EXEMPLIFIES (example→concept)`,
  - `NEAR_TRANSFER (concept↔concept)` for siblings/near-transfer.
- **ID rebasing**: Each chunk prefixed `{doc}-chunk{n}-...` for concepts/resources/examples; relations remap endpoints to avoid duplicate ids across chunks.
- **Persistence**: MERGE/SET into Neo4j; Chroma upserts embeddings keyed by concept id.

## Rationale
- Chunk-level extraction keeps prompts small and parallelizable.
- Vector embeddings enable graph-aware retrieval for M4.
- Id-rebasing prevents collisions from repeated LLM ids.
