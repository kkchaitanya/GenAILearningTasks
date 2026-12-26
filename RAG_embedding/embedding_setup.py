"""Embedding model factory.

Uses Euron's own text embedding model, ``euri-embedding``, through the
Euron (EURI) gateway. EURI exposes an OpenAI-compatible API, so the LangChain
``OpenAIEmbeddings`` client is pointed at the EURI base URL and authenticated
with ``EURI_API_KEY`` (set in the project's ``.env`` file). No Google key or
Google SDK is involved.

``euri-embedding`` is Euron's text-only embedding model (1024 dimensions),
so any FAISS index built with the old ``gemini-embedding-2`` (3072
dimensions) is incompatible and must be rebuilt. The multimodal variant
(``euri-embedding-multimodal``, 768 dimensions) is only needed for
text + image/audio/video inputs, not for text-only PDF chunks.
"""

import os

from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings

# Load environment variables from .env (EURI_API_KEY, EURON_EMBED_MODEL, ...)
load_dotenv(override=True)

# EURI gateway endpoint (OpenAI-compatible).
EURON_BASE_URL = os.getenv(
    "EURON_BASE_URL", "https://api.euron.one/api/v1/euri"
)

# Euron's own text embedding model (1024 dimensions). Override with EURON_EMBED_MODEL.
EURON_EMBED_MODEL = os.getenv("EURON_EMBED_MODEL", "euri-embedding")


def get_euron_embedding_model():
    """Return an OpenAIEmbeddings client for Euron's embedding model.

    Reads ``EURI_API_KEY`` from the environment / ``.env`` file. Raises a
    clear error if the key is missing, instead of failing later with an
    opaque auth error from the gateway.
    """
    api_key = os.getenv("EURI_API_KEY")
    if not api_key:
        raise ValueError(
            "EURI_API_KEY is not set. Add it to a .env file in this folder "
            "(see .env.example) — it is your Euron EURI key, not a Google key."
        )
    return OpenAIEmbeddings(
        model=EURON_EMBED_MODEL,
        api_key=api_key,
        base_url=EURON_BASE_URL,
    )
