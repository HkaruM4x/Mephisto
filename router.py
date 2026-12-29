import re

# Matches full or abbreviated MGRS grids (zone + band + 100k-square + digits).
# Accepts the shorter grids that grid_overlay handles, e.g. 38SMB1234.
_MGRS_RE = re.compile(r'\d{2}[A-Z][A-Z]{2}\s*\d+')

# Matches a decimal lat/lon pair, e.g. 38.8977, -77.0365
_LATLON_RE = re.compile(r'-?\d+\.\d+,\s?-?\d+\.\d+')


def _has_coordinate(query: str) -> bool:
    return bool(_MGRS_RE.search(query.upper()) or _LATLON_RE.search(query))


def route_query(query: str) -> str:
    print("ROUTER CALLED WITH:", query)
    q = query.lower()
    if _has_coordinate(query):
        if any(kw in q for kw in ["distance", "bearing"]):
            return "distance_bearing"
        if any(kw in q for kw in ["zone", "square", "breakdown", "grid zone", "100k square"]):
            return "grid_overlay"
        return "mgrs_convert"
    return "rag_search"
