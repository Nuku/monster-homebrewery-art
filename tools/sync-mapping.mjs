import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const MODULE_ID = "monster-homebrewery-art";
const PACK_KEY = "monster-homebrewery.creatures";
const AUDIT_PATH = path.join(ROOT, "data", "actors-audit.json");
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

const actors = JSON.parse(fs.readFileSync(AUDIT_PATH, "utf8"));
const existingMapping = fs.existsSync(MAPPING_PATH)
  ? JSON.parse(fs.readFileSync(MAPPING_PATH, "utf8"))
  : {};
const prevPackMap = existingMapping[PACK_KEY] || {};

const nextPackMap = {};
let mappedCount = 0;
const folderStats = {};

for (const actor of actors) {
  const folder = actor.folder || "(root)";
  folderStats[folder] ??= { total: 0, mapped: 0 };
  folderStats[folder].total += 1;

  const portraitRel = path.join("art", "portraits", actor.folderSlug, `${actor.fileSlug}.webp`);
  const tokenRel = path.join("art", "tokens", actor.folderSlug, `${actor.fileSlug}.webp`);

  const foundPortrait = findExistingAsset(portraitRel);
  const foundToken = findExistingAsset(tokenRel);

  if (foundPortrait || foundToken) {
    const prev = prevPackMap[actor.id] || {};
    const entry = {};

    if (foundPortrait) {
      entry.actor = foundPortrait;
    } else if (foundToken) {
      // Fallback: use token image as portrait if only token exists
      entry.actor = foundToken;
    }

    if (foundToken) {
      // Preserve custom scale / randomImg / ring settings if already configured,
      // and default to Paizo-style Foundry v13/v14 Dynamic Token Ring metadata.
      const prevToken = prev.token && typeof prev.token === "object" ? prev.token : {};
      const prevRing = prevToken.ring && typeof prevToken.ring === "object" ? prevToken.ring : {};
      const prevSubject = prevRing.subject && typeof prevRing.subject === "object" ? prevRing.subject : {};
      const meta = readTokenMeta(tokenRel);
      const subjectScale = meta?.subjectScale ?? prevSubject.scale ?? prevToken.scale ?? 1.75;

      entry.token = {
        ...prevToken,
        img: foundToken,
        scale: subjectScale,
        ring: {
          enabled: prevRing.enabled ?? true,
          colors: prevRing.colors ?? { ring: null, background: null },
          effects: prevRing.effects ?? 1,
          ...prevRing,
          subject: {
            ...prevSubject,
            scale: subjectScale,
            texture: foundToken,
          },
        },
      };
    } else if (foundPortrait) {
      entry.token = foundPortrait;
    }

    nextPackMap[actor.id] = entry;
    mappedCount += 1;
    folderStats[folder].mapped += 1;
  }
}

const output = {
  ...existingMapping,
  [PACK_KEY]: nextPackMap,
};

fs.writeFileSync(MAPPING_PATH, JSON.stringify(output, null, 2) + "\n", "utf8");

console.log(`Synced ${MAPPING_PATH}`);
console.log(`Mapped: ${mappedCount} / ${actors.length} actors (${((mappedCount / actors.length) * 100).toFixed(1)}%)`);

const partialOrDone = Object.entries(folderStats).filter(([, s]) => s.mapped > 0);
if (partialOrDone.length > 0) {
  console.log("\nFolders with art:");
  for (const [folder, s] of partialOrDone) {
    console.log(`  - ${folder}: ${s.mapped}/${s.total}`);
  }
}
