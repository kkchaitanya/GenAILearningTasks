"""Verification for the Euron/EURI embedding switch.

No network, no API key needed. Covers:
1. Missing EURI_API_KEY -> clear ValueError (not a Google call).
2. Factory returns OpenAIEmbeddings for euri-embedding on the
   EURI base URL, with the key read from the environment.
3. Full embedding.py program path (load PDFs -> chunk -> batch embed ->
   save FAISS) with the embedder replaced by a deterministic fake, so the
   whole pipeline is exercised exactly as __main__ runs it.
"""
import hashlib
import os
import shutil
import sys

# 1) Missing key
from embedding_setup import get_euron_embedding_model

# Pop AFTER import: embedding_setup re-loads .env at import time.
os.environ.pop("EURI_API_KEY", None)

try:
    get_euron_embedding_model()
    sys.exit("FAIL: no error when EURI_API_KEY is missing")
except ValueError as e:
    assert "EURI_API_KEY" in str(e), e
    print("PASS 1: missing key raises clear ValueError")

# 2) Factory config with a key present
os.environ["EURI_API_KEY"] = "dummy-test-key"
model = get_euron_embedding_model()
assert model.model == "euri-embedding", model.model
assert model.openai_api_base == "https://api.euron.one/api/v1/euri", model.openai_api_base
assert model.openai_api_key.get_secret_value() == "dummy-test-key"
assert "google" not in str(type(model)).lower()
print("PASS 2: factory -> OpenAIEmbeddings(euri-embedding) on EURI gateway")

# 3) End-to-end program path with a fake embedder (1024-dim, like the real model)
import numpy as np
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from embedding import load_data_from_folder, chunk_documents, create_and_save_faiss_batched


class FakeEmbed(Embeddings):
    def _vec(self, text):
        rng = np.random.default_rng(int(hashlib.sha256(text.encode()).hexdigest()[:8], 16))
        return rng.standard_normal(1024).tolist()

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


base = os.path.dirname(os.path.abspath(__file__))
documents = load_data_from_folder(os.path.join(base, "financial_pdfs"))
assert documents, "no documents loaded from financial_pdfs"
assert all("file_name" in d.metadata and "role" in d.metadata for d in documents)
print(f"PASS 3a: loaded {len(documents)} pages from {len(set(d.metadata['file_name'] for d in documents))} PDFs")

chunks = chunk_documents(documents, chunk_size_words=2500)
assert chunks and all(c.metadata.get("role") for c in chunks)
print(f"PASS 3b: chunked into {len(chunks)} chunks, metadata preserved")

out = os.path.join(base, "_verify_faiss")
if os.path.exists(out):
    shutil.rmtree(out)
create_and_save_faiss_batched(chunks[:3], FakeEmbed(), out, batch_size=2, sleep_time=0)
from langchain_community.vectorstores import FAISS

db = FAISS.load_local(out, FakeEmbed(), allow_dangerous_deserialization=True)
assert len(db.docstore._dict) == 3, len(db.docstore._dict)
shutil.rmtree(out)
print("PASS 3c: FAISS index saved and reloaded (3 docs)")

print("ALL CHECKS PASSED")
