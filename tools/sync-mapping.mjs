import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const MODULE_ID = "monster-homebrewery-art";
const HOMEBREWERY_PACK = "monster-homebrewery.creatures";
const AUDIT_PATH = path.join(ROOT, "data", "actors-audit.json");
const CORE_AUDIT_PATH = path.join(ROOT, "data", "pf2e-core-missing.json");
const MAPPING_PATH = path.join(ROOT, "art-mapping.json");
const DATASHEET_HB_PATH = path.join(ROOT, "data", "datasheet-homebrewery.json");
const DATASHEET_PF2E_PATH = path.join(ROOT, "data", "datasheet-pf2e.json");

const IMAGE_EXTS = [".webp", ".png", ".jpg", ".jpeg", ".avif"];

const GALLERY_ANCESTRIES = new Set([
  "dwarf", "elf", "gnome", "goblin", "halfling", "human", "leshy", "orc",
  "azarketi", "amurrun", "fetchling", "kholo", "hobgoblin", "kitsune",
  "kobold", "iruxi", "nagaji", "tripkee", "ysoki", "tengu", "vanara",
  "anadi", "android", "automaton", "conrasu", "fleshwarp", "ghoran",
  "goloma", "kashrishi", "poppet", "shisk", "shoony", "skeleton",
  "sprite", "strix", "vishkanya", "aiuvarin", "dromaar", "changeling",
  "dhampir", "geniekin", "nephilim", "beastkin",
]);

const ANCESTRY_ALIASES = {
  catfolk: "amurrun",
  gnoll: "kholo",
  lizardfolk: "iruxi",
  grippli: "tripkee",
  ratfolk: "ysoki",
  "half-elf": "aiuvarin",
  "half-orc": "dromaar",
  aasimar: "nephilim",
  tiefling: "nephilim",
  ifrit: "geniekin",
  oread: "geniekin",
  suli: "geniekin",
  sylph: "geniekin",
  undine: "geniekin",
};

const CATEGORY_TRAIT_MAP = {
  humanoid: "humanoid",
  aberration: "aberrant",
  ooze: "aberrant",
  aquatic: "aquatic",
  amphibious: "aquatic",
  animal: "bestial",
  beast: "bestial",
  dinosaur: "bestial",
  construct: "constructed",
  clockwork: "constructed",
  celestial: "divine",
  angel: "divine",
  archon: "divine",
  azata: "divine",
  dragon: "draconic",
  elemental: "elemental",
  air: "elemental",
  earth: "elemental",
  fire: "elemental",
  water: "elemental",
  metal: "elemental",
  wood: "elemental",
  fey: "fey",
  fiend: "fiendish",
  daemon: "fiendish",
  demon: "fiendish",
  devil: "fiendish",
  rakshasa: "fiendish",
  velstrac: "fiendish",
  fungus: "fungal",
  monitor: "monitor",
  aeon: "monitor",
  inevitable: "monitor",
  protean: "monitor",
  psychopomp: "monitor",
  astral: "planar",
  ethereal: "planar",
  shadow: "planar",
  kami: "planar",
  spirit: "planar",
  plant: "plant",
  leshy: "plant",
  undead: "undead",
  ghost: "undead",
  ghoul: "undead",
  mummy: "undead",
  skeleton: "undead",
  vampire: "undead",
  wight: "undead",
  wraith: "undead",
  zombie: "undead",
};

function buildGalleryTags(actor) {
  const traits = (actor.traits || []).map((t) => String(t).toLowerCase());
  const weapons = (actor.weapons || actor.attacks || []).map((w) => String(w).toLowerCase()).join(" ");
  const armor = (actor.armor || []).map((a) => String(a).toLowerCase()).join(" ");
  const speeds = (actor.speeds || []).map((s) => String(s).toLowerCase()).join(" ");

  const categories = new Set();
  const ancestries = new Set();
  const equipment = new Set();
  const features = new Set();
  const special = new Set();

  for (const t of traits) {
    if (CATEGORY_TRAIT_MAP[t]) categories.add(CATEGORY_TRAIT_MAP[t]);
    const anc = ANCESTRY_ALIASES[t] || t;
    if (GALLERY_ANCESTRIES.has(anc)) ancestries.add(anc);
  }
  if (categories.size === 0) {
    categories.add(ancestries.size > 0 ? "humanoid" : "bestial");
  }

  // Equipment from weapons/armor lists
  if (/\b(greataxe|battleaxe|battle axe|handaxe|hatchet|axe)\b/.test(weapons)) equipment.add("axe");
  if (/\b(club|mace|maul|hammer|warhammer|staff|quarterstaff|cudgel|sap)\b/.test(weapons)) equipment.add("bludgeon");
  if (/\b(bomb|alchemist|flask)\b/.test(weapons)) equipment.add("bomb");
  if (/\b(longbow|shortbow|bow)\b/.test(weapons)) equipment.add("bow");
  if (/\b(crossbow)\b/.test(weapons)) equipment.add("crossbow");
  if (/\b(dart|blowgun|shuriken)\b/.test(weapons)) equipment.add("dart");
  if (/\b(pistol|musket|rifle|firearm|gun|blunderbuss)\b/.test(weapons)) equipment.add("firearm");
  if (/\b(flail|morningstar|whip)\b/.test(weapons)) equipment.add("flail");
  if (/\b(dagger|knife|kukri|starknife)\b/.test(weapons)) equipment.add("knife");
  if (/\b(pick)\b/.test(weapons)) equipment.add("pick");
  if (/\b(spear|longspear|halberd|glaive|pike|trident|ranseur|lance|polearm|javelin|scythe)\b/.test(weapons)) equipment.add("polearm");
  if (/\b(shield|buckler)\b/.test(`${weapons} ${armor}`)) equipment.add("shield");
  if (/\b(sling)\b/.test(weapons)) equipment.add("sling");
  if (/\b(sword|longsword|shortsword|greatsword|rapier|scimitar|falchion|katana|bastard|cutlass)\b/.test(weapons)) equipment.add("sword");

  if (/\b(full plate|half plate|plate|splint)\b/.test(armor)) equipment.add("heavy");
  else if (/\b(chain|scale|breastplate|hide|brigandine)\b/.test(armor)) equipment.add("medium");
  else if (/\b(leather|studded|padded)\b/.test(armor)) equipment.add("light");
  else if (/\b(robe|vestment|clothing|explorer)\b/.test(armor)) equipment.add("clothing");

  if (/\bfly\b/.test(speeds)) features.add("winged");
  if (traits.includes("alchemical") || /\bbomb\b/.test(weapons)) features.add("alchemy");
  if (traits.includes("tech") || traits.includes("clockwork")) features.add("tech");
  if (traits.includes("arcane") || traits.includes("divine") || traits.includes("occult") || traits.includes("primal")) features.add("magic");

  if (String(actor.rarity || "").toLowerCase() === "unique" || traits.includes("unique")) {
    special.add("unique");
  }

  const tags = {};
  if (categories.size) tags.category = [...categories].sort();
  if (ancestries.size) tags.ancestry = [...ancestries].sort();
  if (equipment.size) tags.equipment = [...equipment].sort();
  if (features.size) tags.features = [...features].sort();
  if (special.size) tags.special = [...special].sort();
  return tags;
}

function buildDatasheetEntry(actor, key, source, entry) {
  const tokenSpec = entry.token || {};
  const scale = tokenSpec.ring?.subject?.scale ?? tokenSpec.texture?.scaleX ?? 1.75;
  const portrait = entry.actor;
  const token = tokenSpec.texture?.src || portrait;
  const subject = tokenSpec.ring?.subject?.texture || token;
  return {
    label: actor.name || key,
    key,
    source,
    art: {
      portrait,
      thumb: portrait,
      token,
      subject,
      scale,
    },
    tags: buildGalleryTags(actor),
  };
}

function findExistingAsset(baseRelPath) {
  const withoutExt = baseRelPath.replace(/\.[^.]+$/, "");
  for (const ext of IMAGE_EXTS) {
    const candidateRel = `${withoutExt}${ext}`;
    const candidateAbs = path.join(ROOT, candidateRel);
    if (fs.existsSync(candidateAbs)) {
      return `modules/${MODULE_ID}/${candidateRel.split(path.sep).join("/")}`;
    }
  }
  return null;
}

function readTokenMeta(baseRelPath) {
  const metaAbs = path.join(ROOT, baseRelPath.replace(/\.[^.]+$/, ".meta.json"));
  if (!fs.existsSync(metaAbs)) return null;
  try {
    return JSON.parse(fs.readFileSync(metaAbs, "utf8"));
  } catch {
    return null;
  }
}

function buildMappingEntry(prev, foundPortrait, foundToken, tokenRel) {
  const prevToken = prev?.token && typeof prev.token === "object" ? prev.token : {};
  const prevRing = prevToken.ring && typeof prevToken.ring === "object" ? prevToken.ring : {};
  const prevSubject = prevRing.subject && typeof prevRing.subject === "object" ? prevRing.subject : {};
  const meta = readTokenMeta(tokenRel);
  const subjectScale = meta?.subjectScale ?? prevSubject.scale ?? prevToken.texture?.scaleX ?? prevToken.scale ?? 2;

  const actorPath = foundPortrait || foundToken;
  const tokenPath = foundToken || foundPortrait;

  return {
    actor: actorPath,
    token: {
      randomImg: typeof prevToken.randomImg === "boolean" ? prevToken.randomImg : false,
      texture: {
        src: tokenPath,
        scaleX: subjectScale,
        scaleY: subjectScale,
      },
      ring: {
        enabled: prevRing.enabled ?? Boolean(foundToken),
        subject: {
          texture: tokenPath,
          scale: subjectScale,
        },
      },
      flags: {
        pf2e: {
          linkToActorSize: true,
          autoscale: false,
        },
      },
    },
  };
}

const existingMapping = fs.existsSync(MAPPING_PATH)
  ? JSON.parse(fs.readFileSync(MAPPING_PATH, "utf8"))
  : {};

const output = { ...existingMapping };

// 1. Sync Birreria dei Mostri (monster-homebrewery.creatures)
const homebreweryActors = JSON.parse(fs.readFileSync(AUDIT_PATH, "utf8"));
const prevHbMap = existingMapping[HOMEBREWERY_PACK] || {};
const nextHbMap = {};
const hbDatasheet = [];
let hbMapped = 0;

for (const actor of homebreweryActors) {
  const portraitRel = path.join("art", "portraits", actor.folderSlug, `${actor.fileSlug}.webp`);
  const tokenRel = path.join("art", "tokens", actor.folderSlug, `${actor.fileSlug}.webp`);
  const foundPortrait = findExistingAsset(portraitRel);
  const foundToken = findExistingAsset(tokenRel);
  if (foundPortrait || foundToken) {
    const entry = buildMappingEntry(prevHbMap[actor.id], foundPortrait, foundToken, tokenRel);
    nextHbMap[actor.id] = entry;
    hbDatasheet.push(
      buildDatasheetEntry(
        actor,
        `mha_hb_${actor.folderSlug}_${actor.fileSlug}_${actor.id}`,
        actor.folder ? `Birreria dei Mostri — ${actor.folder}` : "Birreria dei Mostri",
        entry
      )
    );
    hbMapped += 1;
  }
}
output[HOMEBREWERY_PACK] = nextHbMap;

// 2. Sync Core PF2e packs (pf2e.*) if data/pf2e-core-missing.json exists
let coreMappedTotal = 0;
const corePackStats = {};
const pf2eDatasheet = [];
if (fs.existsSync(CORE_AUDIT_PATH)) {
  const coreActors = JSON.parse(fs.readFileSync(CORE_AUDIT_PATH, "utf8"));
  const packBuckets = {};
  for (const actor of coreActors) {
    const portraitRel = path.join("art", "portraits", "pf2e", actor.packSlug, `${actor.fileSlug}.webp`);
    const tokenRel = path.join("art", "tokens", "pf2e", actor.packSlug, `${actor.fileSlug}.webp`);
    const foundPortrait = findExistingAsset(portraitRel);
    const foundToken = findExistingAsset(tokenRel);
    if (foundPortrait || foundToken) {
      packBuckets[actor.pack] ??= {};
      const prevEntry = existingMapping[actor.pack]?.[actor.id];
      const entry = buildMappingEntry(prevEntry, foundPortrait, foundToken, tokenRel);
      packBuckets[actor.pack][actor.id] = entry;
      pf2eDatasheet.push(
        buildDatasheetEntry(
          actor,
          `mha_pf2e_${actor.packSlug}_${actor.fileSlug}_${actor.id}`,
          actor.packLabel ? `PF2e — ${actor.packLabel}` : actor.pack,
          entry
        )
      );
      coreMappedTotal += 1;
      corePackStats[actor.pack] = (corePackStats[actor.pack] || 0) + 1;
    }
  }
  for (const [packKey, entries] of Object.entries(packBuckets)) {
    output[packKey] = entries;
  }
}

fs.writeFileSync(MAPPING_PATH, JSON.stringify(output, null, 2) + "\n", "utf8");
fs.writeFileSync(DATASHEET_HB_PATH, JSON.stringify(hbDatasheet, null, 2) + "\n", "utf8");
fs.writeFileSync(DATASHEET_PF2E_PATH, JSON.stringify(pf2eDatasheet, null, 2) + "\n", "utf8");

console.log(`Synced ${MAPPING_PATH}`);
console.log(`Synced ${DATASHEET_HB_PATH} (${hbDatasheet.length} entries)`);
console.log(`Synced ${DATASHEET_PF2E_PATH} (${pf2eDatasheet.length} entries)`);
console.log(`  - ${HOMEBREWERY_PACK}: ${hbMapped} / ${homebreweryActors.length} actors (${((hbMapped / homebreweryActors.length) * 100).toFixed(1)}%)`);
if (coreMappedTotal > 0) {
  console.log(`  - Core PF2e packs: ${coreMappedTotal} actors across ${Object.keys(corePackStats).length} pack(s):`);
  for (const [pk, n] of Object.entries(corePackStats).sort()) {
    console.log(`      * ${pk}: ${n}`);
  }
}
