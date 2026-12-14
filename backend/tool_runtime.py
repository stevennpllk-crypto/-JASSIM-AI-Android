"""Allow-listed, read-only tool runtime for JASSIM.

Model output can request only registered tool IDs. It cannot provide executable
code, URLs, headers, or arbitrary arguments to network clients.
"""
import re
import connectors

TOOL_CATALOG = [
    {"id": "research.wikipedia", "name": "بحث موسوعي", "description": "بحث في ويكيبيديا", "category": "research", "risk": "low", "approval": "automatic"},
    {"id": "research.arxiv", "name": "بحث علمي", "description": "بحث في أبحاث arXiv", "category": "research", "risk": "low", "approval": "automatic"},
    {"id": "research.crossref", "name": "مراجع أكاديمية", "description": "البحث في بيانات الأوراق العلمية", "category": "research", "risk": "low", "approval": "automatic"},
    {"id": "coding.github_search", "name": "بحث GitHub", "description": "البحث عن مستودعات برمجية عامة", "category": "coding", "risk": "low", "approval": "automatic"},
    {"id": "weather.lookup", "name": "الطقس", "description": "جلب الطقس لموقع يحدده المستخدم", "category": "utilities", "risk": "low", "approval": "automatic"},
]
_HANDLERS = {
    "research.wikipedia": "wikipedia",
    "research.arxiv": "arxiv",
    "research.crossref": "crossref",
    "coding.github_search": "github",
    "weather.lookup": "open_meteo",
}
_MAX_QUERY = 300


def list_tools():
    """Return public metadata only; never expose implementation internals."""
    return [dict(item) for item in TOOL_CATALOG]


def execute_tool(tool_id, arguments, approved=False):
    """Execute one allow-listed read-only connector with bounded input."""
    if not isinstance(tool_id, str) or tool_id not in _HANDLERS:
        raise ValueError("tool_not_allowed")
    if not isinstance(arguments, dict) or set(arguments) != {"query"}:
        raise ValueError("invalid_tool_arguments")
    query = arguments.get("query")
    if not isinstance(query, str):
        raise ValueError("query_must_be_text")
    query = query.strip()
    if not query or len(query) > _MAX_QUERY:
        raise ValueError("invalid_query_length")
    connector_id = _HANDLERS[tool_id]
    result = connectors.run_connector(connector_id, query)
    return {
        "tool": tool_id,
        "status": "completed",
        "result": result,
        "side_effects": "read_only",
    }
