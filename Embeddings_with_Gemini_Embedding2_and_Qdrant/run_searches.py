from openai import OpenAI
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

EURON_API_KEY = "euri-f6c60846e10f3ac4eaddc210338cb569a77c2111014d13a77b813a93af49ecc0"
EURON_base_url="https://api.euron.one/api/v1/euri"

# ==============================================================================
# 1. CLIENTS & CONFIGURATION
# ==============================================================================
# Euron EURI Gateway setup
euron_client = OpenAI(
    api_key=EURON_API_KEY,
    base_url=EURON_base_url,
)
EMBED_MODEL = "gemini-embedding-2"

# Qdrant Cloud setup
QDRANT_URL = "https://cfb9fd61-b1d0-404f-95dd-9f48fd4866ff.eu-central-1-0.aws.cloud.qdrant.io"
QDRANT_API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhY2Nlc3MiOiJtIiwic3ViamVjdCI6ImFwaS1rZXk6M2Q4OWZjNDktZTI3Ni00ZDBkLWE2ZWQtZDI5MGQ4YWQxZjQ4In0.ttTxgIMOd6mUO8riIXa9gOZXVup_1s9BQtnZGuXmPcY"
COLLECTION_NAME = "sentinel_corpus_rag"

qdrant = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)


def get_query_embedding(query_text: str) -> list[float]:
    """Generates a 3072-dimensional embedding using the Euron gateway."""
    resp = euron_client.embeddings.create(
        model=EMBED_MODEL,
        input=[query_text]
    )
    return resp.data[0].embedding


# ==============================================================================
# 2. THE 10 NATURAL LANGUAGE SEARCH QUERIES
# ==============================================================================
queries = [
    "what should an investigator check when a new device makes a large payment",
    "RBI guidelines for unauthorized electronic banking transactions liability",
    "NPCI standard operating procedure for UPI payment dispute escalation",
    "indicators and red flags of first-party synthetic identity fraud",
    "rules regarding immediate chargeback filing after transaction notification",
    "investigator verification steps for ATM cash withdrawal fraud claims",
    "timeline and SLA for bank reversal of unauthorized customer debit",
    "merchant dispute handling protocols for non-receipt of ordered merchandise",
    "escalation process when fraudster bypasses two-factor authentication or OTP",
    "playbook steps for freezing compromised money mule accounts"
]

print("=" * 80)
print("EXECUTING 10 NATURAL LANGUAGE SEARCHES (TOP 5 RESULTS PER QUERY)")
print("=" * 80)

for idx, query in enumerate(queries, start=1):
    print(f"\n[{idx}/10] Query: \"{query}\"")
    print("-" * 80)
    
    query_vector = get_query_embedding(query)
    
    # In newer qdrant-client versions, query_points() replaces search()
    search_response = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=5
    )
    
    for rank, hit in enumerate(search_response.points, start=1):
        doc_type = hit.payload.get("document_type", "Unknown")
        chunk_num = hit.payload.get("chunk_number", "N/A")
        source_doc = hit.payload.get("source_document", "Unknown")
        snippet = hit.payload.get("text", "").replace("\n", " ")[:150]
        
        print(f"  Rank {rank} | Score: {hit.score:.4f} | Type: {doc_type} | Chunk: {chunk_num}")
        print(f"  Doc ID : {source_doc}")
        print(f"  Snippet: {snippet}...\n")



# ==============================================================================
# 3. ONE SEARCH WITH PAYLOAD FILTER
# ==============================================================================
# filtered_query = "escalation procedure for fraud disputes"
# target_filter_type = "chargeback_narratives"  # Filters strictly by payload 'document_type'

# print("=" * 80)
# print(f"FILTERED SEARCH: \"{filtered_query}\"")
# print(f"Filter Constraint: document_type == '{target_filter_type}'")
# print("=" * 80)

# filtered_vector = get_query_embedding(filtered_query)

# filtered_response = qdrant.query_points(
#     collection_name=COLLECTION_NAME,
#     query=filtered_vector,
#     query_filter=Filter(
#         must=[
#             FieldCondition(
#                 key="document_type",
#                 match=MatchValue(value=target_filter_type)
#             )
#         ]
#     ),
#     limit=5
# )

# for rank, hit in enumerate(filtered_response.points, start=1):
#     doc_type = hit.payload.get("document_type")
#     chunk_num = hit.payload.get("chunk_number")
#     source_doc = hit.payload.get("source_document")
#     snippet = hit.payload.get("text", "").replace("\n", " ")[:150]
    
#     print(f"  Rank {rank} | Score: {hit.score:.4f} | Filter Matched Type: {doc_type} | Chunk: {chunk_num}")
#     print(f"  Doc ID : {source_doc}")
#     print(f"  Snippet: {snippet}...\n")