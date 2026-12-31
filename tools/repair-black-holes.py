#!/usr/bin/env python3
"""
Detect and cleanly restore pure-black regions that were accidentally replaced with
transparency during background removal across `art/portraits/` and `art/tokens/`.

Algorithm (`fill_black_cutouts`):
  1. Build a silhouette mask of all non-empty pixels (`alpha >= 8`), which preserves the
     faint 1px anti-aliased outlines left behind along missing black clothing/armor edges.
  2. Dilate the silhouette by `seal_radius` (default 5px at 1024x1024), flood-fill the
     exterior background, then expand the exterior back by `seal_radius`. This seals
     narrow breaks in dashed outlines and dark shadow slots without encroaching outside
     the creature or filling wide real background gaps (between legs, arms, capes, etc.).
  3. Find connected components of interior transparent pixels (`alpha < 180`) not in the
     expanded exterior. For each component, sample the luminance of its bordering opaque
     pixels (stepping 2px inward from the hole edge).
  4. Components bordered by dark pixels (`median_lum <= dark_lum_thresh` or
     `p40_lum <= dark_lum_thresh * 0.8`) are restored by alpha-compositing the hole and
     its 2px semi-transparent fringe OVER pure black `(0, 0, 0, 255)`, which cleanly
     inverts the black despill from `tools/slice-token.py`.
"""

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor
import glob
import json
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parent.parent
PORTRAITS_DIR = ROOT / "art" / "portraits"
TOKENS_DIR = ROOT / "art" / "tokens"


def fill_black_cutouts(
    img: Image.Image,
    seal_radius: int = 5,
    dark_lum_thresh: float = 88.0,
    max_hole_area_frac: float = 0.25,
) -> tuple[Image.Image, dict]:
    """Restore accidentally removed pure-black holes on a 1024x1024 RGBA image."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    raw = bytearray(rgba.tobytes())
    alpha = rgba.getchannel("A")

    # 1. Silhouette of any non-empty pixel (captures faint 1px outlines)
    sil = alpha.point(lambda a: 255 if a >= 8 else 0)

    # 2. Dilate silhouette by seal_radius and flood-fill exterior
    k = seal_radius * 2 + 1
    ss_bytes = sil.filter(ImageFilter.MaxFilter(k)).tobytes()

    ext = bytearray(w * h)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            i = y * w + x
            if ss_bytes[i] == 0 and not ext[i]:
                ext[i] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            i = y * w + x
            if ss_bytes[i] == 0 and not ext[i]:
                ext[i] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                ni = ny * w + nx
                if not ext[ni] and ss_bytes[ni] == 0:
                    ext[ni] = 1
                    q.append((nx, ny))

    # 3. Expand exterior back by seal_radius so we never leave an outer halo
    ext_img = Image.frombytes("L", (w, h), bytes(255 if v else 0 for v in ext))
    ext_expanded = ext_img.filter(ImageFilter.MaxFilter(k)).tobytes()

    # 4. Connected components of interior transparent pixels
    vis = bytearray(w * h)
    fill_mask = bytearray(w * h)
    filled_holes = 0
    skipped_holes = 0
    filled_pixels = 0
    max_comp_area = int(w * h * max_hole_area_frac)

    for y0 in range(1, h - 1):
        for x0 in range(1, w - 1):
            i0 = y0 * w + x0
            if ext_expanded[i0] == 0 and not vis[i0] and raw[i0 * 4 + 3] < 180:
                comp = []
                hq = deque([(x0, y0)])
                vis[i0] = 1
                border_lums = []
                while hq:
                    cx, cy = hq.popleft()
                    comp.append(cy * w + cx)
                    for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            ni = ny * w + nx
                            a = raw[ni * 4 + 3]
                            if a < 180:
                                if ext_expanded[ni] == 0 and not vis[ni]:
                                    vis[ni] = 1
                                    hq.append((nx, ny))
                            else:
                                dx, dy = nx - cx, ny - cy
                                sx = min(w - 1, max(0, nx + dx * 2))
                                sy = min(h - 1, max(0, ny + dy * 2))
                                si = sy * w + sx
                                if raw[si * 4 + 3] >= 200:
                                    r, g, b = raw[si * 4], raw[si * 4 + 1], raw[si * 4 + 2]
                                else:
                                    r, g, b = raw[ni * 4], raw[ni * 4 + 1], raw[ni * 4 + 2]
                                border_lums.append(0.299 * r + 0.587 * g + 0.114 * b)

                if len(comp) > max_comp_area:
                    skipped_holes += 1
                    continue

                if border_lums:
                    border_lums.sort()
                    p40 = border_lums[int(len(border_lums) * 0.40)]
                    med = border_lums[len(border_lums) // 2]
                else:
                    p40 = med = 255.0

                if med <= dark_lum_thresh or p40 <= dark_lum_thresh * 0.8:
                    filled_holes += 1
                    filled_pixels += len(comp)
                    for cidx in comp:
                        fill_mask[cidx] = 1
                else:
                    skipped_holes += 1

    # 5. Dilate fill_mask by 2px into adjacent semi-transparent fringe (not in exterior)
    fm_img = Image.frombytes("L", (w, h), bytes(255 if v else 0 for v in fill_mask))
    fm_dil = fm_img.filter(ImageFilter.MaxFilter(5)).tobytes()

    for i in range(w * h):
        if fill_mask[i] or (fm_dil[i] > 0 and ext_expanded[i] == 0 and raw[i * 4 + 3] < 252):
            a = raw[i * 4 + 3] / 255.0
            raw[i * 4] = int(round(raw[i * 4] * a))
            raw[i * 4 + 1] = int(round(raw[i * 4 + 1] * a))
            raw[i * 4 + 2] = int(round(raw[i * 4 + 2] * a))
            raw[i * 4 + 3] = 255

    out = Image.frombytes("RGBA", (w, h), bytes(raw))
    return out, {
        "filled_holes": filled_holes,
        "skipped_holes": skipped_holes,
        "filled_pixels": filled_pixels,
    }


def _scan_one(path_str: str) -> dict:
    """Fast 256x256 scan to detect black-cutout damage with high recall and precision."""
    im_full = Image.open(path_str).convert("RGBA")
    # Downsample with NEAREST so thin pure-black ink lines are NOT blurred into gray!
    im = im_full.resize((256, 256), Image.Resampling.NEAREST)
    w, h = im.size
    raw = im.tobytes()
    alpha = im.getchannel("A")

    # Measure true near-black opaque pixel ratio (R,G,B < 16 with A >= 240)
    opaque_cnt = 0
    near_black_cnt = 0
    for i in range(w * h):
        o = i * 4
        if raw[o + 3] >= 240:
            opaque_cnt += 1
            if raw[o] < 16 and raw[o + 1] < 16 and raw[o + 2] < 16:
                near_black_cnt += 1
    nb_ratio = (near_black_cnt / opaque_cnt) if opaque_cnt else 0.0

    # Sealed silhouette (seal_radius=2 at 256px ~= 8px at 1024px)
    sil = alpha.point(lambda a: 255 if a >= 8 else 0)
    ss_bytes = sil.filter(ImageFilter.MaxFilter(5)).tobytes()

    ext = bytearray(w * h)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            i = y * w + x
            if ss_bytes[i] == 0 and not ext[i]:
                ext[i] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            i = y * w + x
            if ss_bytes[i] == 0 and not ext[i]:
                ext[i] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                ni = ny * w + nx
                if not ext[ni] and ss_bytes[ni] == 0:
                    ext[ni] = 1
                    q.append((nx, ny))

    ext_img = Image.frombytes("L", (w, h), bytes(255 if v else 0 for v in ext))
    ext_exp = ext_img.filter(ImageFilter.MaxFilter(5)).tobytes()

    vis = bytearray(w * h)
    dark_holes = 0
    dark_area = 0
    very_dark_holes = 0
    very_dark_area = 0
    min_med_lum = 255.0

    for y0 in range(1, h - 1):
        for x0 in range(1, w - 1):
            i0 = y0 * w + x0
            if ext_exp[i0] == 0 and not vis[i0] and raw[i0 * 4 + 3] < 128:
                comp_size = 0
                hq = deque([(x0, y0)])
                vis[i0] = 1
                border_lums = []
                while hq:
                    cx, cy = hq.popleft()
                    comp_size += 1
                    for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            ni = ny * w + nx
                            a = raw[ni * 4 + 3]
                            if a < 128:
                                if ext_exp[ni] == 0 and not vis[ni]:
                                    vis[ni] = 1
                                    hq.append((nx, ny))
                            elif a >= 180:
                                o = ni * 4
                                border_lums.append(0.299 * raw[o] + 0.587 * raw[o + 1] + 0.114 * raw[o + 2])

                if comp_size >= 4 and border_lums:
                    border_lums.sort()
                    med = border_lums[len(border_lums) // 2]
                    if med < min_med_lum:
                        min_med_lum = med
                    if med <= 48.0:
                        dark_holes += 1
                        dark_area += comp_size
                    if med <= 34.0:
                        very_dark_holes += 1
                        very_dark_area += comp_size

    rel = str(Path(path_str).relative_to(ROOT)).replace("\\", "/")
    return {
        "path": rel,
        "nb_ratio": round(nb_ratio, 5),
        "min_med_lum": round(min_med_lum, 1),
        "dark_holes": dark_holes,
        "dark_area": dark_area,
        "very_dark_holes": very_dark_holes,
        "very_dark_area": very_dark_area,
    }


def _render_pair_for_sheet(args_tuple):
    idx, rel_path, seal_radius, dark_lum_thresh = args_tuple
    p = ROOT / rel_path
    orig = Image.open(p).convert("RGBA")
    fixed, stats = fill_black_cutouts(orig, seal_radius=seal_radius, dark_lum_thresh=dark_lum_thresh)
    cell = 240
    o_sm = orig.resize((cell, cell), Image.Resampling.LANCZOS)
    f_sm = fixed.resize((cell, cell), Image.Resampling.LANCZOS)
    return idx, rel_path, o_sm, f_sm, stats


def build_contact_sheets(
    candidates: list[dict],
    out_dir: Path,
    seal_radius: int = 5,
    dark_lum_thresh: float = 88.0,
    per_sheet: int = 16,
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = [
        (i, c["path"], seal_radius, dark_lum_thresh)
        for i, c in enumerate(candidates)
    ]
    with ProcessPoolExecutor() as ex:
        rendered = list(ex.map(_render_pair_for_sheet, tasks, chunksize=4))

    cell = 240
    cols = 2  # 2 pairs per row (= 4 images wide: Before | After || Before | After)
    pad = 12
    gap_pair = 24
    hdr = 24
    pair_w = cell * 2 + 4
    sheet_paths = []

    for start in range(0, len(rendered), per_sheet):
        chunk = rendered[start : start + per_sheet]
        rows = (len(chunk) + cols - 1) // cols
        w = pad * 2 + cols * pair_w + (cols - 1) * gap_pair
        h = pad * 2 + rows * (cell + hdr + pad)
        canvas = Image.new("RGBA", (w, h), (52, 56, 66, 255))
        draw = ImageDraw.Draw(canvas)

        for local_i, (idx, rel_path, o_sm, f_sm, stats) in enumerate(chunk):
            r = local_i // cols
            c = local_i % cols
            x0 = pad + c * (pair_w + gap_pair)
            y0 = pad + r * (cell + hdr + pad)
            short_name = "/".join(rel_path.split("/")[-2:])
            label = f"#{idx:02d} {short_name} (+{stats['filled_pixels']}px)"
            draw.text((x0 + 2, y0 + 4), label[:62], fill=(240, 240, 240, 255))
            iy = y0 + hdr
            draw.rectangle((x0, iy, x0 + cell, iy + cell), fill=(78, 84, 96, 255))
            draw.rectangle((x0 + cell + 4, iy, x0 + pair_w, iy + cell), fill=(78, 84, 96, 255))
            canvas.alpha_composite(o_sm, (x0, iy))
            canvas.alpha_composite(f_sm, (x0 + cell + 4, iy))

        sp = out_dir / f"sheet_{start // per_sheet + 1:02d}.png"
        canvas.convert("RGB").save(sp, "PNG")
        sheet_paths.append(sp)
    return sheet_paths


def _repair_one(args_tuple):
    rel_path, seal_radius, dark_lum_thresh, reslice_token = args_tuple
    p_path = ROOT / rel_path
    rel_sub = p_path.relative_to(PORTRAITS_DIR)
    t_path = TOKENS_DIR / rel_sub

    orig_p = Image.open(p_path).convert("RGBA")
    fixed_p, p_stats = fill_black_cutouts(
        orig_p, seal_radius=seal_radius, dark_lum_thresh=dark_lum_thresh
    )
    fixed_p.save(p_path, "WEBP", quality=92, method=4)

    t_stats = None
    if t_path.exists():
        if reslice_token:
            # Import slice-token dynamically
            import importlib.util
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
            fixed_t, t_stats = fill_black_cutouts(
                orig_t, seal_radius=seal_radius, dark_lum_thresh=dark_lum_thresh
            )
            fixed_t.save(t_path, "WEBP", quality=92, method=4)

    return rel_path, p_stats, t_stats


def main():
    parser = argparse.ArgumentParser(description="Detect and repair black-cutout holes in portraits & tokens.")
    parser.add_argument("--scan-out", help="Write full 4,364-portrait scan JSON to this path")
    parser.add_argument("--scan-in", help="Reuse an existing scan JSON instead of re-scanning")
    parser.add_argument("--candidates-in", help="Render contact sheets directly from a pre-filtered candidates JSON")
    parser.add_argument("--contact-sheets", help="Output directory for before/after candidate contact sheets")
    parser.add_argument("--candidates-out", help="Write filtered candidate list JSON to this path")
    parser.add_argument("--apply-list", help="JSON file containing list of portrait relative paths to repair in-place")
    parser.add_argument("--reslice-tokens", action="store_true", help="Re-slice matching tokens from repaired portraits using slice-token.py")
    parser.add_argument("--seal-radius", type=int, default=5, help="Morphological seal radius in px at 1024x1024 (default: 5)")
    parser.add_argument("--dark-lum-thresh", type=float, default=88.0, help="Max border luminance for dark hole fill (default: 88.0)")
    args = parser.parse_args()

    if args.apply_list:
        paths = json.loads(Path(args.apply_list).read_text(encoding="utf-8"))
        if paths and isinstance(paths[0], dict):
            paths = [x["path"] for x in paths]
        tasks = [(p, args.seal_radius, args.dark_lum_thresh, args.reslice_tokens) for p in paths]
        with ProcessPoolExecutor() as ex:
            results = list(ex.map(_repair_one, tasks, chunksize=2))
        total_px = sum(r[1]["filled_pixels"] for r in results)
        print(f"Repaired {len(results)} portrait/token pairs (total portrait pixels restored: {total_px:,})")
        for rel, ps, ts in results:
            print(f"  {rel}: portrait +{ps['filled_pixels']}px ({ps['filled_holes']} holes), token={ts}")
        return

    if args.candidates_in:
        candidates = json.loads(Path(args.candidates_in).read_text(encoding="utf-8"))
        if candidates and isinstance(candidates[0], str):
            candidates = [{"path": p} for p in candidates]
        if args.contact_sheets and candidates:
            sheets = build_contact_sheets(
                candidates,
                Path(args.contact_sheets),
                seal_radius=args.seal_radius,
                dark_lum_thresh=args.dark_lum_thresh,
            )
            print(f"Generated {len(sheets)} contact sheets in {args.contact_sheets}")
        return

    if args.scan_in:
        scan_data = json.loads(Path(args.scan_in).read_text(encoding="utf-8"))
    else:
        all_paths = sorted(glob.glob(str(PORTRAITS_DIR / "**" / "*.webp"), recursive=True))
        print(f"Scanning {len(all_paths)} portraits at 256x256 (NEAREST + sealed holes)...")
        with ProcessPoolExecutor() as ex:
            scan_data = list(ex.map(_scan_one, all_paths, chunksize=32))
        if args.scan_out:
            Path(args.scan_out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.scan_out).write_text(json.dumps(scan_data, indent=2), encoding="utf-8")
            print(f"Saved scan to {args.scan_out}")

    # Candidate filter: high-recall criteria for black-stripped portraits
    candidates = [
        r for r in scan_data
        if (
            (r["nb_ratio"] <= 0.005 and r["dark_holes"] >= 2 and r["dark_area"] >= 15)
            or (r["nb_ratio"] <= 0.002 and r["dark_area"] >= 25)
            or (r["very_dark_holes"] >= 3 and r["very_dark_area"] >= 30)
        )
    ]
    candidates.sort(key=lambda r: (r["nb_ratio"] > 0.005, -r["dark_area"]))
    print(f"Flagged {len(candidates)} candidate portraits.")
    for i, c in enumerate(candidates[:40]):
        print(
            f"  #{i:02d} nb={c['nb_ratio']:.5f} lum={c['min_med_lum']:4.1f} "
            f"dh={c['dark_holes']:2d} da={c['dark_area']:4d} vdh={c['very_dark_holes']:2d} {c['path']}"
        )

    if args.candidates_out:
        Path(args.candidates_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.candidates_out).write_text(json.dumps(candidates, indent=2), encoding="utf-8")

    if args.contact_sheets and candidates:
        sheets = build_contact_sheets(
            candidates,
            Path(args.contact_sheets),
            seal_radius=args.seal_radius,
            dark_lum_thresh=args.dark_lum_thresh,
        )
        print(f"Generated {len(sheets)} contact sheets in {args.contact_sheets}")


if __name__ == "__main__":
    main()
