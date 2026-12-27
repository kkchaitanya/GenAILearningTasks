import base64
import mimetypes
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.environ["EURI_API_KEY"],
    base_url="https://api.euron.one/api/v1/euri",
)

EMBED_MODEL = "euri-embedding-multimodal"
DIMENSIONS = 768  # default unit-length vector size returned by the model


def _image_to_data_url(image_path: str) -> str:
    mime_type, _ = mimetypes.guess_type(image_path)
    mime_type = mime_type or "image/png"
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime_type};base64,{b64}"


def _format_item(item: dict):
    if item["type"] == "text":
        return item["content"]
    elif item["type"] == "image":
        return {"image": _image_to_data_url(item["content"])}
    else:
        raise ValueError(f"Unsupported item type: {item['type']}")


def get_euron_embeddings(items: list[dict]) -> list[list[float]]:
    """Embed a batch of text/image items in a single API call."""
    formatted_inputs = [_format_item(item) for item in items]
    resp = client.embeddings.create(model=EMBED_MODEL, input=formatted_inputs)
    return [d.embedding for d in resp.data]


def get_euron_embedding(item: dict) -> list[float]:
    """Embed a single item (text or image)."""
    return get_euron_embeddings([item])[0]
