#!/usr/bin/env python3
"""
Resumable batch generator for Birreria dei Mostri — Art Mapping (`monster-homebrewery-art`).

Generates Pathfinder 2e Monster Core / Bestiary-style full-body monster art via the
Gemini API (default: `gemini-nano-banana-3`), slices each illustration into a
transparent 1024x1024 sheet portrait and Foundry V14 Dynamic Token Ring pop-out
subject (`tools/slice-token.py`), verifies asset integrity, and syncs `art-mapping.json`.
"""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from PIL import Image


ROOT = Path(__file__).resolve().parent.parent
AUDIT_PATH = ROOT / "data" / "actors-audit.json"
SLICER_PATH = ROOT / "tools" / "slice-token.py"
SYNC_PATH = ROOT / "tools" / "sync-mapping.mjs"


FOLDER_STYLE_HINTS = {
    "Abyss Creatures": "demonic, abyssal dark-fantasy horror",
    "Age of Antiquity": "ancient Mesopotamian and Mediterranean mythological fantasy",
    "Airship Adventures": "sky-pirate, aerial arcane-punk and high-altitude fantasy",
    "Amonkhet": "ancient Egyptian desert fantasy with weathered gold, bronze, and lapis lazuli accents",
    "Arcanis": "classic high-fantasy epic warfare and ancient empires",
    "Blighted Woods": "corrupted dark-forest, twisted briar, fungal and sylvan decay fantasy",
    "Bonus Bestiary": "classic Pathfinder Bestiary monster illustration",
    "Book of Beautiful Horrors": "gritty Slavic dark-fantasy monster hunter horror",
    "Book of Fiends": "infernal, diabolic and fiendish dark fantasy",
    "Corpus Angelus": "radiant celestial, marble, gold-and-alabaster angelic fantasy",
    "Corpus Malicious": "macabre shadow, necrotic and gothic dark fantasy",
    "Creature Codex": "rich tabletop fantasy bestiary creature",
    "Dark Messiah": "gritty gothic dark-fantasy sword-and-sorcery",
    "Deadly Denizens": "rugged wilderness and primal fantasy bestiary",
    "Diablo": "gothic dark-fantasy hellish action-RPG aesthetic adapted to painterly PF2e style",
    "Divina Commedia": "Dante's Inferno classical infernal and allegorical dark fantasy",
    "Dragonlords": "mythic ancient Greek / Bronze-Age heroic fantasy",
    "Eldritch Hunt": "Victorian gothic cosmic-horror monster hunter aesthetic",
    "Fairy Tales": "storybook dark-fantasy folklore and classic fairytale reimagined for Pathfinder",
    "Grim Hollow": "bleak gothic dark-fantasy horror with weathered iron, bone, and tattered cloth",
    "Heroes of Horror": "eerie gothic psychological horror fantasy",
    "Icewind Dale": "frozen arctic tundra, rime-encrusted glacial dark fantasy",
    "Infinite Planes": "extraplanar, outer-planes fiendish and cosmic fantasy",
    "Ixalan": "Mesoamerican jungle, feathered dinosaur, sun-gold and jade fantasy",
    "Ixor": "elemental volcanic and high-magic bestiary fantasy",
    "Kaladesh": "ornate filigree brass, glowing blue aether-powered clockwork fantasy",
    "Kibbles Compendium": "heroic high-fantasy tabletop bestiary",
    "Liber Mortis": "macabre necromantic undead horror fantasy",
    "Music Mascots": "heavy-metal album-cover dark-fantasy creature reimagined as a painterly Pathfinder 2e monster",
}


def build_prompt(actor: dict) -> str:
    name = actor["name"]
    folder = actor.get("folder") or ""
    top_folder = folder.split(" / ")[0] if folder else ""
    theme_hint = FOLDER_STYLE_HINTS.get(top_folder, "classic high-fantasy tabletop bestiary")

    size = actor.get("size", "Medium")
    traits = actor.get("traits") or []
    armor = actor.get("armor") or []
    weapons = actor.get("weapons") or []
    attacks = actor.get("attacks") or []
    actions = actor.get("notableActions") or []
    speeds = actor.get("speeds") or []
    blurb = (actor.get("blurb") or "").strip()
    notes = (actor.get("publicNotes") or "").strip()

    details = [f"Creature name: {name}"]
    if folder:
        details.append(f"Setting / theme: {folder} ({theme_hint})")
    details.append(f"Size & traits: {size} {', '.join(traits) if traits else 'fantasy creature'}")
    if armor:
        details.append(f"Armor / attire: {', '.join(armor)}")
    if weapons:
        details.append(f"Held weapons: {', '.join(weapons)}")
    if attacks:
        details.append(f"Natural attacks / limbs: {', '.join(attacks)}")
    if actions:
        details.append(f"Signature abilities / visual motifs: {', '.join(actions[:6])}")
    if any(k in " ".join(speeds).lower() for k in ("fly", "swim", "burrow", "climb")):
        details.append(f"Locomotion: {', '.join(speeds)}")
    if blurb:
        details.append(f"Description: {blurb}")
    if notes:
        details.append(f"Lore notes: {notes[:300]}")

    is_swarm = "swarm" in [t.lower() for t in traits] or "swarm" in name.lower()
    pose_line = (
        "Show a cohesive, dense, dynamic cluster of tiny creatures forming a clear unified silhouette."
        if is_swarm
        else "Dynamic three-quarter heroic or predatory stance showing distinctive silhouette, head, torso, limbs, weapons, wings, or tail clearly."
    )

    return (
        "Generate a single full-body tabletop RPG monster illustration in the exact visual style of "
        "Pathfinder 2e Monster Core / Bestiary artwork (Paizo painterly digital fantasy illustration: "
        "crisp inked contours, rich painterly brushwork, dramatic warm sunlight and cool rim lighting, "
        "high anatomical and material detail).\n\n"
        + "\n".join(details)
        + f"\n\nPose: {pose_line}\n\n"
        "CRITICAL COMPOSITION & BACKGROUND RULES:\n"
        "- Full body completely visible from head/horns/wingtips/weapon tips to feet/paws/tail, with comfortable empty white margin around all four edges (nothing cropped off).\n"
        "- Isolated on a completely flat, uniform pure solid white (#FFFFFF) background.\n"
        "- NO scenery, NO background texture, NO floor, NO ground shadow, NO cast shadow, NO magic haze or floating detached particles behind the figure, NO border, NO frame, NO text, NO watermark."
    )


def choose_slicer_args(actor: dict) -> list[str]:
    """Choose sensible framing defaults based on creature traits/anatomy."""
    traits = {t.lower() for t in (actor.get("traits") or [])}
    name_l = actor["name"].lower()
    speeds_l = " ".join(actor.get("speeds") or []).lower()

    if "swarm" in traits or "swarm" in name_l:
        return ["--subject-scale", "1.75", "--crop-fraction", "0.85", "--zoom", "1.0"]
    if "humanoid" in traits or "human" in traits or "elf" in traits or "dwarf" in traits or "angel" in traits:
        return ["--subject-scale", "2.0", "--crop-fraction", "0.58", "--zoom", "1.05"]
    if "fly" in speeds_l or "dragon" in traits or "dragon" in name_l:
        return ["--subject-scale", "2.0", "--crop-fraction", "0.72", "--zoom", "1.10"]
    return ["--subject-scale", "2.0", "--crop-fraction", "0.72", "--zoom", "1.05"]


def call_gemini_image(api_key: str, model: str, prompt: str, max_retries: int = 6) -> bytes:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": "1:1"},
        },
    }
    body = json.dumps(payload).encode("utf-8")

    for attempt in range(max_retries):
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for cand in data.get("candidates", []):
                for part in cand.get("content", {}).get("parts", []):
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        return base64.b64decode(inline["data"])
            finish = data.get("candidates", [{}])[0].get("finishReason", "UNKNOWN")
            raise RuntimeError(f"No image returned (finishReason={finish})")
        except urllib.error.HTTPError as e:
            err_text = ""
            try:
                err_text = e.read().decode("utf-8", errors="ignore")[:300]
            except Exception:
                pass
            # Retry on 429, 500, 502, 503, 504
            if e.code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
                wait = min(60.0, (2.0 ** attempt) * 2.0 + random.uniform(0.5, 2.5))
                time.sleep(wait)
                continue
            raise RuntimeError(f"HTTP {e.code}: {err_text}") from e
        except Exception as e:
            if attempt < max_retries - 1:
                wait = min(30.0, (2.0 ** attempt) * 1.5 + random.uniform(0.3, 1.5))
                time.sleep(wait)
                continue
            raise


def verify_webp(path: Path) -> tuple[bool, str]:
    if not path.exists() or path.stat().st_size < 1024:
        return False, "missing or tiny file"
    with Image.open(path) as im:
        if im.size != (1024, 1024):
            return False, f"unexpected size {im.size}"
        rgba = im.convert("RGBA")
        w, h = rgba.size
        corners = [
            rgba.getpixel((0, 0))[3],
            rgba.getpixel((w - 1, 0))[3],
            rgba.getpixel((0, h - 1))[3],
            rgba.getpixel((w - 1, h - 1))[3],
        ]
        if any(a > 20 for a in corners):
            return False, f"non-transparent corners {corners}"
        if rgba.getbbox() is None:
            return False, "empty transparent image"
    return True, "ok"


def process_actor(actor: dict, api_key: str, model: str, raw_dir: Path, preview_dir: Path | None) -> tuple[str, bool, str]:
    folder_slug = actor["folderSlug"]
    file_slug = actor["fileSlug"]
    label = f"{folder_slug}/{file_slug}"

    portrait_out = ROOT / "art" / "portraits" / folder_slug / f"{file_slug}.webp"
    token_out = ROOT / "art" / "tokens" / folder_slug / f"{file_slug}.webp"
    meta_out = token_out.with_suffix(".meta.json")

    if portrait_out.exists() and token_out.exists() and meta_out.exists():
        return label, True, "skipped (already exists)"

    raw_out = raw_dir / folder_slug / f"{file_slug}.png"
    raw_out.parent.mkdir(parents=True, exist_ok=True)

    try:
        if not raw_out.exists() or raw_out.stat().st_size < 1024:
            prompt = build_prompt(actor)
            img_bytes = call_gemini_image(api_key, model, prompt)
            raw_out.write_bytes(img_bytes)

        cmd = [
            sys.executable,
            str(SLICER_PATH),
            "--input", str(raw_out),
            "--portrait-out", str(portrait_out),
            "--token-out", str(token_out),
            *choose_slicer_args(actor),
        ]
        if preview_dir is not None:
            prev_out = preview_dir / folder_slug / f"{file_slug}_preview.png"
            cmd.extend(["--preview-out", str(prev_out)])

        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            return label, False, f"slicer failed: {res.stderr.strip()[:200]}"

        ok_p, msg_p = verify_webp(portrait_out)
        if not ok_p:
            return label, False, f"portrait check failed: {msg_p}"
        ok_t, msg_t = verify_webp(token_out)
        if not ok_t:
            return label, False, f"token check failed: {msg_t}"

        return label, True, "generated"
    except Exception as e:
        return label, False, str(e)


def run_sync():
    subprocess.run(["node", str(SYNC_PATH)], cwd=str(ROOT), check=False, capture_output=True)


def main():
    parser = argparse.ArgumentParser(description="Batch generate PF2e monster portraits & dynamic ring tokens.")
    parser.add_argument("--key-file", help="Path to file containing Gemini API key")
    parser.add_argument("--model", default="gemini-nano-banana-3", help="Gemini image model ID")
    parser.add_argument("--raw-dir", required=True, help="Scratch directory for raw generated images")
    parser.add_argument("--preview-dir", help="Optional directory to save simulated ring previews")
    parser.add_argument("--folder", help="Optional folder or folderSlug filter (exact or prefix)")
    parser.add_argument("--actor", help="Optional actor fileSlug or id filter")
    parser.add_argument("--limit", type=int, default=0, help="Max pending actors to process (0 = all)")
    parser.add_argument("--concurrency", type=int, default=4, help="Parallel worker threads (default: 4)")
    parser.add_argument("--sync-every", type=int, default=15, help="Run sync-mapping.mjs every N completions")
    args = parser.parse_args()

    api_key = ""
    if args.key_file:
        api_key = Path(args.key_file).read_text(encoding="utf-8").strip()
    elif os.environ.get("GEMINI_API_KEY"):
        api_key = os.environ["GEMINI_API_KEY"].strip()
    if not api_key:
        print("ERROR: Provide --key-file or set GEMINI_API_KEY.", file=sys.stderr)
        sys.exit(2)

    actors = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    if args.folder:
        f_low = args.folder.lower()
        actors = [
            a for a in actors
            if a["folderSlug"].lower() == f_low
            or a["folder"].lower() == f_low
            or a["folderSlug"].lower().startswith(f_low + "/")
        ]
    if args.actor:
        a_low = args.actor.lower()
        actors = [a for a in actors if a["fileSlug"].lower() == a_low or a["id"].lower() == a_low]

    pending = []
    already_done = 0
    for a in actors:
        p = ROOT / "art" / "portraits" / a["folderSlug"] / f"{a['fileSlug']}.webp"
        t = ROOT / "art" / "tokens" / a["folderSlug"] / f"{a['fileSlug']}.webp"
        m = t.with_suffix(".meta.json")
        if p.exists() and t.exists() and m.exists():
            already_done += 1
        else:
            pending.append(a)

    if args.limit > 0:
        pending = pending[: args.limit]

    print(f"Model: {args.model} | Already done: {already_done} | Pending this run: {len(pending)} | Concurrency: {args.concurrency}", flush=True)
    if not pending:
        run_sync()
        return

    raw_dir = Path(args.raw_dir)
    preview_dir = Path(args.preview_dir) if args.preview_dir else None
    lock = threading.Lock()
    done_ok = 0
    done_fail = 0
    failures = []
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futs = {
            pool.submit(process_actor, a, api_key, args.model, raw_dir, preview_dir): a
            for a in pending
        }
        for fut in as_completed(futs):
            label, ok, msg = fut.result()
            with lock:
                if ok:
                    done_ok += 1
                else:
                    done_fail += 1
                    failures.append((label, msg))
                total_done = done_ok + done_fail
                elapsed = time.time() - t0
                rate = total_done / max(0.1, elapsed) * 60.0
                status_tag = "OK" if ok else "FAIL"
                print(f"[{total_done}/{len(pending)}] {status_tag} {label} ({msg}) | {rate:.1f}/min", flush=True)
                if args.sync_every > 0 and done_ok > 0 and done_ok % args.sync_every == 0:
                    run_sync()

    run_sync()
    elapsed = time.time() - t0
    print(f"\nFinished in {elapsed:.1f}s | Success: {done_ok} | Failed: {done_fail}", flush=True)
    if failures:
        print("Failures:", flush=True)
        for lbl, err in failures[:30]:
            print(f"  - {lbl}: {err}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
