from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast
from collections.abc import Sequence

from knowledge_api import (
    Concept,
    Example,
    GraphNode,
    GraphStore,
    KnowledgeGraphFragment,
    Relation,
    RelationType,
    Resource,
)
from neo4j import Driver, GraphDatabase

if TYPE_CHECKING:

    from neo4j.graph import Node, Relationship

    from .config import Neo4jConfig


class Neo4jGraphStore(GraphStore):
    """Minimal Neo4j-backed GraphStore implementation."""

    def __init__(self, config: Neo4jConfig) -> None:
        self._driver: Driver = GraphDatabase.driver(config.uri, auth=(config.user, config.password))
        self._database = config.database

    def close(self) -> None:
        self._driver.close()

    def add_node(self, node: GraphNode) -> None:
        with self._driver.session(database=self._database) as session:
            with session.begin_transaction() as tx:
                self._upsert_node(tx, node)
                tx.commit()

    def add_edge(self, relation: Relation) -> None:
        with self._driver.session(database=self._database) as session:
            with session.begin_transaction() as tx:
                self._upsert_edge(tx, relation)
                tx.commit()

    def add_nodes_batch(self, nodes: Sequence[GraphNode]) -> None:
        if not nodes:
            return
        with self._driver.session(database=self._database) as session:
            with session.begin_transaction() as tx:
                for node in nodes:
                    self._upsert_node(tx, node)
                tx.commit()

    def add_edges_batch(self, relations: Sequence[Relation]) -> None:
        if not relations:
            return
        with self._driver.session(database=self._database) as session:
            with session.begin_transaction() as tx:
                for relation in relations:
                    self._upsert_edge(tx, relation)
                tx.commit()

    def get_neighborhood(self, concept_id: str, depth: int = 1) -> KnowledgeGraphFragment:
        """Fetch a local neighborhood around the concept. Depth >1 can be added later; for now we
        pull one hop away to provide prerequisites, siblings, and resources.
        """
        query = """
        MATCH (c:Concept {id: $concept_id})
        OPTIONAL MATCH (c)-[r]-(n)
        RETURN c AS anchor, collect(distinct n) AS nodes, collect(distinct r) AS relations
        """
        with self._driver.session(database=self._database) as session:
            record = session.run(query, concept_id=concept_id, depth=depth).single()

        if record is None:
            return KnowledgeGraphFragment(anchor_concept=concept_id)

        anchor_node = record["anchor"]
        nodes = [self._node_to_model(anchor_node)] if anchor_node else []
        for raw_node in record["nodes"]:
            if raw_node:
                node_model = self._node_to_model(raw_node)
                if node_model:
                    nodes.append(node_model)

        relations = [self._relationship_to_model(rel) for rel in record["relations"] if rel]

        concepts: list[Concept] = []
        resources: list[Resource] = []
        examples: list[Example] = []
        for node in nodes:
            if isinstance(node, Concept):
                concepts.append(node)
            elif isinstance(node, Resource):
                resources.append(node)
            elif isinstance(node, Example):
                examples.append(node)

        return KnowledgeGraphFragment(
            anchor_concept=concept_id, concepts=concepts, resources=resources, examples=examples, relations=relations,
        )

    def _label_for(self, node: GraphNode) -> str:
        if isinstance(node, Concept):
            return "Concept"
        if isinstance(node, Resource):
            return "Resource"
        if isinstance(node, Example):
            return "Example"
        msg = f"Unsupported node type: {type(node)}"
        raise ValueError(msg)

    def _node_to_model(self, node: Node) -> GraphNode | None:
        labels = {label.lower() for label in getattr(node, "labels", [])}
        data = dict(node)
        data.setdefault("id", node.get("id"))
        if "concept" in labels:
            return Concept(**data)
        if "resource" in labels:
            return Resource(**data)
        if "example" in labels:
            return Example(**data)
        return None

    def _relationship_to_model(self, relation: Relationship) -> Relation:
        rel_type = RelationType[relation.type]
        payload = dict(relation)
        source_id = relation.start_node.get("id") if relation.start_node else None
        target_id = relation.end_node.get("id") if relation.end_node else None
        if source_id is None or target_id is None:
            msg = "Relationship missing endpoint ids"
            raise ValueError(msg)
        return Relation(
            source=cast("str", source_id),
            target=cast("str", target_id),
            type=rel_type,
            **payload,
        )

    def _merge_list_fields(self, current: dict[str, Any], new: dict[str, Any], list_keys: tuple[str, ...]) -> dict[str, Any]:
        merged = dict(current)
        for key, value in new.items():
            if key in list_keys:
                existing_list = merged.get(key, []) or []
                incoming_list = value or []
                merged[key] = list(dict.fromkeys([*existing_list, *incoming_list]))  # preserve order, de-dupe
            else:
                merged[key] = value
        return merged

    def _upsert_node(self, runner: Any, node: GraphNode) -> None:
        label = self._label_for(node)
        # Neo4j properties must be primitives/arrays; drop dict metadata on Example nodes.
        if isinstance(node, Example):
            props = node.model_dump(exclude={"metadata"}, exclude_none=True)
        else:
            props = node.model_dump(exclude_none=True)
        existing = runner.run(f"MATCH (n:{label} {{id: $id}}) RETURN n", id=node.id).single()

        merged_props = props
        if existing:
            current = dict(existing["n"])
            merged_props = self._merge_list_fields(current, props, list_keys=("aliases", "definitions"))

        cypher = f"MERGE (n:{label} {{id: $id}}) SET n += $props"
        runner.run(cypher, id=node.id, props=merged_props)

    def _upsert_edge(self, runner: Any, relation: Relation) -> None:
        rel_label = relation.type.name
        # Neo4j properties must be primitives/arrays; drop dict payloads like `data`.
        props = relation.model_dump(exclude={"source", "target", "type", "data"}, exclude_none=True)
        cypher = (
            f"MATCH (s {{id: $source}})\n"
            f"MATCH (t {{id: $target}})\n"
            f"MERGE (s)-[r:{rel_label}]->(t)\n"
            "SET r += $props"
        )
        runner.run(cypher, source=relation.source, target=relation.target, props=props)
