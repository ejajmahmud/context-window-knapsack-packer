"""Dependency-aware 0/1 priority-knapsack packer for heterogeneous LLM context windows."""
from .core import (
    ContextArtifact,
    DroppedArtifact,
    KnapsackPackerError,
    PackingResult,
    pack_context_window,
)

__version__ = "0.1.0"
__all__ = [
    "ContextArtifact",
    "DroppedArtifact",
    "KnapsackPackerError",
    "PackingResult",
    "pack_context_window",
]
