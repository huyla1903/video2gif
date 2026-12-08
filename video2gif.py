#!/usr/bin/env python3
"""
@title        video2gif
@version      0.2.0
@author       La Gia Huy
@since        2026-10-05
@updated      2026-12-08
@engine       Python 3
@target       Windows; ffmpeg
@about        Convert .mov/.mp4 files to GIF at full resolution, optionally under a size limit.

              Without --max-kb: output matches the source (declared resolution, source fps,
              256 colors, no denoise). --fps and --colors override fps and palette size.

              With --max-kb, priority order (see CLAUDE.md):
                  1. resolution  - always kept at the source's declared size
                  2. file size   - must be <= --max-kb
                  3. colors      - palette size, then dithering
                  4. frame rate  - lowered first

              Frame rates are tried as source_fps / n (e.g. 25, 12.5, 8.33, 6.25 ...) so
              frames stay evenly spaced and GIF delays land on whole centiseconds.
              --fps N (or --fps source) locks the frame rate; then only colors/dither are
              lowered to fit. --colors N (2-256) locks the palette size; then only fps
              (and dither) are lowered. Leave either out to let the search adjust it.
              Locking both leaves only dither to adjust, which rarely saves much.

              Never overwrites: if NAME.gif exists, writes NAME_v2.gif, NAME_v3.gif ...

              Edge fix: some exports declare e.g. 375x375 but only decode 374 real columns;
              forcing the declared size fabricates a garbage edge pixel. We detect the real
              decodable size, crop to it, and smear the last good column/row back out to
              the declared size.

              Usage:
                  python video2gif.py file1.mov file2.mp4 ...
                  python video2gif.py --max-kb 1000 file.mov
                  python video2gif.py --max-kb 1000 --start 2 --duration 5 file.mov
                  python video2gif.py --max-kb 20000 --fps source file.mov
                  python video2gif.py --fps 25 --colors 128 file.mov

              Requires ffmpeg/ffprobe on PATH or in C:\\ffmpeg\\bin.
@changelog    0.1.0  first version: size-limited search, odd-size edge fix
              0.2.0  --fps (fixed / source) and --colors (fixed) options, each auto when
                     omitted; finer color steps; lowest-fps probe skips hopeless sweeps;
                     never overwrite an existing GIF (adds _v2, _v3 ...)
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

COLORS = [256, 224, 192, 160, 128, 96, 64, 48, 32]
DITHERS = ["bayer:bayer_scale=5", "none"]  # better-looking first
# Temporal-only denoise: removes film grain that otherwise changes every
# pixel every frame (roughly halves GIF size) without softening edges.
# Only used when a size limit is set.
DENOISE = "hqdn3d=0:0:6:6"


def find_exe(name):
    exe = shutil.which(name)
    if exe:
        return exe
    fallback = Path(r"C:\ffmpeg\bin") / f"{name}.exe"
    if fallback.exists():
        return str(fallback)
    sys.exit(f"'{name}' not found. Install ffmpeg or put it in C:\\ffmpeg\\bin")


def probe(ffprobe, path):
    out = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate",
         "-of", "csv=p=0:s=x", path],
        capture_output=True, text=True, check=True).stdout.strip()
    w, h, rate = out.split("x")
    return int(w), int(h), Fraction(rate)


def real_dimension(ffmpeg, path, axis, declared):
    """Crop at the declared size along one axis; ffmpeg silently clamps to
    the real decodable size, which we read back from the PPM header."""
    vf = f"crop={declared}:2:0:0" if axis == "w" else f"crop=2:{declared}:0:0"
    r = subprocess.run(
        [ffmpeg, "-v", "error", "-i", path, "-vf", vf, "-frames:v", "1",
         "-f", "image2pipe", "-vcodec", "ppm", "-pix_fmt", "rgb24", "-"],
        capture_output=True)
    if not r.stdout:
        return declared
    w, h = r.stdout.split(b"\n", 3)[1].split()
    return int(w) if axis == "w" else int(h)


def encode(ffmpeg, src, dst, geom, fps, colors, dither, denoise, start, duration):
    dw, dh, rw, rh = geom
    vf = f"fps={fps},"
    if denoise:
        vf += f"{DENOISE},"
    vf += f"crop={rw}:{rh}:0:0,format=rgb24"
    if (rw, rh) != (dw, dh):
        vf += (f",pad={dw}:{dh}:0:0,"
               f"fillborders=right={dw - rw}:bottom={dh - rh}:mode=smear")
    vf += (f",split[a][b];[a]palettegen=max_colors={colors}:stats_mode=diff[p];"
           f"[b][p]paletteuse=dither={dither}:diff_mode=rectangle")
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    if start:
        cmd += ["-ss", str(start)]
    if duration:
        cmd += ["-t", str(duration)]
    cmd += ["-i", str(src), "-an", "-filter_complex", vf, "-loop", "0", str(dst)]
    subprocess.run(cmd, check=True)
    return os.path.getsize(dst)


def unique_path(path):
    """NAME.gif, or NAME_v2.gif, NAME_v3.gif ... if it already exists."""
    n = 2
    candidate = path
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_v{n}{path.suffix}")
        n += 1
    return candidate


def convert(ffmpeg, ffprobe, src, args):
    print(f"\n=== {src.name} ===")
    outdir = Path(args.outdir) if args.outdir else src.parent
    outdir.mkdir(parents=True, exist_ok=True)
    output = unique_path(outdir / (src.stem + ".gif"))

    dw, dh, src_fps = probe(ffprobe, str(src))
    rw = real_dimension(ffmpeg, str(src), "w", dw)
    rh = real_dimension(ffmpeg, str(src), "h", dh)
    geom = (dw, dh, rw, rh)
    if args.fps is None:
        fixed_fps = None
    elif args.fps == "source":
        fixed_fps = src_fps
    else:
        fixed_fps = Fraction(args.fps).limit_denominator(1000)
    limit_txt = f"<= {args.max_kb} KB" if args.max_kb else "no size limit"
    fps_txt = f", fps fixed at {float(fixed_fps):g}" if fixed_fps else ""
    colors_txt = f"{args.colors} colors fixed" if args.colors else "colors auto"
    print(f"Source {dw}x{dh} @ {float(src_fps):g} fps, {limit_txt}{fps_txt}, {colors_txt}")
    if args.max_kb and fixed_fps and args.colors:
        print("  Note: fps and colors are both fixed, so only dithering can change.")
    if (rw, rh) != (dw, dh):
        print(f"  Real decodable frame is {rw}x{rh} -> rebuilding edge to {dw}x{dh}")

    if not args.max_kb:
        fps = fixed_fps or src_fps
        colors = args.colors or 256
        size = encode(ffmpeg, src, output, geom, fps, colors, DITHERS[0],
                      False, args.start, args.duration)
        print(f"Done: {output} ({size / 1024:.1f} KB, {dw}x{dh}, "
              f"{float(fps):.2f} fps, {colors} colors)")
        return True

    limit = args.max_kb * 1024
    if fixed_fps:
        fps_steps = [fixed_fps]
    else:
        fps_steps = []
        n = 1
        while src_fps / n >= args.min_fps:
            fps_steps.append(src_fps / n)
            n += 1
        if not fps_steps:
            fps_steps = [src_fps]

    tmpdir = tempfile.mkdtemp()
    tmp = os.path.join(tmpdir, "out.gif")
    best = None
    def attempt(fps, colors, dither):
        nonlocal best
        size = encode(ffmpeg, src, tmp, geom, fps, colors, dither,
                      True, args.start, args.duration)
        print(f"  colors={colors:3d} dither={dither.split(':')[0]:5s} "
              f"fps={float(fps):5.2f} -> {size / 1024:7.1f} KB")
        if best is None or size < best:
            best = size
            shutil.copyfile(tmp, output)
        return size

    try:
        for colors in ([args.colors] if args.colors else COLORS):
            for dither in DITHERS:
                # Lowest fps first: if even that is too big, skip the whole sweep.
                if len(fps_steps) > 1 and attempt(fps_steps[-1], colors, dither) > limit:
                    continue
                for fps in fps_steps:
                    size = attempt(fps, colors, dither)
                    if size <= limit:
                        shutil.copyfile(tmp, output)
                        print(f"Done: {output} ({size / 1024:.1f} KB, {dw}x{dh}, "
                              f"{float(fps):.2f} fps, {colors} colors, dither={dither})")
                        return True
        hint = "a lower --fps" if fixed_fps else "lower --min-fps"
        if args.colors:
            hint += ", fewer --colors (or leave colors on auto)"
        print(f"Could not reach {args.max_kb} KB. Smallest result saved: "
              f"{output} ({best / 1024:.1f} KB). Try --duration or {hint}.")
        return False
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Video -> GIF at full resolution, optional size limit")
    ap.add_argument("files", nargs="+", help="video files to convert")
    ap.add_argument("--max-kb", type=int, default=None,
                    help="size limit in KB (e.g. 1000 = 1 MB); omit to match source settings")
    ap.add_argument("--min-fps", type=float, default=4,
                    help="lowest frame rate before reducing colors (default 4)")
    ap.add_argument("--fps", default=None,
                    help="lock the frame rate: a number (e.g. 50, 12.5) or 'source'; "
                         "with --max-kb only colors are lowered to fit")
    ap.add_argument("--colors", type=int, default=None,
                    help="lock the palette size, 2-256; with --max-kb only fps is lowered "
                         "to fit (default: auto, 256 lowered only if needed)")
    ap.add_argument("--start", type=float, help="start time in seconds")
    ap.add_argument("--duration", type=float, help="clip length in seconds")
    ap.add_argument("--outdir", help="output directory (default: next to input)")
    args = ap.parse_args()
    if args.colors is not None and not 2 <= args.colors <= 256:
        ap.error("--colors must be between 2 and 256")
    if args.fps is not None:
        args.fps = args.fps.strip().lower()
        if args.fps in ("source", "s", "keep", "k"):
            args.fps = "source"
        else:
            try:
                if float(args.fps) <= 0:
                    raise ValueError
            except ValueError:
                ap.error("--fps must be a positive number or 'source'")

    ffmpeg, ffprobe = find_exe("ffmpeg"), find_exe("ffprobe")
    ok = True
    for f in args.files:
        p = Path(f)
        if not p.exists():
            print(f"Skipping (not found): {f}")
            ok = False
            continue
        try:
            ok &= convert(ffmpeg, ffprobe, p, args)
        except Exception as e:
            print(f"  ERROR converting {f}: {e}")
            ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
