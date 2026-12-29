from tools import rag_search, mgrs_convert, distance_bearing, grid_overlay
from router import route_query

TOOL_MAP = {
    "rag_search":       rag_search,
    "mgrs_convert":     mgrs_convert,
    "distance_bearing": distance_bearing,
    "grid_overlay":     grid_overlay,
}

def run_mephisto(user_query: str) -> dict:
    tool_name = route_query(user_query)
    tool_output = TOOL_MAP[tool_name](user_query)
    return {
        "routed_to": tool_name,
        "answer": tool_output
    }


