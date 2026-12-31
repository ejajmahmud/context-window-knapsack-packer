import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from context_window_knapsack_packer import (
    ContextArtifact,
    KnapsackPackerError,
    pack_context_window,
)
from context_window_knapsack_packer.cli import main


class TestContextWindowKnapsackPacker(unittest.TestCase):
    def test_exact_knapsack_beats_greedy_ratio(self):
        # Greedy by ratio picks a(51 tok, 7.0 pri) leaving 49 unused; exact picks b+c(50+50=100, pri=12.0).
        artifacts = [
            ContextArtifact("a", "rag_chunk", "A", tokens=51, priority=7.0),
            ContextArtifact("b", "rag_chunk", "B", tokens=50, priority=6.0),
            ContextArtifact("c", "rag_chunk", "C", tokens=50, priority=6.0),
        ]
        res = pack_context_window(artifacts, budget_tokens=100)
        self.assertEqual(set(res.packed_ids), {"b", "c"})
        self.assertEqual(res.used_tokens, 100)
        self.assertAlmostEqual(res.total_priority, 12.0)

    def test_dependency_closure_requires_parent(self):
        artifacts = [
            ContextArtifact("parent", "tool_schema", "schema", tokens=50, priority=2.0),
            ContextArtifact("child", "tool_output", "result", tokens=40, priority=9.0, depends_on=("parent",)),
            ContextArtifact("solo", "rag_chunk", "solo", tokens=70, priority=8.5),
        ]
        res = pack_context_window(artifacts, budget_tokens=95)
        self.assertEqual(set(res.packed_ids), {"parent", "child"})
        self.assertEqual(res.dropped_artifacts[0].artifact_id, "solo")

    def test_category_caps_enforced_with_drop_reason(self):
        artifacts = [
            ContextArtifact("r1", "rag_chunk", "one", tokens=20, priority=9.0),
            ContextArtifact("r2", "rag_chunk", "two", tokens=20, priority=8.0),
            ContextArtifact("d1", "git_diff", "diff", tokens=30, priority=5.0),
        ]
        res = pack_context_window(artifacts, budget_tokens=100, category_caps={"rag_chunk": 1})
        self.assertEqual(set(res.packed_ids), {"r1", "d1"})
        self.assertEqual(res.dropped_artifacts[0].reason, "category_cap_reached")

    def test_pinned_overflow_reported_gracefully(self):
        artifacts = [
            ContextArtifact("p1", "system_rule", "rule1", tokens=60, priority=10.0, pinned=True),
            ContextArtifact("p2", "system_rule", "rule2", tokens=60, priority=10.0, pinned=True),
        ]
        res = pack_context_window(artifacts, budget_tokens=80)
        self.assertTrue(res.pinned_overflow)
        self.assertEqual(res.packed_ids, ("p1",))
        self.assertEqual(res.dropped_artifacts[0].reason, "pinned_overflow")

    def test_dependency_cycle_and_unknown_dep_raise_error(self):
        cyc = [
            ContextArtifact("a", "k", "x", tokens=10, priority=1.0, depends_on=("b",)),
            ContextArtifact("b", "k", "y", tokens=10, priority=1.0, depends_on=("a",)),
        ]
        with self.assertRaises(KnapsackPackerError):
            pack_context_window(cyc, budget_tokens=50)
        with self.assertRaises(KnapsackPackerError):
            pack_context_window([ContextArtifact("x", "k", "x", tokens=10, priority=1.0, depends_on=("missing",))], 50)

    def test_cli_demo_and_input_file(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--json"])
        self.assertEqual(rc, 0)
        demo = json.loads(buf.getvalue())
        self.assertIn("sys_core", demo["packed_ids"])
        self.assertLessEqual(demo["used_tokens"], 130)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pack.json"
            p.write_text(
                json.dumps(
                    {
                        "budget_tokens": 50,
                        "artifacts": [
                            {"artifact_id": "a1", "kind": "rag_chunk", "content": "x", "tokens": 30, "priority": 5.0},
                            {"artifact_id": "a2", "kind": "rag_chunk", "content": "y", "tokens": 30, "priority": 3.0},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            out = io.StringIO()
            with redirect_stdout(out):
                rc2 = main(["--input", str(p), "--json"])
            self.assertEqual(rc2, 0)
            self.assertEqual(json.loads(out.getvalue())["packed_ids"], ["a1"])
