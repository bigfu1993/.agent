---
name: game-asset-generation-cellcog
description: 使用 CellCog 生成成套游戏素材、动画帧或多模态资源。适用于用户指定该服务的游戏制作，独立 GLB 任务用 3d-model-generation-cellcog。
metadata:
  openclaw:
    emoji: "🎮"
    os: [darwin, linux, windows]
    requires:
      bins: [python3]
      env: [CELLCOG_API_KEY]
  author: CellCog
  homepage: https://cellcog.ai
  dependencies: [cellcog]
---
# Game Asset Generation - Build Game Worlds, Not Just Sprites

Game development assets and prototypes with character consistency across all assets.

Game development is a multi-discipline problem — mechanics, art, music, UI, and level design all need to feel unified. CellCog reasons deeply about your game's vision first, then produces character-consistent art, tilesets, music, sound effects, UI elements, 3D models, and full game design documents — all cohesive from a single brief.

## 调用前核对

- 确认用户已选择 CellCog，且授权覆盖要外发的素材、任务数量和可能的费用。只传本次所需数据，不发送密钥或无关项目文件。
- 优先读当前可用的 `cellcog` 技能或对应版本 SDK 文档，核对 provider、文件上传方式、返回值、任务状态和计费档位。缺少可用依赖或授权时先交付提示词与素材清单，说明未提交任务。
- 只检查 `CELLCOG_API_KEY` 是否已配置，不打印其值。示例中的 provider 应取实际宿主对应的值，异步通知仅发往已核实且获授权的会话。

```python
from cellcog import CellCogClient

client = CellCogClient(agent_provider=provider)
result = client.create_chat(prompt=prompt, task_label=task_label, chat_mode="agent")
```

若提交超时或状态不明确，先按任务记录查重。未确认失败或超出原有授权时不重复提交。交付前检查返回的实际文件、格式及项目要求，不能把已受理当成已完成。

---

## What You Can Create

### Character Design

Bring your game characters to life:

- **Player Characters**: "Design a cyberpunk samurai protagonist with multiple poses"
- **NPCs**: "Create a friendly merchant character for a fantasy RPG"
- **Enemies**: "Design a boss monster - corrupted tree guardian"
- **Character Sheets**: "Create a full character sheet with idle, run, attack poses"
- **Portraits**: "Generate dialogue portraits for my visual novel cast"

**Example prompt:**
> "Design a main character for a cozy farming game:
> 
> Style: Stardew Valley / pixel art inspired but higher resolution
> Character: Young farmer, customizable gender, friendly expression
> 
> Need:
> - Front, back, side views
> - Idle pose
> - Walking animation frames (4 directions)
> - Tool-holding poses (hoe, watering can)
> 
> Color palette: Warm, earthy tones"

### Environment & Tiles

Build your game worlds:

- **Tilesets**: "Create a forest tileset for a top-down RPG"
- **Backgrounds**: "Design parallax backgrounds for a side-scroller"
- **Level Concepts**: "Create concept art for a haunted mansion level"
- **Props**: "Generate decorative props for a medieval tavern"
- **UI Elements**: "Design health bars, inventory slots, and buttons"

**Example prompt:**
> "Create a tileset for a dungeon crawler:
> 
> Style: 16-bit inspired, dark fantasy
> 
> Include:
> - Floor tiles (stone, dirt, water)
> - Wall tiles (brick, cave, decorated)
> - Doors (wooden, iron, magic)
> - Props (torches, chests, barrels, bones)
> - Traps (spikes, pressure plates)
> 
> All tiles should seamlessly connect."

### Game Concepts

Develop your game ideas:

- **Game Design Documents**: "Create a GDD for a roguelike deckbuilder"
- **Story Outlines**: "Write the main storyline for a sci-fi RPG"
- **Mechanics Design**: "Design a unique combat system for my action game"
- **World Building**: "Create the lore for a post-apocalyptic world"
- **Pitch Decks**: "Build a pitch deck for my indie game to show publishers"

**Example prompt:**
> "Create a game design document for a mobile puzzle game:
> 
> Core concept: Match-3 meets city building
> Target: Casual players, 5-minute sessions
> 
> Include:
> - Core loop explanation
> - Progression system
> - Monetization strategy (ethical F2P)
> - First 10 levels design
> - Art style recommendations
> 
> Reference games: Gardenscapes meets SimCity"

### 3D Models & Assets

Production-ready 3D models in GLB format for your game engine:

- **Characters**: "Create a 3D model of my RPG protagonist"
- **Weapons & Items**: "Generate 3D weapon models — sword, axe, bow, staff"
- **Props**: "Create 3D dungeon props — chests, barrels, torches"
- **Vehicles**: "Build a low-poly spaceship for my mobile game"
- **Environment pieces**: "Generate 3D trees, rocks, and buildings for my world"

CellCog handles the full pipeline — describe what you want, and it generates optimized reference images then converts to textured 3D models. Batch generation supported (e.g., "create 10 weapon models").

GLB output works with Unity, Unreal, Godot, Three.js, and Blender. Specify poly count and PBR materials for your target platform.

For dedicated 3D generation workflows, also check out `3d-model-generation-cellcog`.

### Sprites & Animation

Assets ready for your game engine:

- **Sprite Sheets**: "Create a sprite sheet for a ninja character"
- **Animated Effects**: "Design explosion and hit effect animations"
- **Items**: "Generate icons for weapons, potions, and armor"
- **Particle Effects**: "Create magic spell effect concepts"

### UI/UX Design

Make your game feel polished:

- **Main Menus**: "Design a main menu for a horror game"
- **HUD Elements**: "Create health, mana, and stamina bars"
- **Inventory Systems**: "Design an inventory UI for a survival game"
- **Dialogue Boxes**: "Create dialogue UI for a visual novel"

---

## Art Styles

| Style | Best For | Characteristics |
|-------|----------|-----------------|
| **Pixel Art** | Retro, indie | Nostalgic, clear, limited palette |
| **Hand-Painted** | RPGs, fantasy | Rich, detailed, artistic |
| **Vector/Flat** | Mobile, casual | Clean, scalable, modern |
| **Low Poly 3D** | Stylized 3D games | Geometric, distinctive |
| **Anime/Manga** | Visual novels, JRPGs | Expressive, stylized |
| **Realistic** | AAA-style | Detailed, immersive |
| **3D Models (GLB)** | Game engines, AR/VR | Textured, customizable topology and poly count |

---

## Choosing Mode & Tier

| Scenario | Recommended |
|----------|-------------|
| Individual assets and small sets | `chat_mode="agent"` (defaults to the `"core"` tier) |
| Full game concepts, complex world building, style-consistent asset fleets | `chat_mode="agent", chat_tier="max"` |

档位以当前服务契约为准。质量不满意时先检查原始要求与可修正项，付费重试或切换 `max` 须在用户已授权的范围内。

Agent Team (`chat_mode="team"`) is reserved for deep research — don't use it for game asset generation.

---

## Example Prompts

**Full character design:**
> "Design an enemy type for my metroidvania:
> 
> Concept: Shadow creatures that emerge from walls
> Behavior: Ambush predator, retreats when hit
> 
> Need:
> - Concept art showing the creature emerging from shadow
> - Idle animation frames (lurking)
> - Attack animation frames
> - Death/dissolve animation
> 
> Style: Dark, fluid, unsettling but not gory (Teen rating)"

**Complete tileset:**
> "Create a complete tileset for a beach/tropical level:
> 
> Style: Bright, colorful, 32x32 pixel tiles
> 
> Include:
> - Sand (multiple variations)
> - Water (shallow, deep, animated waves)
> - Palm trees and tropical plants
> - Rocks and cliffs
> - Beach items (shells, starfish, umbrellas)
> - Wooden platforms/bridges
> 
> Should work for a platformer game."

**Game concept:**
> "Design a game concept: 'Wizard's Delivery Service'
> 
> Pitch: You're a wizard who delivers magical packages across a fantasy kingdom
> Genre: Cozy adventure / time management
> Platform: PC and Switch
> 
> I need:
> - Core gameplay loop
> - Progression systems
> - Character concepts for the wizard and NPCs
> - 3 sample delivery missions
> - Art style moodboard
> 
> Vibe: Studio Ghibli meets Overcooked"

---

## Tips for Better Game Assets

1. **Specify dimensions**: "32x32 tiles" or "1920x1080 background" prevents mismatched assets.

2. **Reference existing games**: "Style like Hollow Knight" or "Celeste-inspired" gives clear direction.

3. **Think about implementation**: Request assets in formats your engine can use. Mention if you need transparency, layers, or specific file types.

4. **Consistency matters**: When requesting multiple assets, describe your game's overall style guide so everything matches.

5. **Animation frames**: Specify frame count and whether you need sprite sheets or individual frames.

6. **Consider your scope**: Start with placeholder assets and iterate. Perfect is the enemy of shipped.

---

## 缺少依赖时

以下为可选安装示例。仅在用户授权安装后，根据当前官方说明核对包来源、版本与目标环境，再选择相应方式。

**Claude Code, Cursor, Codex + 70 more agents:** `npx skills add cellcog/skills --skill cellcog`
**OpenClaw:** `openclaw skills install @cellcog/cellcog`
**CellCog plugin users:** run `/cellcog-setup` (or `/cellcog:cellcog-setup` depending on your tool)
**Manual setup:** `pip install -U cellcog` and set `CELLCOG_API_KEY`. See the **cellcog** skill for SDK reference.
