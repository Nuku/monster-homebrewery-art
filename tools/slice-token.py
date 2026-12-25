#!/usr/bin/env python3
"""
Slice a full-body PF2e monster illustration into:
  1. A clean transparent full-art portrait WebP for the Actor sheet (`img`).
  2. A Foundry V13-V14 Dynamic Token Ring pop-out subject WebP (`ring.subject.texture`),
     aligned to Foundry's r = 2/3 (0.6667) inner subject window.
  3. (Optional) A simulated Dynamic Token Ring preview PNG to visually verify fit.

Pure Python + Pillow (no numpy/rembg required).
"""

import argparse
from collections import deque
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


def has_meaningful_alpha(img: Image.Image) -> bool:
    """Return True if corners are already transparent."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    corners = [
        rgba.getpixel((0, 0))[3],
        rgba.getpixel((w - 1, 0))[3],
        rgba.getpixel((0, h - 1))[3],
        rgba.getpixel((w - 1, h - 1))[3],
    ]
    return sum(1 for a in corners if a < 20) >= 3


def remove_solid_background(
    img: Image.Image,
    tol_hard: float = 28.0,
    tol_soft: float = 62.0,
) -> Image.Image:
    """
    Edge flood-fill background removal from all 4 borders with soft alpha feathering
    and subtle color despill on semi-transparent fringe pixels.
    Preserves enclosed interior highlights (eyes, teeth, white fur, armor glints).
    """
    rgba = img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    # Estimate background RGB from inset samples (avoiding 1-6px grid/divider lines on outer borders)
    inset = max(6, min(w, h) // 64)
    samples = [
        px[inset, inset][:3],
        px[w - 1 - inset, inset][:3],
        px[inset, h - 1 - inset][:3],
        px[w - 1 - inset, h - 1 - inset][:3],
        px[w // 4, inset][:3],
        px[w // 2, inset][:3],
        px[(3 * w) // 4, inset][:3],
        px[w // 4, h - 1 - inset][:3],
        px[w // 2, h - 1 - inset][:3],
        px[(3 * w) // 4, h - 1 - inset][:3],
        px[inset, h // 4][:3],
        px[inset, h // 2][:3],
        px[inset, (3 * h) // 4][:3],
        px[w - 1 - inset, h // 4][:3],
        px[w - 1 - inset, h // 2][:3],
        px[w - 1 - inset, (3 * h) // 4][:3],
    ]
    bg_r = sorted(s[0] for s in samples)[len(samples) // 2]
    bg_g = sorted(s[1] for s in samples)[len(samples) // 2]
    bg_b = sorted(s[2] for s in samples)[len(samples) // 2]

    def color_dist(r: int, g: int, b: int) -> float:
        dr = r - bg_r
        dg = g - bg_g
        db = b - bg_b
        return math.sqrt(dr * dr + dg * dg + db * db)

    visited = bytearray(w * h)
    bg_mask = bytearray(w * h)  # 1 = definite bg, 2 = soft fringe
    q = deque()

    def try_seed(x: int, y: int):
        idx = y * w + x
        if visited[idx]:
            return
        r, g, b, a = px[x, y]
        if a < 10 or color_dist(r, g, b) <= tol_soft:
            visited[idx] = 1
            q.append((x, y))

    # Seed from outer borders AND an inset ring so thin 1-6px grid lines/frames cannot block flood-fill
    seed_inset = max(4, min(w, h) // 128)
    for x in range(w):
        try_seed(x, 0)
        try_seed(x, h - 1)
        try_seed(x, seed_inset)
        try_seed(x, h - 1 - seed_inset)
    for y in range(h):
        try_seed(0, y)
        try_seed(w - 1, y)
        try_seed(seed_inset, y)
        try_seed(w - 1 - seed_inset, y)

    while q:
        x, y = q.popleft()
        idx = y * w + x
        r, g, b, a = px[x, y]
        d = color_dist(r, g, b)
        if a < 10 or d <= tol_hard:
            bg_mask[idx] = 1
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < w and 0 <= ny < h:
                    nidx = ny * w + nx
                    if not visited[nidx]:
                        nr, ng, nb, na = px[nx, ny]
                        if na < 10 or color_dist(nr, ng, nb) <= tol_soft:
                            visited[nidx] = 1
                            q.append((nx, ny))
        elif d <= tol_soft:
            bg_mask[idx] = 2

    # Strip any thin border/grid-line artifacts sitting right outside removed background along the 4 edges
    rim = seed_inset + 2
    for x in range(w):
        if bg_mask[rim * w + x] == 1:
            for y in range(rim):
                bg_mask[y * w + x] = 1
        if bg_mask[(h - 1 - rim) * w + x] == 1:
            for y in range(h - rim, h):
                bg_mask[y * w + x] = 1
    for y in range(h):
        row = y * w
        if bg_mask[row + rim] == 1:
            for x in range(rim):
                bg_mask[row + x] = 1
        if bg_mask[row + (w - 1 - rim)] == 1:
            for x in range(w - rim, w):
                bg_mask[row + x] = 1

    # Also remove enclosed pure-background holes (e.g. gaps inside curved horns, arms, or wings)
    # Only target large flat regions matching the background closely so eyes/teeth/highlights stay intact.
    hole_tol = min(14.0, tol_hard * 0.5)
    min_hole_area = max(48, (w * h) // 16000)
    hole_visited = bytearray(w * h)
    for y0 in range(h):
        row0 = y0 * w
        for x0 in range(w):
            idx0 = row0 + x0
            if bg_mask[idx0] or hole_visited[idx0]:
                continue
            r, g, b, a = px[x0, y0]
            if a < 10 or color_dist(r, g, b) > hole_tol:
                continue
            # BFS this interior background pocket
            comp = []
            hq = deque([(x0, y0)])
            hole_visited[idx0] = 1
            while hq:
                cx0, cy0 = hq.popleft()
                cidx = cy0 * w + cx0
                comp.append((cx0, cy0, cidx))
                for nx, ny in ((cx0 - 1, cy0), (cx0 + 1, cy0), (cx0, cy0 - 1), (cx0, cy0 + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        nidx = ny * w + nx
                        if not bg_mask[nidx] and not hole_visited[nidx]:
                            nr, ng, nb, na = px[nx, ny]
                            if na < 10 or color_dist(nr, ng, nb) <= tol_hard:
                                hole_visited[nidx] = 1
                                hq.append((nx, ny))
            if len(comp) >= min_hole_area:
                for hx, hy, hidx in comp:
                    bg_mask[hidx] = 1
                # Mark immediate 1px rim around the hole as soft fringe if within tol_soft
                for hx, hy, _ in comp:
                    for nx, ny in ((hx - 1, hy), (hx + 1, hy), (hx, hy - 1), (hx, hy + 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            nidx = ny * w + nx
                            if bg_mask[nidx] == 0:
                                nr, ng, nb, _ = px[nx, ny]
                                if color_dist(nr, ng, nb) <= tol_soft:
                                    bg_mask[nidx] = 2

    # Apply alpha + slight despill on fringe
    out = rgba.copy()
    opx = out.load()
    span = max(1.0, tol_soft - tol_hard)
    for y in range(h):
        row = y * w
        for x in range(w):
            m = bg_mask[row + x]
            if m == 1:
                opx[x, y] = (0, 0, 0, 0)
            elif m == 2:
                r, g, b, a = opx[x, y]
                d = color_dist(r, g, b)
                t = max(0.0, min(1.0, (d - tol_hard) / span))
                new_a = int(a * t)
                if new_a <= 4:
                    opx[x, y] = (0, 0, 0, 0)
                else:
                    # Un-blend background spill
                    inv = 1.0 - t
                    dr = max(0, min(255, int((r - bg_r * inv) / max(0.25, t))))
                    dg = max(0, min(255, int((g - bg_g * inv) / max(0.25, t))))
                    db = max(0, min(255, int((b - bg_b * inv) / max(0.25, t))))
                    opx[x, y] = (dr, dg, db, new_a)

    # Erode 1px halo gently by smoothing only the alpha edge where alpha < 250
    alpha = out.getchannel("A")
    blurred = alpha.filter(ImageFilter.GaussianBlur(radius=0.6))
    apx = alpha.load()
    bpx = blurred.load()
    for y in range(h):
        for x in range(w):
            a0 = apx[x, y]
            if 0 < a0 < 245:
                apx[x, y] = min(a0, bpx[x, y])
    out.putalpha(alpha)
    return out


def export_full_portrait(cutout: Image.Image, out_path: Path, size: int = 1024, pad_frac: float = 0.04):
    """Trim transparent margins and place cleanly centered on a square transparent WebP."""
    bbox = cutout.getbbox()
    if bbox:
        cutout = cutout.crop(bbox)
    cw, ch = cutout.size
    inner = int(size * (1.0 - 2.0 * pad_frac))
    scale = min(inner / max(1, cw), inner / max(1, ch))
    nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
    resized = cutout.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(resized, ((size - nw) // 2, (size - nh) // 2), resized)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, "WEBP", quality=92, method=4)


def build_dynamic_ring_subject(
    cutout: Image.Image,
    size: int = 1024,
    subject_scale: float = 2.0,
    crop_fraction: float = 0.72,
    zoom: float = 1.0,
    x_shift: float = 0.0,
    y_shift: float = 0.0,
    popout_cutoff: float = 0.05,
) -> Image.Image:
    """
    Build a Paizo-style Foundry V13-V14 Dynamic Token Ring pop-out subject with
    connected-component anatomy preservation (ZERO flat horizontal mid-air cuts).

    When `ring.subject.scale = S` (e.g. 2.0), Foundry renders this square texture at
    `S` times the token's grid square, centered on the token:
      - Token grid square half-size on this canvas: R_token = (size / 2) / S
      - Foundry 2/3 inner ring radius on this canvas: R_inner = R_token * (2 / 3)

    Algorithm:
      1. Center horizontally on the creature's upper-torso opaque pixel centroid
         (so asymmetric wings, tails, or polearms don't push the head/body off-center).
      2. Find every connected component of opaque pixels lying outside the inner ring
         (`dist > R_inner`).
      3. For each exterior component:
         - If it exits through the bottom-center base (`y > cy + 0.55 * R_inner` and
           `|x - cx| < 0.85 * R_inner`), or extends below the lower ring rim
           (`max_y > cy + 1.15 * R_inner` while wrapping under the torso), restrain that
           component cleanly INSIDE `R_inner` (hidden under Foundry's ring border).
         - Otherwise (wings, horns, heads, raised weapons, arched tails), preserve the
           ENTIRE component 100% intact with zero flat cuts!
    """
    bbox = cutout.getbbox()
    if bbox:
        cutout = cutout.crop(bbox)

    cw, ch = cutout.size
    r_half = size / 2.0
    r_token = r_half / max(1.0, subject_scale)
    r_inner = r_token * (2.0 / 3.0)

    # Compute upper-torso opaque pixel centroid (8%..55% height) so asymmetric wings/weapons
    # never pull the creature's head & chest sideways into the ring wall.
    alpha_ch = cutout.getchannel("A")
    apx = alpha_ch.load()
    y_band_top = int(ch * 0.08)
    y_band_bot = max(y_band_top + 1, int(ch * 0.55))
    sum_x = 0.0
    sum_w = 0.0
    step = max(1, min(cw, ch) // 160)
    for yy in range(y_band_top, y_band_bot, step):
        for xx in range(0, cw, step):
            a = apx[xx, yy]
            if a > 40:
                sum_x += xx * a
                sum_w += a
    u_mid_x = (sum_x / sum_w) if sum_w > 0 else (cw / 2.0)

    # Estimate which horizontal side ('left' or 'right') holds the creature's head/face
    # using high-frequency edge detail in the upper 72% of the silhouette.
    def _detect_head_side() -> str:
        small = cutout.resize((128, max(32, int(round(128 * ch / max(1, cw))))), Image.Resampling.BILINEAR)
        sw, sh = small.size
        edges = small.convert("L").filter(ImageFilter.FIND_EDGES).load()
        sapx = small.getchannel("A").load()
        l_score = 0.0
        r_score = 0.0
        y_max = int(sh * 0.72)
        mid_x = sw / 2.0
        for yy in range(0, y_max):
            yw = 1.3 if yy < sh * 0.45 else 1.0
            for xx in range(sw):
                if sapx[xx, yy] > 80:
                    e = edges[xx, yy]
                    val = (e * e / 255.0) * yw
                    if xx < mid_x:
                        l_score += val
                    else:
                        r_score += val
        return "left" if l_score >= r_score else "right"

    ds = 4
    gw = size // ds
    gh = size // ds
    gcx = r_half / ds
    gcy = r_half / ds
    gr_inner = r_inner / ds
    max_hang_y = gcy + gr_inner * 1.35

    def _eval_placement(
        pass_crop_frac: float,
        pass_zoom: float,
        pass_xs: float,
        pass_ys: float,
        bot_y_frac: float = 0.50,
        bot_x_frac: float = 0.88,
        rear_side: str | None = None,
    ):
        focus_h = max(1, int(round(ch * max(0.35, min(1.0, pass_crop_frac)))))
        nominal_h = (r_token * 1.05 + r_inner * 1.02) * pass_zoom
        scale_by_focus = nominal_h / max(1, focus_h)
        max_canvas_w = size * 0.94
        max_canvas_top_room = r_half * 0.94 + r_inner * 1.02
        scale = min(scale_by_focus, max_canvas_w / max(1, cw), max_canvas_top_room / max(1, focus_h))

        fw = max(1, int(round(cw * scale)))
        fh = max(1, int(round(ch * scale)))

        margin = int(round(size * 0.03))
        paste_x = int(round(r_half - (u_mid_x * scale) + pass_xs * r_token))
        if fw <= size - 2 * margin:
            paste_x = max(margin, min(size - margin - fw, paste_x))
        paste_y = int(round((r_half + r_inner * 1.02) - (focus_h * scale) + pass_ys * r_token))
        paste_y = max(margin, paste_y)

        # Fast 256x256 exterior connected-component analysis
        gfw = max(1, int(round(fw / ds)))
        gfh = max(1, int(round(fh / ds)))
        gpx = int(round(paste_x / ds))
        gpy = int(round(paste_y / ds))
        small_cut = alpha_ch.resize((gfw, gfh), Image.Resampling.BILINEAR)
        small_a = Image.new("L", (gw, gh), 0)
        small_a.paste(small_cut, (gpx, gpy))
        spx = small_a.load()

        ext = bytearray(gw * gh)
        inside_cells = 0
        for gy in range(gh):
            dy = gy + 0.5 - gcy
            row = gy * gw
            for gx in range(gw):
                if spx[gx, gy] > 16:
                    dx = gx + 0.5 - gcx
                    if math.hypot(dx, dy) > gr_inner - 0.5:
                        ext[row + gx] = 1
                    else:
                        inside_cells += 1

        visited = bytearray(gw * gh)
        keep_ext = bytearray(gw * gh)
        bot_exit_y = gcy + gr_inner * bot_y_frac
        bot_exit_x_half = gr_inner * bot_x_frac

        kept_cells = 0
        clipped_cells = 0
        kept_head_cells = 0
        clipped_rear_cells = 0
        crown_clipped_cells = 0

        for gy0 in range(gh):
            row0 = gy0 * gw
            for gx0 in range(gw):
                idx0 = row0 + gx0
                if not ext[idx0] or visited[idx0]:
                    continue
                comp = []
                q = deque([(gx0, gy0)])
                visited[idx0] = 1
                touches_bot_exit = False
                touches_top_or_upper_side = False
                touches_crown = False
                touches_rear_mid = False
                max_y = gy0
                sum_cx = 0.0
                while q:
                    x, y = q.popleft()
                    cidx = y * gw + x
                    comp.append((x, y, cidx))
                    sum_cx += x
                    if y > max_y:
                        max_y = y
                    if y >= bot_exit_y and abs((x + 0.5) - gcx) <= bot_exit_x_half:
                        touches_bot_exit = True
                    if y < gcy - gr_inner * 0.15:
                        touches_top_or_upper_side = True
                    if y < gcy - gr_inner * 0.45 and abs((x + 0.5) - gcx) <= gr_inner * 0.85:
                        touches_crown = True
                    if rear_side == "left" and (x + 0.5) < gcx - gr_inner * 0.65 and y > gcy - gr_inner * 0.10:
                        touches_rear_mid = True
                    elif rear_side == "right" and (x + 0.5) > gcx + gr_inner * 0.65 and y > gcy - gr_inner * 0.10:
                        touches_rear_mid = True
                    for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                        if 0 <= nx < gw and 0 <= ny < gh:
                            nidx = ny * gw + nx
                            if ext[nidx] and not visited[nidx]:
                                visited[nidx] = 1
                                q.append((nx, ny))

                # Ignore tiny stray speckles outside the ring
                if len(comp) < 12:
                    continue

                comp_mean_x = sum_cx / len(comp)
                is_rear_comp = (
                    (rear_side == "left" and comp_mean_x < gcx - gr_inner * 0.35)
                    or (rear_side == "right" and comp_mean_x > gcx + gr_inner * 0.35)
                )

                if not touches_bot_exit and not (is_rear_comp and touches_rear_mid) and (touches_top_or_upper_side or max_y <= max_hang_y):
                    for cx0, cy0, cidx in comp:
                        keep_ext[cidx] = 1
                        if rear_side == "left" and cx0 >= gcx - gr_inner * 0.2:
                            kept_head_cells += 1
                        elif rear_side == "right" and cx0 <= gcx + gr_inner * 0.2:
                            kept_head_cells += 1
                        elif rear_side is None and cy0 < gcy:
                            kept_head_cells += 1
                    kept_cells += len(comp)
                else:
                    clipped_cells += len(comp)
                    if touches_crown:
                        crown_clipped_cells += sum(
                            1 for cx0, cy0, _ in comp
                            if cy0 < gcy - gr_inner * 0.35 and abs((cx0 + 0.5) - gcx) <= gr_inner * 0.90
                        )
                    if is_rear_comp or touches_rear_mid:
                        clipped_rear_cells += len(comp)

        return {
            "fw": fw,
            "fh": fh,
            "paste_x": paste_x,
            "paste_y": paste_y,
            "keep_ext": keep_ext,
            "ext": ext,
            "kept_cells": kept_cells,
            "clipped_cells": clipped_cells,
            "kept_head_cells": kept_head_cells,
            "clipped_rear_cells": clipped_rear_cells,
            "crown_clipped_cells": crown_clipped_cells,
            "inside_cells": inside_cells,
        }

    # Pass 1: standard placement
    best = _eval_placement(crop_fraction, zoom, x_shift, y_shift)

    # Pass 2: if the creature wrapped around the lower ring (zero/tiny pop-out, or head/crown
    # was guillotined at the top of the ring!), search nearby placements that tuck the lower
    # body cleanly inside the ring while letting the head/upper torso pop out intact.
    if (
        best["kept_cells"] < 55
        or best["clipped_cells"] < 30
        or best["crown_clipped_cells"] >= 18
    ) and x_shift == 0.0 and y_shift == 0.0:
        head_side = _detect_head_side()
        rear_side = "right" if head_side == "left" else "left"
        xs_list = (0.0, 0.14, 0.26, -0.10) if head_side == "right" else (0.0, -0.14, -0.26, 0.10)

        best_score = -1e9
        found = None
        ring_area = math.pi * gr_inner * gr_inner

        # First try centered/gentle zoom-out placements specifically to un-clip the crown
        if best["crown_clipped_cells"] >= 18:
            for cf in (crop_fraction, 0.80, 0.88):
                for z in (zoom * 0.92, zoom * 0.84, zoom * 0.76, zoom * 0.68):
                    for ys in (0.0, 0.06, 0.12, 0.18, -0.05):
                        for xs in (0.0, -0.08, 0.08):
                            cand = _eval_placement(cf, z, xs, ys)
                            if cand["crown_clipped_cells"] > 6:
                                continue
                            if cand["kept_cells"] < 40 or cand["clipped_cells"] < 40:
                                continue
                            fill_ratio = cand["inside_cells"] / ring_area
                            if fill_ratio < 0.42:
                                continue
                            score = (
                                min(cand["kept_head_cells"], 2200) * 1.4
                                + min(cand["clipped_cells"], 2200) * 0.55
                                + fill_ratio * 700.0
                                + z * 500.0
                                - abs(xs) * 200.0
                                - abs(ys) * 120.0
                            )
                            if score > best_score:
                                best_score = score
                                found = cand

        if found is None:
            for cf in (crop_fraction, 0.80, 0.90):
                for z in (zoom, zoom * 0.90, zoom * 0.80):
                    for ys in (0.06, 0.14, 0.22, 0.30, -0.04):
                        for xs in xs_list:
                            cand = _eval_placement(cf, z, xs, ys, bot_y_frac=0.45, bot_x_frac=1.05, rear_side=rear_side)
                            if cand["crown_clipped_cells"] > 12:
                                continue
                            if cand["kept_head_cells"] < 80 or cand["clipped_cells"] < 350:
                                continue
                            fill_ratio = cand["inside_cells"] / ring_area
                            if fill_ratio < 0.45:
                                continue
                            score = (
                                min(cand["kept_head_cells"], 1800) * 1.2
                                + min(cand["clipped_cells"], 2500) * 0.65
                                + min(cand["clipped_rear_cells"], 1500) * 0.5
                                + fill_ratio * 600.0
                                + z * 350.0
                                + (1.0 - cf) * 700.0
                                - abs(xs) * 150.0
                                - abs(ys) * 80.0
                            )
                            if score > best_score:
                                best_score = score
                                found = cand
        if found is None:
            # Relaxed fallback for very compact/round creatures
            for cf in (0.80, 0.92):
                for z in (zoom, zoom * 0.85, zoom * 0.72):
                    for ys in (0.10, 0.22, 0.34):
                        for xs in xs_list:
                            cand = _eval_placement(cf, z, xs, ys, bot_y_frac=0.45, bot_x_frac=1.05, rear_side=rear_side)
                            if cand["crown_clipped_cells"] > 12:
                                continue
                            if cand["kept_cells"] < 55 or cand["clipped_cells"] < 50:
                                continue
                            score = min(cand["kept_cells"], 1200) + min(cand["clipped_cells"], 1200) + z * 300.0
                            if score > best_score:
                                best_score = score
                                found = cand
        if found is not None:
            best = found

    # Safety net: if a very wide creature STILL bridges top-to-bottom around the ring,
    # never guillotine the upper crown! Preserve all exterior pixels in the upper hemisphere
    # (y < gcy - 0.10 * gr_inner) so the head/horns/wings always pop out cleanly.
    if best["crown_clipped_cells"] >= 18:
        ext_map = best["ext"]
        keep_ext = best["keep_ext"]
        cut_y = int(round(gcy - gr_inner * 0.05))
        for gy in range(0, max(0, cut_y)):
            row = gy * gw
            for gx in range(gw):
                if ext_map[row + gx]:
                    keep_ext[row + gx] = 1

    scaled_full = cutout.resize((best["fw"], best["fh"]), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(scaled_full, (best["paste_x"], best["paste_y"]), scaled_full)

    # Dilate keep_ext by 1 grid cell (4px) so full-res soft edges of kept pop-outs are never nicked
    keep_ext = best["keep_ext"]
    keep_dilated = bytearray(keep_ext)
    for gy in range(gh):
        row = gy * gw
        for gx in range(gw):
            if keep_ext[row + gx]:
                for ny in range(max(0, gy - 1), min(gh, gy + 2)):
                    nrow = ny * gw
                    for nx in range(max(0, gx - 1), min(gw, gx + 2)):
                        keep_dilated[nrow + nx] = 1

    # Apply final mask:
    # - Inside R_inner: always keep
    # - Outside R_inner: keep if in keep_dilated, otherwise cleanly anti-alias clip to R_inner
    cx = cy = r_half
    feather = 2.0
    px = canvas.load()
    for y in range(size):
        dy = y - cy
        gy_row = (y // ds) * gw
        for x in range(size):
            r0, g0, b0, a0 = px[x, y]
            if a0 == 0:
                continue
            dx = x - cx
            dist = math.hypot(dx, dy)
            if dist <= r_inner - feather:
                continue
            if keep_dilated[gy_row + (x // ds)]:
                continue
            if dist >= r_inner + feather:
                px[x, y] = (0, 0, 0, 0)
            else:
                t = (r_inner + feather - dist) / (2.0 * feather)
                px[x, y] = (r0, g0, b0, int(a0 * max(0.0, min(1.0, t))))

    return canvas


def render_ring_preview(subject: Image.Image, out_path: Path, subject_scale: float = 2.0):
    """
    Composite the sliced subject over a simulated Foundry V14 2/3 dynamic token ring
    at the exact `subject_scale`, including a subtle token-square outline so emerging
    wings/horns outside the grid square are clearly visible.
    """
    size = subject.size[0]
    cx = cy = size / 2.0
    r_half = size / 2.0
    r_token = r_half / max(1.0, subject_scale)
    r_inner = r_token * (2.0 / 3.0)
    r_band_out = r_token * 0.74
    r_outer = r_token * 0.83

    bg = Image.new("RGBA", (size, size), (24, 26, 32, 255))
    draw = ImageDraw.Draw(bg)

    # Subtle token grid-square border (matches Foundry's gold selection box)
    draw.rectangle(
        (cx - r_token, cy - r_token, cx + r_token, cy + r_token),
        outline=(170, 140, 75, 140),
        width=2,
    )

    # Dark slate background disc inside the ring
    draw.ellipse(
        (cx - r_band_out, cy - r_band_out, cx + r_band_out, cy + r_band_out),
        fill=(44, 48, 58, 255),
    )

    # Simulated Foundry dynamic ring (outer bronze bevel + inner gold dynamic color band)
    ring_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(ring_layer)
    rdraw.ellipse(
        (cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer),
        fill=(145, 118, 72, 255),
    )
    rdraw.ellipse(
        (cx - r_band_out, cy - r_band_out, cx + r_band_out, cy + r_band_out),
        fill=(196, 162, 92, 255),
    )
    rdraw.ellipse(
        (cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner),
        fill=(0, 0, 0, 0),
    )

    # Composite: background disc -> ring -> pop-out subject on top
    comp = Image.alpha_composite(bg, ring_layer)
    comp = Image.alpha_composite(comp, subject)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    comp.save(out_path, "PNG")


def main():
    parser = argparse.ArgumentParser(description="Slice PF2e monster art into portrait + Foundry dynamic ring subject.")
    parser.add_argument("--input", required=True, help="Source full-art image path (PNG/WebP/JPG)")
    parser.add_argument("--portrait-out", required=True, help="Output transparent full-art portrait WebP")
    parser.add_argument("--token-out", required=True, help="Output Foundry dynamic ring subject WebP")
    parser.add_argument("--preview-out", help="Optional simulated Foundry dynamic ring preview PNG")
    parser.add_argument("--size", type=int, default=1024, help="Output square size in pixels (default: 1024)")
    parser.add_argument("--subject-scale", type=float, default=1.75, help="Foundry ring.subject.scale (1.0-2.0, default: 1.75)")
    parser.add_argument("--crop-fraction", type=float, default=0.72, help="Upper-body height fraction to frame (default: 0.72)")
    parser.add_argument("--zoom", type=float, default=1.0, help="Additional token framing zoom (default: 1.0)")
    parser.add_argument("--x-shift", type=float, default=0.0, help="Horizontal shift as fraction of token half-size")
    parser.add_argument("--y-shift", type=float, default=0.0, help="Vertical shift as fraction of token half-size")
    parser.add_argument("--popout-cutoff", type=float, default=0.05, help="Vertical pop-out cutoff below center (fraction of token half-size)")
    parser.add_argument("--tol-hard", type=float, default=28.0, help="Hard background color tolerance")
    parser.add_argument("--tol-soft", type=float, default=62.0, help="Soft background fringe tolerance")
    args = parser.parse_args()

    src = Image.open(args.input).convert("RGBA")
    if has_meaningful_alpha(src):
        cutout = src
    else:
        cutout = remove_solid_background(src, tol_hard=args.tol_hard, tol_soft=args.tol_soft)

    export_full_portrait(cutout, Path(args.portrait_out), size=args.size)
    subject = build_dynamic_ring_subject(
        cutout,
        size=args.size,
        subject_scale=args.subject_scale,
        crop_fraction=args.crop_fraction,
        zoom=args.zoom,
        x_shift=args.x_shift,
        y_shift=args.y_shift,
        popout_cutoff=args.popout_cutoff,
    )
    token_path = Path(args.token_out)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    subject.save(token_path, "WEBP", quality=92, method=4)

    # Save sidecar metadata so tools/sync-mapping.mjs automatically picks up the exact subject scale
    import json
    meta_path = token_path.with_suffix(".meta.json")
    meta_path.write_text(
        json.dumps({"subjectScale": args.subject_scale}, indent=2) + "\n",
        encoding="utf-8",
    )

    if args.preview_out:
        render_ring_preview(subject, Path(args.preview_out), subject_scale=args.subject_scale)

    print(f"Portrait: {args.portrait_out}")
    print(f"Token:    {args.token_out} (subjectScale={args.subject_scale})")
    if args.preview_out:
        print(f"Preview:  {args.preview_out}")


if __name__ == "__main__":
    main()
