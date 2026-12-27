import uuid
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

from extract_pdf import extract_content
from euron_embed import get_euron_embeddings, DIMENSIONS

qdrant = QdrantClient(path="./qdrant_db")
COLLECTION_NAME = "urban_energy_euron_multimodal"


def build_vector_store():
    if qdrant.collection_exists(COLLECTION_NAME):
        qdrant.delete_collection(COLLECTION_NAME)

    qdrant.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=DIMENSIONS, distance=Distance.COSINE),
    )

    items = extract_content("UrbanRenewableEnergyFieldCatalog.pdf")
    print(f"Embedding {len(items)} items (text + images) in a single batch...")

    vectors = get_euron_embeddings(items)

    points = [
        PointStruct(
            id=str(uuid.uuid4()),
            vector=vec,
            payload={
                "type": item["type"],
                "content": item["content"],
                "page": item["page"],
                "source": item["source"],
            },
        )
        for item, vec in zip(items, vectors)
    ]

    qdrant.upsert(collection_name=COLLECTION_NAME, points=points)
    print(f"Stored {len(points)} multimodal vectors ({DIMENSIONS}-dim) in Qdrant.")


if __name__ == "__main__":
    build_vector_store()
