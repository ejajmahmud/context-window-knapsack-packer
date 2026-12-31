"""CLI entrypoint for context-window-knapsack-packer."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import ContextArtifact, KnapsackPackerError, pack_context_window


def _demo_payload() -> Dict[str, Any]:
    return {
        "budget_tokens": 130,
        "category_caps": {"rag_chunk": 1},
        "artifacts": [
            {"artifact_id": "sys_core", "kind": "system_rule", "content": "Safety rules", "tokens": 30, "priority": 10.0, "pinned": True},
            {"artifact_id": "diff_1", "kind": "git_diff", "content": "diff --git a/app.py", "tokens": 45, "priority": 8.0},
            {"artifact_id": "rag_a", "kind": "rag_chunk", "content": "Primary spec", "tokens": 50, "priority": 7.5},
            {"artifact_id": "rag_b", "kind": "rag_chunk", "content": "Secondary spec", "tokens": 40, "priority": 6.5},
            {"artifact_id": "tool_res", "kind": "tool_output", "content": "Test failure log", "tokens": 40, "priority": 9.0, "depends_on": ["diff_1"]},
        ],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="context-window-knapsack-packer",
        description="Pack heterogeneous context artifacts into a token budget with dependency & cap constraints.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in knapsack packing demo")
    parser.add_argument("--input", type=str, help="Path to JSON artifacts + budget payload")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    try:
        if args.demo:
            payload = _demo_payload()
        elif args.input:
            payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        else:
            parser.error("Provide --input <path> or --demo")
            return 2

        if not isinstance(payload, dict) or not isinstance(payload.get("artifacts"), list):
            raise KnapsackPackerError("Payload must be a JSON object with an 'artifacts' list")

        artifacts = [ContextArtifact.from_dict(a) for a in payload["artifacts"]]
        result = pack_context_window(
            artifacts=artifacts,
            budget_tokens=int(payload.get("budget_tokens", 4096)),
            category_caps=payload.get("category_caps"),
        )
    except (OSError, json.JSONDecodeError, KnapsackPackerError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(
            f"used={result.used_tokens}/{result.budget_tokens} priority={result.total_priority:.2f} "
            f"packed={list(result.packed_ids)} dropped={len(result.dropped_artifacts)}"
        )
    return 0 if not result.pinned_overflow else 1


if __name__ == "__main__":
    raise SystemExit(main())
