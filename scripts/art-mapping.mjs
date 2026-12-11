const MODULE_ID = "monster-homebrewery-art";
const DEFAULT_MAPPING_PATH = `modules/${MODULE_ID}/art-mapping.json`;

let refreshWrapped = false;

/**
 * Convert a mapping entry into the ActorArtPartial shape expected by PF2e's
 * `game.pf2e.system.moduleArt.map` (merged onto compendium actors via `mergeObject`).
 */
function buildActorArtPartial(entry) {
  if (!entry || typeof entry !== "object") return null;

  const partial = {};

  if (typeof entry.actor === "string" && entry.actor.trim().length > 0) {
    partial.img = entry.actor.trim();
  }

  if (typeof entry.token === "string" && entry.token.trim().length > 0) {
    partial.prototypeToken = {
      texture: { src: entry.token.trim() },
    };
  } else if (entry.token && typeof entry.token === "object") {
    const tokenSpec = entry.token;
    const prototypeToken = {};

    if (typeof tokenSpec.img === "string" && tokenSpec.img.trim().length > 0) {
      prototypeToken.texture = { src: tokenSpec.img.trim() };
    }

    if (typeof tokenSpec.scale === "number" && tokenSpec.scale > 0) {
      prototypeToken.texture ??= {};
      prototypeToken.texture.scaleX = tokenSpec.scale;
      prototypeToken.texture.scaleY = tokenSpec.scale;
      prototypeToken.flags = { pf2e: { linkToActorSize: true, autoscale: false } };
    }

    if (typeof tokenSpec.randomImg === "boolean") {
      prototypeToken.randomImg = tokenSpec.randomImg;
    }

    if (tokenSpec.ring && typeof tokenSpec.ring === "object") {
      prototypeToken.ring = foundry.utils.deepClone(tokenSpec.ring);
      const ringScale = prototypeToken.ring?.subject?.scale;
      if (typeof ringScale === "number" && ringScale > 0 && !prototypeToken.flags?.pf2e) {
        prototypeToken.flags = { pf2e: { linkToActorSize: true, autoscale: false } };
      }
    }

    if (Object.keys(prototypeToken).length > 0) {
      partial.prototypeToken = prototypeToken;
    }
  }

  return Object.keys(partial).length > 0 ? partial : null;
}

/**
 * Fetch the art mapping JSON file configured on this module.
 */
async function loadArtMapping() {
  const mod = game.modules.get(MODULE_ID);
  const mappingPath = mod?.flags?.[MODULE_ID]?.mapping || DEFAULT_MAPPING_PATH;

  try {
    const response = await fetch(mappingPath);
    if (!response.ok) {
      console.warn(`${MODULE_ID} | Failed to load art mapping at ${mappingPath} (${response.status})`);
      return null;
    }
    const data = await response.json();
    return data && typeof data === "object" ? data : null;
  } catch (error) {
    console.warn(`${MODULE_ID} | Error loading art mapping at ${mappingPath}:`, error);
    return null;
  }
}

/**
 * Apply mapped portraits and tokens into PF2e's `moduleArt.map` and compendium indexes.
 *
 * PF2e's built-in `ModuleArt#refresh()` only reads packs in the `pf2e.*` namespace,
 * whereas `ActorPF2e` looks up `game.pf2e.system.moduleArt.map.get(uuid)` for any pack.
 * Injecting third-party pack UUIDs here bridges that gap cleanly without modifying
 * the upstream LevelDB compendiums.
 */
async function applyThirdPartyArtMapping() {
  const moduleArt = game.pf2e?.system?.moduleArt;
  if (!moduleArt?.map) {
    console.warn(`${MODULE_ID} | PF2e moduleArt registry not available.`);
    return;
  }

  const mapping = await loadArtMapping();
  if (!mapping) return;

  let appliedCount = 0;

  for (const [packKey, actorEntries] of Object.entries(mapping)) {
    if (!actorEntries || typeof actorEntries !== "object") continue;

    const pack = game.packs.get(packKey);
    if (!pack) {
      console.warn(`${MODULE_ID} | Compendium pack not found: ${packKey}`);
      continue;
    }

    const index = pack.indexed ? pack.index : await pack.getIndex();

    for (const [actorId, entry] of Object.entries(actorEntries)) {
      const record = index.get(actorId);
      if (!record) continue;

      const partial = buildActorArtPartial(entry);
      if (!partial) continue;

      if (partial.img) {
        record.img = partial.img;
      }

      moduleArt.map.set(`Compendium.${packKey}.Actor.${actorId}`, partial);
      appliedCount += 1;
    }
  }

  if (appliedCount > 0) {
    console.log(`${MODULE_ID} | Applied art mappings to ${appliedCount} compendium actor(s).`);

    const instances = foundry.applications?.instances?.values?.();
    if (instances) {
      const CompendiumClass = foundry.applications?.sidebar?.apps?.Compendium;
      for (const app of instances) {
        if (CompendiumClass && app instanceof CompendiumClass) {
          app.render();
        }
      }
    }
  }
}

/**
 * Wrap `game.pf2e.system.moduleArt.refresh()` so third-party mappings survive
 * any subsequent PF2e art refresh (which calls `this.map.clear()`).
 */
function wrapModuleArtRefresh() {
  if (refreshWrapped) return;
  const moduleArt = game.pf2e?.system?.moduleArt;
  if (!moduleArt || typeof moduleArt.refresh !== "function") return;

  const originalRefresh = moduleArt.refresh.bind(moduleArt);
  moduleArt.refresh = async function (...args) {
    const result = await originalRefresh(...args);
    await applyThirdPartyArtMapping();
    return result;
  };
  refreshWrapped = true;
}

Hooks.once("setup", () => {
  wrapModuleArtRefresh();
});

Hooks.once("ready", async () => {
  wrapModuleArtRefresh();
  await applyThirdPartyArtMapping();
});
