# Changelog

All notable changes to this tool are tracked here, version by version, so
each downloaded zip is self-documenting.

## v0.2.0 — Revert to v0.0.9 core
- **User feedback: the v0.1.x line made real output quality worse
  (colors lighter/washed out, leftover background still unresolved),
  and v0.0.9 was better overall.** Rather than keep patching forward,
  reverted `remove_background()` to the exact v0.0.9 baseline:
  - Removed color decontamination (`decontaminate_edges`) entirely.
  - Removed interior shadow correction (`reduce_interior_shadows`)
    entirely; `--remove-shadow` is back to v0.0.9's original behavior
    (alpha-threshold based; only affects semi-transparent edge pixels,
    not fully-opaque interior shadows — this was a known limitation in
    v0.0.9 too, not a regression).
  - Removed the `--model` flag and alternate segmentation model support.
  - Restored the exact v0.0.9 downscale-restore logic (pristine
    full-resolution original color, only the alpha mask is upsampled) —
    verified with a pixel-diff test: 0.0 mean difference vs. the source,
    confirming output color fidelity now exactly matches v0.0.9 again.
  - **Kept** the two additions considered safe because they don't touch
    the color pipeline at all: `--rotate` (a pure preprocessing step
    before anything else runs) and `--save-alpha-debug` (a read-only
    diagnostic export that changes no processing behavior).
  - Everything from v0.0.1 through v0.0.9 (DPI handling, `--max-dimension`
    OOM fix, exact passport face-height/margin spec, head-scale
    calibration, background-padding fix) is unchanged and intact.
- **Known, still-open issue** (present since it was first reported):
  leftover background can remain above the head on low-contrast
  hair-vs-background photos (e.g. grayish hair against a warm-toned
  wall). This is believed to be a genuine segmentation-model accuracy
  limit, not a bug in this tool's code — no fix has been validated on a
  real photo yet. `--save-alpha-debug` remains available if you want to
  self-diagnose or share a privacy-safe mask for further investigation.

## v0.1.3
- **New `--model` flag** for the leftover-background-above-the-head issue.
  Using a privacy-safe anonymized test image (real hair texture, real
  problem background, face manually redacted), measured the actual
  hair/background colors and built a matched synthetic reproduction to
  test alternative segmentation models head-to-head:
  - `u2net` (previous/current default): baseline.
  - `isnet-general-use`: measurably less leftover background in the exact
    problem region in this test (~21% fewer stray pixels in the top band,
    ~11-25% fewer opaque pixels overall depending on measurement) —
    worth trying via `--model isnet-general-use`.
  - `u2net_human_seg`: tested WORSE for this case (included noticeably
    more background as foreground) — included for completeness, not
    recommended based on this test.
  - Default remains `u2net` since this was validated on a synthetic
    reproduction, not the actual photo (which wasn't shared, for privacy
    — understandably). Try `--model isnet-general-use` directly on your
    own photos and compare.

## v0.1.2
- **New: `--save-alpha-debug PATH` flag** for privacy-safe troubleshooting.
  Saves the computed alpha (transparency) mask as a separate grayscale
  PNG — a pure black/white/gray silhouette shape with zero photographic
  detail (no skin tone, no facial features, nothing identifying). Lets
  you inspect exactly where segmentation succeeded or failed, and share
  that shape for troubleshooting without ever sharing the actual photo.

## v0.1.1
- **Fixed a real regression introduced in v0.1.0: colors looked "lighter"
  / washed out on large photos, even with default settings.** Cause: the
  v0.1.0 downscale-restore logic started upsampling the *color* data back
  up from the reduced processing resolution via LANCZOS interpolation for
  every large photo — even when neither `--remove-hair` nor
  `--remove-shadow` was used, so there was no actual reason to discard the
  pristine full-resolution original color. Upscaling a downsized copy back
  up (e.g. 1600px -> 4032px) visibly softens detail and shifts apparent
  brightness/contrast.
  - Fix: pristine full-resolution original color is now restored whenever
    neither color-modifying feature actually ran (the common/default
    case) — verified with an exact pixel-level diff test: 0.0 mean
    difference vs. the original source in an unmodified region, confirming
    output color fidelity now exactly matches v0.0.9 again.
  - The upscaled-processed-color path is now only used in the specific
    cases that actually need it: `--remove-hair` (decontamination ran) or
    `--remove-shadow` (interior shadow correction ran) on a large photo.

## v0.1.0
- **New: `--rotate` flag.** Rotates the input image by the given number of
  degrees (-180 to 180, positive = clockwise) before any other processing
  — background removal, face detection, and passport layout all operate
  on the rotated image. Validated with a direction check (a marked corner
  moved exactly where a clockwise rotation predicts) and confirmed to flow
  correctly into `--passport` mode.
- **Fixed: `--remove-shadow` had no effect on interior shadows** (e.g. a
  shirt collar's shadow falling on the neck). Root cause: the previous
  implementation only thresholded the *alpha* channel, but a cast shadow
  on skin is a fully-opaque pixel — alpha never touches it, so the option
  was a no-op for exactly the case reported. Added genuine interior-shadow
  lightening using edge-preserving illumination normalization, restricted
  to the subject region. Verified on a synthetic collar-shadow test: the
  shadowed band's brightness went from 102.7 (dark) to 189.7, closely
  matching the 187.0 brightness of adjacent unshadowed skin.
- **Investigated the background halo/fringe around hair.** Added proper
  color decontamination (via `pymatting`, already a dependency) for the
  `--remove-hair` path, where it gives a real, measurable improvement.
  For the default `--keep-hair` path, discovered that rembg's own
  `alpha_matting=True` pipeline already performs this exact correction
  internally — so the residual halo visible with low-contrast hair (e.g.
  salt-and-pepper hair against a cream/tan background) is a genuine
  segmentation-quality limit of the underlying model, not a compositing
  bug. Confirmed by testing several trimap-threshold tunings, none of
  which meaningfully helped. If this matters for your photos, try
  `--remove-hair` for a tighter (less fringe-prone) edge, or a `--bg-color`
  closer to your actual shooting background to minimize visible tinting.

## v0.0.9
- **Fixed the real root cause of the "no headroom / hair clipped" bug.**
  The v0.0.8 padding fix addressed a real but secondary issue; the actual
  main cause was that OpenCV's Haar Cascade face detector only finds a box
  from roughly the eyebrows to the chin — it does not include the
  forehead or hair at all. The tool was using that box directly as "head
  height," so the calculated margin above the head was actually landing
  partway into the forehead/hairline, clipping hair and leaving no visible
  headroom — this happened even on ordinary photos with plenty of real
  background, not just tight crops.
  - Fix: the detected face box height is now scaled up (default 1.4x) to
    estimate the true head height (crown-to-chin), with the extra height
    assumed to extend above the detected box. Verified on a normal
    portrait: visible headroom went from 0" (completely clipped) to
    ~0.33" (hair fully visible, close to the 0.2567" target).
  - New `--head-scale` flag (default `1.4`) lets you tune this per your
    own photos: increase it (e.g. 1.5-1.6) if hair still gets clipped;
    decrease it (e.g. 1.2-1.3) if there's too much empty space above the
    head. This is an estimate, not a true hair/crown detector — some
    manual tuning may be needed for unusual hairstyles or hats.

## v0.0.8
- **Fixed a real bug: "above head" margin could silently become 0.**
  When a source photo was tightly framed or a close-up (not enough real
  space around the face for the exact 1.23"/0.2567"/0.5133" spec), the
  crop was previously clamped to fit inside the source image — which
  silently discarded the requested headroom margin instead of honoring
  the spec.
  - Fix: the tool now pads the canvas with the passport background color
    (matching `--bg-color`) whenever the source photo doesn't have enough
    room around the face, so the exact framing spec is always achieved
    regardless of how tightly the original photo was cropped. Prints a
    clear note when this happens.
  - Verified analytically on a deliberately tight test crop: above-head
    margin now measures exactly 0.2567" as specified, where it previously
    would have been 0.

## v0.0.7
- Passport photo framing now follows an exact spec instead of an
  approximate "aim for ~60% of frame" heuristic:
  - Face height (the detected face box, roughly forehead-to-chin) is
    exactly **1.23 inches** within the 2"x2" frame.
  - The remaining 0.77 inches (2" − 1.23") is split with the space above
    the head being **half** the space below the chin: **0.2567" above**,
    **0.5133" below**.
  - Verified analytically against a real detected face: math lands on
    exactly 1.2300" / 0.2567" / 0.5133" as intended.
  - Note: this precision is only as good as the face detector's own
    accuracy — Haar Cascade detection has some inherent variance run to
    run, same as any auto-detection passport tool.

## v0.0.6
- **Fixed: large phone photos (12MP+) could get silently killed by the OS**
  (shows up as a bare `Killed` message, no Python error). Cause: the
  `--keep-hair` alpha-matting step's memory use scales heavily with pixel
  count, and a full-resolution modern phone photo (e.g. 4032x3024) could
  push memory use past several GB.
  - Fix: background removal now processes on a downscaled copy (longest
    side capped at 1600px by default) and upsamples just the resulting
    transparency mask back to the input's exact original resolution — so
    the final output is still full original resolution, verified via
    testing (input and output pixel dimensions match exactly).
  - Verified on a 4032x3024 test image: peak memory dropped from ~3.85GB
    (killed) to ~1.7GB (succeeded) on a 3.9GB-RAM test machine.
  - New `--max-dimension` flag (default 1600) controls the cap; set to
    `0` to disable and always process at full resolution if you have
    plenty of RAM and want maximum edge precision.

## v0.0.5
- Fixed a behavior gap: previously, when `--dpi` was omitted, the output
  was *always* tagged 300 DPI regardless of the input file's actual DPI
  metadata — silently overwriting it. Now:
  - **Normal mode** (no `--passport`): if `--dpi` is omitted, the input
    file's own DPI metadata is read and preserved in the output. If the
    input has no DPI metadata at all (common for PNGs/screenshots), it
    falls back to 300 and says so.
  - **Passport mode**: still defaults to 300 DPI when `--dpi` is omitted,
    since DPI there directly determines real pixel dimensions for the
    2x2in photo and 6x4in sheet, not just a metadata tag.
  - In both modes, an explicit `--dpi` always wins.
- Confirmed and documented: without `--passport`, output pixel dimensions
  (and therefore aspect ratio) always exactly match the input — no
  cropping or resizing happens outside passport mode.

## v0.0.4
- `run.sh` now checks upfront whether Python's `venv` module is available
  before attempting to create the private environment. If it's missing
  (some minimal Ubuntu installs don't ship it by default), you get a
  clear one-time instruction (`sudo apt install python3-venv`) instead of
  a cryptic Python error.
- Same fix applied if `venv` creation itself fails partway (e.g. `ensurepip`
  missing) — the error is caught and explained rather than left raw.

## v0.0.3
- No code changes. Reviewed privacy properties of the tool (what data, if
  any, leaves the machine; whether photos are used for model training)
  and confirmed compatibility with Ubuntu 22.04.

## v0.0.2
- Removed reliance on `pip install --break-system-packages`.
- Added `run.sh`, a wrapper script that transparently creates and reuses a
  hidden, private environment (`.venv`) the first time it's run — no
  manual virtual-environment setup, no `sudo`, nothing installed
  system-wide.
- Pinned `opencv-python-headless<5` after discovering the new OpenCV 5.0
  release removed the classic Haar Cascade face-detection data files that
  passport-photo face-centering depends on.
- Added a documented example combining `--passport` with the hair/shadow/
  background-color/DPI/line-color flags together.

## v0.0.1
- Initial version: CLI tool for local background removal (rembg/U2Net)
  with `--keep-hair` / `--remove-hair` and `--keep-shadow` /
  `--remove-shadow` options.
- `--passport` mode: auto-detects and centers the face (OpenCV Haar
  Cascade), crops to a 2"x2" passport photo, and lays out 6 copies on a
  6"x4" sheet with configurable separator lines.
- `--dpi` and `--bg-color` options; dependency self-check via `--check`.
