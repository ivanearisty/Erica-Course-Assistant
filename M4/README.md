# M4: Query & Generation (GraphRAG)

Note: Build takes 6-8 hours

This is how the current pipeline meets the milestone requirements:

- **Candidate concepts**: We embed the user query with Chroma and grab the top‑k hits (default 5) from the concept embeddings (`concept_id` metadata). These become anchor candidates.
- **Subgraph selection**: For each top concept we pull a depth‑1 neighborhood from Neo4j (`get_neighborhood`), then merge fragments while capping very high‑degree nodes. The merged subgraph contains:
  - prerequisite chains (`PREREQ_OF`) to scaffold explanations,
  - sibling/near nodes (`NEAR_TRANSFER`) for near‑transfer checks,
  - attached resources/examples (`EXPLAINS`/`EXEMPLIFIES`) with spans/timecodes when present.
- **Prompt construction**: `build_system_prompt` serializes the neighborhood (concepts, relations, resources) and sets tutoring instructions (explain simple→complex, cite concept ids/URLs, optional near‑transfer question). The system prompt is returned alongside the answer for transparency.
- **Generation**: We call OpenRouter with `OPENROUTER_MODEL` (configured to a Qwen 2.5 instruct model) and `temperature=0.1`. The assistant response is annotated with:
  - `Nodes used: [...]` listing concept ids,
  - `Resources: [...]` listing resource URLs.
  This satisfies “include nodes and references” after each answer.

### Rationale
- Vector search narrows to a few relevant concepts before graph traversal, avoiding a noisy global walk.
- Depth‑1 neighborhoods keep the subgraph coherent and small enough for the prompt, while still capturing prerequisites/siblings/resources.
- Returning the system prompt and cited ids/URLs lets us audit what the model saw and referenced.

### Running / Outputs
- API endpoint: `POST /v1/chat/completions` (OpenAI‑style). OpenWebUI points here via `OPENAI_API_BASE_URL`.
- Example answers for the required questions are in `Answer1.md`, `Answer2.md`, `Answer3.md`, including the nodes/resources used and the system prompts.
