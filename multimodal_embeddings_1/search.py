from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

from euron_embed import get_euron_embedding

qdrant = QdrantClient(path="./qdrant_db")
COLLECTION_NAME = "urban_energy_euron_multimodal"


def search(query_text: str, top_k: int = 3, filter_type: str | None = None):
    query_vector = get_euron_embedding({"type": "text", "content": query_text})

    query_filter = None
    if filter_type:
        query_filter = Filter(
            must=[FieldCondition(key="type", match=MatchValue(value=filter_type))]
        )

    results = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        query_filter=query_filter,
        limit=top_k,
    ).points

    print(f"\nQuery: '{query_text}' (filter={filter_type})")
    print("-" * 55)
    for hit in results:
        p = hit.payload
        preview = p["content"] if p["type"] == "image" else p["content"][:120] + "..."
        print(f"Score: {hit.score:.4f} | Type: {p['type'].upper()} | Page: {p['page']}")
        print(f"  -> {preview}\n")


if __name__ == "__main__":
    search("rooftop solar panel array commercial building", top_k=3)
    search("photovoltaic panels under blue sky", top_k=2, filter_type="image")
    search("technical specifications comparison table", top_k=2, filter_type="text")
