# Birreria dei Mostri — Art Mapping (`monster-homebrewery-art`)

Companion Foundry VTT (**v14 / Pathfinder 2e**) module providing full-body sheet portraits and Foundry V14 **Dynamic Token Ring** pop-out subjects (`subjectScale: 2`) for actors in [Birreria dei Mostri](https://github.com/SolMayer/Birreria-dei-Mostri) (`monster-homebrewery`) without modifying its upstream LevelDB packs.

**Current coverage (`v0.1.0`):** **418 / 474 actors (88.2%)** mapped across 31 folders (23 folders 100% complete).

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

PF2e's built-in declarative `flags.<module-id>["pf2e-art"]` loader only resolves packs in the `pf2e.*` namespace, while `ActorPF2e` looks up `game.pf2e.system.moduleArt.map.get("Compendium.<pack>.Actor.<id>")` for **any** pack.

[`scripts/art-mapping.mjs`](scripts/art-mapping.mjs) bridges that gap by:
1. Loading [`art-mapping.json`](art-mapping.json) on `ready`.
2. Injecting each mapped actor into `game.pf2e.system.moduleArt.map` under `Compendium.monster-homebrewery.creatures.Actor.<id>` with Paizo-style `prototypeToken.ring` metadata (`ring.enabled: true`, `ring.subject.scale`, `ring.subject.texture`, `texture.scaleX/Y`, and `flags.pf2e.autoscale: false`).
3. Updating the compendium `index` entry's `img` so portraits appear in the Compendium sidebar.
4. Wrapping `game.pf2e.system.moduleArt.refresh()` so mappings survive any PF2e art refresh.

---

## Development & Resuming Remaining Actors

- `data/actors-audit.json` & `data/actors-audit.csv` — Full audit of all 474 actors in `monster-homebrewery.creatures`.
- `tools/slice-token.py` — Slices full-body art into transparent `1024×1024` sheet portraits and Foundry `r = 2/3` Dynamic Token Ring pop-out subjects.
- `tools/generate-batch.py` — Resumable Gemini API batch generator (`gemini-nano-banana-3`) that skips completed actors and slices/verifies new ones.
- `tools/sync-mapping.mjs` — Regenerates `art-mapping.json` from assets in `art/portraits/` and `art/tokens/`:
  ```bash
  node tools/sync-mapping.mjs
  ```
