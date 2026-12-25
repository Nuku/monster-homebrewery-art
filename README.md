# Birreria dei Mostri & PF2e Bestiary — Art Mapping (`monster-homebrewery-art`)

A **Foundry VTT v14 (Pathfinder 2e)** art mapping module that adds **4,364** transparent full-body actor portraits and **Foundry V14 Dynamic Token Ring** pop-out subjects (**8,728** `1024×1024` WebP assets total) across **[Birreria dei Mostri](https://github.com/SolMayer/Birreria-dei-Mostri)** and **58 core PF2e bestiary compendiums** not covered by official Paizo token packs.

![Foundry V14 Dynamic Token Ring Showcase](docs/token-showcase.png)

---

## What It Does

- **Full-Body Sheet Portraits**: Transparent `1024×1024` WebP character and monster art for actor sheets and the compendium browser.
- **Foundry V14 Dynamic Token Ring Pop-Out Tokens**: Properly masked, `r = 2/3`-aligned subject textures (`ring.subject.texture` + per-actor `subjectScale`) so heads, horns, wings, and weapons break cleanly out of any Foundry Dynamic Token Ring while lower bodies stay tucked inside.
- **Non-Destructive & Official-Pack Friendly**: Uses Foundry's native `compendiumArtMappings`, `tokenRingSubjectMappings`, and `galleryDatasheets` without modifying upstream compendiums, and focuses on packs outside Paizo's official Bestiaries / Monster Core token modules.
- **Pathfinder Token Gallery Integration**: Registers both `Birreria dei Mostri Artwork` (474 entries) and `PF2e Core Bestiaries Artwork` (3,890 entries) into **Pathfinder Tokens: Character Gallery** (`pf2e-tokens-characters`) with filterable `category`, `ancestry`, `equipment`, `features`, and `special` tags.
- **100% Coverage**:
  - **Birreria dei Mostri** (`monster-homebrewery.creatures`): **474 / 474 actors (100%)**
  - **Core PF2e Bestiaries**: **3,890 actors across 58 packs** — Lost Omens, Rulebooks, Adventure Paths, Standalone Adventures & One-Shots, and Pathfinder Society Seasons 1–7.

---

## Requirements

- **Foundry VTT** v14 (verified on `14.370`)
- **Pathfinder 2e (`pf2e`)** system
- **[Birreria dei Mostri (`monster-homebrewery`)](https://github.com/SolMayer/Birreria-dei-Mostri)** v9.0.0+ *(optional / recommended — core PF2e bestiary mappings work with or without it)*

---

## Installation

### 1. Install `Birreria dei Mostri — Art Mapping`
In Foundry VTT → **Add-on Modules** → **Install Module**, paste this **Manifest URL**:
```text
https://github.com/Nuku/monster-homebrewery-art/releases/latest/download/module.json
```

### 2. *(Optional)* Install `Birreria dei Mostri`
If you also want the 474 homebrew creatures from Birreria dei Mostri, install its manifest:
```text
https://github.com/SolMayer/Birreria-dei-Mostri/releases/latest/download/module.json
```

### 3. Enable in Your World
1. Launch your **PF2e** world in Foundry VTT.
2. Open **Game Settings** → **Manage Modules**.
3. Enable **Birreria dei Mostri — Art Mapping** (`monster-homebrewery-art`) (and **Birreria dei Mostri** if installed), then click **Save Module Settings**.
4. Open any mapped compendium — actors automatically display their portraits in the compendium browser, full-body art on their sheets, and pop-out Dynamic Token Ring subjects when placed on a scene.

---

## Coverage Summary (`v1.25.0`)

| Category | Packs | Mapped Actors |
| --- | ---: | ---: |
| **Birreria dei Mostri** (`monster-homebrewery.creatures`) | 1 | **474** |
| **Lost Omens & Rulebook Bestiaries** (Lost Omens, Howl of the Wild, Rage of Elements, Battlecry!, Dark Archive, NPC Gallery, Blog) | 7 | **549** |
| **Adventure Paths** (Strength of Thousands, Agents of Edgewatch, Fists of the Ruby Phoenix, Age of Ashes, Blood Lords, Sky King's Tomb, Outlaws of Alkenstar, etc.) | 24 | **1,469** |
| **Standalone Adventures & One-Shots** (Vaultlines, Feybound, Bastion of Blasphemies, Prey for Death, Dead God's Hand, etc.) | 19 | **544** |
| **Pathfinder Society (Seasons 1–7 + Introductions)** | 8 | **1,328** |
| **Total** | **59** | **4,364** |

<details>
<summary><strong>Full 59-Pack Breakdown (click to expand)</strong></summary>

| Compendium Pack | Actors |
| --- | ---: |
| `monster-homebrewery.creatures` | 474 |
| `pf2e.abomination-vaults-bestiary` | 6 |
| `pf2e.age-of-ashes-bestiary` | 102 |
| `pf2e.agents-of-edgewatch-bestiary` | 129 |
| `pf2e.bastion-of-blasphemies-bestiary` | 68 |
| `pf2e.battlecry-bestiary` | 55 |
| `pf2e.blog-bestiary` | 30 |
| `pf2e.blood-lords-bestiary` | 95 |
| `pf2e.claws-of-the-tyrant-bestiary` | 27 |
| `pf2e.crown-of-the-kobold-king-bestiary` | 27 |
| `pf2e.curtain-call-bestiary` | 44 |
| `pf2e.dawn-of-the-frogs` | 17 |
| `pf2e.extinction-curse-bestiary` | 6 |
| `pf2e.fall-of-plaguestone-bestiary` | 21 |
| `pf2e.feybound-bestiary` | 75 |
| `pf2e.fists-of-the-ruby-phoenix-bestiary` | 127 |
| `pf2e.gatewalkers-bestiary` | 64 |
| `pf2e.hellbreakers-bestiary` | 58 |
| `pf2e.hells-destiny-bestiary` | 83 |
| `pf2e.howl-of-the-wild-bestiary` | 74 |
| `pf2e.kingmaker-bestiary` | 1 |
| `pf2e.lost-omens-bestiary` | 308 |
| `pf2e.malevolence-bestiary` | 12 |
| `pf2e.menace-under-otari-bestiary` | 20 |
| `pf2e.myth-speaker-bestiary` | 5 |
| `pf2e.night-of-the-gray-death-bestiary` | 15 |
| `pf2e.npc-gallery` | 1 |
| `pf2e.one-shot-bestiary` | 28 |
| `pf2e.outlaws-of-alkenstar-bestiary` | 82 |
| `pf2e.pathfinder-dark-archive` | 7 |
| `pf2e.pfs-introductions-bestiary` | 4 |
| `pf2e.pfs-season-1-bestiary` | 259 |
| `pf2e.pfs-season-2-bestiary` | 199 |
| `pf2e.pfs-season-3-bestiary` | 197 |
| `pf2e.pfs-season-4-bestiary` | 175 |
| `pf2e.pfs-season-5-bestiary` | 184 |
| `pf2e.pfs-season-6-bestiary` | 252 |
| `pf2e.pfs-season-7-bestiary` | 58 |
| `pf2e.prey-for-death-bestiary` | 36 |
| `pf2e.quest-for-the-frozen-flame-bestiary` | 64 |
| `pf2e.rage-of-elements-bestiary` | 74 |
| `pf2e.revenge-of-the-runelords-bestiary` | 54 |
| `pf2e.rusthenge-bestiary` | 18 |
| `pf2e.season-of-ghosts-bestiary` | 57 |
| `pf2e.seven-dooms-for-sandpoint-bestiary` | 53 |
| `pf2e.shades-of-blood-bestiary` | 73 |
| `pf2e.shadows-at-sundown-bestiary` | 13 |
| `pf2e.sky-kings-tomb-bestiary` | 85 |
| `pf2e.spore-war-bestiary` | 61 |
| `pf2e.stolen-fate-bestiary` | 3 |
| `pf2e.strength-of-thousands-bestiary` | 146 |
| `pf2e.the-dead-gods-hand-bestiary` | 29 |
| `pf2e.the-enmity-cycle-bestiary` | 12 |
| `pf2e.the-slithering-bestiary` | 9 |
| `pf2e.triumph-of-the-tusk-bestiary` | 70 |
| `pf2e.troubles-in-grayce-bestiary` | 27 |
| `pf2e.troubles-in-otari-bestiary` | 12 |
| `pf2e.vaultlines-bestiary` | 78 |
| `pf2e.wardens-of-wildwood-bestiary` | 1 |

</details>

---

## How It Works

This module uses **Foundry VTT V12–V14's native `compendiumArtMappings`** and **`tokenRingSubjectMappings`** flags in [`module.json`](module.json) (matching official *Pathfinder Tokens* modules), with [`art-mapping.json`](art-mapping.json) formatted as direct `PrototypeToken` partials (`token.texture.{src, scaleX, scaleY}`, `token.ring.subject.{texture, scale}`, `token.randomImg`, and `token.flags.pf2e`).

[`scripts/art-mapping.mjs`](scripts/art-mapping.mjs) also mirrors the same entries into `game.pf2e.system.moduleArt.map` and wraps `moduleArt.refresh()` as a belt-and-suspenders fallback for PF2e's `ActorPF2e._initializeSource`.

---

## Pipeline & Tools

- [`data/visual-descriptions.json`](data/visual-descriptions.json) — Curated visual descriptions and poses for all 57 core PF2e packs.
- [`tools/slice-token.py`](tools/slice-token.py) — Removes solid backgrounds, exports transparent `1024×1024` sheet portraits, and builds Foundry `r = 2/3` Dynamic Token Ring pop-out subjects with `.meta.json` scale sidecars.
- [`tools/sync-mapping.mjs`](tools/sync-mapping.mjs) — Regenerates `art-mapping.json` from assets in `art/portraits/` and `art/tokens/`:
  ```bash
  node tools/sync-mapping.mjs
  ```
