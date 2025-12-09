from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, cast

from knowledge_api import KnowledgeGraph, RelationType, ResourceType
from openai import OpenAI
from openai.types.chat import ChatCompletionAssistantMessageParam, ChatCompletionSystemMessageParam, ChatCompletionUserMessageParam
from openai.types.chat.chat_completion import ChatCompletion

from .prompts import build_extraction_prompt


class OpenRouterClient:
    """
    OpenRouter client using the official OpenAI SDK to match their API expectations.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://openrouter.ai/api/v1",
        referer: str | None = None,
        title: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        resolved_title = title or os.getenv("OPENROUTER_TITLE") or "Erica Assistant"
        headers: dict[str, str] = {"X-Title": resolved_title}
        ref = referer or os.getenv("OPENROUTER_REFERRER") or "https://erica.local"
        if ref:
            headers["HTTP-Referer"] = ref

        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            default_headers=headers,
            timeout=timeout,
        )
        self._model = model

    def chat(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        response_format: Any = None,
    ) -> dict[str, Any]:
        typed_messages: list[
            ChatCompletionSystemMessageParam | ChatCompletionUserMessageParam | ChatCompletionAssistantMessageParam
        ] = [{"role": "system", "content": system_prompt}, *messages]  # type: ignore[list-item]
        completion: ChatCompletion = self._client.chat.completions.create(
            model=self._model,
            temperature=temperature,
            messages=typed_messages,
            response_format=response_format,
        )
        return completion.model_dump()

    def extract_knowledge(self, text: str) -> KnowledgeGraph:
        """Ask the model to convert free text into a KnowledgeGraph payload."""
        prompt = build_extraction_prompt(text)
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                data = self.chat(
                    prompt,
                    messages=[{"role": "user", "content": "Return JSON only."}],
                    temperature=0.0,
                    response_format={"type": "json_object"},
                )
                content = data["choices"][0]["message"]["content"]
                parsed = self._safe_load_json(content)
                normalized = self._normalize_graph_payload(parsed)
                return KnowledgeGraph(**normalized)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logging.warning("[llm] retrying due to parse failure: %s", exc)
        if last_error:
            raise last_error
        msg = "Unexpected LLM parsing failure"
        raise RuntimeError(msg)

    def _safe_load_json(self, raw: str) -> dict[str, Any]:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            cleaned = raw.strip()
            fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", cleaned, flags=re.IGNORECASE)
            match = fenced or re.search(r"\{[\s\S]*\}", cleaned)
            if not match:
                msg = f"Model did not return valid JSON: {cleaned[:200]}"
                raise ValueError(msg) from exc
            try:
                parsed = json.loads(match.group(1) if fenced else match.group(0))
            except json.JSONDecodeError:
                msg = f"Model did not return valid JSON: {cleaned[:200]}"
                raise ValueError(msg) from exc
        if not isinstance(parsed, dict):
            msg = "Model response was not a JSON object"
            raise TypeError(msg)
        return cast("dict[str, Any]", parsed)

    def _normalize_graph_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Coerce LLM output into the strict KnowledgeGraph schema to avoid parse errors."""

        def coerce_difficulty(value: Any) -> int | None:
            if value is None:
                return None
            if isinstance(value, (int, float)):
                return int(value)
            if isinstance(value, str):
                lowered = value.strip().lower()
                mapping = {
                    "beginner": 1,
                    "easy": 1,
                    "novice": 1,
                    "intermediate": 2,
                    "medium": 2,
                    "mid": 2,
                    "advanced": 3,
                    "hard": 3,
                    "expert": 3,
                }
                if lowered.isdigit():
                    return int(lowered)
                if lowered in mapping:
                    return mapping[lowered]
            return None

        def as_str_list(value: Any) -> list[str]:
            if isinstance(value, list):
                return [str(item) for item in value if item is not None]
            if isinstance(value, str):
                stripped = value.strip()
                return [stripped] if stripped else []
            return []

        def coerce_resource_type(value: Any) -> str:
            alias = {
                "book": ResourceType.PDF.value,
                "textbook": ResourceType.PDF.value,
                "paper": ResourceType.PDF.value,
                "pdf": ResourceType.PDF.value,
                "slides": ResourceType.SLIDE.value,
                "slide": ResourceType.SLIDE.value,
                "deck": ResourceType.SLIDE.value,
                "video": ResourceType.VIDEO.value,
                "youtube": ResourceType.VIDEO.value,
                "lecture": ResourceType.VIDEO.value,
                "course": ResourceType.WEB.value,
                "article": ResourceType.WEB.value,
                "blog": ResourceType.WEB.value,
                "web": ResourceType.WEB.value,
                "site": ResourceType.WEB.value,
                "codebase": ResourceType.WEB.value,
                "repository": ResourceType.WEB.value,
                "docs": ResourceType.WEB.value,
                "documentation": ResourceType.WEB.value,
            }
            if isinstance(value, str):
                lowered = value.strip().lower()
                if lowered in alias:
                    return alias[lowered]
                if lowered in ResourceType._value2member_map_:  # type: ignore[attr-defined]
                    return lowered
            return ResourceType.WEB.value

        def coerce_relation_type(value: Any) -> str:
            alias = {
                "depends_on": RelationType.PREREQ_OF.value,
                "requires": RelationType.PREREQ_OF.value,
                "prereq": RelationType.PREREQ_OF.value,
                "prerequisite_of": RelationType.PREREQ_OF.value,
                "uses": RelationType.EXPLAINS.value,
                "includes": RelationType.EXPLAINS.value,
                "ingests": RelationType.EXPLAINS.value,
                "applies_to": RelationType.EXPLAINS.value,
                "implements": RelationType.EXEMPLIFIES.value,
                "demonstrates": RelationType.EXEMPLIFIES.value,
                "related_to": RelationType.NEAR_TRANSFER.value,
                "similar_to": RelationType.NEAR_TRANSFER.value,
            }
            if isinstance(value, str):
                lowered = value.strip().lower()
                if lowered in alias:
                    return alias[lowered]
                if lowered in RelationType._value2member_map_:  # type: ignore[attr-defined]
                    return lowered
            return RelationType.EXPLAINS.value

        def normalize_concepts(items: Any) -> list[dict[str, Any]]:
            normalized: list[dict[str, Any]] = []
            if not isinstance(items, list):
                return normalized
            for item in items:
                if not isinstance(item, dict):
                    continue
                concept = dict(item)
                concept["difficulty"] = coerce_difficulty(concept.get("difficulty"))
                concept["aliases"] = as_str_list(concept.get("aliases"))
                concept["definitions"] = as_str_list(concept.get("definitions"))
                normalized.append(concept)
            return normalized

        def normalize_resources(items: Any) -> list[dict[str, Any]]:
            normalized: list[dict[str, Any]] = []
            if not isinstance(items, list):
                return normalized
            for item in items:
                if not isinstance(item, dict):
                    continue
                resource = dict(item)
                resource["type"] = coerce_resource_type(resource.get("type"))
                resource["timecodes"] = as_str_list(resource.get("timecodes"))
                normalized.append(resource)
            return normalized

        def normalize_relations(items: Any) -> list[dict[str, Any]]:
            normalized: list[dict[str, Any]] = []
            if not isinstance(items, list):
                return normalized
            for item in items:
                if not isinstance(item, dict):
                    continue
                relation = dict(item)
                relation["type"] = coerce_relation_type(relation.get("type"))
                normalized.append(relation)
            return normalized

        examples = payload.get("examples")
        if not isinstance(examples, list):
            examples = []

        return {
            "concepts": normalize_concepts(payload.get("concepts")),
            "resources": normalize_resources(payload.get("resources")),
            "examples": examples,
            "relations": normalize_relations(payload.get("relations")),
        }
