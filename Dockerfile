FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1

RUN apt-get update && \
    apt-get install -y --no-install-recommends build-essential ffmpeg && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./ 
COPY src ./src

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir fastapi uvicorn[standard] neo4j pymongo chromadb pydantic requests beautifulsoup4 pypdf httpx

RUN pip install --no-cache-dir -e src/knowledge_api -e src/knowledge_impl -e src/llm_service -e src/ingestion_impl -e src/erica_server

EXPOSE 8080

CMD ["uvicorn", "erica_server.app:app", "--host", "0.0.0.0", "--port", "8080"]
