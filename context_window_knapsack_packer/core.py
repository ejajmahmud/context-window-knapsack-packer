"""Core dependency-aware 0/1 knapsack optimization and overflow diagnostics."""
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


class KnapsackPackerError(ValueError):
    """Raised when artifacts, budgets, dependencies, or category caps are invalid."""


@dataclass(frozen=True)
class ContextArtifact:
    """Heterogeneous context item competing for token budget in the prompt window."""

    artifact_id: str
    kind: str
    content: str
    tokens: int
    priority: float
    pinned: bool = False
    depends_on: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.artifact_id.strip():
            raise KnapsackPackerError("artifact_id must be non-empty")
        if not self.kind.strip():
            raise KnapsackPackerError(f"Artifact '{self.artifact_id}' requires non-empty kind")
        if isinstance(self.tokens, bool) or not isinstance(self.tokens, int) or self.tokens <= 0:
            raise KnapsackPackerError(f"Artifact '{self.artifact_id}' tokens must be a positive int")
        if self.priority < 0:
            raise KnapsackPackerError(f"Artifact '{self.artifact_id}' priority must be >= 0")

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ContextArtifact":
        if not isinstance(payload, dict):
            raise KnapsackPackerError("Each artifact must be a JSON object")
        return cls(
            artifact_id=str(payload.get("artifact_id", "")).strip(),
            kind=str(payload.get("kind", "rag_chunk")).strip(),
            content=str(payload.get("content", "")),
            tokens=int(payload["tokens"]),
            priority=float(payload.get("priority", 1.0)),
            pinned=bool(payload.get("pinned", False)),
            depends_on=tuple(str(d) for d in payload.get("depends_on", [])),
        )


@dataclass(frozen=True)
class DroppedArtifact:
    """Diagnostic record explaining why an artifact was excluded from the context window."""

    artifact_id: str
    kind: str
    tokens: int
    priority: float
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "kind": self.kind,
            "tokens": self.tokens,
            "priority": round(self.priority, 4),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class PackingResult:
    """Optimal packed context window and overflow diagnostics."""

    budget_tokens: int
    used_tokens: int
    remaining_tokens: int
    total_priority: float
    pinned_overflow: bool
    packed_ids: Tuple[str, ...]
    packed_artifacts: Tuple[ContextArtifact, ...]
    dropped_artifacts: Tuple[DroppedArtifact, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "budget_tokens": self.budget_tokens,
            "used_tokens": self.used_tokens,
            "remaining_tokens": self.remaining_tokens,
            "total_priority": round(self.total_priority, 4),
            "pinned_overflow": self.pinned_overflow,
            "packed_ids": list(self.packed_ids),
            "dropped_artifacts": [d.to_dict() for d in self.dropped_artifacts],
        }


def _validate_and_close_dependencies(
    by_id: Dict[str, ContextArtifact],
) -> Dict[str, Set[str]]:
    """Validate dependency references, reject cycles, and return transitive closure per artifact."""
    closures: Dict[str, Set[str]] = {}
    visiting: Set[str] = set()

    def dfs(aid: str) -> Set[str]:
        if aid in closures:
            return closures[aid]
        if aid in visiting:
            raise KnapsackPackerError(f"Dependency cycle detected involving '{aid}'")
        visiting.add(aid)
        closure: Set[str] = {aid}
        for dep in by_id[aid].depends_on:
            if dep not in by_id:
                raise KnapsackPackerError(f"Artifact '{aid}' depends on unknown artifact '{dep}'")
            closure |= dfs(dep)
        visiting.remove(aid)
        closures[aid] = closure
        return closure

    for aid in by_id:
        dfs(aid)
    return closures


def pack_context_window(
    artifacts: Sequence[ContextArtifact],
    budget_tokens: int,
    category_caps: Optional[Dict[str, int]] = None,
) -> PackingResult:
    """Solve dependency-aware 0/1 priority knapsack packing under token budget and category caps."""
    if isinstance(budget_tokens, bool) or not isinstance(budget_tokens, int) or budget_tokens < 0:
        raise KnapsackPackerError("budget_tokens must be a non-negative integer")

    caps: Dict[str, int] = {}
    if category_caps:
        for k, v in category_caps.items():
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                raise KnapsackPackerError(f"Category cap for '{k}' must be a non-negative integer")
            caps[str(k)] = v

    by_id: Dict[str, ContextArtifact] = {}
    order_index: Dict[str, int] = {}
    for idx, art in enumerate(artifacts):
        if art.artifact_id in by_id:
            raise KnapsackPackerError(f"Duplicate artifact_id '{art.artifact_id}'")
        by_id[art.artifact_id] = art
        order_index[art.artifact_id] = idx

    if not artifacts:
        return PackingResult(
            budget_tokens=budget_tokens,
            used_tokens=0,
            remaining_tokens=budget_tokens,
            total_priority=0.0,
            pinned_overflow=False,
            packed_ids=(),
            packed_artifacts=(),
            dropped_artifacts=(),
        )

    closures = _validate_and_close_dependencies(by_id)

    # Force-include pinned items and their transitive dependencies.
    pinned_set: Set[str] = set()
    for aid, art in by_id.items():
        if art.pinned:
            pinned_set |= closures[aid]

    pinned_tokens = sum(by_id[aid].tokens for aid in pinned_set)
    pinned_overflow = pinned_tokens > budget_tokens

    kind_counts: Dict[str, int] = {}
    for aid in pinned_set:
        k = by_id[aid].kind
        kind_counts[k] = kind_counts.get(k, 0) + 1

    if pinned_overflow:
        # Pack pinned subset only if it fits; otherwise report overflow while keeping only fitting pinned items.
        kept_pinned: Set[str] = set()
        used = 0
        for art in artifacts:
            if art.artifact_id in pinned_set and used + art.tokens <= budget_tokens:
                kept_pinned.add(art.artifact_id)
                used += art.tokens
        dropped = [
            DroppedArtifact(
                artifact_id=art.artifact_id,
                kind=art.kind,
                tokens=art.tokens,
                priority=art.priority,
                reason="pinned_overflow" if art.artifact_id in pinned_set else "budget_exceeded",
            )
            for art in artifacts
            if art.artifact_id not in kept_pinned
        ]
        packed_list = tuple(art for art in artifacts if art.artifact_id in kept_pinned)
        return PackingResult(
            budget_tokens=budget_tokens,
            used_tokens=used,
            remaining_tokens=budget_tokens - used,
            total_priority=sum(a.priority for a in packed_list),
            pinned_overflow=True,
            packed_ids=tuple(a.artifact_id for a in packed_list),
            packed_artifacts=packed_list,
            dropped_artifacts=tuple(dropped),
        )

    rem_budget = budget_tokens - pinned_tokens
    candidates = [art for art in artifacts if art.artifact_id not in pinned_set]

    # Exact branch-and-bound over remaining candidates honoring transitive dependencies and category caps.
    # Order candidates by priority/token density descending for rapid upper-bound pruning.
    candidates.sort(key=lambda a: (a.priority / float(a.tokens), a.priority, -order_index[a.artifact_id]), reverse=True)
    n_cand = len(candidates)

    best_extra_priority = 0.0
    best_selected: Set[str] = set()

    # Precompute remaining max possible priority suffix bound.
    suffix_pri = [0.0] * (n_cand + 1)
    for i in range(n_cand - 1, -1, -1):
        suffix_pri[i] = suffix_pri[i + 1] + candidates[i].priority

    def search(idx: int, curr_set: Set[str], curr_tok: int, curr_pri: float, curr_kinds: Dict[str, int]) -> None:
        nonlocal best_extra_priority, best_selected
        if curr_pri > best_extra_priority + 1e-12:
            best_extra_priority = curr_pri
            best_selected = set(curr_set)
        if idx >= n_cand:
            return
        if curr_pri + suffix_pri[idx] <= best_extra_priority + 1e-12:
            return

        art = candidates[idx]
        # Branch 1: Attempt to include art (and any unincluded dependencies in its closure).
        needed = [d for d in closures[art.artifact_id] if d not in pinned_set and d not in curr_set]
        if art.artifact_id in needed or not needed:
            add_tokens = sum(by_id[d].tokens for d in needed)
            if curr_tok + add_tokens <= rem_budget:
                # Check category caps for all newly added items.
                cap_ok = True
                temp_kinds = dict(curr_kinds)
                for d in needed:
                    dk = by_id[d].kind
                    temp_kinds[dk] = temp_kinds.get(dk, 0) + 1
                    if dk in caps and temp_kinds[dk] > caps[dk]:
                        cap_ok = False
                        break
                if cap_ok:
                    add_pri = sum(by_id[d].priority for d in needed)
                    curr_set.update(needed)
                    search(idx + 1, curr_set, curr_tok + add_tokens, curr_pri + add_pri, temp_kinds)
                    curr_set.difference_update(needed)

        # Branch 2: Exclude art.
        search(idx + 1, curr_set, curr_tok, curr_pri, curr_kinds)

    search(0, set(), 0, 0.0, dict(kind_counts))

    final_set = pinned_set | best_selected
    packed_list = tuple(art for art in artifacts if art.artifact_id in final_set)
    used_tokens = sum(a.tokens for a in packed_list)
    final_kinds: Dict[str, int] = {}
    for a in packed_list:
        final_kinds[a.kind] = final_kinds.get(a.kind, 0) + 1

    dropped_list: List[DroppedArtifact] = []
    for art in artifacts:
        if art.artifact_id in final_set:
            continue
        unmet_deps = [d for d in art.depends_on if d not in final_set]
        if art.kind in caps and final_kinds.get(art.kind, 0) >= caps[art.kind]:
            reason = "category_cap_reached"
        elif art.tokens > rem_budget:
            reason = "exceeds_remaining_budget"
        elif unmet_deps:
            reason = "dependency_unmet"
        else:
            reason = "outcompeted_by_higher_priority"
        dropped_list.append(
            DroppedArtifact(
                artifact_id=art.artifact_id,
                kind=art.kind,
                tokens=art.tokens,
                priority=art.priority,
                reason=reason,
            )
        )

    return PackingResult(
        budget_tokens=budget_tokens,
        used_tokens=used_tokens,
        remaining_tokens=budget_tokens - used_tokens,
        total_priority=sum(a.priority for a in packed_list),
        pinned_overflow=False,
        packed_ids=tuple(a.artifact_id for a in packed_list),
        packed_artifacts=packed_list,
        dropped_artifacts=tuple(dropped_list),
    )
