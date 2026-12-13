from ddgs import DDGS

def web_search(query: str, max_results: int = 3) -> str:
    try:
        results = DDGS().text(query, max_results=max_results)
        if not results:
            return "No results found."
        return "\n\n".join(
            f"Title: {r['title']}\nSnippet: {r['body']}" for r in results
        )
    except Exception as e:
        return f"Error performing web search: {e}"

schema_web_search = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "Search the web for up-to-date information.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query string."
                }
            },
            "required": ["query"],
        },
    },
}