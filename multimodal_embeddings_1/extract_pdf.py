import os
import fitz  # PyMuPDF

PDF_PATH = "urban_energy_catalog.pdf"
IMAGE_DIR = "extracted_images"
os.makedirs(IMAGE_DIR, exist_ok=True)

def extract_content(pdf_path):
    doc = fitz.open(pdf_path)
    items = []

    for page_num in range(len(doc)):
        page = doc[page_num]

        # 1. Extract text
        text = page.get_text("text").strip()
        if text:
            # Simple paragraph chunking
            for idx, chunk in enumerate(text.split("\n\n")):
                clean = chunk.strip()
                if len(clean) > 30:  # skip tiny headers/page numbers
                    items.append({
                        "type": "text",
                        "content": clean,
                        "page": page_num + 1,
                        "source": f"page_{page_num + 1}_text_{idx}"
                    })

        # 2. Extract images
        for img_index, img in enumerate(page.get_images(full=True)):
            xref = img[0]
            base_image = doc.extract_image(xref)
            ext = base_image["ext"]
            img_path = os.path.join(IMAGE_DIR, f"page_{page_num + 1}_img_{img_index}.{ext}")
            
            with open(img_path, "wb") as f:
                f.write(base_image["image"])

            items.append({
                "type": "image",
                "content": img_path,
                "page": page_num + 1,
                "source": f"page_{page_num + 1}_img_{img_index}"
            })

    return items

if __name__ == "__main__":
    extracted = extract_content(PDF_PATH)
    print(f"Extracted {len(extracted)} total items:")
    for item in extracted:
        print(f"  - [{item['type']}] Page {item['page']}: {item['source']}")
