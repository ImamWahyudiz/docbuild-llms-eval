"""Layer 1: Upstream-compatible evaluator for docbuild llms.txt and Markdown outputs.

Architecture boundary:
This package MUST remain pure Python + docbuild-compatible libraries
(justhtml, pydantic, pyyaml, rich, click) with ZERO dependencies on fastmcp
or LLM SDKs so it can be upstreamed cleanly to docbuild/tools/ (epic #800).
"""
