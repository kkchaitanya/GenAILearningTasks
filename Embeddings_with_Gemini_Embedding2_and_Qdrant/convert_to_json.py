import os
import json
import gzip

# Paths
INPUT_DIR = r"C:\Users\Dell\Downloads\corpus\corpus"
OUTPUT_DIR = r"C:\Users\Dell\Downloads\corpus\extracted_json"

print(f"Scanning for files in: {INPUT_DIR}\n")

converted_count = 0

# Walk through all directories and subdirectories
for root, dirs, files in os.walk(INPUT_DIR):
    for filename in files:
        # Target .jsonl.gz and .jsonl files
        if not (filename.endswith(".jsonl.gz") or filename.endswith(".jsonl")):
            continue

        file_path = os.path.join(root, filename)

        # Preserve relative directory structure (e.g., chargeback_narratives/holdout)
        rel_dir = os.path.relpath(root, INPUT_DIR)
        target_dir = os.path.join(OUTPUT_DIR, rel_dir)
        os.makedirs(target_dir, exist_ok=True)

        # Determine target .json filename
        if filename.endswith(".jsonl.gz"):
            base_name = filename[:-9]  # Remove .jsonl.gz
        else:
            base_name = filename[:-6]  # Remove .jsonl

        out_file_path = os.path.join(target_dir, f"{base_name}.json")
        print(f"Converting: {os.path.join(rel_dir, filename)} -> {os.path.join(rel_dir, base_name + '.json')}")

        records = []
        is_gz = file_path.endswith(".gz")
        open_func = gzip.open if is_gz else open

        with open_func(file_path, mode="rt", encoding="utf-8", errors="ignore") as f:
            for line_num, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    print(f"  Warning: Skipped corrupted line {line_num} in {filename}")

        # Save as a formatted JSON array [...]
        with open(out_file_path, "w", encoding="utf-8") as out_f:
            json.dump(records, out_f, ensure_ascii=False, indent=2)

        converted_count += 1
        print(f"  Saved {len(records)} records.")

print(f"\nDone! Converted {converted_count} file(s) into: {OUTPUT_DIR}")