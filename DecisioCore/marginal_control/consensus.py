from __future__ import annotations

from dataclasses import dataclass, field
from dataclasses import replace
from typing import Any

from .boundary import (
    Boundary,
    Margin
)


@dataclass(frozen=True)
class ConsensusFragment:
    """Consensus fragment carried by one or more boundaries on margins.

    Design alignment:
        A global consensus is gradually formed by fusing fragments from multiple
        decision nodes. DecisioCore stores the fragment as solver-agnostic
        metadata plus boundaries; the engine-facing translation still happens
        through marginal_control boundary payloads.
    """

    id: str
    boundaries: tuple[Boundary, ...] = field(default_factory=tuple)
    priority: int = 0
    source: str = "local"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("ConsensusFragment.id must not be empty")
        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "boundaries", tuple(self.boundaries or ()))
        object.__setattr__(self, "priority", int(self.priority))
        object.__setattr__(self, "source", str(self.source or "local"))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "boundaries": [boundary.to_dict() for boundary in self.boundaries],
            "priority": self.priority,
            "source": self.source,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class BalanceAssessment:
    """Reachability-based decision-balance assessment."""

    scope: str
    balanced: bool
    status: str
    reachable_count: int
    unreachable_count: int
    unknown_count: int
    bottlenecks: tuple[str, ...] = field(default_factory=tuple)
    records: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "balanced": self.balanced,
            "status": self.status,
            "reachable_count": self.reachable_count,
            "unreachable_count": self.unreachable_count,
            "unknown_count": self.unknown_count,
            "bottlenecks": list(self.bottlenecks),
            "records": [dict(record) for record in self.records],
        }


class ConsensusManager:
    """Consensus utilities for fusion, bottleneck detection and balance checks.

    This layer is intentionally lower than ``objective_system``. It can carry
    expert rules, risk appetite, local control ranges, or opaque linear
    expressions as boundaries on margins. The meaning of those expressions is
    owned by the defining node or decision maker; objective_system may later
    wrap them in business-friendly templates.
    """

    def fuse_fragments(
        self,
        fragments: list[ConsensusFragment | dict[str, Any]],
        *,
        strategy: str = "priority",
    ) -> dict[str, Any]:
        """Fuse consensus fragments into one boundary payload.

        Supported strategies are deliberately simple:
        - ``priority``: higher priority fragment wins for the same boundary key.
        - ``latest``: later fragment wins for the same boundary key.
        - ``merge``: keep the tightest interval for the same boundary key.

        A Margin may carry multiple Boundary objects. Boundaries with explicit
        ``id``, ``expression_key`` or ``group_id`` are fused independently; a
        boundary without explicit identity keeps the legacy ``margin_id`` key.
        """

        normalized = [self._coerce_fragment(item) for item in fragments]
        strategy_key = str(strategy or "priority").lower()
        if strategy_key not in {"priority", "latest", "merge"}:
            raise ValueError(f"Unsupported consensus fusion strategy: {strategy}")

        boundary_map: dict[str, Boundary] = {}
        audit: list[dict[str, Any]] = []
        for order, fragment in enumerate(normalized):
            for boundary in fragment.boundaries:
                boundary_key = self._boundary_key(boundary)
                before = boundary_map.get(boundary_key)
                selected = self._select_boundary(
                    before,
                    boundary,
                    fragment=fragment,
                    order=order,
                    strategy=strategy_key,
                )
                boundary_map[boundary_key] = selected
                audit.append({
                    "event": "fuse_boundary",
                    "strategy": strategy_key,
                    "fragment": fragment.id,
                    "boundary_key": boundary_key,
                    "margin_id": boundary.margin_id,
                    "selected": selected.to_dict(),
                    "replaced": before.to_dict() if before is not None else None,
                })

        boundaries_by_margin: dict[str, list[dict[str, Any]]] = {}
        for boundary_key, boundary in sorted(boundary_map.items()):
            payload = boundary.to_dict()
            payload.setdefault("metadata", {})
            payload["metadata"] = {
                **dict(payload.get("metadata", {}) or {}),
                "boundary_key": boundary_key,
            }
            boundaries_by_margin.setdefault(boundary.margin_id, []).append(payload)

        return {
            "schema": "DecisioCore.marginal_control.consensus.v1",
            "strategy": strategy_key,
            "fragments": [fragment.to_dict() for fragment in normalized],
            "boundaries": {
                boundary_key: boundary.to_dict()
                for boundary_key, boundary in sorted(boundary_map.items())
            },
            "boundaries_by_margin": boundaries_by_margin,
            "audit_trace": audit,
        }

    def detect_bottleneck(
        self,
        margins: list[Margin],
        engine: Any,
        *,
        threshold: float = 0.0,
    ) -> Margin | None:
        """
        Detect the highest-violation margin using non-invasive engine protocols.
        """

        best_margin: Margin | None = None
        best_score = threshold
        for margin in margins:
            metrics = self._margin_metrics(margin, engine)
            if metrics is None:
                continue

            score = self._score(metrics)
            if score > best_score:
                best_score = score
                best_margin = margin

        return best_margin

    def detect_boundary_bottlenecks(
        self,
        boundaries: list[Boundary] | tuple[Boundary, ...],
        engine: Any = None,
    ) -> list[dict[str, Any]]:
        """Detect bottleneck candidates from unreachable boundaries."""

        bottlenecks = []
        for boundary in boundaries:
            record = self._boundary_reachability(boundary, engine)
            if record["status"] == "unreachable":
                bottlenecks.append({
                    "margin_id": boundary.margin_id,
                    "boundary": boundary.to_dict(),
                    "reachability": record,
                    "reason": "boundary_unreachable",
                })

        return bottlenecks

    def assess_balance(
        self,
        boundaries: list[Boundary] | tuple[Boundary, ...],
        engine: Any = None,
        *,
        scope: str = "global",
        bottleneck_margin_ids: list[str] | tuple[str, ...] | None = None,
    ) -> BalanceAssessment:
        """Assess decision balance using boundary reachability.

        Design alignment:
            Decision balance means all bottleneck-related boundaries are
            reachable. Global balance means all boundaries are reachable. Unknown
            reachability is not treated as balanced because it cannot prove that
            a consensus fragment is safe to execute.
        """

        selected_ids = set(str(item) for item in (bottleneck_margin_ids or ()))
        selected = [
            boundary for boundary in boundaries
            if not selected_ids or boundary.margin_id in selected_ids
        ]
        records = [
            self._boundary_reachability(
                boundary, engine
            ) for boundary in selected
        ]
        reachable = sum(
            1 for record in records if record["status"] == "reachable"
        )
        unreachable = sum(
            1 for record in records if record["status"] == "unreachable"
        )
        unknown = sum(
            1 for record in records if record["status"] == "unknown"
        )
        bottlenecks = tuple(
            record["margin_id"] for record in records
            if record["status"] == "unreachable"
        )
        balanced = bool(selected) and unreachable == 0 and unknown == 0
        if balanced:
            status = "balanced"
        elif unreachable:
            status = "unbalanced"
        else:
            status = "unknown"

        return BalanceAssessment(
            scope=str(scope or "global"),
            balanced=balanced,
            status=status,
            reachable_count=reachable,
            unreachable_count=unreachable,
            unknown_count=unknown,
            bottlenecks=bottlenecks,
            records=tuple(records),
        )

    def interactive_calibrate(
            self, decision_maker_input: Any
    ) -> dict[str, Any]:
        """Pure computation boundary calibration; no blocking user interaction."""

        if not isinstance(decision_maker_input, dict):
            raise TypeError("decision_maker_input must be a dictionary")

        boundary = decision_maker_input.get("boundary")
        if isinstance(boundary, dict):
            boundary = Boundary(**boundary)

        if not isinstance(boundary, Boundary):
            raise ValueError(
                "decision_maker_input requires a Boundary or boundary dictionary"
            )

        feedback = str(decision_maker_input.get("feedback", "accept")).lower()
        step = float(decision_maker_input.get("step", 0.1))
        if step < 0:
            raise ValueError("step must be non-negative")

        lower = boundary.lower_bound
        upper = boundary.upper_bound
        audit = [
            {
                "event": "input",
                "boundary": boundary.to_dict(),
                "feedback": feedback,
                "step": step
            }
        ]

        width = upper - lower
        delta = min(width / 2, step)
        if feedback in {
                "accept", "accepted", "ok", "满意"
        } or width == 0 or delta == 0:
            calibrated = boundary
        elif feedback in {"too_high", "high", "upper", "偏高"}:
            calibrated = replace(boundary, upper_bound=max(lower, upper - delta))
        elif feedback in {"too_low", "low", "lower", "偏低"}:
            calibrated = replace(boundary, lower_bound=min(upper, lower + delta))
        elif feedback in {"widen", "relax", "放宽"}:
            calibrated = replace(
                boundary, lower_bound=lower - delta, upper_bound=upper + delta
            )
        else:
            raise ValueError(f"Unsupported calibration feedback: {feedback}")

        audit.append({"event": "calibrated", "boundary": calibrated.to_dict()})

        return {
            "boundary": calibrated,
            "boundary_dict": calibrated.to_dict(),
            "audit_trace": audit,
        }

    def _margin_metrics(
            self,
            margin: Margin,
            engine: Any
    ) -> dict[str, Any] | None:
        if hasattr(engine, "analyze_margin"):
            metrics = engine.analyze_margin(margin)
            return metrics if isinstance(metrics, dict) else None

        if hasattr(engine, "get_margin_metrics"):
            metrics = engine.get_margin_metrics(margin.id)
            return metrics if isinstance(metrics, dict) else None

        return None

    def _score(self, metrics: dict[str, Any]) -> float:
        for key in ("violation", "score", "load", "penalty", "risk"):
            if key in metrics:
                try:
                    return float(metrics[key])
                except (TypeError, ValueError):
                    return 0.0

        return 0.0

    def _coerce_fragment(
            self,
            item: ConsensusFragment | dict[str, Any]
    ) -> ConsensusFragment:
        if isinstance(item, ConsensusFragment):
            return item

        if not isinstance(item, dict):
            raise TypeError("consensus fragment must be ConsensusFragment or dict")

        boundaries = []
        for boundary in item.get("boundaries", ()) or ():
            if isinstance(boundary, Boundary):
                boundaries.append(boundary)
            elif isinstance(boundary, dict):
                boundaries.append(Boundary(**boundary))
            else:
                raise TypeError("fragment boundary must be Boundary or dict")

        return ConsensusFragment(
            id=str(item.get("id") or item.get("name") or "fragment"),
            boundaries=tuple(boundaries),
            priority=int(item.get("priority", 0)),
            source=str(item.get("source", "local")),
            metadata=dict(item.get("metadata", {}) or {}),
        )

    def _boundary_key(self, boundary: Boundary) -> str:
        """Return the fusion key for a boundary on a Margin.

        The same Margin can carry multiple boundary expressions, for example a
        capacity Margin may simultaneously carry an OEE boundary and a labor
        overtime boundary. Explicit boundary identity keeps those expressions
        separate; missing identity falls back to the legacy margin-level key.
        """

        for key in (boundary.id, boundary.expression_key, boundary.group_id):
            if str(key).strip():
                return f"{boundary.margin_id}::{key}"

        return boundary.margin_id

    def _select_boundary(
        self,
        current: Boundary | None,
        candidate: Boundary,
        *,
        fragment: ConsensusFragment,
        order: int,
        strategy: str,
    ) -> Boundary:
        candidate_metadata = {
            **dict(candidate.metadata),
            "consensus_fragment": fragment.id,
            "consensus_priority": fragment.priority,
            "consensus_order": order,
        }
        candidate = replace(candidate, metadata=candidate_metadata)
        if current is None:
            return candidate

        if strategy == "latest":
            return candidate

        if strategy == "priority":
            current_priority = int(current.metadata.get("consensus_priority", 0))
            return candidate if fragment.priority >= current_priority else current

        lower = max(current.lower_bound, candidate.lower_bound)
        upper = min(current.upper_bound, candidate.upper_bound)
        if lower > upper:
            return replace(
                candidate,
                lower_bound=lower,
                upper_bound=lower,
                metadata={
                    **candidate_metadata,
                    "merge_conflict": True,
                    "message": "Consensus interval intersection is empty; collapsed to lower bound for explicit review.",
                },
            )

        return replace(
            candidate,
            lower_bound=lower,
            upper_bound=upper,
            metadata={
                **candidate_metadata,
                "merged_from": [current.to_dict(), candidate.to_dict()],
            },
        )

    def _boundary_reachability(
        self,
        boundary: Boundary,
        engine: Any = None,
    ) -> dict[str, Any]:
        status = "unknown"
        evidence: Any = None
        if engine is not None:
            if hasattr(engine, "is_boundary_reachable"):
                evidence = engine.is_boundary_reachable(boundary)
            elif hasattr(engine, "check_boundary_reachability"):
                evidence = engine.check_boundary_reachability(boundary)

        if evidence is None:
            evidence = boundary.metadata.get(
                "reachable",
                boundary.metadata.get("reachability"),
            )

        if isinstance(evidence, dict):
            raw = evidence.get("status", evidence.get("reachable"))
        else:
            raw = evidence

        if isinstance(raw, bool):
            status = "reachable" if raw else "unreachable"
        elif raw is not None:
            raw_text = str(raw).lower()
            if raw_text in {"reachable", "ok", "true", "1", "可达"}:
                status = "reachable"
            elif raw_text in {"unreachable", "failed", "false", "0", "不可达"}:
                status = "unreachable"

        return {
            "margin_id": boundary.margin_id,
            "boundary_id": boundary.id,
            "expression_key": boundary.expression_key,
            "group_id": boundary.group_id,
            "status": status,
            "evidence": evidence,
            "boundary": boundary.to_dict(),
        }
