
def route_query(query: str) -> str:
    q = query.lower()
    if any(kw in q for kw in ["mgrs","grid","coordinate"]):
        return "mgrs_convert"
    if any(kw in q for kw in ["pace","comms","comms plan"]):
        return "generate_pace"
    if any(kw in q for kw in ["opord","operations order","fragmentary"]):
        return "build_opord"

    return "rag_search"
