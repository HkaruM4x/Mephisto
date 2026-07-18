from tools import rag_search, mgrs_convert, distance_bearing, grid_overlay, generate_pace, build_opord
from router import route_query
import re

TOOL_MAP = {
    "rag_search":       rag_search,
    "mgrs_convert":     mgrs_convert,
    "distance_bearing": distance_bearing,
    "grid_overlay":     grid_overlay,
    "generate_pace":    generate_pace,
    "build_opord":      build_opord,
}

def run_mephisto(user_query: str) -> dict:
    tool_name = route_query(user_query)
    tool_output = TOOL_MAP[tool_name](user_query)
    return {
        "routed_to": tool_name,
        "answer": tool_output
    }


