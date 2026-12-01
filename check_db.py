import sys
sys.path.insert(0, "app")
sys.stdout.reconfigure(encoding="utf-8")

from indexing import ensure_index
from retrieval import retrieve

col = ensure_index()
print(f"Total chunks : {col.count()}")

# Chunks biologie
print("\n=== Chunks biologie ===")
for i, node in enumerate(retrieve("cours biologie departement enseignement", top_n=8)):
    meta = node.node.metadata
    src = meta.get("title") or meta.get("file_name") or meta.get("source") or "?"
    print(f"[{i+1}] {src}")
    print(f"     {node.node.get_content()[:250]}\n")

# Sources contenant "bio"
all_meta = col.get(include=["metadatas"])["metadatas"]
bio = sorted({m["source"] for m in all_meta if "bio" in m.get("source", "")})
print(f"\n=== Sources contenant 'bio' : {len(bio)} ===")
for src in bio:
    print(f"  {src}")
