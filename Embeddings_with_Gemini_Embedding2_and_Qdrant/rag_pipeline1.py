from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import QdrantClient
import os
import json
import uuid
from qdrant_client.models import VectorParams, Distance, PointStruct
from openai import OpenAI
from tqdm import tqdm
import time
# ==============================================================================
# CONFIGURATION
# ==============================================================================
QDRANT_URL = "https://cfb9fd61-b1d0-404f-95dd-9f48fd4866ff.eu-central-1-0.aws.cloud.qdrant.io"
QDRANT_API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhY2Nlc3MiOiJtIiwic3ViamVjdCI6ImFwaS1rZXk6M2Q4OWZjNDktZTI3Ni00ZDBkLWE2ZWQtZDI5MGQ4YWQxZjQ4In0.ttTxgIMOd6mUO8riIXa9gOZXVup_1s9BQtnZGuXmPcY"
COLLECTION_NAME = "sentinel_corpus_rag"
VECTOR_DIM = 3072

EURON_API_KEY = "euri-f6c60846e10f3ac4eaddc210338cb569a77c2111014d13a77b813a93af49ecc0"
EURON_base_url="https://api.euron.one/api/v1/euri"
# Path where your extracted JSON directories live
EXTRACTED_JSON_DIR = r"C:\Users\Dell\Downloads\Embeddings_with_Gemini_Embedding2_and_Qdrant\Embeddings_with_Gemini_Embedding2_and_Qdrant\extracted_json"

# ==============================================================================
# 1. QDRANT CLIENT INITIALIZATION & HEALTH CHECK
# ==============================================================================
print("\n[Step 1] Connecting to Qdrant Cloud...")
client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
health_check = client.get_collections()
print(f"Health Check Passed! Existing Collections: {[c.name for c in health_check.collections]}")

# ==============================================================================
# 2. DOCUMENT LOADING, CLEANING & CHUNKING (>= 200 Documents)
# ==============================================================================
print("\n[Step 2] Loading, cleaning, and chunking documents...")

# 2. Text Splitter Setup
# Target chunk size: 800 chars (~150-200 tokens)
# Overlap: 120 chars (~15%) to avoid splitting critical clauses mid-rule
splitter = RecursiveCharacterTextSplitter(
    chunk_size=800,
    chunk_overlap=120,
    # Markdown headers break first, then paragraphs, sentences, and words
    separators=["\n## ", "\n# ", "\n\n", "\n", ". ", " ", ""]
)

processed_chunks = []
loaded_docs_count = 0
TARGET_MIN_DOCS = 220 # Requirement is at least 200


# 3. Traverse subfolders (chargeback_narratives, investigator_notes, playbooks, etc.)
for root, _, files in os.walk(EXTRACTED_JSON_DIR):
    for filename in files:
        if not filename.endswith(".json"):
            continue

        file_path = os.path.join(root, filename)
        with open(file_path, "r", encoding="utf-8") as f:
            try:
                records = json.load(f)
            except json.JSONDecodeError:
                continue

            # Ensure records is a list of objects
            if isinstance(records, dict):
                records = [records]

            for record in records:
                # 1. Target the text field
                raw_text = record.get("content", "").strip()
                if not raw_text or len(raw_text) < 40:
                    continue

                # 2. Extract assignment-required IDs and types
                doc_id = record.get("document_id") or record.get("id") or str(uuid.uuid4())
                doc_type = record.get("kind") or os.path.basename(os.path.dirname(root))

                # 3. Split content into chunks
                chunks = splitter.split_text(raw_text)

                for idx, chunk in enumerate(chunks):
                    processed_chunks.append({
                        "chunk_id": f"{doc_id}_c{idx + 1}",
                        "text": chunk,
                        # Required Qdrant payload items:
                        "source_document": doc_id,
                        "document_type": doc_type,
                        "chunk_number": idx + 1,
                        "total_chunks": len(chunks),
                        # Additional useful metadata from your schema
                        "title": record.get("title", ""),
                        "split": record.get("split", ""),
                        "transaction_id": record.get("transaction_id", "")
                    })

                loaded_docs_count += 1
                if loaded_docs_count >= TARGET_MIN_DOCS:
                    break

        if loaded_docs_count >= TARGET_MIN_DOCS:
            break

print(f"Extraction Summary:")
print(f"- Total source documents parsed: {loaded_docs_count}")
print(f"- Total chunks generated: {len(processed_chunks)}")

print(f"{processed_chunks[0]}")


# ==============================================================================
# 1. CREATE COLLECTION (DIMENSION: 3072, METRIC: COSINE)
# ==============================================================================
print(f"Setting up collection '{COLLECTION_NAME}'...")

# Recreate to ensure fresh dimensions and prevent conflicts
if client.collection_exists(COLLECTION_NAME):
    print(f"Removing existing '{COLLECTION_NAME}' collection...")
    client.delete_collection(COLLECTION_NAME)

client.create_collection(
    collection_name=COLLECTION_NAME,
    vectors_config=VectorParams(
        size=VECTOR_DIM,
        distance=Distance.COSINE
    )
)
print(f"Collection '{COLLECTION_NAME}' created successfully with size {VECTOR_DIM} and Cosine distance.")
euron_client = OpenAI(
    api_key=EURON_API_KEY,
    base_url=EURON_base_url,
)
EMBED_MODEL = "gemini-embedding-2"
# ==============================================================================
# 2. HELPER FUNCTIONS FOR EURON EMBEDDINGS
# ==============================================================================
def get_embeddings_batch(texts: list[str]) -> list[list[float]]:
    """Generates embeddings in batches using the Euron gateway."""
    resp = euron_client.embeddings.create(
        model=EMBED_MODEL,
        input=texts
    )
    return [item.embedding for item in resp.data]

def get_single_embedding(text: str) -> list[float]:
    """Generates an embedding for a single search query."""
    resp = euron_client.embeddings.create(
        model=EMBED_MODEL,
        input=[text]
    )
    return resp.data[0].embedding

# ==============================================================================
# 4. BATCH EMBEDDING & UPSERTION WITH PAYLOAD
# ==============================================================================
# `processed_chunks` is the list of chunks extracted from your JSON files
def upsert_chunks_to_qdrant(chunks: list[dict], batch_size: int = 16):
    print(f"\nEmbedding and upserting {len(chunks)} chunks in batches of {batch_size}...")

    for i in tqdm(range(0, len(chunks), batch_size), desc="Upserting Batches"):
        batch = chunks[i : i + batch_size]
        batch_texts = [item["text"] for item in batch]

        try:
            # Batch embedding via Euron API
            vectors = get_embeddings_batch(batch_texts)

            # Build PointStruct with assignment required payload
            points = []
            for item, vec in zip(batch, vectors):
                point = PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vec,
                    payload={
                        "text": item["text"],
                        # REQUIRED PAYLOAD KEYS:
                        "source_document": item["source_document"],
                        "document_type": item["document_type"],
                        "chunk_number": item["chunk_number"],
                        # Extra metadata preserved from schema:
                        "title": item.get("title", ""),
                        "split": item.get("split", ""),
                        "transaction_id": item.get("transaction_id", "")
                    }
                )
                points.append(point)

            # Upsert batch into Qdrant
            client.upsert(
                collection_name=COLLECTION_NAME,
                points=points
            )

            # Brief pause to respect rate limits
            time.sleep(0.1)

        except Exception as e:
            print(f"\nError processing batch starting at index {i}: {e}")
            time.sleep(2)

    # Verification
    coll_info = client.get_collection(COLLECTION_NAME)
    print(f"\nUpsert finished! Total points in Qdrant: {coll_info.points_count}")


# Run the upsertion
upsert_chunks_to_qdrant(processed_chunks, batch_size=16)
