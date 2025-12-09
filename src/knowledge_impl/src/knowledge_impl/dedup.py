from __future__ import annotations

from typing import TYPE_CHECKING

from rapidfuzz import fuzz

if TYPE_CHECKING:
    from collections.abc import Iterable

    from knowledge_api import Concept


def cluster_similar_concepts(concepts: Iterable[Concept], threshold: int = 85) -> list[list[Concept]]:
    """Group concepts whose titles are similar above the threshold (0-100).
    Simple greedy clustering to suggest merges.
    """
    clusters: list[list[Concept]] = []
    for concept in concepts:
        placed = False
        for cluster in clusters:
            if fuzz.ratio(concept.title, cluster[0].title) >= threshold:
                cluster.append(concept)
                placed = True
                break
        if not placed:
            clusters.append([concept])
    return clusters


def merge_concept_cluster(cluster: list[Concept]) -> Concept:
    """Merge a cluster into a single canonical Concept by extending definitions/aliases.
    Uses the first concept as canonical.
    """
    if not cluster:
        msg = "cluster must not be empty"
        raise ValueError(msg)

    canonical = cluster[0].model_copy(deep=True)
    alias_set: list[str] = []
    def_set: list[str] = []

    def _extend_unique(target: list[str], incoming: list[str]) -> None:
        seen = set(target)
        for item in incoming:
            if item not in seen:
                target.append(item)
                seen.add(item)

    _extend_unique(alias_set, canonical.aliases)
    _extend_unique(def_set, canonical.definitions)

    for concept in cluster[1:]:
        _extend_unique(alias_set, [concept.title])
        _extend_unique(alias_set, concept.aliases)
        _extend_unique(def_set, concept.definitions)

    canonical.aliases = alias_set
    canonical.definitions = def_set
    return canonical
