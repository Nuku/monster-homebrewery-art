#!/usr/bin/env python3
"""
Human-initiated NovelAI V4.5 (Omegalaser 1.0) generator for missing core PF2e actors.

Complies strictly with NovelAI Terms of Service (Section 9.1.6):
  - Every individual image generation is triggered by explicit human action
    (either a single `--pack/--actor` invocation or interactive per-actor confirmation).
  - Never runs unattended batch loops or auto-retries on HTTP 429 rate limits.

Outputs:
  - Full transparent 1024x1024 sheet portrait: art/portraits/pf2e/<packSlug>/<fileSlug>.webp
  - Foundry V14 Dynamic Token Ring subject:    art/tokens/pf2e/<packSlug>/<fileSlug>.webp (+ .meta.json)
  - Syncs art-mapping.json via `node tools/sync-mapping.mjs`
"""

import argparse
import base64
import json
import os
from pathlib import Path
import random
import string
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
CORE_AUDIT_PATH = ROOT / "data" / "pf2e-core-missing.json"
VISUAL_DESC_PATH = ROOT / "data" / "visual-descriptions.json"
SLICER_PATH = ROOT / "tools" / "slice-token.py"
SYNC_PATH = ROOT / "tools" / "sync-mapping.mjs"
NAI_IMAGE_URL = "https://image.novelai.net/ai/generate-image"
NAI_BG_REMOVE_URL = "https://image.novelai.net/ai/remove-background"


def make_correlation_id() -> str:
    return "".join(random.choices(string.ascii_letters + string.digits, k=6))


_VISUAL_CACHE: dict | None = None


def load_visual_descriptions() -> dict:
    global _VISUAL_CACHE
    if _VISUAL_CACHE is None:
        if VISUAL_DESC_PATH.exists():
            _VISUAL_CACHE = json.loads(VISUAL_DESC_PATH.read_text(encoding="utf-8"))
        else:
            _VISUAL_CACHE = {}
    return _VISUAL_CACHE


def lookup_visual_entry(actor: dict) -> dict | None:
    db = load_visual_descriptions()
    pack_map = db.get(actor.get("pack", "")) or {}
    entry = pack_map.get(actor.get("fileSlug", ""))
    if entry:
        return entry
    # Fallback scan by actor id within pack
    aid = actor.get("id")
    if aid:
        for v in pack_map.values():
            if isinstance(v, dict) and v.get("id") == aid:
                return v
    return None


def build_nai_prompt(actor: dict) -> tuple[str, str, bool]:
    """Build a Pathfinder 2e painterly digital fantasy prompt + negative prompt for NovelAI V4.5.

    Returns (positive, negative, used_curated_visual).
    """
    name = actor["name"]
    size = actor.get("size") or "Medium"
    traits = actor.get("traits") or []
    armor = actor.get("armor") or []
    weapons = actor.get("weapons") or []
    attacks = actor.get("attacks") or []
    actions = actor.get("notableActions") or []
    notes = (actor.get("publicNotes") or "").strip()

    traits_lower = {t.lower() for t in traits}
    if "troop" in traits_lower or "swarm" in traits_lower:
        framing = "full body, cohesive compact group formation, centered, complete figures from head to feet, generous white margin around edges"
    else:
        framing = "full body, solo, centered, complete figure from head to feet, generous white margin around edges"

    parts = [
        "Pathfinder 2e bestiary illustration, Paizo painterly digital fantasy art, crisp inked contours, rich painterly brushwork, dramatic warm rim lighting, high detail",
        framing,
        "simple pure white background, solid white background, isolated subject, no shadow, no ground",
    ]

    curated = lookup_visual_entry(actor)
    used_curated = bool(curated and curated.get("visual"))
    if used_curated:
        parts.append(f"{name}")
        parts.append(curated["visual"].strip())
        if curated.get("pose"):
            parts.append(curated["pose"].strip())
    else:
        parts.append(f"{name}")
        parts.append(f"{size.lower()} {' '.join(traits)} fantasy creature" if traits else f"{size.lower()} fantasy creature")
        if armor:
            parts.append(f"wearing {', '.join(armor)}")
        if weapons:
            parts.append(f"wielding {', '.join(weapons)}")
        elif attacks:
            parts.append(f"natural attacks: {', '.join(attacks[:4])}")
        if actions:
            parts.append(f"visual motifs: {', '.join(actions[:4])}")
        if notes:
            # Take first 1-2 descriptive sentences cleanly
            snippet = notes[:240].rsplit(".", 1)[0].strip()
            if snippet:
                parts.append(snippet)

    positive = ", ".join(p for p in parts if p)
    negative = (
        "lowres, bad anatomy, bad hands, blurry, cropped, cut off, out of frame, "
        "scenery, landscape, floor, ground shadow, cast shadow, background texture, "
        "border, frame, text, watermark, signature, logo, multiple views, chibi, anime flat shading"
    )
    return positive, negative, used_curated


def choose_slicer_args(actor: dict) -> list[str]:
    traits = {t.lower() for t in (actor.get("traits") or [])}
    speeds_l = " ".join(actor.get("speeds") or []).lower()
    if "swarm" in traits or "swarm" in actor["name"].lower():
        return ["--subject-scale", "1.75", "--crop-fraction", "0.85", "--zoom", "1.0"]
    if "humanoid" in traits or "human" in traits or "elf" in traits or "dwarf" in traits or "dhampir" in traits:
        return ["--subject-scale", "2.0", "--crop-fraction", "0.58", "--zoom", "1.05"]
    if "fly" in speeds_l or "dragon" in traits:
        return ["--subject-scale", "2.0", "--crop-fraction", "0.72", "--zoom", "1.10"]
    return ["--subject-scale", "2.0", "--crop-fraction", "0.72", "--zoom", "1.05"]


def build_payload(positive: str, negative: str, model: str, width: int, height: int, steps: int, scale: float, seed: int | None) -> dict:
    params = {
        "params_version": 3,
        "width": width,
        "height": height,
        "scale": scale,
        "sampler": "k_euler_ancestral",
        "steps": steps,
        "n_samples": 1,
        "noise_schedule": "karras",
        "cfg_rescale": 0,
        "negative_prompt": negative,
        "v4_prompt": {
            "caption": {"base_caption": positive, "char_captions": []},
            "use_coords": False,
            "use_order": True,
        },
        "v4_negative_prompt": {
            "caption": {"base_caption": negative, "char_captions": []},
            "legacy_uc": False,
        },
    }
    if seed is not None:
        params["seed"] = seed
    return {
        "input": positive,
        "model": model,
        "action": "generate",
        "parameters": params,
    }


def call_novelai(url: str, token: str, payload: dict) -> dict:
    corr_id = make_correlation_id()
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-correlation-id": corr_id,
            "User-Agent": "monster-homebrewery-art/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")[:400]
        if e.code == 429:
            raise RuntimeError(f"HTTP 429 Rate Limited (do NOT auto-retry per NovelAI ToS): {err_body}") from e
        if e.code == 401:
            raise RuntimeError(f"HTTP 401 Unauthorized (check NOVELAI_API_KEY): {err_body}") from e
        if e.code == 402:
            raise RuntimeError(f"HTTP 402 Payment Required (insufficient Anlas or tier limit): {err_body}") from e
        raise RuntimeError(f"HTTP {e.code} (x-correlation-id={corr_id}): {err_body}") from e


def generate_one(actor: dict, token: str, args) -> bool:
    positive, negative, used_curated = build_nai_prompt(actor)
    tag = "CURATED" if used_curated else "FALLBACK"
    print(f"  Prompt source: [{tag}]")
    payload = build_payload(
        positive=positive,
        negative=negative,
        model=args.model,
        width=args.width,
        height=args.height,
        steps=args.steps,
        scale=args.scale,
        seed=args.seed,
    )

    if args.dry_run:
        print(json.dumps(payload, indent=2))
        return True

    resp = call_novelai(NAI_IMAGE_URL, token, payload)
    images = resp.get("images") or []
    if not images or not images[0].get("image"):
        raise RuntimeError(f"Unexpected NovelAI response keys: {list(resp.keys())}")

    img_bytes = base64.b64decode(images[0]["image"])
    raw_dir = Path(args.raw_dir)
    raw_path = raw_dir / actor["packSlug"] / f"{actor['fileSlug']}_nai.png"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_bytes(img_bytes)

    slicer_input = raw_path
    if args.use_nai_bg_removal:
        bg_resp = call_novelai(
            NAI_BG_REMOVE_URL,
            token,
            {"image": images[0]["image"]},
        )
        bg_img = bg_resp.get("image")
        if bg_img:
            cut_path = raw_dir / actor["packSlug"] / f"{actor['fileSlug']}_nobg.png"
            cut_path.write_bytes(base64.b64decode(bg_img))
            slicer_input = cut_path

    portrait_out = ROOT / "art" / "portraits" / "pf2e" / actor["packSlug"] / f"{actor['fileSlug']}.webp"
    token_out = ROOT / "art" / "tokens" / "pf2e" / actor["packSlug"] / f"{actor['fileSlug']}.webp"

    cmd = [
        sys.executable,
        str(SLICER_PATH),
        "--input", str(slicer_input),
        "--portrait-out", str(portrait_out),
        "--token-out", str(token_out),
        *choose_slicer_args(actor),
    ]
    if args.preview_out:
        cmd.extend(["--preview-out", str(args.preview_out)])

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"slice-token.py failed: {res.stderr.strip()}")

    subprocess.run(["node", str(SYNC_PATH)], cwd=str(ROOT), check=True)
    print(f"Generated & mapped: {actor['pack']} :: {actor['name']}")
    print(f"  Portrait: {portrait_out}")
    print(f"  Token:    {token_out}")
    return True


def load_dotenv_key(env_path: Path, var_name: str = "NOVELAI_API_KEY") -> str:
    if not env_path.exists():
        return ""
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == var_name:
            return v.strip().strip('"').strip("'")
    return ""


def main():
    parser = argparse.ArgumentParser(description="Human-initiated NovelAI V4.5 generator for missing core PF2e actors.")
    parser.add_argument("--key-file", help="Path to file containing NovelAI Persistent API Token (or use NOVELAI_API_KEY)")
    parser.add_argument("--pack", required=True, help="Core PF2e pack name or key (e.g. npc-gallery, pf2e.npc-gallery, or 'all' with --upgrade-v45)")
    parser.add_argument("--actor", help="Single actor fileSlug or id to generate")
    parser.add_argument("--interactive", action="store_true", help="Interactively prompt before each individual actor")
    parser.add_argument("--upgrade-v45", action="store_true", help="Target existing art generated with NovelAI V4.5 (detected from raw PNG metadata) for V5 upgrade")
    parser.add_argument("--type", default="npc", help="Filter by actor type in interactive mode (default: npc, or 'all')")
    parser.add_argument("--model", default="nai-diffusion-5-full", help="NovelAI diffusion model (default: nai-diffusion-5-full)")
    parser.add_argument("--width", type=int, default=1024, help="Width (multiple of 64, default: 1024)")
    parser.add_argument("--height", type=int, default=1024, help="Height (multiple of 64, default: 1024)")
    parser.add_argument("--steps", type=int, default=28, help="Diffusion steps (default: 28)")
    parser.add_argument("--scale", type=float, default=5.5, help="CFG scale (default: 5.5)")
    parser.add_argument("--seed", type=int, default=None, help="Optional fixed seed")
    parser.add_argument("--use-nai-bg-removal", action="store_true", help="Use NovelAI V5 /ai/remove-background before slicing")
    parser.add_argument("--raw-dir", default=str(ROOT / "scratch" / "nai_raw"), help="Directory for raw NovelAI PNGs")
    parser.add_argument("--preview-out", help="Optional simulated Dynamic Token Ring preview PNG path")
    parser.add_argument("--dry-run", action="store_true", help="Print payload without calling NovelAI API")
    args = parser.parse_args()

    if not args.actor and not args.interactive:
        parser.error("Specify either --actor <slug> for a single generation or --interactive for human-confirmed stepping.")

    token = ""
    if not args.dry_run:
        if args.key_file:
            token = Path(args.key_file).read_text(encoding="utf-8").strip()
        elif os.environ.get("NOVELAI_API_KEY"):
            token = os.environ["NOVELAI_API_KEY"].strip()
        else:
            token = load_dotenv_key(ROOT / ".env")
        if not token:
            print("ERROR: Provide --key-file, set NOVELAI_API_KEY, or add NOVELAI_API_KEY to .env.", file=sys.stderr)
            sys.exit(2)

    all_audit = json.loads(CORE_AUDIT_PATH.read_text(encoding="utf-8"))
    if args.pack.lower() == "all":
        if not args.upgrade_v45:
            parser.error("--pack all is only supported with --upgrade-v45.")
        pack_key = "all"
        actors = all_audit
    else:
        pack_key = args.pack if args.pack.startswith("pf2e.") else f"pf2e.{args.pack}"
        actors = [a for a in all_audit if a["pack"] == pack_key]

    if args.actor:
        a_low = args.actor.lower()
        matches = [a for a in actors if a["fileSlug"].lower() == a_low or a["id"].lower() == a_low]
        if not matches:
            print(f"ERROR: Actor '{args.actor}' not found in {pack_key}.", file=sys.stderr)
            sys.exit(1)
        generate_one(matches[0], token, args)
        return

    # Interactive mode: explicit human confirmation before EVERY single API call
    if args.type != "all":
        actors = [a for a in actors if a.get("type") == args.type]

    if args.upgrade_v45:
        from PIL import Image
        raw_root = Path(args.raw_dir)
        pending = []
        for a in actors:
            raw_png = raw_root / a["packSlug"] / f"{a['fileSlug']}_nai.png"
            if not raw_png.exists():
                continue
            try:
                with Image.open(raw_png) as im:
                    src = im.info.get("Source") or ""
            except Exception:
                continue
            if "V4.5" in src:
                pending.append(a)
        print(f"Pack {pack_key}: {len(pending)} V4.5 actor(s) queued for V5 upgrade (type={args.type}).")
    else:
        pending = [
            a for a in actors
            if not (ROOT / "art" / "portraits" / "pf2e" / a["packSlug"] / f"{a['fileSlug']}.webp").exists()
        ]
        print(f"Pack {pack_key}: {len(pending)} pending actor(s) (type={args.type}).")
    for idx, actor in enumerate(pending, 1):
        label = f"{actor['packSlug']} :: {actor['name']}" if pack_key == "all" else actor["name"]
        print(f"\n[{idx}/{len(pending)}] {label} ({actor['size']} {', '.join(actor['traits'])})")
        choice = input("Generate with NovelAI? [y=generate / s=skip / q=quit]: ").strip().lower()
        if choice == "q":
            break
        if choice != "y":
            continue
        generate_one(actor, token, args)


if __name__ == "__main__":
    main()
