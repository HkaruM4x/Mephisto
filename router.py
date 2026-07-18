import re


def route_query(query: str) -> str:
    print("ROUTER CALLED WITH:", query)
    q = query.lower()
    mgrs_pattern = r'\d{2}[A-Z][A-Z]{2}\s?\d{5}\s?\d{5}'
    if any(kw in q for kw in ["distance", "bearing"]):
        return "distance_bearing"
    if any(kw in q for kw in ["zone", "square", "breakdown", "grid zone", "100k square"]):
        return "grid_overlay"
    if any(kw in q for kw in ["mgrs","grid","coordinate","convert", "lat", "lon", "latitude", "longitude"]):
        return "mgrs_convert"
    if re.search(mgrs_pattern, q.upper()):
        return "mgrs_convert"
    if any(kw in q for kw in ["pace","comms","comms plan"]):
        return "generate_pace"
    if any(kw in q for kw in ["opord","operations order","fragmentary"]):
        return "build_opord"

    return "rag_search"
