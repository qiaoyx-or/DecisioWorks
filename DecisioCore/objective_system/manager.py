from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Literal

from .models import (
    DecisionFactor,
    FactorStatus
)


ConflictPolicy = Literal["error", "replace"]


class DecisionFactorManager:
    """Lifecycle manager for objective-system decision factors.

    Design alignment: this class is the registration/query/setting/cleanup
    module for decision factors. It also keeps a compact audit trail so target
    reconstruction can be explained after template switches or weight changes.
    """

    def __init__(self) -> None:
        self._factors: dict[str, DecisionFactor] = {}
        self._audit_log: list[dict[str, Any]] = []

    def register(
            self,
            factor: DecisionFactor,
            *,
            on_conflict: ConflictPolicy = "error",
            actor: str = "system",
            reason: str = "register",
    ) -> DecisionFactor:
        factor = DecisionFactor.from_config(factor)
        before = self._factors.get(factor.id)
        if before is not None:
            if on_conflict == "error":
                raise ValueError(f"Factor {factor.id} already exists")

            if on_conflict != "replace":
                raise ValueError(f"Unsupported conflict policy: {on_conflict}")

        self._factors[factor.id] = factor
        self._record(
            "register" if before is None else "replace",
            factor=factor,
            before=before,
            actor=actor,
            reason=reason,
        )

        return factor

    def exists(self, factor_id: str) -> bool:
        return factor_id in self._factors

    def get(self, factor_id: str) -> DecisionFactor:
        try:
            return self._factors[factor_id]
        except KeyError as exc:
            raise ValueError(f"Factor {factor_id} not found") from exc

    def query_all(self) -> list[DecisionFactor]:
        return [
            self._factors[key] for key in sorted(self._factors)
        ]

    def query_by_status(
            self,
            status: FactorStatus
    ) -> list[DecisionFactor]:
        status = status if isinstance(
            status, FactorStatus
        ) else FactorStatus(str(status).upper())

        return [
            factor for factor in self.query_all() if factor.status == status
        ]

    def query_enabled(self) -> list[DecisionFactor]:
        return self.query_by_status(FactorStatus.ENABLED)

    def update_factor(
        self,
        factor_id: str,
        status: FactorStatus | None = None,
        weight: float | None = None,
        *,
        name: str | None = None,
        expected_version: int | None = None,
        actor: str = "system",
        reason: str = "update",
    ) -> DecisionFactor:
        old_factor = self.get(factor_id)
        if expected_version is not None and old_factor.version != expected_version:
            raise ValueError(
                f"Factor {factor_id} version mismatch: expected {expected_version}, actual {old_factor.version}"
            )

        new_factor = replace(
            old_factor,
            name=name if name is not None else old_factor.name,
            status=status if status is not None else old_factor.status,
            weight=float(weight) if weight is not None else old_factor.weight,
            version=old_factor.version + 1,
        )
        self._factors[factor_id] = new_factor
        self._record(
            "update",
            factor=new_factor,
            before=old_factor,
            actor=actor,
            reason=reason,
        )

        return new_factor

    def apply_normalization(
            self,
            normalized_factors: list[DecisionFactor],
            *,
            reason: str = "weight_governance",
    ) -> None:
        """Write solver-facing factor weights back to the manager."""

        before_by_id = dict(self._factors)
        for factor in normalized_factors:
            if factor.id not in self._factors:
                raise ValueError(
                    f"Cannot normalize unknown factor: {factor.id}"
                )
            self._factors[factor.id] = factor

        self._audit_log.append({
            "sequence": len(self._audit_log) + 1,
            "timestamp": _utc_now(),
            "action": "normalize",
            "factor_id": None,
            "factor_name": None,
            "actor": "system",
            "reason": reason,
            "before": {
                factor_id: factor.normalized_weight
                for factor_id, factor in before_by_id.items()
            },
            "after": {
                factor.id: factor.normalized_weight
                for factor in normalized_factors
            },
        })

    def remove_factor(
            self,
            factor_id: str,
            *,
            missing_ok: bool = True,
            actor: str = "system",
            reason: str = "cleanup",
    ) -> DecisionFactor | None:
        if factor_id not in self._factors:
            if missing_ok:
                return None

            raise ValueError(f"Factor {factor_id} not found")

        factor = self._factors.pop(factor_id)
        self._record(
            "remove",
            factor=factor,
            before=factor,
            actor=actor,
            reason=reason,
        )
        return factor

    def clear(self, *, actor: str = "system", reason: str = "clear") -> None:
        factor_count = len(self._factors)
        self._factors.clear()
        self._audit_log.append({
            "sequence": len(self._audit_log) + 1,
            "timestamp": _utc_now(),
            "action": "clear",
            "factor_id": None,
            "factor_name": None,
            "actor": actor,
            "reason": reason,
            "before": {"factor_count": factor_count},
            "after": {"factor_count": 0},
        })

    def audit_log(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        if limit is None:
            return [dict(item) for item in self._audit_log]
        return [dict(item) for item in self._audit_log[-int(limit):]]

    def snapshot(self) -> dict[str, object]:
        factors = self.query_all()

        return {
            "factor_count": len(factors),
            "enabled_factor_count": sum(
                1 for factor in factors if factor.is_enabled
            ),
            "audit_log_count": len(self._audit_log),
            "latest_audit": self.audit_log(limit=5),
            "factors": [factor.to_dict() for factor in factors],
        }

    def _record(
            self,
            action: str,
            *,
            factor: DecisionFactor,
            before: DecisionFactor | None = None,
            actor: str = "system",
            reason: str = "",
    ) -> None:
        self._audit_log.append({
            "sequence": len(self._audit_log) + 1,
            "timestamp": _utc_now(),
            "action": action,
            "factor_id": factor.id,
            "factor_name": factor.name,
            "actor": actor,
            "reason": reason,
            "before": before.to_dict() if before is not None else None,
            "after": factor.to_dict() if action != "remove" else None,
        })


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
