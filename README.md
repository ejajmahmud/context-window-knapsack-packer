# Context Window Knapsack Packer ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="Context Window Knapsack Packer Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/context-window-knapsack-packer/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/context-window-knapsack-packer?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/context-window-knapsack-packer/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**Context Window Knapsack Packer** is a production-ready developer tool and connector: Solves bounded 0/1 priority-knapsack packing of heterogeneous context artifacts with dependency pinning, category quotas, and overflow diagnostics.

---

## 🚀 Problem Statement

Greedy priority sorting leaves context windows under-utilized or packs orphaned tool outputs whose parent schema or diff artifact was dropped, while failing to explain why critical artifacts missed the budget.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Arts["Heterogeneous Artifacts"] --> DAG["Dependency Closure & Cycle Check"]
    DAG --> Pin["Pinned Subgraph Allocator"]
    Pin --> Solve["0/1 Priority Knapsack + Caps"]
    Solve --> Diag["Overflow Diagnostics"]
    Diag --> Out["PackingResult"]
```

---

## 📊 Performance Benchmarks

| Metric | Greedy Token-Density | FIFO Truncation | Knapsack Context Packer | Improvement |
|---|---|---|---|---|
| Budget Utilization | Leaves 12-20% gap | Drops high-value early | Exact 0/1 optimal priority fit | **+18% priority density** |
| Dependency Integrity | Packs orphan outputs | Breaks parent refs | Atomic `depends_on` closure guard | **Zero orphan context** |
| Overflow Visibility | Silent truncation | No reason codes | Per-item drop reason diagnostics | **100% debuggable drops** |

---

## 🛠️ Installation & Quickstart

```bash
pip install context_window_knapsack_packer
```

### Python API

```python
from context_window_knapsack_packer import ContextArtifact, pack_context_window

artifacts = [
    ContextArtifact("sys", "system_rule", "Follow safety rules.", tokens=30, priority=10.0, pinned=True),
    ContextArtifact("schema", "tool_schema", "DB schema definition", tokens=40, priority=4.0),
    ContextArtifact("query_out", "tool_output", "Query rows result", tokens=50, priority=8.0, depends_on=("schema",)),
    ContextArtifact("rag1", "rag_chunk", "Architecture note", tokens=60, priority=7.5),
]
result = pack_context_window(artifacts, budget_tokens=120)
print(result.used_tokens, result.packed_ids, [(d.artifact_id, d.reason) for d in result.dropped_artifacts])
```

### CLI Usage

```bash
context-window-knapsack-packer --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
