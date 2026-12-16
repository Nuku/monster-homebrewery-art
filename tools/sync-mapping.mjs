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

const IMAGE_EXTS = [".webp", ".png", ".jpg", ".jpeg", ".avif"];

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
let hbMapped = 0;

for (const actor of homebreweryActors) {
  const portraitRel = path.join("art", "portraits", actor.folderSlug, `${actor.fileSlug}.webp`);
  const tokenRel = path.join("art", "tokens", actor.folderSlug, `${actor.fileSlug}.webp`);
  const foundPortrait = findExistingAsset(portraitRel);
  const foundToken = findExistingAsset(tokenRel);
  if (foundPortrait || foundToken) {
    nextHbMap[actor.id] = buildMappingEntry(prevHbMap[actor.id], foundPortrait, foundToken, tokenRel);
    hbMapped += 1;
  }
}
output[HOMEBREWERY_PACK] = nextHbMap;

// 2. Sync Core PF2e packs (pf2e.*) if data/pf2e-core-missing.json exists
let coreMappedTotal = 0;
const corePackStats = {};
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
      packBuckets[actor.pack][actor.id] = buildMappingEntry(prevEntry, foundPortrait, foundToken, tokenRel);
      coreMappedTotal += 1;
      corePackStats[actor.pack] = (corePackStats[actor.pack] || 0) + 1;
    }
  }
  for (const [packKey, entries] of Object.entries(packBuckets)) {
    output[packKey] = entries;
  }
}

fs.writeFileSync(MAPPING_PATH, JSON.stringify(output, null, 2) + "\n", "utf8");

console.log(`Synced ${MAPPING_PATH}`);
console.log(`  - ${HOMEBREWERY_PACK}: ${hbMapped} / ${homebreweryActors.length} actors (${((hbMapped / homebreweryActors.length) * 100).toFixed(1)}%)`);
if (coreMappedTotal > 0) {
  console.log(`  - Core PF2e packs: ${coreMappedTotal} actors across ${Object.keys(corePackStats).length} pack(s):`);
  for (const [pk, n] of Object.entries(corePackStats).sort()) {
    console.log(`      * ${pk}: ${n}`);
  }
}
