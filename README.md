# Birreria dei Mostri — Art Mapping (`monster-homebrewery-art`)

Companion Foundry VTT (**v14 / Pathfinder 2e**) module providing full-body sheet portraits and Foundry V14 **Dynamic Token Ring** pop-out subjects (`subjectScale: 2`) for actors in [Birreria dei Mostri](https://github.com/SolMayer/Birreria-dei-Mostri) (`monster-homebrewery`) without modifying its upstream LevelDB packs.

**Current coverage (`v1.0.0`):** **474 / 474 actors (100.0%)** mapped across all **37 folders** (948 transparent `1024×1024` WebP assets).

---

## Requirements

This module **requires**:
- **Foundry VTT** v14 (verified on `14.370`)
- **Pathfinder 2e (`pf2e`)** system
- **[Birreria dei Mostri (`monster-homebrewery`)](https://github.com/SolMayer/Birreria-dei-Mostri)** v9.0.0+ — declared as a required dependency in `module.json` (`relationships.requires`)

---

## Installation

### 1. Install the required source module (`Birreria dei Mostri`)
In Foundry VTT → **Add-on Modules** → **Install Module**, paste this **Manifest URL**:
```text
https://github.com/SolMayer/Birreria-dei-Mostri/releases/latest/download/module.json
```

### 2. Install `Birreria dei Mostri — Art Mapping`

> **Note for Private Repositories:** Foundry VTT's built-in *Install Module* dialog fetches release URLs unauthenticated and cannot download directly from a **private** GitHub repository. Use the manual ZIP install below while this repository is private.

#### Manual ZIP Installation (Recommended for Private Repo)
1. Download **`monster-homebrewery-art.zip`** from the [latest GitHub Release](https://github.com/Nuku/monster-homebrewery-art/releases/latest).
2. Open your Foundry VTT User Data folder → `Data/modules/`.
3. Create a folder named `monster-homebrewery-art` and extract the contents of `monster-homebrewery-art.zip` into it so `module.json` sits at:
   ```text
   <FoundryUserData>/Data/modules/monster-homebrewery-art/module.json
   ```
4. Restart Foundry VTT (or return to Setup).

#### Manifest URL Installation (If Repository Is Made Public)
```text
https://github.com/Nuku/monster-homebrewery-art/releases/latest/download/module.json
```

### 3. Enable in Your World
1. Launch your **PF2e** world in Foundry VTT.
2. Open **Game Settings** → **Manage Modules**.
3. Enable **Birreria dei Mostri** (`monster-homebrewery`) and **Birreria dei Mostri — Art Mapping** (`monster-homebrewery-art`), then click **Save Module Settings**.
4. Open the **Birreria dei Mostri → Creatures** compendium — mapped actors will automatically show their portraits in the compendium browser, full-body art on their sheets, and pop-out Dynamic Token Ring subjects on the canvas.

---

## How It Works

This module uses **Foundry VTT V12–V14's native `compendiumArtMappings`** and **`tokenRingSubjectMappings`** flags in `module.json` (matching the official *Pathfinder Tokens: Bestiaries* and *Monster Core 2* packs), with [`art-mapping.json`](art-mapping.json) formatted as direct `PrototypeToken` partials (`token.texture.{src, scaleX, scaleY}`, `token.ring.subject.{texture, scale}`, `token.randomImg`, and `token.flags.pf2e`).

[`scripts/art-mapping.mjs`](scripts/art-mapping.mjs) also mirrors the same entries into `game.pf2e.system.moduleArt.map` and wraps `moduleArt.refresh()` as a belt-and-suspenders fallback for PF2e's `ActorPF2e._initializeSource`.

---

## Development & Resuming Remaining Actors

- `data/actors-audit.json` & `data/actors-audit.csv` — Full audit of all 474 actors in `monster-homebrewery.creatures`.
- `tools/slice-token.py` — Slices full-body art into transparent `1024×1024` sheet portraits and Foundry `r = 2/3` Dynamic Token Ring pop-out subjects.
- `tools/generate-batch.py` — Resumable Gemini API batch generator (`gemini-nano-banana-3`) that skips completed actors and slices/verifies new ones.
- `tools/sync-mapping.mjs` — Regenerates `art-mapping.json` from assets in `art/portraits/` and `art/tokens/`:
  ```bash
  node tools/sync-mapping.mjs
  ```
