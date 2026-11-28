# Task 21E — Continuous Semantic Coverage (40-90s)

## 1. Execution Summary
Analyzed 40-90s in five 10-second windows using balanced perception contract. One model instance kept loaded across all requests. Window 70-80 truncated (finish=length). All others completed without truncation.

## 2. Technical Configuration
- Model: Qwen3VL-8B, llama-server Vulkan, B2 config
- Windows: 40-50, 50-60, 60-70, 70-80, 80-90
- Max tokens: 1536, temp 0.2
- Frames: 3 per window
- Evidence: transcript + OCR/HUD (included in prompt)

## 3. Window Results

### Window 40-50s
- Finish: stop, Tokens: 3317, Time: 35.77s
- Transcript: Well, we know where he's going to be going.
- Response (first 600 chars): DIRECTLY_OBSERVED_FACTS:
- Frame 41s: First-person view of a bow being drawn. The player’s hands are visible holding the bow. A wooden structure with metal trusses is in the foreground. A compass HUD is visible at the top of the screen, showing cardinal directions (N, NE, SE, etc.) and degrees (310, 330, 340, 350, 40, 50, 60, 70, 80, 830, 88, 89). A red “STARVING” indicator with the number “31” is visible in the bottom right. Other HUD elements include “100” and “110” (possibly health or stamina), “20” and “29” (possibly resource or ammo), and “V” and “imslacks” (possibly player name or team i

### Window 50-60s
- Finish: stop, Tokens: 3103, Time: 32.67s
- Transcript: He's got a gun! Bro, he's a rat. No, please don't. No!
- Response (first 600 chars): DIRECTLY_OBSERVED_FACTS:
- Frame 00:51: A person is lying prone on a wooden structure. The structure appears to be part of a larger, partially collapsed metal framework. In the background, there is a body of water, green terrain, and a red-and-white striped lighthouse. The player’s hand and a bow are visible in the foreground.
- Frame 00:55: The player is holding a bow with a drawn string. The camera angle is from above the wooden structure. A person is visible running on the ground below the structure, moving away from the player’s position. The environment remains consistent with the previou

### Window 60-70s
- Finish: stop, Tokens: 3468, Time: 41.1s
- Transcript: What kind of people are here? Ooh, military great. Extended mag, who gives a shit?
- Response (first 600 chars): DIRECTLY_OBSERVED_FACTS:
- At 00:01:00, the player is on a wooden structure overlooking a body of water with distant land and trees. A character is lying prone on the wooden platform. The HUD shows “LOOT” above the prone character and a health bar at 100/100. The player’s inventory is visible at the bottom, showing a weapon and tools. The player’s status shows “STARVING 26” and a health bar at 100.
- At 00:01:05, the player is viewing the inventory screen of a character named “Joseph.” The inventory contains various items with quantities (e.g., “x15,” “x300,” “x143”). The character model is vi

### Window 70-80s
- Finish: length, Tokens: 3506, Time: 43.52s
- Transcript: Okay, money. What the hell was that? Somebody just flew down off the edge.
- Response (first 600 chars): DIRECTLY_OBSERVED_FACTS:
- At 00:00:07 (71s): The player is in an inventory screen. A character named “Joseph” is displayed on the left. The inventory contains items including “Soap x2” in the Loot section, and “x3” and “x152” in the Inventory section. The player’s health, stamina, and hunger bars are visible at the bottom right. The player is “STARVING” with a value of 7.
- At 00:00:08 (75s): The player is in a third-person view, looking at a tall metal tower structure partially obscured by trees. The sun is low on the horizon. The player’s inventory is visible at the bottom, showing a weapon

### Window 80-90s
- Finish: stop, Tokens: 2886, Time: 34.77s
- Transcript: Oh, what the fuck?
- Response (first 600 chars): DIRECTLY_OBSERVED_FACTS:
- At 00:01:21, the player is in an outdoor environment with tall grass, trees, and a large red metal structure (likely a power line tower) in the background. The sky is dim, suggesting dawn or dusk.
- At 00:01:25, the player is viewing an inventory screen for a character named “Joseph.” The screen shows categories: “LOOT,” “HATS,” “Clothing,” “Belt,” and “INVENTORY.” Joseph’s inventory contains items such as a knife, a rifle, and a medical kit. The character model is visible on the left, wearing a vest and pants. The player’s health (82) and stamina (59) are displayed 

## 4. Performance and Resources
- Total processing: 187.83s
- Baseline RAM: 13.808GB, Peak RAM: ~13.9GB, Post-cleanup RAM: 7.853GB
- Window 70-80 truncated at 1536 tokens (finish=length)

## 5. Artifacts
- Windows: semantic_coverage_v2/window_40_50.json ... window_80_90.json
- Summary: semantic_coverage_v2/coverage_summary.json
- Server log: semantic_coverage_v2/server.log
- Report: semantic_coverage_v2/report.md
- Source hash: ab4b8952... (unchanged)
- Checkpoint 4a35c1b: preserved

