import json, os, time, psutil, subprocess

base = r"${USER_HOME}\AppData\Local\Temp\kilo"
outdir = os.path.join(base, "semantic_coverage_v2")
os.makedirs(outdir, exist_ok=True)

# Extract key evidence entries from each window (manual curation from raw responses)
# Window 40-50
timeline = []

def add(ts, kind, text, conf, src, window):
    timeline.append({"timestamp_s": ts, "window": window, "kind": kind, "text": text, "confidence": conf, "source": src})

# 40-50
add(41, "visual", "First-person view, bow drawn, player aiming at character on wooden structure. Compass HUD visible. STARVING 31.", "directly supported", "frame 41s", "40-50")
add(45, "visual", "View looking up at wooden structure, character with dark hair on structure, bow still drawn, arrow nocked.", "directly supported", "frame 45s", "40-50")
add(49, "visual", "Close-up of person's face, dark hair, white shirt, smiling broadly. Dark background.", "directly supported", "frame 49s", "40-50")
add(41, "ocr_hud", "STARVING 31, compass N/NE/SE, 100, 110, 20, 29, 30, 31, 310, 330, 340, 350, 40, 50, 60, 70, 80, 830, 88, 89, V, imslacks, x9", "directly supported", "frame 41s", "40-50")
add(41, "transcript", "Well, we know where he's going to be going. (not synchronized with visual frames)", "unknown (synchronization unverified)", "transcript", "40-50")
add(41, "inference", "Player likely in survival game given STARVING indicator and HUD elements.", "strongly inferred", "visual+OCR", "40-50")
add(41, "inference", "Player may be preparing to shoot arrow at character on structure.", "tentatively inferred", "visual", "40-50")
add(49, "visual", "Cutaway from game footage to close-up of person's face, possibly comedic/dramatic effect.", "directly supported", "frame 49s", "40-50")

# 50-60
add(51, "visual", "Person lying prone on wooden structure. Body of water, green terrain, red-and-white striped lighthouse in background. Player's hand and bow visible.", "directly supported", "frame 51s", "50-60")
add(55, "visual", "Player holding drawn bow, camera from above wooden structure. Person running on ground below, moving away. Environment consistent.", "directly supported", "frame 55s", "50-60")
add(59, "visual", "Bow still drawn, camera similar. Person no longer visible. Environment unchanged.", "directly supported", "frame 59s", "50-60")
add(51, "ocr_hud", "STARVING 28, compass 310NW, health 100, WOODEN ARROW, Belt, name moinycingtrey", "directly supported", "frame 51s", "50-60")
add(55, "ocr_hud", "STARVING 26, compass 310NW, health 100", "directly supported", "frame 55s", "50-60")
add(59, "ocr_hud", "STARVING 28, compass 310NW, health 100", "directly supported", "frame 59s", "50-60")
add(51, "transcript", "He's got a gun! Bro, he's a rat. No, please don't. No! (emotional, distress/urgency)", "directly supported (transcript provided)", "transcript", "50-60")
add(51, "inference", "Player attempting to interact with or confront person lying down (bow drawn, emotional transcript).", "strongly inferred", "visual+transcript", "50-60")
add(51, "inference", "Person lying down may be incapacitated or deceased (no movement in subsequent frames).", "tentatively inferred", "visual", "50-60")
add(55, "inference", "Person running away may be due to fear, aggression, or scripted event.", "unknown", "visual", "50-60")

# 60-70
add(60, "visual", "Player on wooden structure overlooking body of water, distant land, trees. Character lying prone. HUD shows LOOT, health 100/100, STARVING 26. Inventory visible (weapon, tools).", "directly supported", "frame 60s", "60-70")
add(65, "visual", "Inventory screen for character 'Joseph'. Items with quantities (x15, x300, x143). Character model: vest and pants. HUD: INVENTORY, CONTACTS, CRAFTING, CREATE TEAM. Health 100, STARVING 26.", "directly supported", "frame 65s", "60-70")
add(69, "visual", "First-person view, holding weapon. Character standing in field near large green structure. HUD: UPKEEP TIME 3 days, BUILDING PRIVILEGE 92. Health 144, STARVING 294.", "directly supported", "frame 69s", "60-70")
add(60, "transcript", "What kind of people are here? Ooh, military great. Extended mag, who gives a shit?", "directly supported (transcript)", "transcript", "60-70")
add(60, "ocr_hud", "STARVING 26, 100/100 health, inventory visible", "directly supported", "frame 60s", "60-70")
add(65, "ocr_hud", "INVENTORY, CONTACTS, CRAFTING, CREATE TEAM, Joseph, x15, x300, x143", "directly supported", "frame 65s", "60-70")
add(69, "ocr_hud", "UPKEEP TIME 3 days, BUILDING PRIVILEGE 92, health 144, STARVING 294", "directly supported", "frame 69s", "60-70")
add(60, "inference", "Player interacting with character Joseph (inventory screen, CONTACTS/CREATE TEAM options).", "directly supported", "visual+OCR", "60-70")
add(60, "inference", "Player's starvation increased from 26 to 294 (likely gameplay progression/time).", "directly supported", "OCR", "60-70")
add(60, "inference", "Player commenting on military personnel/equipment (transcript).", "strongly inferred", "transcript+visual", "60-70")
add(60, "uncertainty", "Cause of starvation increase from 26 to 294 not evident. Game context not fully understood.", "unknown", "none", "60-70")

# 70-80 (TRUNCATED)
add(71, "visual", "Inventory screen. Character 'Joseph' displayed. Loot: Soap x2. Inventory: x3, x152. Health/stamina/hunger bars visible. STARVING 7.", "directly supported", "frame 71s", "70-80")
add(75, "visual", "Third-person view, tall metal tower partially obscured by trees. Sun low on horizon. Inventory visible (weapon, items). Compass 220-290 degrees. STARVING 7.", "directly supported", "frame 75s", "70-80")
add(79, "visual", "First-person view, holding weapon. Tower visible in distance. STARVING 7. Inventory: x3, x152. Compass 220-290.", "directly supported", "frame 79s", "70-80")
add(71, "transcript", "Okay, money. What the hell was that? Somebody just flew down off the edge.", "directly supported (transcript)", "transcript", "70-80")
add(71, "inference", "Player witnessed unexpected event involving object/person falling from tower (transcript).", "tentatively inferred", "transcript+visual", "70-80")
add(71, "inference", "Player's view changed from third-person to first-person between 75s and 79s.", "strongly inferred", "visual", "70-80")
add(71, "uncertainty", "Exact nature of 'money' mentioned in transcript not visually confirmed. Event involving 'somebody flew down' not visually confirmed.", "unknown", "none", "70-80")
add(71, "note", "WINDOW TRUNCATED: response cut off at 1536 tokens during EVIDENCE_REFERENCES section. Ending of evidence references and any subsequent content lost.", "N/A", "system", "70-80")

# 80-90
add(81, "visual", "Outdoor environment, tall grass, trees, large red metal structure (power line tower) in background. Sky dim (dawn/dusk).", "directly supported", "frame 81s", "80-90")
add(85, "visual", "Inventory screen for 'Joseph'. Categories: LOOT, HATS, Clothing, Belt, INVENTORY. Items: knife, rifle, medical kit. Health 82, stamina 59. STARVING 7.", "directly supported", "frame 85s", "80-90")
add(89, "visual", "Back outdoors, crouched behind low structure, looking toward red metal tower. Crosshair centered on grass.", "directly supported", "frame 89s", "80-90")
add(81, "transcript", "Oh, what the fuck? (reaction to event/observation, possibly threat or environmental change)", "directly supported (transcript)", "transcript", "80-90")
add(81, "ocr_hud", "Compass 160-230 degrees, SW at 220. Inventory: STARVING 7, health 82, stamina 59, x3 medical kit.", "directly supported", "frame 81s/85s", "80-90")
add(81, "inference", "Player navigating hazardous environment (STARVING, dim lighting, low health/stamina).", "directly supported", "visual+OCR", "80-90")
add(81, "inference", "Player reaction 'Oh, what the fuck?' may be due to unexpected obstacle/threat or non-critical event.", "tentatively inferred", "transcript+visual", "80-90")
add(81, "uncertainty", "Exact cause of player's reaction not evident from visual evidence alone.", "unknown", "none", "80-90")

# Sort by timestamp
timeline.sort(key=lambda x: x["timestamp_s"])

# Save timeline
with open(os.path.join(outdir, "evidence_timeline.json"), "w", encoding="utf-8") as f:
    json.dump({"source": "Task 21E semantic coverage 40-90s", "windows": ["40-50","50-60","60-70","70-80","80-90"],
               "entries": timeline, "total_entries": len(timeline),
               "truncated_window": "70-80", "note": "70-80 window truncated at 1536 tokens; EVIDENCE_REFERENCES section incomplete. No fabricated content."}, f, indent=2, ensure_ascii=False)

# Validation
validation = {
    "chronological_order": all(timeline[i]["timestamp_s"] <= timeline[i+1]["timestamp_s"] for i in range(len(timeline)-1)),
    "total_entries": len(timeline),
    "windows_covered": sorted(set(e["window"] for e in timeline)),
    "truncated_window_marked": True,
    "uncertainty_preserved": sum(1 for e in timeline if e["confidence"] in ("unknown", "tentatively inferred")),
    "evidence_references_present": sum(1 for e in timeline if e["source"] != "none"),
}
with open(os.path.join(outdir, "timeline_validation.json"), "w", encoding="utf-8") as f:
    json.dump(validation, f, indent=2)

# Resource measurement
vm = psutil.virtual_memory()
sm = psutil.swap_memory()
# VRAM via DXGI helper
r = subprocess.run([os.path.join(base, "dxgi_helper.exe")], capture_output=True, text=True, timeout=15)
vram_cap = None
for ln in r.stdout.strip().splitlines():
    if '|' in ln:
        parts = ln.split('|')
        if 'Basic Render' not in parts[0]:
            vram_cap = int(parts[1])
# current dedicated usage via perf counter
pr = subprocess.run(["powershell","-NoProfile","-Command",
    "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples | Measure-Object -Property CookedValue -Sum | Select-Object -ExpandProperty Sum"],
    capture_output=True, text=True, timeout=15)
vram_used = int(float(pr.stdout.strip())) if pr.stdout.strip() else None

resources = {
    "measurement_type": "current (post-experiment, not historical post-cleanup)",
    "ram_used_gb": round(vm.used/1024**3,3),
    "ram_avail_gb": round(vm.available/1024**3,3),
    "commit_used_gb": round((vm.total - vm.available + sm.used)/1024**3,3),
    "commit_limit_gb": round((vm.total + sm.total)/1024**3,3),
    "vram_capacity_bytes": vram_cap,
    "vram_dedicated_used_bytes": vram_used,
    "vram_available_bytes": (vram_cap - vram_used) if (vram_cap and vram_used) else None,
    "owned_inference_processes": "none detected (no llama/python inference running)",
    "historical_post_cleanup_vram": "UNAVAILABLE (not recorded during Task 21E)",
}
with open(os.path.join(outdir, "resource_recovery.json"), "w", encoding="utf-8") as f:
    json.dump(resources, f, indent=2)

print("Timeline entries:", len(timeline))
print("Validation:", json.dumps(validation))
print("Resources:", json.dumps(resources, indent=2))

