"""Strict Pydantic v2 request/response schemas enforcing Observer vs Evaluator separation."""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

ScenarioCode = Literal["B0", "B1", "B2", "B3"]
Perspective = Literal["observer", "evaluator_truth", "evaluator_overlay"]
TTLInferenceMode = Literal[
    "unique_candidate_only",
    "ambiguity_bounded",
    "all_candidates",
]
TTLInferenceTarget = Literal[
    "first_arrival_forwarding_edges",
    "physical_graph_edges",
]


# ---------------------------------------------------------------------------
# Request Contracts
# ---------------------------------------------------------------------------


def _normalize_optional_label(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = val.strip()
    return cleaned if cleaned else None


class SimulationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioCode = "B0"
    node_count: int = Field(default=18, ge=2, le=500)
    seed: int = 11
    epoch: int = Field(default=1, ge=0, lt=2**64)
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    timing_jitter: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    extra_edge_probability: float = Field(default=0.15, ge=0.0, le=1.0, allow_inf_nan=False)
    source_node_id: int = Field(default=0, ge=0, le=100000)
    destination_node_id: int | None = Field(default=None, ge=0, le=100000)
    message_id: str | None = Field(default=None, max_length=64)
    payload_label: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _validate_jitter_vs_delay(self) -> SimulationCreateRequest:
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        if self.source_node_id >= self.node_count:
            raise ValueError("source_node_id must be less than node_count")
        if self.destination_node_id is not None and self.destination_node_id >= self.node_count:
            raise ValueError("destination_node_id must be less than node_count")
        self.message_id = _normalize_optional_label(self.message_id)
        self.payload_label = _normalize_optional_label(self.payload_label)
        return self


class ObserverSimulationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioCode
    node_count: int
    seed: int
    epoch: int
    ttl: int
    transmission_delay: float
    timing_jitter: float
    extra_edge_probability: float
    message_id: str | None = None


class ComparisonCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_count: int = Field(default=16, ge=2, le=500)
    seed: int = 42
    epoch: int = Field(default=1, ge=0, lt=2**64)
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    timing_jitter: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate_jitter_vs_delay(self) -> ComparisonCreateRequest:
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        return self


class CustomTopologyNodeSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int = Field(ge=0, le=100000)
    label: str = Field(min_length=1, max_length=40)
    x: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    y: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _strip_label(self) -> CustomTopologyNodeSchema:
        cleaned = self.label.strip()
        if not cleaned:
            raise ValueError("Node label cannot be blank")
        self.label = cleaned
        return self


class CustomTopologyEdgeSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    u: int = Field(ge=0, le=100000)
    v: int = Field(ge=0, le=100000)


MAX_CUSTOM_TOPOLOGY_NODES = 100
MAX_CUSTOM_TOPOLOGY_EDGES = 1500


def _validate_custom_topology_graph(
    nodes: list[CustomTopologyNodeSchema],
    edges: list[CustomTopologyEdgeSchema],
    source_node_id: int,
    *,
    require_edge: bool,
) -> None:
    if len(nodes) < 2:
        raise ValueError("Custom topology requires at least 2 nodes")

    node_ids = [n.id for n in nodes]
    id_set = set(node_ids)
    if len(id_set) != len(node_ids):
        raise ValueError("Custom topology node IDs must be unique")

    if source_node_id not in id_set:
        raise ValueError(f"Source node {source_node_id} does not exist in nodes")

    if require_edge and len(edges) < 1:
        raise ValueError("Custom topology requires at least 1 connection to run a simulation")

    seen_edges: set[tuple[int, int]] = set()
    for edge in edges:
        if edge.u == edge.v:
            raise ValueError(f"Self-connection detected on node {edge.u}")
        if edge.u not in id_set or edge.v not in id_set:
            raise ValueError(f"Edge ({edge.u}, {edge.v}) references an unknown node ID")
        canonical = (min(edge.u, edge.v), max(edge.u, edge.v))
        if canonical in seen_edges:
            raise ValueError(f"Duplicate connection ({canonical[0]}, {canonical[1]})")
        seen_edges.add(canonical)


class CustomTopologyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    nodes: list[CustomTopologyNodeSchema] = Field(min_length=2, max_length=MAX_CUSTOM_TOPOLOGY_NODES)
    edges: list[CustomTopologyEdgeSchema] = Field(default_factory=list, max_length=MAX_CUSTOM_TOPOLOGY_EDGES)
    source_node_id: int = Field(default=0, ge=0, le=100000)

    @model_validator(mode="after")
    def _validate_topology(self) -> CustomTopologyCreateRequest:
        cleaned = self.name.strip()
        if not cleaned:
            raise ValueError("Topology name cannot be blank")
        self.name = cleaned
        _validate_custom_topology_graph(
            self.nodes,
            self.edges,
            self.source_node_id,
            require_edge=False,
        )
        return self


class CustomTopologyRecordResponse(BaseModel):
    topology_id: str
    name: str
    created_at: str
    node_count: int
    edge_count: int
    source_node_id: int
    nodes: list[CustomTopologyNodeSchema]
    edges: list[CustomTopologyEdgeSchema]


class CustomTopologyListResponse(BaseModel):
    topologies: list[CustomTopologyRecordResponse]


class CustomTopologySimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topology_name: str | None = Field(default=None, max_length=80)
    nodes: list[CustomTopologyNodeSchema] = Field(min_length=2, max_length=MAX_CUSTOM_TOPOLOGY_NODES)
    edges: list[CustomTopologyEdgeSchema] = Field(min_length=1, max_length=MAX_CUSTOM_TOPOLOGY_EDGES)
    source_node_id: int = Field(default=0, ge=0, le=100000)
    destination_node_id: int | None = Field(default=None, ge=0, le=100000)
    message_id: str | None = Field(default=None, max_length=64)
    payload_label: str | None = Field(default=None, max_length=120)
    scenario: ScenarioCode = "B0"
    seed: int = 11
    epoch: int = Field(default=1, ge=0, lt=2**64)
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    timing_jitter: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate_custom_sim(self) -> CustomTopologySimulationRequest:
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        _validate_custom_topology_graph(
            self.nodes,
            self.edges,
            self.source_node_id,
            require_edge=True,
        )
        if self.destination_node_id is not None and self.destination_node_id not in {
            n.id for n in self.nodes
        }:
            raise ValueError(f"Destination node {self.destination_node_id} does not exist in nodes")
        self.message_id = _normalize_optional_label(self.message_id)
        self.payload_label = _normalize_optional_label(self.payload_label)
        return self


class ObserverCustomSimulationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    created_at: str
    topology_name: str
    node_count: int
    scenario: ScenarioCode
    seed: int
    epoch: int
    ttl: int
    transmission_delay: float
    timing_jitter: float
    perspective: Literal["observer"] = "observer"


class ObserverCustomSimulationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    perspective: Literal["observer"] = "observer"
    runs: list[ObserverCustomSimulationSummary]


class EvaluatorCustomSimulationSummary(BaseModel):
    run_id: str
    created_at: str
    topology_name: str
    node_count: int
    edge_count: int
    scenario: ScenarioCode
    source_node_id: int
    destination_node_id: int | None = None
    message_id: str = ""
    payload_label: str | None = None
    seed: int
    epoch: int
    ttl: int
    transmission_delay: float
    timing_jitter: float
    perspective: Literal["evaluator_truth", "evaluator_overlay"]


class EvaluatorCustomSimulationListResponse(BaseModel):
    perspective: Literal["evaluator_truth", "evaluator_overlay"]
    runs: list[EvaluatorCustomSimulationSummary]


def _validate_custom_source_spec(
    *,
    custom_run_id: str | None,
    nodes: list[CustomTopologyNodeSchema] | None,
    edges: list[CustomTopologyEdgeSchema] | None,
    source_node_id: int | None,
) -> None:
    if custom_run_id is not None:
        cleaned = custom_run_id.strip()
        if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned:
            raise ValueError("Invalid custom_run_id")
        return
    if nodes is None or edges is None:
        raise ValueError("Provide either custom_run_id or explicit nodes and edges")
    resolved_source = int(source_node_id) if source_node_id is not None else nodes[0].id
    _validate_custom_topology_graph(nodes, edges, resolved_source, require_edge=True)


class CustomTopologyComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    custom_run_id: str | None = Field(default=None, max_length=64)
    nodes: list[CustomTopologyNodeSchema] | None = Field(
        default=None, min_length=2, max_length=MAX_CUSTOM_TOPOLOGY_NODES
    )
    edges: list[CustomTopologyEdgeSchema] | None = Field(
        default=None, min_length=1, max_length=MAX_CUSTOM_TOPOLOGY_EDGES
    )
    source_node_id: int | None = Field(default=None, ge=0, le=100000)
    seed: int = 11
    epoch: int = Field(default=1, ge=0, lt=2**64)
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    timing_jitter: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate(self) -> CustomTopologyComparisonRequest:
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        _validate_custom_source_spec(
            custom_run_id=self.custom_run_id,
            nodes=self.nodes,
            edges=self.edges,
            source_node_id=self.source_node_id,
        )
        return self


class CustomTopologyInvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    custom_run_id: str | None = Field(default=None, max_length=64)
    nodes: list[CustomTopologyNodeSchema] | None = Field(
        default=None, min_length=2, max_length=MAX_CUSTOM_TOPOLOGY_NODES
    )
    edges: list[CustomTopologyEdgeSchema] | None = Field(
        default=None, min_length=1, max_length=MAX_CUSTOM_TOPOLOGY_EDGES
    )
    source_node_id: int | None = Field(default=None, ge=0, le=100000)
    scenario: ScenarioCode = "B1"
    seed: int = 11
    epochs: list[int] = Field(
        default_factory=lambda: [0, 1, 2, 3, 4],
        min_length=2,
        max_length=24,
    )
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    timing_jitter: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    timing_tolerance: float = Field(default=0.45, ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate(self) -> CustomTopologyInvestigationRequest:
        if any(e < 0 or e >= 2**64 for e in self.epochs):
            raise ValueError("All epochs must satisfy 0 <= epoch < 2**64")
        if len(set(self.epochs)) != len(self.epochs):
            raise ValueError("Epochs must not contain duplicates")
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        _validate_custom_source_spec(
            custom_run_id=self.custom_run_id,
            nodes=self.nodes,
            edges=self.edges,
            source_node_id=self.source_node_id,
        )
        return self


class CustomTopologyTTLInferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    custom_run_id: str | None = Field(default=None, max_length=64)
    nodes: list[CustomTopologyNodeSchema] | None = Field(
        default=None, min_length=2, max_length=MAX_CUSTOM_TOPOLOGY_NODES
    )
    edges: list[CustomTopologyEdgeSchema] | None = Field(
        default=None, min_length=1, max_length=MAX_CUSTOM_TOPOLOGY_EDGES
    )
    source_node_id: int | None = Field(default=None, ge=0, le=100000)
    scenario: ScenarioCode = "B3"
    seed: int = 11
    epoch: int = Field(default=1, ge=0, lt=2**64)
    num_messages: int = Field(default=6, ge=1, le=12)
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    timing_jitter: float = Field(default=0.2, ge=0.0, allow_inf_nan=False)
    delay_padding: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    timing_seed: int = 1000
    workload_seed: int = 2000
    mode: TTLInferenceMode = "unique_candidate_only"
    max_parent_candidates: int | None = None

    @model_validator(mode="after")
    def _validate(self) -> CustomTopologyTTLInferenceRequest:
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        if self.mode == "unique_candidate_only":
            if self.max_parent_candidates is not None and self.max_parent_candidates != 1:
                raise ValueError("unique_candidate_only requires max_parent_candidates == 1")
        elif self.mode == "ambiguity_bounded":
            if self.max_parent_candidates is not None and self.max_parent_candidates < 1:
                raise ValueError("ambiguity_bounded requires max_parent_candidates >= 1")
        else:
            if self.max_parent_candidates is not None:
                raise ValueError("all_candidates does not accept max_parent_candidates")
        _validate_custom_source_spec(
            custom_run_id=self.custom_run_id,
            nodes=self.nodes,
            edges=self.edges,
            source_node_id=self.source_node_id,
        )
        return self


class CustomTopologyTimingSweepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    custom_run_id: str | None = Field(default=None, max_length=64)
    nodes: list[CustomTopologyNodeSchema] | None = Field(
        default=None, min_length=2, max_length=MAX_CUSTOM_TOPOLOGY_NODES
    )
    edges: list[CustomTopologyEdgeSchema] | None = Field(
        default=None, min_length=1, max_length=MAX_CUSTOM_TOPOLOGY_EDGES
    )
    source_node_id: int | None = Field(default=None, ge=0, le=100000)
    seed: int = 11
    timing_jitter: float = Field(default=0.2, ge=0.0, allow_inf_nan=False)
    tolerances: list[float] = Field(
        default_factory=lambda: [0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.45, 0.6, 0.8],
        min_length=1,
        max_length=32,
    )
    epochs: list[int] = Field(
        default_factory=lambda: [0, 1, 2, 3, 4],
        min_length=2,
        max_length=24,
    )
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate(self) -> CustomTopologyTimingSweepRequest:
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        if any((not math.isfinite(t)) or t < 0.0 for t in self.tolerances):
            raise ValueError("Tolerances must be finite and non-negative")
        if len(set(self.epochs)) != len(self.epochs) or any(e < 0 or e >= 2**64 for e in self.epochs):
            raise ValueError("Epochs must be unique integers in [0, 2**64)")
        _validate_custom_source_spec(
            custom_run_id=self.custom_run_id,
            nodes=self.nodes,
            edges=self.edges,
            source_node_id=self.source_node_id,
        )
        return self


# Explicit upper bounds aligned with Phase 5A workload protections:
# max 24 epochs (23 cross-epoch transitions) and max 32 timing tolerances
# prevent excessive synchronous SimPy/correlation loops while supporting defaults cleanly.
MAX_IDENTITY_EPOCHS = 24
MAX_TIMING_SWEEP_EPOCHS = 24
MAX_TIMING_SWEEP_TOLERANCES = 32


class IdentityInvestigationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioCode = "B1"
    node_count: int = Field(default=16, ge=2, le=500)
    seed: int = 11
    epochs: list[int] = Field(
        default_factory=lambda: [0, 1, 2, 3, 4],
        min_length=2,
        max_length=MAX_IDENTITY_EPOCHS,
    )
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    timing_jitter: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    timing_tolerance: float = Field(default=0.45, ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate_epochs_and_jitter(self) -> IdentityInvestigationCreateRequest:
        if any(e < 0 or e >= 2**64 for e in self.epochs):
            raise ValueError("All epochs must satisfy 0 <= epoch < 2**64")
        if len(set(self.epochs)) != len(self.epochs):
            raise ValueError("Epochs must not contain duplicates")
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        return self


class TimingSweepCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_count: int = Field(default=30, ge=2, le=500)
    seed: int = 11
    timing_jitter: float = Field(default=0.2, ge=0.0, allow_inf_nan=False)
    tolerances: list[float] = Field(
        default_factory=lambda: [0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.45, 0.6, 0.8],
        min_length=1,
        max_length=MAX_TIMING_SWEEP_TOLERANCES,
    )
    epochs: list[int] = Field(
        default_factory=lambda: [0, 1, 2, 3, 4],
        min_length=2,
        max_length=MAX_TIMING_SWEEP_EPOCHS,
    )
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate_bounds(self) -> TimingSweepCreateRequest:
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        if any((not math.isfinite(t)) or t < 0.0 for t in self.tolerances):
            raise ValueError("Tolerances must be finite and non-negative")
        if len(set(self.epochs)) != len(self.epochs) or any(e < 0 or e >= 2**64 for e in self.epochs):
            raise ValueError("Epochs must be unique integers in [0, 2**64)")
        return self


MAX_CUSTOM_STUDY_NODE_COUNTS = 12
MAX_CUSTOM_STUDY_SEEDS = 20
MAX_CUSTOM_STUDY_JITTERS = 12
MAX_CUSTOM_STUDY_EPOCHS = 24
# Bounds len(node_counts) * len(seeds) * len(timing_jitters).
# Canonical multi-seed suite uses 3 sizes * 5 seeds * 2 jitters = 30 grid points.
MAX_CUSTOM_STUDY_GRID_STEPS = 60


class CustomStudyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_counts: list[int] = Field(
        default_factory=lambda: [10],
        min_length=1,
        max_length=MAX_CUSTOM_STUDY_NODE_COUNTS,
    )
    seeds: list[int] = Field(
        default_factory=lambda: [11],
        min_length=1,
        max_length=MAX_CUSTOM_STUDY_SEEDS,
    )
    timing_jitters: list[float] = Field(
        default_factory=lambda: [0.0],
        min_length=1,
        max_length=MAX_CUSTOM_STUDY_JITTERS,
    )
    epochs: list[int] = Field(
        default_factory=lambda: [0, 1, 2, 3, 4],
        min_length=2,
        max_length=MAX_CUSTOM_STUDY_EPOCHS,
    )
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    approximate_timing_tolerance: float = Field(default=0.45, ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate_custom_study(self) -> CustomStudyCreateRequest:
        if any(n < 2 or n > 500 for n in self.node_counts) or len(set(self.node_counts)) != len(self.node_counts):
            raise ValueError("node_counts must be unique integers in [2, 500]")
        if any((not math.isfinite(j)) or j < 0.0 or j > self.transmission_delay for j in self.timing_jitters):
            raise ValueError("Every timing_jitter must satisfy 0 <= jitter <= transmission_delay")
        if len(set(self.epochs)) != len(self.epochs) or any(e < 0 or e >= 2**64 for e in self.epochs):
            raise ValueError("Epochs must be unique integers in [0, 2**64)")
        total_grid = len(self.node_counts) * len(self.seeds) * len(self.timing_jitters)
        if total_grid > MAX_CUSTOM_STUDY_GRID_STEPS:
            raise ValueError(
                f"Requested custom study grid ({total_grid} steps) exceeds maximum allowed limit "
                f"({MAX_CUSTOM_STUDY_GRID_STEPS} steps across node_counts x seeds x timing_jitters)"
            )
        return self


# ---------------------------------------------------------------------------
# Resource Creation Receipts
# ---------------------------------------------------------------------------


class SimulationCreatedResponse(BaseModel):
    run_id: str
    created_at: str
    cached: bool
    config: SimulationCreateRequest


class ComparisonCreatedResponse(BaseModel):
    comparison_id: str
    created_at: str
    cached: bool
    config: ComparisonCreateRequest


class IdentityInvestigationCreatedResponse(BaseModel):
    investigation_id: str
    created_at: str
    cached: bool
    config: IdentityInvestigationCreateRequest


class TimingSweepCreatedResponse(BaseModel):
    sweep_id: str
    created_at: str
    cached: bool
    config: TimingSweepCreateRequest


# ---------------------------------------------------------------------------
# Observer-Scoped Models (extra="forbid" prevents accidental field leaks)
# ---------------------------------------------------------------------------


class ObserverAnnouncement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity: str
    epoch: int
    protocol_version: int | None = None
    announcement_id: str | None = None
    neighbours: list[str] | None = None

    @model_serializer
    def _serialize_minimal(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "identity": self.identity,
            "epoch": self.epoch,
        }
        if self.protocol_version is not None:
            out["protocol_version"] = self.protocol_version
        if self.announcement_id is not None:
            out["announcement_id"] = self.announcement_id
        if self.neighbours is not None:
            out["neighbours"] = self.neighbours
        return out


class ObserverNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot: int
    x: float
    y: float
    visible_id: str
    short_id: str
    tx_count: int
    announcement: ObserverAnnouncement | None = None


class ObserverTransmissionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_idx: int
    sender_slot: int
    sender_visible: str
    ttl: int
    time: float
    message_id: str


class ObserverTelemetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observed_nodes: int
    inferred_link_count: int
    observed_tx_count: int
    disclosure_mode: Literal["ordinary_list", "minimum_disclosure_token"]


class ObserverSimulationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    perspective: Literal["observer"] = "observer"
    config: ObserverSimulationConfig
    nodes: list[ObserverNode]
    announcements: list[ObserverAnnouncement]
    inferred_edges: list[tuple[int, int]]
    selected_edge: tuple[int, int] | None = None
    transmissions: list[ObserverTransmissionEvent]
    telemetry: ObserverTelemetry


class ObserverTraceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    perspective: Literal["observer"] = "observer"
    disclosure_mode: Literal["ordinary_list", "minimum_disclosure_token"]
    total_events: int
    transmissions: list[ObserverTransmissionEvent]
    announcements: list[ObserverAnnouncement]


# ---------------------------------------------------------------------------
# Evaluator-Scoped Models
# ---------------------------------------------------------------------------


class EvaluatorNode(BaseModel):
    id: int
    x: float
    y: float
    degree: int
    visible_id: str
    short_id: str
    delivered: bool
    delivery_time: float | None = None
    neighbours: list[int]
    inferred_neighbours: list[int]
    tx_count: int
    announcement: dict[str, Any] | None = None


class EvaluatorEdgeClassification(BaseModel):
    u: int
    v: int
    status: Literal["tp", "fp", "fn", "truth"]


class EvaluatorTransmissionEvent(BaseModel):
    event_idx: int
    sender: int
    receiver: int
    sender_visible: str
    ttl: int
    time: float
    delivery_time: float | None = None
    message_id: str


class EvaluatorJourneyEvent(BaseModel):
    seq: int
    event_type: Literal["transmission", "reception", "forwarding", "suppression", "delivery"]
    message_id: str
    node: int
    sender: int
    receiver: int | None = None
    sender_visible: str
    ttl: int
    time: float
    is_destination: bool = False


class EvaluatorSimulationResponse(BaseModel):
    run_id: str
    perspective: Literal["evaluator_truth", "evaluator_overlay"]
    source_id: int = 0
    destination_id: int | None = None
    destination_reached: bool | None = None
    destination_delivery_time: float | None = None
    message_id: str = ""
    payload_label: str | None = None
    first_arrival_parent: dict[int, int] = Field(default_factory=dict)
    first_arrival_tree_edges: list[tuple[int, int]] = Field(default_factory=list)
    journey_events: list[EvaluatorJourneyEvent] = Field(default_factory=list)
    config: SimulationCreateRequest
    nodes: list[EvaluatorNode]
    ground_truth_edges: list[tuple[int, int]]
    inferred_edges: list[tuple[int, int]]
    edge_classifications: list[EvaluatorEdgeClassification]
    selected_edge: tuple[int, int] | None = None
    transmissions: list[EvaluatorTransmissionEvent]
    metrics: dict[str, Any]
    delivery_ratio: float
    latency_stats: dict[str, Any]
    overhead: dict[str, Any]
    duplicate_drops: int


class EvaluatorTraceResponse(BaseModel):
    run_id: str
    perspective: Literal["evaluator_truth", "evaluator_overlay"]
    total_events: int
    transmissions: list[EvaluatorTransmissionEvent]
    announcements: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Comparison, Identity Investigation, Timing Sweep, Custom Studies, Datasets
# ---------------------------------------------------------------------------


class ObserverComparisonResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comparison_id: str
    perspective: Literal["observer"] = "observer"
    config: ComparisonCreateRequest
    scenarios: dict[ScenarioCode, ObserverSimulationResponse]


class EvaluatorComparisonResponse(BaseModel):
    comparison_id: str
    perspective: Literal["evaluator_truth", "evaluator_overlay"]
    config: ComparisonCreateRequest
    summary: list[dict[str, Any]]
    scenarios: dict[ScenarioCode, EvaluatorSimulationResponse]


class IdentitySignatureEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visible_id: str
    tx_count: int
    ttl_sequence: list[int]
    timestamps: list[float]
    intervals: list[float]


class ObserverEpochTimeline(BaseModel):
    model_config = ConfigDict(extra="forbid")

    epoch: int
    observed_events: list[dict[str, Any]]
    signatures: list[IdentitySignatureEvidence]


class ObserverTransitionPredictions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous_epoch: int
    current_epoch: int
    direct_predicted_links: list[tuple[str, str]]
    exact_predicted_links: list[tuple[str, str]]
    approximate_predicted_links: list[tuple[str, str]]


class ObserverIdentityInvestigationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation_id: str
    perspective: Literal["observer"] = "observer"
    config: IdentityInvestigationCreateRequest
    epochs: list[ObserverEpochTimeline]
    transitions: list[ObserverTransitionPredictions]


class EvaluatorAttackMetrics(BaseModel):
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float


class EvaluatorTransitionResult(BaseModel):
    previous_epoch: int
    current_epoch: int
    direct_predicted_links: list[tuple[str, str]]
    exact_predicted_links: list[tuple[str, str]]
    approximate_predicted_links: list[tuple[str, str]]
    true_links: list[tuple[str, str]]
    direct_metrics: EvaluatorAttackMetrics
    exact_metrics: EvaluatorAttackMetrics
    approximate_metrics: EvaluatorAttackMetrics


class EvaluatorEpochDetail(BaseModel):
    epoch: int
    observed_events: list[dict[str, Any]]
    signatures: list[IdentitySignatureEvidence]
    identity_to_node: dict[str, int]


class EvaluatorIdentityInvestigationResponse(BaseModel):
    investigation_id: str
    perspective: Literal["evaluator_truth", "evaluator_overlay"]
    config: IdentityInvestigationCreateRequest
    epochs: list[EvaluatorEpochDetail]
    transitions: list[EvaluatorTransitionResult]


class TimingSweepResponse(BaseModel):
    sweep_id: str
    config: TimingSweepCreateRequest
    rows: list[dict[str, Any]]


class CustomStudyJobResponse(BaseModel):
    job_id: str
    state: Literal["queued", "running", "completed", "failed"]
    completed_steps: int
    total_steps: int
    status_message: str
    run_id: str | None = None
    error: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"]
    engine_ready: bool
    datasets_valid: int
    datasets_total: int
    total_records: int
    custom_run_count: int


# ---------------------------------------------------------------------------
# Stage 3 TTL-Causality Inference (POST/GET /api/v1/ttl-inference)
# ---------------------------------------------------------------------------


class TTLInferenceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioCode = "B3"
    node_count: int = Field(default=16, ge=2, le=100)
    seed: int = 11
    epoch: int = Field(default=1, ge=0, lt=2**64)
    num_messages: int = Field(default=6, ge=1, le=12)
    ttl: int = Field(default=10, ge=0, le=1000)
    transmission_delay: float = Field(default=1.0, ge=0.0, allow_inf_nan=False)
    timing_jitter: float = Field(default=0.2, ge=0.0, allow_inf_nan=False)
    delay_padding: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    extra_edge_probability: float = Field(default=0.15, ge=0.0, le=1.0, allow_inf_nan=False)
    timing_seed: int = 1000
    workload_seed: int = 2000
    mode: TTLInferenceMode = "unique_candidate_only"
    max_parent_candidates: int | None = None

    @model_validator(mode="after")
    def _validate_ttl_inference(self) -> TTLInferenceCreateRequest:
        if self.timing_jitter > self.transmission_delay:
            raise ValueError("timing_jitter cannot exceed transmission_delay")
        if self.mode == "unique_candidate_only":
            if self.max_parent_candidates is not None and self.max_parent_candidates != 1:
                raise ValueError("unique_candidate_only requires max_parent_candidates == 1")
        elif self.mode == "ambiguity_bounded":
            if self.max_parent_candidates is not None and self.max_parent_candidates < 1:
                raise ValueError("ambiguity_bounded requires max_parent_candidates >= 1")
        else:
            if self.max_parent_candidates is not None:
                raise ValueError("all_candidates does not accept max_parent_candidates")
        return self


class TTLInferenceCreatedResponse(BaseModel):
    inference_id: str
    created_at: str
    cached: bool
    config: TTLInferenceCreateRequest


class ObserverTTLDiagnostics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluated_child_events: int
    no_candidate_events: int
    unique_candidate_events: int
    ambiguous_events: int
    mean_candidate_set_size: float
    max_candidate_set_size: int
    unique_candidate_fraction: float


class ObserverTTLCandidateObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: str
    child_slot: int
    child_visible: str
    child_ttl: int
    child_time: float
    candidate_parent_slots: list[int]
    candidate_parents: list[str]
    candidate_count: int


class ObserverTTLCandidateEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    u_slot: int
    v_slot: int
    u_visible: str
    v_visible: str
    support: int
    fractional_weight: float
    supporting_observation_indices: list[int]


class ObserverTTLScenarioView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioCode
    disclosure_mode: Literal["ordinary_list", "minimum_disclosure_token"]
    observed_nodes: int
    observed_tx_count: int
    observed_announcements: int
    nodes: list[ObserverNode]
    announcements: list[ObserverAnnouncement]
    transmissions: list[ObserverTransmissionEvent]
    resolved_max_parent_candidates: int | None
    min_delay: float
    max_delay: float
    diagnostics: ObserverTTLDiagnostics
    candidate_observations: list[ObserverTTLCandidateObservation]
    candidate_edges: list[ObserverTTLCandidateEdge]
    announcement_inferred_edges: list[tuple[int, int]]
    selected_edge: tuple[int, int] | None = None


class ObserverTTLInferenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inference_id: str
    perspective: Literal["observer"] = "observer"
    config: TTLInferenceCreateRequest
    scenarios: dict[ScenarioCode, ObserverTTLScenarioView]


class EvaluatorTTLTargetMetrics(BaseModel):
    target: TTLInferenceTarget
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float
    jaccard: float
    inferred_edge_count: int
    target_edge_count: int


class EvaluatorAnnouncementMetrics(BaseModel):
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float
    jaccard: float


class EvaluatorTTLTargetView(BaseModel):
    target: TTLInferenceTarget
    target_edges: list[tuple[int, int]]
    edge_classifications: list[EvaluatorEdgeClassification]
    metrics: EvaluatorTTLTargetMetrics


class EvaluatorTTLCandidateEdge(BaseModel):
    u: int
    v: int
    u_visible: str
    v_visible: str
    support: int
    fractional_weight: float
    supporting_observation_indices: list[int]


class EvaluatorTTLCandidateObservation(BaseModel):
    message_id: str
    child_id: int
    child_visible: str
    child_ttl: int
    child_time: float
    candidate_parent_ids: list[int]
    candidate_parents: list[str]
    candidate_count: int
    true_first_arrival_parent: int | None = None


class EvaluatorTTLNode(BaseModel):
    id: int
    x: float
    y: float
    degree: int
    visible_id: str
    short_id: str
    tx_count: int
    neighbours: list[int]
    candidate_neighbours: list[int]
    announcement: dict[str, Any] | None = None


class EvaluatorTTLScenarioView(BaseModel):
    scenario: ScenarioCode
    nodes: list[EvaluatorTTLNode]
    identity_to_node: dict[str, int]
    resolved_max_parent_candidates: int | None
    min_delay: float
    max_delay: float
    diagnostics: ObserverTTLDiagnostics
    candidate_observations: list[EvaluatorTTLCandidateObservation]
    candidate_edges: list[EvaluatorTTLCandidateEdge]
    first_arrival_target: EvaluatorTTLTargetView
    physical_target: EvaluatorTTLTargetView
    announcement_only_metrics: EvaluatorAnnouncementMetrics
    selected_edge: tuple[int, int] | None = None


class EvaluatorTTLInferenceResponse(BaseModel):
    inference_id: str
    perspective: Literal["evaluator_truth", "evaluator_overlay"]
    config: TTLInferenceCreateRequest
    scenarios: dict[ScenarioCode, EvaluatorTTLScenarioView]
