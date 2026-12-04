"""MCP server of gate (``/mcp``, docs/mcp.md): mounted only when ``TOWER_MCP_ENABLED``.

``server`` is the HTTP binding (FastAPI); ``tools`` and the tool modules do not import
FastAPI, so the benchmark (``tower mcp bench``) can run the same tools in-process.
"""
