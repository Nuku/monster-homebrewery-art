#!/usr/bin/env python3
"""
Detect and cleanly restore pure-white interior regions (white fur, cloth, skulls,
feathers, highlights, snow/ice) that were accidentally replaced with transparency
during white-background removal in `tools/slice-token.py`.

How it avoids filling real white-background gaps (between limbs, inside fire/magic loops,
or inside wispy smoke/ribbons):
  1. Only examines strictly enclosed interior transparent holes (`alpha < 180` not
     connected to the outer border — no aggressive sealing).
  2. For each hole, samples its surrounding opaque border at 2px inward and also checks
     wall solidity at 6px inward:
       - `med_min_rgb >= min_rgb_thresh` (e.g. 185): ensures the surrounding surface is
         genuinely near-white/pale-neutral, automatically rejecting dark ink outlines,
         golden/fiery halos, and colored armor/limbs.
       - `solid_wall_ratio >= wall_solidity_thresh` (e.g. 0.78): ensures the hole sits
         inside a solid opaque body/cloth/fur region rather than a thin glowing ribbon
         or wispy smoke loop.
  3. Restores qualifying holes (+ 2px semi-transparent fringe) by alpha-compositing
     OVER pure white `(255, 255, 255, 255)`, which mathematically inverts the white
     despill from `tools/slice-token.py` with zero halo or jagged edges.
"""

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor
import glob
import importlib.util
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parent.parent
PORTRAITS_DIR = ROOT / "art" / "portraits"
TOKENS_DIR = ROOT / "art" / "tokens"


def fill_white_cutouts(
    img: Image.Image,
    min_rgb_thresh: float = 180.0,
    wall_solidity_thresh: float = 0.85,
    max_hole_area_frac: float = 0.015,
    min_hole_area: int = 8,
) -> tuple[Image.Image, dict]:
    """Restore accidentally removed pure-white interior holes on a 1024x1024 RGBA image."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    raw = bytearray(rgba.tobytes())

    # 1. Flood-fill exterior transparent pixels (alpha < 180? No, use alpha < 40 so thin
    #    opaque white fur strands don't leak exterior into interior holes)
    trans_thresh = 40
    ext = bytearray(w * h)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            i = y * w + x
            if raw[i * 4 + 3] < trans_thresh and not ext[i]:
                ext[i] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            i = y * w + x
            if raw[i * 4 + 3] < trans_thresh and not ext[i]:
                ext[i] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                ni = ny * w + nx
                if not ext[ni] and raw[ni * 4 + 3] < trans_thresh:
                    ext[ni] = 1
                    q.append((nx, ny))

    # 2. Find enclosed interior transparent components
    vis = bytearray(w * h)
    fill_mask = bytearray(w * h)
    filled_holes = 0
    skipped_holes = 0
    filled_pixels = 0
    max_comp_area = int(w * h * max_hole_area_frac)

    for y0 in range(1, h - 1):
        for x0 in range(1, w - 1):
            i0 = y0 * w + x0
            if not ext[i0] and not vis[i0] and raw[i0 * 4 + 3] < trans_thresh:
                comp = []
                hq = deque([(x0, y0)])
                vis[i0] = 1
                border_min_rgbs = []
                wall_checks = 0
                wall_solid = 0

                while hq:
                    cx, cy = hq.popleft()
                    comp.append(cy * w + cx)
                    for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            ni = ny * w + nx
                            a = raw[ni * 4 + 3]
                            if a < trans_thresh:
                                if not ext[ni] and not vis[ni]:
                                    vis[ni] = 1
                                    hq.append((nx, ny))
                            else:
                                dx, dy = nx - cx, ny - cy
                                # Sample 2px inward for color (skipping 1px anti-aliased fringe)
                                sx = min(w - 1, max(0, nx + dx * 2))
                                sy = min(h - 1, max(0, ny + dy * 2))
                                si = sy * w + sx
                                if raw[si * 4 + 3] >= 220:
                                    o = si * 4
                                    border_min_rgbs.append(min(raw[o], raw[o + 1], raw[o + 2]))
                                elif a >= 180:
                                    o = ni * 4
                                    border_min_rgbs.append(min(raw[o], raw[o + 1], raw[o + 2]))

                                # Check that 8px outward is NOT exterior background
                                # (using `not ext[wi]` avoids penalizing jagged fur/cloth holes
                                # whose own curve sits 8px away, while still rejecting thin ribbons)
                                wx = min(w - 1, max(0, nx + dx * 8))
                                wy = min(h - 1, max(0, ny + dy * 8))
                                wi = wy * w + wx
                                wall_checks += 1
                                if not ext[wi]:
                                    wall_solid += 1

                if len(comp) < min_hole_area or len(comp) > max_comp_area or not border_min_rgbs:
                    skipped_holes += 1
                    continue

                border_min_rgbs.sort()
                med_min_rgb = border_min_rgbs[len(border_min_rgbs) // 2]
                p75_min_rgb = border_min_rgbs[int(len(border_min_rgbs) * 0.75)]
                wall_ratio = (wall_solid / wall_checks) if wall_checks else 0.0

                bright_ok = (med_min_rgb >= min_rgb_thresh) or (
                    p75_min_rgb >= min_rgb_thresh + 25.0 and med_min_rgb >= min_rgb_thresh - 35.0
                )
                if bright_ok and wall_ratio >= wall_solidity_thresh:
                    filled_holes += 1
                    filled_pixels += len(comp)
                    for cidx in comp:
                        fill_mask[cidx] = 1
                else:
                    skipped_holes += 1

    if filled_pixels == 0:
        return rgba, {
            "filled_holes": 0,
            "skipped_holes": skipped_holes,
            "filled_pixels": 0,
        }

    # 3. Dilate fill_mask by 3px into adjacent semi-transparent fringe (not in exterior)
    fm_img = Image.frombytes("L", (w, h), bytes(255 if v else 0 for v in fill_mask))
    fm_dil = fm_img.filter(ImageFilter.MaxFilter(7)).tobytes()

    # 4. Composite over PURE WHITE (255, 255, 255, 255) to mathematically invert white despill
    for i in range(w * h):
        if fill_mask[i] or (fm_dil[i] > 0 and not ext[i] and raw[i * 4 + 3] < 252):
            o = i * 4
            a = raw[o + 3] / 255.0
            inv = 1.0 - a
            raw[o] = int(round(raw[o] * a + 255.0 * inv))
            raw[o + 1] = int(round(raw[o + 1] * a + 255.0 * inv))
            raw[o + 2] = int(round(raw[o + 2] * a + 255.0 * inv))
            raw[o + 3] = 255

    out = Image.frombytes("RGBA", (w, h), bytes(raw))
    return out, {
        "filled_holes": filled_holes,
        "skipped_holes": skipped_holes,
        "filled_pixels": filled_pixels,
    }


def _scan_one(args_tuple):
    path_str, min_rgb_thresh, wall_solidity_thresh = args_tuple
    # Fast 256x256 NEAREST pre-screen with the exact same min_rgb + wall_solidity logic
    im = Image.open(path_str).convert("RGBA").resize((256, 256), Image.Resampling.NEAREST)
    w, h = im.size
    raw = im.tobytes()

    ext = bytearray(w * h)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            i = y * w + x
            if raw[i * 4 + 3] < 40 and not ext[i]:
                ext[i] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            i = y * w + x
            if raw[i * 4 + 3] < 40 and not ext[i]:
                ext[i] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                ni = ny * w + nx
                if not ext[ni] and raw[ni * 4 + 3] < 40:
                    ext[ni] = 1
                    q.append((nx, ny))

    vis = bytearray(w * h)
    qual_holes = 0
    qual_area = 0
    max_comp_area = int(w * h * 0.08)

    for y0 in range(1, h - 1):
        for x0 in range(1, w - 1):
            i0 = y0 * w + x0
            if not ext[i0] and not vis[i0] and raw[i0 * 4 + 3] < 40:
                comp_size = 0
                hq = deque([(x0, y0)])
                vis[i0] = 1
                border_min_rgbs = []
                wall_checks = 0
                wall_solid = 0
                while hq:
                    cx, cy = hq.popleft()
                    comp_size += 1
                    for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            ni = ny * w + nx
                            a = raw[ni * 4 + 3]
                            if a < 40:
                                if not ext[ni] and not vis[ni]:
                                    vis[ni] = 1
                                    hq.append((nx, ny))
                            else:
                                dx, dy = nx - cx, ny - cy
                                sx = min(w - 1, max(0, nx + dx))
                                sy = min(h - 1, max(0, ny + dy))
                                si = sy * w + sx
                                if raw[si * 4 + 3] >= 220:
                                    o = si * 4
                                    border_min_rgbs.append(min(raw[o], raw[o + 1], raw[o + 2]))
                                elif a >= 180:
                                    o = ni * 4
                                    border_min_rgbs.append(min(raw[o], raw[o + 1], raw[o + 2]))

                                wx = min(w - 1, max(0, nx + dx * 2))
                                wy = min(h - 1, max(0, ny + dy * 2))
                                wi = wy * w + wx
                                wall_checks += 1
                                if not ext[wi]:
                                    wall_solid += 1

                if 2 <= comp_size <= max_comp_area and border_min_rgbs:
                    border_min_rgbs.sort()
                    med = border_min_rgbs[len(border_min_rgbs) // 2]
                    p75 = border_min_rgbs[int(len(border_min_rgbs) * 0.75)]
                    wr = (wall_solid / wall_checks) if wall_checks else 0.0
                    bright_ok = (med >= min_rgb_thresh) or (
                        p75 >= min_rgb_thresh + 25.0 and med >= min_rgb_thresh - 35.0
                    )
                    if bright_ok and wr >= wall_solidity_thresh:
                        qual_holes += 1
                        qual_area += comp_size

    rel = str(Path(path_str).relative_to(ROOT)).replace("\\", "/")
    return {
        "path": rel,
        "qual_holes": qual_holes,
        "qual_area": qual_area,
    }


def _repair_one(args_tuple):
    rel_path, min_rgb_thresh, wall_solidity_thresh, reslice_token = args_tuple
    p_path = ROOT / rel_path
    rel_sub = p_path.relative_to(PORTRAITS_DIR)
    t_path = TOKENS_DIR / rel_sub

    orig_p = Image.open(p_path).convert("RGBA")
    fixed_p, p_stats = fill_white_cutouts(
        orig_p,
        min_rgb_thresh=min_rgb_thresh,
        wall_solidity_thresh=wall_solidity_thresh,
    )
    if p_stats["filled_pixels"] == 0:
        return rel_path, p_stats, None

    fixed_p.save(p_path, "WEBP", quality=92, method=4)

    t_stats = None
    if t_path.exists():
        if reslice_token:
            spec = importlib.util.spec_from_file_location("slice_token", ROOT / "tools" / "slice-token.py")
            st = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(st)
            meta_path = t_path.with_suffix(".meta.json")
            scale = 1.75
            if meta_path.exists():
                try:
                    scale = float(json.loads(meta_path.read_text(encoding="utf-8")).get("subjectScale", 1.75))
                except Exception:
                    pass
            subject = st.build_dynamic_ring_subject(fixed_p, size=1024, subject_scale=scale)
            subject.save(t_path, "WEBP", quality=92, method=4)
            t_stats = {"resliced": True, "subjectScale": scale}
        else:
            orig_t = Image.open(t_path).convert("RGBA")
            fixed_t, t_stats = fill_white_cutouts(
                orig_t,
                min_rgb_thresh=min_rgb_thresh,
                wall_solidity_thresh=wall_solidity_thresh,
            )
            if t_stats["filled_pixels"] > 0:
                fixed_t.save(t_path, "WEBP", quality=92, method=4)

    return rel_path, p_stats, t_stats


def main():
    parser = argparse.ArgumentParser(description="Detect and repair white-cutout holes in portraits & tokens.")
    parser.add_argument("--scan-out", help="Write full 4,364-portrait white-hole scan JSON")
    parser.add_argument("--apply-list", help="JSON file of portrait relative paths to repair in-place")
    parser.add_argument("--reslice-tokens", action="store_true", help="Re-slice matching tokens via slice-token.py")
    parser.add_argument("--min-rgb-thresh", type=float, default=180.0, help="Min median(min(R,G,B)) of hole border (default: 180)")
    parser.add_argument("--wall-solidity", type=float, default=0.85, help="Min non-exterior wall solidity at 8px inward (default: 0.85)")
    args = parser.parse_args()

    if args.apply_list:
        paths = json.loads(Path(args.apply_list).read_text(encoding="utf-8"))
        if paths and isinstance(paths[0], dict):
            paths = [x["path"] for x in paths]
        tasks = [(p, args.min_rgb_thresh, args.wall_solidity, args.reslice_tokens) for p in paths]
        with ProcessPoolExecutor() as ex:
            results = list(ex.map(_repair_one, tasks, chunksize=2))
        repaired = [r for r in results if r[1]["filled_pixels"] > 0]
        total_px = sum(r[1]["filled_pixels"] for r in repaired)
        print(f"Repaired {len(repaired)}/{len(results)} portrait/token pairs (total +{total_px:,} px)")
        return

    all_paths = sorted(glob.glob(str(PORTRAITS_DIR / "**" / "*.webp"), recursive=True))
    print(f"Scanning {len(all_paths)} portraits for solid-walled white holes...")
    tasks = [(p, args.min_rgb_thresh, args.wall_solidity) for p in all_paths]
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(_scan_one, tasks, chunksize=32))
    res.sort(key=lambda r: -r["qual_area"])

    if args.scan_out:
        Path(args.scan_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.scan_out).write_text(json.dumps(res, indent=2), encoding="utf-8")

    for t in (10, 30, 60, 100, 200):
        print(f"qual_area >= {t:3d}: {sum(1 for r in res if r['qual_area'] >= t)}")
    print("\nTop 30:")
    for i, r in enumerate(res[:30]):
        print(f"#{i:02d} h={r['qual_holes']:2d} area={r['qual_area']:4d} {r['path']}")


if __name__ == "__main__":
    main()
