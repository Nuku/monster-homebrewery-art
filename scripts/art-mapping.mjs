const MODULE_ID = "monster-homebrewery-art";
const DEFAULT_MAPPING_PATH = `modules/${MODULE_ID}/art-mapping.json`;

let refreshWrapped = false;

/**
 * Convert a Foundry `compendiumArtMappings` entry into the ActorArtPartial shape
 * expected by PF2e's `game.pf2e.system.moduleArt.map` as a belt-and-suspenders
 * mirror alongside Foundry V14's native `game.compendiumArt`.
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
    const prototypeToken = foundry.utils.deepClone(tokenSpec);

    // Support legacy `{ img, scale }` shape if present alongside native `{ texture, ring }`
    if (typeof prototypeToken.img === "string") {
      prototypeToken.texture ??= {};
      prototypeToken.texture.src ??= prototypeToken.img;
      delete prototypeToken.img;
    }
    if (typeof prototypeToken.scale === "number" && prototypeToken.scale > 0) {
      prototypeToken.texture ??= {};
      prototypeToken.texture.scaleX ??= prototypeToken.scale;
      prototypeToken.texture.scaleY ??= prototypeToken.scale;
      delete prototypeToken.scale;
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
  const mappingPath =
    mod?.flags?.compendiumArtMappings?.pf2e?.mapping ||
    mod?.flags?.[MODULE_ID]?.mapping ||
    DEFAULT_MAPPING_PATH;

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
 * Mirror third-party pack entries into PF2e's `moduleArt.map` and compendium indexes
 * so both Foundry Core `game.compendiumArt` and PF2e's `ActorPF2e._initializeSource`
 * resolve portraits and Dynamic Token Ring subjects seamlessly.
 */
async function applyThirdPartyArtMapping() {
  const moduleArt = game.pf2e?.system?.moduleArt;
  if (!moduleArt?.map) return;

  const mapping = await loadArtMapping();
  if (!mapping) return;

  let appliedCount = 0;

  for (const [packKey, actorEntries] of Object.entries(mapping)) {
    if (!actorEntries || typeof actorEntries !== "object") continue;

    const pack = game.packs.get(packKey);
    if (!pack) continue;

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
    console.log(`${MODULE_ID} | Synced ${appliedCount} actor art mapping(s) into PF2e moduleArt.`);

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
