import json
for v, d in [("zombie", "zombie_0f246058bcc20a43"), ("rust", "rust_faafd80305a2e83f")]:
    r = json.load(open(f"research/creative_foundation/_cache/{d}/visual.json", encoding="utf-8"))["response"]
    print("==", v, "==")
    print(json.dumps(r, indent=1)[:1800])
    print()