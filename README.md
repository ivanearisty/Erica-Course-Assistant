Erica is an AI tutor for the Intro to AI course built around a GraphRAG architecture.

## Stack
- Python 3.11, uv/hatchling workspaces.
- FastAPI backend (`erica_server`) exposed at `/v1/chat/completions`.
- Storage adapters: Neo4j graph, MongoDB document store, Chroma vector store.
- LLM access via OpenRouter + Qwen2.5 (`llm_service`).
- Ingestion helpers for web pages and PDFs (`ingestion_impl`).

## Services
Run everything with Docker Compose (Neo4j, MongoDB, Chroma, OpenWebUI, Erica API):
```bash
docker compose up --build
```
Configure secrets in `.env` (`OPENROUTER_API_KEY`, `NEO4J_PASSWORD`, etc.).

## Python workspace layout
- `src/knowledge_api`: Pydantic models + interfaces for graph/vector/document stores.
- `src/knowledge_impl`: Neo4j, Chroma, and MongoDB implementations of those interfaces.
- `src/llm_service`: OpenRouter client and prompts for extraction/generation.
- `src/ingestion_impl`: Course web crawler and PDF ingestor that write into the document store.
- `src/erica_server`: FastAPI service wiring retrieval + generation for OpenWebUI.

## Minimal flows
- Ingestion (M2):
  - Instantiate `MongoDocumentStore`, `CourseCrawler`, and `PdfIngestor` to pull course pages and slides.
  - Each ingested page/page-span is stored as a `RawDocument` ready for LLM featurization.
- Graph construction (M3):
  - Fetch `RawDocument` chunks, call `OpenRouterClient.extract_knowledge`, then persist via `Neo4jGraphStore` + `ChromaVectorStore`.
- Query/generation (M4):
  - `POST /v1/chat/completions` mirrors the OpenAI shape and assembles a system prompt from nearby concepts/resources before calling the LLM.
  - The response echoes nodes/resources used alongside the model answer for transparency.

## Local development
- Install deps with `uv sync` (workspace members listed in `pyproject.toml`), or `pip install -e` for individual packages.
- Run the API locally: `uv run uvicorn erica_server.app:app --reload --port 8080`.
- Health check: `curl http://localhost:8080/health`.
