# Photo Background Remover & Passport Photo Tool — v0.2.0

A fully local tool to remove image backgrounds and build print-ready
2"x2" passport photo sheets. No account, API key, or registration needed
anywhere. No sudo for normal use. No manual virtual-environment juggling.

See `CHANGELOG.md` for the full version history.

## What changed in v0.2.0 — revert to the v0.0.9 core

The v0.1.x line introduced real quality regressions (colors looking
lighter/washed out) without actually fixing the leftover-background issue
it was meant to address. Rather than keep patching forward, this version
reverts the core image-processing logic (`remove_background()`) to the
exact v0.0.9 baseline — verified with a pixel-diff test showing 0.0 mean
difference vs. the original source, confirming output color fidelity
exactly matches v0.0.9 again.

**Removed** (all from the v0.1.x line): color decontamination, interior
shadow correction (`--remove-shadow` is back to v0.0.9's original,
simpler alpha-threshold behavior), and the `--model` flag/alternate
segmentation models.

**Kept**, since they don't touch the color pipeline and were validated
independently: `--rotate` and `--save-alpha-debug`.

**Still open**: leftover background above the head on low-contrast
hair-vs-background photos. No validated fix exists yet — see
"Troubleshooting" below for how to help diagnose it further.

## Version history



- **Fixed the actual root cause of clipped hair / zero headroom.** The
  face detector only finds eyebrows-to-chin, never forehead or hair — the
  tool was treating that box as the full head, so the "above head" margin
  was landing inside the hairline. Fixed by scaling the detected box up to
  estimate true head height. New `--head-scale` flag (default `1.4`) lets
  you tune this for your own photos — see the Passport section below.

## What changed in v0.0.8

- **Fixed: the "above head" margin could end up as 0** on tightly-framed
  or close-up source photos. The crop used to be clamped to fit inside
  the source image, silently discarding the requested headroom instead of
  honoring the exact framing spec. Now the tool pads the canvas with the
  background color whenever needed, so the 1.23" face height / 0.2567"
  above / 0.5133" below spec is always achieved exactly — verified against
  a deliberately tight test case.

## What changed in v0.0.7

- Passport photo framing now targets an exact spec: face height is
  **1.23"** within the 2"x2" frame, with the leftover 0.77" split so the
  space above the head is exactly **half** the space below the chin
  (0.2567" above, 0.5133" below). Previously this was an approximate
  "~60% of frame" heuristic.

## What changed in v0.0.6

- **Fixed large-photo crashes.** Modern phone photos (12MP+, e.g.
  4032x3024 from an iPhone) could get silently killed by the OS with just
  a bare `Killed` message and no error — this was the Linux OOM killer,
  triggered by the memory-heavy alpha-matting step used for `--keep-hair`.
  Background removal now runs on an internally downscaled copy (capped at
  1600px on the longest side by default) and restores full original
  resolution afterward. Tested on a 4032x3024 image: memory use dropped
  from ~3.85GB (killed) to ~1.7GB (succeeded), with output resolution
  confirmed identical to the input.
- New `--max-dimension` flag (default `1600`) controls this cap. Set to
  `0` to force full-resolution processing if your machine has plenty of
  RAM and you want maximum edge precision.

## What changed in v0.0.5

- **DPI handling fixed.** Previously, omitting `--dpi` always forced the
  output to 300 DPI, silently overwriting whatever DPI the input file
  actually had. Now:
  - Normal mode (no `--passport`): omitting `--dpi` preserves the input
    file's own DPI metadata; falls back to 300 only if the input has none.
  - Passport mode: still defaults to 300 DPI when `--dpi` is omitted,
    because there DPI sets real pixel dimensions, not just a tag.
  - An explicit `--dpi` always overrides either way.
- **Aspect ratio confirmed:** without `--passport`, the tool never crops
  or resizes — output pixel dimensions always exactly match the input.

## How `--dpi` and `--passport` interact (quick reference)

| Mode | `--dpi` given? | Result |
|---|---|---|
| Normal (no `--passport`) | No | Output DPI tag = input's own DPI metadata (or 300 if input has none) |
| Normal (no `--passport`) | Yes | Output DPI tag = whatever you specified |
| `--passport` | No | Output built at 300 DPI (2x2in / 6x4in sized in real pixels) |
| `--passport` | Yes | Output built at your specified DPI |

Note: in normal mode, DPI is just a metadata tag — the actual pixel
dimensions never change. In `--passport` mode, DPI directly controls the
real pixel size of the crop and sheet, since those need to be an exact
physical 2"x2" / 6"x4".

## What changed in v0.0.4

- `run.sh` now checks upfront whether your system's Python has the `venv`
  module available, and gives a clear one-time instruction
  (`sudo apt install python3-venv`) if it doesn't — instead of a
  confusing raw error partway through setup. This is the one situation
  where a system-level install may be needed; it's a standard Ubuntu
  package, not one of this tool's own dependencies, and it's one-time.

## What changed in v0.0.2

- Removed all use of `--break-system-packages`.
- Removed the need for you to create/activate a virtual environment yourself.
- Added `run.sh` — a single wrapper script that transparently sets up an
  isolated environment for the tool the first time you use it, and reuses
  it silently every time after. You just run `./run.sh ...` like any
  normal command.
- Pinned `opencv-python-headless` to a 4.x release (a brand-new 5.0
  release removed the classic face-detection data files this tool relies
  on for centering passport photos).

## Why a hidden environment at all?

Ubuntu 24.04+ blocks `pip install` from touching your system Python
directly — even with `--user` — to protect the OS's own Python tools. The
only way around that without `sudo` or `--break-system-packages` is an
isolated environment. `run.sh` creates one for you automatically (a
hidden `.venv` folder next to the script) the first time you run it. You
never see it, activate it, or manage it — you just run `./run.sh`.

## 1. One-time setup

```bash
chmod +x run.sh
```

That's it. No install step to run by hand — the first real command you
run will set everything up automatically (see below).

## 2. Basic background removal

```bash
./run.sh input.jpg output.png
```

The first time you run this, you'll see it quietly create its private
environment and install the few required packages (~1-2 minutes,
one-time). It will also download the U2Net AI model (~170MB) the first
time it actually removes a background, caching it in `~/.u2net/` for all
future use — this needs internet once, after which everything runs fully
offline.

Every run after that skips straight to processing your photo.

Output is a transparent PNG by default. Options:

| Flag | Effect |
|---|---|
| `--keep-hair` (default) | Preserves fine flyaway hair strands, soft edges |
| `--remove-hair` | Clips to a tighter, smoother head outline |
| `--keep-shadow` (default) | Preserves soft contact shadows |
| `--remove-shadow` | Strips soft shadow regions for a cleaner cutout |
| `--bg-color white` | Composite onto a solid color instead of transparent |
| `--dpi 300` | Output resolution. See the table above for what happens if you omit this. |
| `--max-dimension 1600` | Caps processing resolution to avoid out-of-memory crashes on large photos; output is still full original resolution. Set to `0` to disable. |
| `--rotate 0` | Rotates the input by this many degrees (-180 to 180, positive = clockwise) before anything else, including `--passport` layout. |

Example — tight outline, no shadow, on a white background:

```bash
./run.sh input.jpg output.png --remove-hair --remove-shadow --bg-color white
```

## 3. Passport photo sheet

```bash
./run.sh input.jpg sheet.png --passport --dpi 300
```

This will:
1. Remove the background
2. Auto-detect your face and center/crop it to a proper 2"x2" passport photo
3. Composite it onto a solid background (white by default; change with `--bg-color`)
4. Lay out 6 copies on a 6"x4" canvas (3 columns x 2 rows) with thin black
   separator lines for easy cutting (`--line-color` to change)

Use a clear, front-facing, well-lit photo for best face-detection results.
If no face is found, the tool falls back to a centered square crop and
prints a warning so you know to retake the photo.

### Combining `--passport` with other options

`--passport` is just another flag — it combines freely with all the hair,
shadow, background color, DPI, and line color options above. For example,
a passport sheet with a tight (no-flyaway) hair outline, shadows stripped
out, a light blue background instead of white, gray separator lines, and
150 DPI:

```bash
./run.sh input.jpg sheet.png --passport --remove-hair --remove-shadow --bg-color "#ADD8E6" --line-color gray --dpi 150
```

Anything you leave out just uses its default (`--keep-hair`,
`--keep-shadow`, white background, black lines, 300 DPI).

### If hair is clipped or there's too much/too little space above the head

`--passport` mode auto-detects your face and estimates head height from
it, but the face detector itself only finds eyebrows-to-chin — it doesn't
see hair or foreheads. The tool compensates with `--head-scale` (default
`1.4`), which estimates true head height from the detected face box. If
your specific photo still doesn't look right:

```bash
# Hair getting clipped at the top? Increase it:
./run.sh input.jpg sheet.png --passport --head-scale 1.55

# Too much empty space above the head? Decrease it:
./run.sh input.jpg sheet.png --passport --head-scale 1.25
```

Combines with all the other flags as usual.

## 4. Checking your setup

```bash
./run.sh --check
```

## Notes

- All processing happens on your machine — no images are ever uploaded anywhere.
- Supported input formats: anything Pillow can read (jpg, jpeg, png, bmp, webp, etc.)
- Output is always PNG (needed to support transparency).
- If you ever want to fully remove the tool, just delete the folder — the
  hidden `.venv` environment lives inside it and nothing was installed
  outside of it.

## Troubleshooting

**Leftover background left behind, especially above the head, especially
with grayish/lighter hair against a warm-toned wall or background.**
This is a known, currently-unresolved issue — believed to be a genuine
accuracy limit of the underlying segmentation model on low-contrast
hair-vs-background photos, not a bug in this tool's code, but no fix has
been validated on a real photo yet (an earlier attempt at a fix caused a
worse regression and was reverted in v0.2.0). If you run into this:
```bash
./run.sh input.jpg output.png --save-alpha-debug alpha_mask.png
```
This saves a separate grayscale PNG showing only the segmentation shape
(white = kept, black = removed, gray = partially transparent) — no skin
tone, no facial features, no photographic detail at all. Open it yourself
to see exactly where the mask is wrong, or share that file (or an
anonymized/redacted crop of the actual photo, with facial features drawn
over) instead of the real photo when asking for help diagnosing it.

**The process just prints `Killed` and stops, no error message.**
This is the Linux out-of-memory (OOM) killer — the process used more RAM
than your system could give it. As of v0.0.6, large photos are
automatically downscaled internally to avoid this (see `--max-dimension`
above), but if you still hit it:

- Check your available RAM and swap:
  ```bash
  free -h
  ```
  If `Swap: total` shows `0B`, your system has no swap space, so there's
  no cushion once RAM fills up.
- Confirm it really was the OOM killer:
  ```bash
  dmesg | grep -i "killed process"
  # or
  journalctl -k | grep -i "out of memory"
  ```
- If it still happens, lower `--max-dimension` further (e.g. `--max-dimension 1000`),
  or add `--remove-hair` (skips the memory-heavy alpha-matting step entirely).
