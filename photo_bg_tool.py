#!/usr/bin/env python3
"""
photo_bg_tool.py
=================
A local, offline-after-first-run tool to:
  1. Remove backgrounds from photos (jpg/jpeg/png/etc.), with options to
     keep/remove fine hair detail and keep/remove soft shadows.
  2. Generate a standard 2"x2" passport photo with the face auto-centered,
     and lay out 6 copies on a 6"x4" print sheet with thin separator lines.

Everything runs locally. The only "download" that happens is the first time
you run background removal: the rembg library fetches its U2Net AI model
(~170MB) from GitHub once and caches it in ~/.u2net/ for all future runs.
No account, API key, or registration is required anywhere.

Run `python photo_bg_tool.py --check` to verify your setup before first use.
"""

import argparse
import sys
import os


# ---------------------------------------------------------------------------
# Dependency check — runs first, before importing heavy libraries, so we can
# give a clean, actionable message instead of a raw stack trace.
# ---------------------------------------------------------------------------

REQUIRED_PACKAGES = {
    "PIL": "pillow",
    "numpy": "numpy",
    "cv2": "opencv-python-headless",
    "rembg": "rembg",
    "onnxruntime": "onnxruntime",
}


def check_dependencies(verbose=True):
    """Check that all required packages are importable. Returns True/False."""
    missing = []
    for module_name, pip_name in REQUIRED_PACKAGES.items():
        try:
            __import__(module_name)
        except ImportError:
            missing.append(pip_name)

    if missing:
        if verbose:
            print("Missing required packages:")
            for pkg in missing:
                print(f"  - {pkg}")
            print("\nInstall everything with:")
            print(f"  pip install {' '.join(sorted(set(REQUIRED_PACKAGES.values())))} --break-system-packages")
            print(
                "\n(--break-system-packages is only needed on newer Debian/Ubuntu "
                "systems that lock down pip; omit it if pip installs normally for you, "
                "or use a virtual environment instead.)"
            )
        return False

    if verbose:
        print("All required packages are installed.")
        print(
            "Note: the first time you actually remove a background, rembg will "
            "download its AI model (~170MB) automatically and cache it in "
            "~/.u2net/. This requires an internet connection once; after that "
            "everything runs fully offline."
        )
    return True


# ---------------------------------------------------------------------------
# Core image processing (imports deferred until after the dependency check)
# ---------------------------------------------------------------------------

def remove_background(input_path, keep_hair, keep_shadow, max_dimension=1600):
    """
    Removes the background from the image at input_path.
    Returns a PIL Image (RGBA) with the subject cut out on a transparent
    background.

    keep_hair:
        True  -> use alpha matting for soft, detailed edges (flyaway hairs)
        False -> disable alpha matting and lightly erode the mask for a
                 cleaner, tighter outline
    keep_shadow:
        True  -> leave the alpha mask as computed (soft shadow regions kept
                 as semi-transparent)
        False -> binarize the alpha mask more aggressively so faint shadow
                 regions (which show up as low, non-zero alpha) get dropped
    max_dimension:
        Modern phone photos (12MP+, e.g. 4032x3024) can push the alpha
        matting step's memory use to multiple gigabytes and get killed by
        the OS (visible as a plain "Killed" message with no Python error).
        If the input's longest side exceeds this many pixels, processing
        runs on a downscaled copy to keep memory in check, and the
        resulting alpha (transparency) mask is then upsampled back to the
        original resolution — so the final output is still full original
        resolution, just with the cutout edge computed at a slightly
        lower effective resolution. Set to 0 to disable downscaling
        entirely (use with caution on large images/low-RAM machines).
    """
    import io
    import numpy as np
    from PIL import Image
    import cv2
    from rembg import remove, new_session

    original = Image.open(input_path).convert("RGB")
    orig_w, orig_h = original.size
    longest_side = max(orig_w, orig_h)

    downscaled = max_dimension and longest_side > max_dimension
    if downscaled:
        scale = max_dimension / longest_side
        proc_size = (max(1, round(orig_w * scale)), max(1, round(orig_h * scale)))
        proc_img = original.resize(proc_size, Image.LANCZOS)
        print(f"Input is {orig_w}x{orig_h} ({longest_side}px longest side); "
              f"processing at {proc_size[0]}x{proc_size[1]} to limit memory use, "
              f"then restoring full resolution. (Use --max-dimension 0 to disable.)")
    else:
        proc_img = original

    buf = io.BytesIO()
    proc_img.save(buf, format="PNG")
    input_bytes = buf.getvalue()

    session = new_session("u2net")

    if keep_hair:
        # Alpha matting produces softer, more detailed edges around hair.
        output_bytes = remove(
            input_bytes,
            session=session,
            alpha_matting=True,
            alpha_matting_foreground_threshold=240,
            alpha_matting_background_threshold=10,
            alpha_matting_erode_size=5,
        )
    else:
        output_bytes = remove(
            input_bytes,
            session=session,
            alpha_matting=False,
        )

    img = Image.open(io.BytesIO(output_bytes)).convert("RGBA")

    if not keep_hair:
        # Tighten the outline: erode the alpha channel slightly so fine
        # flyaway strands (low-confidence, thin regions) are trimmed away.
        r, g, b, a = img.split()
        a_np = np.array(a)
        kernel = np.ones((3, 3), np.uint8)
        a_np = cv2.erode(a_np, kernel, iterations=1)
        img = Image.merge("RGBA", (r, g, b, Image.fromarray(a_np)))

    if not keep_shadow:
        # Shadows typically show up as semi-transparent (mid-alpha) fringe
        # regions rather than fully opaque subject pixels. Binarizing the
        # alpha channel at a fairly high threshold strips these out while
        # leaving the solid subject intact.
        r, g, b, a = img.split()
        a_np = np.array(a)
        threshold = 160
        a_np = np.where(a_np >= threshold, 255, 0).astype("uint8")
        img = Image.merge("RGBA", (r, g, b, Image.fromarray(a_np)))

    if downscaled:
        # Keep the original full-resolution color data; only the alpha
        # (transparency) mask came from the downscaled processing, so
        # upsample just that channel back to the original size.
        _, _, _, a = img.split()
        a_full = a.resize((orig_w, orig_h), Image.LANCZOS)
        r_full, g_full, b_full = original.split()
        img = Image.merge("RGBA", (r_full, g_full, b_full, a_full))

    return img


def composite_on_background(rgba_img, bg_color):
    """Flattens an RGBA image onto a solid background color, returns RGB image."""
    from PIL import Image

    if bg_color is None:
        return rgba_img  # stays transparent

    background = Image.new("RGBA", rgba_img.size, bg_color)
    flattened = Image.alpha_composite(background, rgba_img)
    return flattened.convert("RGB")


def parse_color(color_str):
    """Parses a color name or hex string into an RGBA tuple PIL understands."""
    from PIL import ImageColor

    rgb = ImageColor.getrgb(color_str)
    return rgb + (255,)


# ---------------------------------------------------------------------------
# Passport photo mode
# ---------------------------------------------------------------------------

def detect_face_box(pil_rgb_image):
    """
    Detects the largest face in the image using OpenCV's built-in Haar
    Cascade classifier (ships with opencv-python, no separate download).
    Returns (x, y, w, h) in pixel coordinates, or None if no face is found.
    """
    import numpy as np
    import cv2

    cv_img = cv2.cvtColor(np.array(pil_rgb_image), cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)

    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    face_cascade = cv2.CascadeClassifier(cascade_path)

    faces = face_cascade.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
    )

    if len(faces) == 0:
        return None

    # Pick the largest detected face (by area) in case of multiple detections.
    faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
    return tuple(faces[0])


def make_passport_photo(rgb_img, dpi, bg_color=(255, 255, 255), head_scale=1.4):
    """
    Given a flattened RGB image (background already composited to a solid
    color), produces a 2"x2" passport photo with the head centered and
    sized to an exact specification:
      - Head height (crown of the head / top of hair, to chin) is exactly
        FACE_HEIGHT_IN inches tall within the 2" frame.
      - The remaining vertical space (2" - FACE_HEIGHT_IN) is split
        between the margin above the head and the margin below the chin,
        with the "above head" margin being exactly half of the "below
        chin" margin (i.e. above:below = 1:2).

    Important calibration note: OpenCV's Haar Cascade face detector only
    finds a box roughly from the eyebrows to the chin — it does NOT
    include the forehead or any hair. Using that raw box as "head height"
    would put the top-of-frame margin partway into the hairline, clipping
    hair and leaving no visible headroom. To correct for this, the
    detected face box height is scaled up by `head_scale` to estimate the
    true head height (crown to chin), and the extra height is assumed to
    sit above the detected box (where the forehead and hair are).

    head_scale:
        Multiplier applied to the detected face-box height to estimate
        true head height. Default 1.4 is a reasonable starting point for
        typical hairstyles/foreheads, but it's just an estimate (there's
        no hair/crown detector here) — if hair still gets clipped in your
        output, increase it (try 1.5-1.6); if there's too much empty
        space above the head, decrease it (try 1.2-1.3).

    If the source photo doesn't have enough real estate around the head to
    achieve this exactly (e.g. a tightly-cropped or close-up photo), the
    canvas is padded with bg_color rather than silently clipping the
    margin — the framing spec is honored exactly regardless of how the
    source photo was originally framed.

    Falls back to a plain centered square crop if no face is detected.
    """
    import math
    from PIL import Image

    TOTAL_IN = 2.0
    FACE_HEIGHT_IN = 1.23
    remaining_in = TOTAL_IN - FACE_HEIGHT_IN          # space left to distribute
    above_in = remaining_in / 3                        # above:below = 1:2
    below_in = remaining_in - above_in                  # i.e. 2 * above_in

    # Express each region as a fraction of the total 2" frame height; these
    # sum to exactly 1.0 by construction (above_in + FACE_HEIGHT_IN + below_in == TOTAL_IN).
    above_frac = above_in / TOTAL_IN
    face_frac = FACE_HEIGHT_IN / TOTAL_IN

    target_px = int(TOTAL_IN * dpi)
    w, h = rgb_img.size

    face_box = detect_face_box(rgb_img)

    if face_box is not None:
        fx, fy, fw, fh = face_box
        face_cx = fx + fw / 2

        # Estimate the true head (crown-to-chin), extending upward from
        # the detected box to account for forehead + hair that Haar
        # Cascade doesn't detect. The box's bottom edge is kept as the
        # chin line (Haar boxes track the chin fairly well); the extra
        # height from head_scale is added above the box's top edge.
        head_height_px = fh * head_scale
        head_top_estimate = fy - (head_scale - 1) * fh

        # Solve for the square crop size (in source pixels) such that,
        # once resized down to the 2"x2" output, the estimated head
        # height occupies exactly face_frac of the frame.
        crop_size = head_height_px / face_frac

        # Desired (unclamped) crop position, so the "above head" margin is
        # above_frac of the frame: the estimated head top sits
        # above_frac*crop_size down from the crop's top edge.
        left = face_cx - crop_size / 2
        top = head_top_estimate - above_frac * crop_size
        right = left + crop_size
        bottom = top + crop_size

        # If this crop would extend outside the source image on any side,
        # pad the canvas with the passport background color rather than
        # clamping — clamping would silently shrink or eliminate the
        # requested margin, breaking the exact framing spec.
        pad_left = max(0, math.ceil(-left))
        pad_top = max(0, math.ceil(-top))
        pad_right = max(0, math.ceil(right - w))
        pad_bottom = max(0, math.ceil(bottom - h))

        if pad_left or pad_top or pad_right or pad_bottom:
            new_w = w + pad_left + pad_right
            new_h = h + pad_top + pad_bottom
            padded = Image.new("RGB", (new_w, new_h), bg_color)
            padded.paste(rgb_img, (pad_left, pad_top))
            rgb_img = padded
            left += pad_left
            top += pad_top
            print("Note: the source photo didn't have enough space around the head "
                  "for the exact requested framing (1.23in head height with proportional "
                  "margins) — extended the canvas with the background color to compensate.")

        crop_left = int(round(left))
        crop_top = int(round(top))
        crop_size_rounded = int(round(crop_size))
        crop_box = (crop_left, crop_top, crop_left + crop_size_rounded, crop_top + crop_size_rounded)
    else:
        # No face found: fall back to a centered square crop of the image.
        crop_size = min(w, h)
        left = (w - crop_size) / 2
        top = (h - crop_size) / 2
        crop_box = (int(left), int(top), int(left + crop_size), int(top + crop_size))

    cropped = rgb_img.crop(crop_box)
    passport_photo = cropped.resize((target_px, target_px), Image.LANCZOS)
    return passport_photo, (face_box is not None)


def build_passport_sheet(passport_photo, dpi, line_color=(0, 0, 0)):
    """
    Lays out 6 copies of a 2"x2" passport photo on a 6"x4" canvas
    (2 columns x 3 rows... actually 3 columns x 2 rows fits 2x2 photos best),
    with a thin separator line grid between them.
    """
    from PIL import Image, ImageDraw

    sheet_w_px = int(6 * dpi)
    sheet_h_px = int(4 * dpi)
    photo_px = int(2 * dpi)
    line_width = max(1, dpi // 150)  # thin line, scales sensibly with DPI

    sheet = Image.new("RGB", (sheet_w_px, sheet_h_px), (255, 255, 255))

    # 3 columns x 2 rows of 2"x2" photos exactly fills a 6"x4" sheet.
    cols, rows = 3, 2
    for row in range(rows):
        for col in range(cols):
            x = col * photo_px
            y = row * photo_px
            sheet.paste(passport_photo, (x, y))

    draw = ImageDraw.Draw(sheet)
    # Vertical separator lines
    for col in range(1, cols):
        x = col * photo_px
        draw.line([(x, 0), (x, sheet_h_px)], fill=line_color, width=line_width)
    # Horizontal separator line
    for row in range(1, rows):
        y = row * photo_px
        draw.line([(0, y), (sheet_w_px, y)], fill=line_color, width=line_width)
    # Outer border for a clean cut guide
    draw.rectangle([(0, 0), (sheet_w_px - 1, sheet_h_px - 1)], outline=line_color, width=line_width)

    return sheet


def get_source_dpi(input_path):
    """
    Reads the DPI metadata embedded in the input image, if any.
    Returns a (x_dpi, y_dpi) tuple of floats, or None if the file has no
    DPI metadata (common for plain PNGs, screenshots, web-downloaded
    images, etc.).
    """
    from PIL import Image

    with Image.open(input_path) as img:
        dpi = img.info.get("dpi")

    if not dpi:
        return None
    # Guard against garbage/zero values some files carry.
    if dpi[0] <= 0 or dpi[1] <= 0:
        return None
    return (float(dpi[0]), float(dpi[1]))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="Remove image backgrounds locally, and optionally build a 6-up 2x2 passport photo sheet.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("input", nargs="?", help="Path to the input image (jpg, jpeg, png, etc.)")
    parser.add_argument("output", nargs="?", help="Path to write the output image")

    parser.add_argument(
        "--check", action="store_true",
        help="Check that all dependencies are installed, then exit."
    )

    hair_group = parser.add_mutually_exclusive_group()
    hair_group.add_argument("--keep-hair", action="store_true", help="Preserve fine flyaway hair strands (soft edges). Default.")
    hair_group.add_argument("--remove-hair", action="store_true", help="Clip to a tighter, smoother head outline.")

    shadow_group = parser.add_mutually_exclusive_group()
    shadow_group.add_argument("--keep-shadow", action="store_true", help="Preserve soft contact shadows. Default.")
    shadow_group.add_argument("--remove-shadow", action="store_true", help="Strip out soft shadow regions for a cleaner cutout.")

    parser.add_argument(
        "--bg-color", default=None,
        help="Composite the cutout onto this solid background color (name or hex, e.g. white or '#ffffff'). "
             "If omitted, output stays transparent (ignored in --passport mode, which always uses a solid color)."
    )

    parser.add_argument(
        "--max-dimension", type=int, default=1600,
        help="Cap the longest side (in pixels) used for the memory-heavy background-removal "
             "step on large photos (e.g. 12MP+ phone photos), to avoid the process being killed "
             "for using too much RAM. The final output is still restored to the input's full "
             "resolution. Set to 0 to disable and always process at full resolution."
    )
    parser.add_argument(
        "--rotate", type=float, default=0.0,
        help="Rotate the input image by this many degrees (clockwise for positive values, "
             "counter-clockwise for negative), before any other processing — including "
             "background removal, face detection, and passport layout. Range: -180 to 180."
    )
    parser.add_argument(
        "--save-alpha-debug", metavar="PATH",
        help="Diagnostic aid: also save the computed alpha (transparency) mask as a "
             "separate grayscale PNG at PATH. Contains no photographic detail — no skin "
             "tone, no facial features, just the black/white/gray segmentation shape — so "
             "it's safe to share for troubleshooting without revealing anything identifying."
    )
    parser.add_argument("--passport", action="store_true", help="Produce a 6x4in sheet of 6 passport (2x2in) photos instead of a single cutout.")
    parser.add_argument(
        "--dpi", type=int, default=None,
        help="Output resolution in DPI. In --passport mode this sizes the 2x2in/6x4in "
             "outputs and defaults to 300 if omitted. In normal mode, if omitted, the "
             "input file's own DPI metadata is preserved (falling back to 300 only if "
             "the input has no DPI metadata at all)."
    )
    parser.add_argument("--line-color", default="black", help="Separator line color for the passport sheet (name or hex).")
    parser.add_argument(
        "--head-scale", type=float, default=1.4,
        help="Passport mode only. The face detector only finds eyebrows-to-chin, not "
             "forehead/hair, so this multiplier estimates true head height (crown-to-chin) "
             "from the detected face box. If hair gets clipped in your output, increase this "
             "(try 1.5-1.6). If there's too much empty space above the head, decrease it "
             "(try 1.2-1.3)."
    )

    return parser


def main():
    parser = build_arg_parser()
    args = parser.parse_args()

    if args.check:
        ok = check_dependencies(verbose=True)
        sys.exit(0 if ok else 1)

    if not args.input or not args.output:
        parser.error("input and output paths are required (unless using --check)")

    if not check_dependencies(verbose=False):
        print("Dependencies are missing. Run with --check for details on how to install them.", file=sys.stderr)
        sys.exit(1)

    if not os.path.isfile(args.input):
        print(f"Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    if not (-180 <= args.rotate <= 180):
        print(f"--rotate must be between -180 and 180 degrees (got {args.rotate}).", file=sys.stderr)
        sys.exit(1)

    effective_input_path = args.input
    if args.rotate != 0:
        import tempfile
        from PIL import Image

        print(f"Rotating input by {args.rotate} degrees before processing...")
        # PIL's rotate() is counter-clockwise for positive angles; negate so
        # positive --rotate values match the more common clockwise convention.
        rotated = Image.open(args.input).convert("RGB").rotate(
            -args.rotate, expand=True, fillcolor=(255, 255, 255), resample=Image.BICUBIC
        )
        tmp_dir = tempfile.mkdtemp(prefix="photo_bg_tool_")
        rotated_path = os.path.join(tmp_dir, "rotated_input.png")
        rotated.save(rotated_path)
        effective_input_path = rotated_path

    keep_hair = not args.remove_hair       # defaults to keep-hair
    keep_shadow = not args.remove_shadow   # defaults to keep-shadow

    print(f"Removing background from {args.input} "
          f"(hair={'keep' if keep_hair else 'remove'}, shadow={'keep' if keep_shadow else 'remove'})...")
    cutout = remove_background(effective_input_path, keep_hair=keep_hair, keep_shadow=keep_shadow, max_dimension=args.max_dimension)

    if args.save_alpha_debug:
        alpha_only = cutout.split()[-1]  # just the transparency channel; no photo content
        alpha_only.save(args.save_alpha_debug)
        print(f"Saved alpha (segmentation shape) mask to {args.save_alpha_debug} — "
              f"contains no photographic detail, safe to share for troubleshooting.")

    if args.passport:
        # Passport mode needs a concrete DPI to compute real pixel sizes for
        # the 2x2in photo and 6x4in sheet, so an explicit default makes sense
        # here regardless of the input file's own metadata.
        effective_dpi = args.dpi if args.dpi is not None else 300
        save_dpi_tuple = (effective_dpi, effective_dpi)

        bg_color_str = args.bg_color or "white"
        bg_color = parse_color(bg_color_str)
        flattened = composite_on_background(cutout, bg_color)

        print(f"Detecting face and building 2x2in passport photo at {effective_dpi} DPI (background: {bg_color_str})...")
        passport_photo, face_found = make_passport_photo(flattened, effective_dpi, bg_color=bg_color[:3], head_scale=args.head_scale)
        if not face_found:
            print("Warning: no face detected — used a centered crop instead. "
                  "For best results, use a photo with a clearly visible, front-facing face.")

        line_color = parse_color(args.line_color)[:3]
        print("Laying out 6 copies on a 6x4in sheet...")
        sheet = build_passport_sheet(passport_photo, effective_dpi, line_color=line_color)

        sheet.save(args.output, dpi=save_dpi_tuple)
        print(f"Saved passport sheet to {args.output}")
    else:
        # Normal mode: no resizing/cropping happens here, so DPI is purely a
        # metadata tag. If the user gave --dpi, honor it explicitly. If not,
        # preserve whatever DPI the input file itself was tagged with, rather
        # than silently overwriting it with an unrelated default.
        if args.dpi is not None:
            save_dpi_tuple = (args.dpi, args.dpi)
            print(f"Using explicit output DPI: {args.dpi}")
        else:
            source_dpi = get_source_dpi(args.input)
            if source_dpi is not None:
                save_dpi_tuple = source_dpi
                print(f"Preserving input's DPI metadata: {source_dpi[0]:.0f}x{source_dpi[1]:.0f}")
            else:
                save_dpi_tuple = (300, 300)
                print("Input has no DPI metadata; defaulting output DPI to 300.")

        bg_color = parse_color(args.bg_color) if args.bg_color else None
        result = composite_on_background(cutout, bg_color)
        result.save(args.output, dpi=save_dpi_tuple)
        print(f"Saved cutout to {args.output}")


if __name__ == "__main__":
    main()
