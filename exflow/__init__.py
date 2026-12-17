"""exflow — Production pipeline for reconstructing Bitcoin exchange flows from raw blocks.

Designed to work identically on local Bitcoin Core JSON-RPC (`getblock(hash, 3)`)
and public API block caches, with streaming/incremental clustering for multi-year scale.
"""

__version__ = "0.3.0"
