"""Render a plan to a finished 1080x1920 video in a single encode."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from . import TARGET_H, TARGET_W, draw, layout, media

FADE = 0.15  # seconds for overlay and title fades
POP_SCALES = (0.9, 0.97)


def _fmt(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _frame_time(window: tuple[float, float], fps: float) -> float:
    """A seek time that lands exactly on the middle frame of a window.

    A seek returns the first frame at or after the time asked for, so aim half a frame
    before the frame that is wanted.
    """
    first = round(window[0] * fps)
    count = max(1, round((window[1] - window[0]) * fps))
    return round(max(0.0, (first + (count - 1) // 2 - 0.5) / fps), 4)


def _caption_layers(plan: dict[str, Any], layer_dir: Path, pop: bool) -> dict[str, Any]:
    """Draw every caption frame and write the playlist that sequences them."""
    from PIL import Image

    fps = float(plan["fps"])
    frame = 1.0 / fps
    total = float(plan["duration"])
    blank = layer_dir / "cap_blank.png"
    Image.new("RGBA", (TARGET_W, draw.STRIP_H), (0, 0, 0, 0)).save(blank)

    timeline: list[tuple[float, float, str]] = []  # (start, end, file name)
    records: list[dict[str, Any]] = []
    fonts: set[str] = set()
    cursor = 0.0
    for n, cue in enumerate(plan["cues"]):
        frames, info = draw.caption_frames(
            cue, plan["style"], highlight=bool(plan["highlight"]), custom_font=plan.get("font")
        )
        fonts.add(info["font"])
        first_name, first_window = None, None
        for k, (start, end, image, _active) in enumerate(frames):
            start, end = media.snap(max(start, cursor), fps), media.snap(min(end, total), fps)
            if end - start < frame * 0.5:
                continue
            name = f"cap_{n:04d}_{k}.png"
            image.save(layer_dir / name)
            first_name = first_name or name
            if start > cursor:
                timeline.append((cursor, start, blank.name))
            if pop and k == 0 and end - start >= frame * (len(POP_SCALES) + 3):
                for step, scale in enumerate(POP_SCALES):
                    pop_name = f"cap_{n:04d}_pop{step}.png"
                    draw.pop_frame(image, scale).save(layer_dir / pop_name)
                    timeline.append((start, start + frame, pop_name))
                    start += frame
            timeline.append((start, end, name))
            if first_window is None:
                first_window = (start, end)
            cursor = end
        if first_name and first_window:
            records.append(
                {
                    "start": cue["start"],
                    "end": cue["end"],
                    "text": info["text"],
                    "lines": info["lines"],
                    "bbox": info["bbox"],
                    "png": first_name,
                    "size": info["size"],
                    "sample_at": _frame_time(first_window, fps),
                }
            )
    if cursor < total:
        timeline.append((cursor, total, blank.name))

    lines = ["ffconcat version 1.0"]
    for start, end, name in timeline:
        lines += [f"file '{name}'", f"duration {end - start:.6f}"]
    lines.append(f"file '{timeline[-1][2] if timeline else blank.name}'")
    playlist = layer_dir / "captions.ffconcat"
    playlist.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"playlist": playlist.name, "cues": records, "fonts": sorted(fonts)}


INLINE_GRAPH_LIMIT = 12000  # characters; longer filter graphs are passed in a file


def _graph_args(graph: str, path: Path) -> list[str]:
    """Hand the filter graph to ffmpeg: on the command line when short, in a file when long.

    A long edit has hundreds of cuts and its graph outgrows what some systems accept as
    one argument. ffmpeg 7 and later read a file with `-/filter_complex`; earlier
    versions use `-filter_complex_script`.
    """
    if len(graph) <= INLINE_GRAPH_LIMIT:
        return ["-filter_complex", graph.replace("\n", "")]
    path.write_text(graph + "\n", encoding="utf-8")
    flag = "-/filter_complex" if media.ffmpeg_major() >= 7 else "-filter_complex_script"
    return [flag, path.name]


def _segment_chains(plan: dict[str, Any]) -> tuple[list[str], list[list[str]], int]:
    """Cut the kept segments out of the source and join them.

    The source is decoded once, front to back, and each kept segment is picked out by
    frame and sample number, so memory stays flat however many cuts there are. A hook
    that moves to the front is read through a second, seeked input: taking it from the
    same pass would mean holding everything before it in memory.

    Returns (graph lines, per-input ffmpeg options, number of inputs used). The joined
    streams are labelled [vcat] and, when there is audio, [acat].
    """
    source = plan["source"]["path"]
    fps = float(plan["fps"])
    fps_s = media.fps_arg(fps)
    has_audio = bool(plan["source"]["has_audio"])
    hook = [s for s in plan["segments"] if s.get("hook")]
    body = [s for s in plan["segments"] if not s.get("hook")]
    lines: list[str] = []
    inputs: list[list[str]] = []
    order: list[str] = []

    def audio_tail(length: float) -> str:
        fade = min(0.012, length / 4.0)
        return (
            f"asetpts=PTS-STARTPTS,afade=t=in:st=0:d={fade:.4f},"
            f"afade=t=out:st={max(0.0, length - fade):.4f}:d={fade:.4f}"
        )

    def pick(tag: str, v_src: str, a_src: str, segs: list[dict[str, Any]], offset: float) -> None:
        """Split one decoded stream into its kept segments. `offset` is where the stream starts."""
        count = len(segs)
        v_names = [f"[{tag}v{k}]" for k in range(count)]
        a_names = [f"[{tag}a{k}]" for k in range(count)]
        v_feed = [f"[{tag}vs{k}]" for k in range(count)] if count > 1 else [f"[{tag}vn]"]
        a_feed = [f"[{tag}as{k}]" for k in range(count)] if count > 1 else [f"[{tag}an]"]
        reach = max(float(seg["end"]) for seg in segs) - offset + 0.1
        lines.append(
            f"{v_src}fps={fps_s}:start_time=0,{_SQUARE_PIXELS}"
            + (f",split={count}" if count > 1 else "")
            + "".join(v_feed)
        )
        if has_audio:  # padded, so sound that stops before the picture cannot cut a segment short
            lines.append(
                f"{a_src}aresample=48000:first_pts=0,aformat=channel_layouts=stereo,"
                f"apad=whole_dur={reach:.3f}"
                + (f",asplit={count}" if count > 1 else "")
                + "".join(a_feed)
            )
        for k, seg in enumerate(segs):
            start, end = float(seg["start"]) - offset, float(seg["end"]) - offset
            lines.append(
                f"{v_feed[k]}trim=start_frame={round(start * fps)}:end_frame={round(end * fps)},"
                f"setpts=PTS-STARTPTS{v_names[k]}"
            )
            order.append(v_names[k])
            if has_audio:
                lines.append(
                    f"{a_feed[k]}atrim=start_sample={round(start * 48000)}"
                    f":end_sample={round(end * 48000)},{audio_tail(end - start)}{a_names[k]}"
                )
                order.append(a_names[k])

    index = 0
    if body:
        inputs.append(["-i", source])
        body_index, index = index, index + 1
    for n, seg in enumerate(hook):
        length = float(seg["end"]) - float(seg["start"])
        inputs.append(
            ["-ss", f"{float(seg['start']):.6f}", "-t", f"{length + 0.5:.6f}", "-i", source]
        )
        pick(f"h{n}", f"[{index}:v:0]", f"[{index}:a:0]", [seg], float(seg["start"]))
        index += 1
    if body:
        pick("b", f"[{body_index}:v:0]", f"[{body_index}:a:0]", body, 0.0)
    parts = len(hook) + len(body)
    lines.append(
        f"{''.join(order)}concat=n={parts}:v=1:a={1 if has_audio else 0}[vcat]"
        + ("[acat]" if has_audio else "")
    )
    return lines, inputs, index


def _zoom_chains(plan: dict[str, Any], src: str) -> tuple[list[str], str]:
    """Punch-in zooms. One scaled copy of the picture per zoom level, switched on by time."""
    by_scale: dict[float, list[tuple[float, float]]] = {}
    for z in plan["zooms"]:
        a, b, scale = float(z["start"]), float(z["end"]), round(float(z["scale"]), 3)
        if b > a and scale > 1.0:
            by_scale.setdefault(scale, []).append((a, b))
    if not by_scale:
        return [], src
    face = plan["framing"].get("face", {})
    ax = min(0.8, max(0.2, face["cx"])) if face.get("found") else 0.5
    ay = min(0.6, max(0.25, (face["top"] + face["bottom"]) / 2)) if face.get("found") else 0.4
    half_frame = 0.5 / float(plan["fps"])
    lines: list[str] = []
    current = src
    for n, (scale, spans) in enumerate(sorted(by_scale.items())):
        width = int(round(TARGET_W * scale / 2.0)) * 2
        height = int(round(TARGET_H * scale / 2.0)) * 2
        x, y = int((width - TARGET_W) * ax), int((height - TARGET_H) * ay)
        when = "+".join(f"between(t,{_fmt(a)},{_fmt(b - half_frame)})" for a, b in spans)
        lines.append(f"{current}split[zbase{n}][zsrc{n}]")
        lines.append(
            f"[zsrc{n}]scale={width}:{height}:flags=bilinear,"
            f"crop={TARGET_W}:{TARGET_H}:{x}:{y}[zin{n}]"
        )
        lines.append(f"[zbase{n}][zin{n}]overlay=0:0:enable='{when}'[zout{n}]")
        current = f"[zout{n}]"
    return lines, current


_SQUARE_PIXELS = "scale=trunc(iw*sar/2)*2:ih,setsar=1"  # undo non-square pixels first


def _blur() -> str:
    return "gblur=sigma=14" if media.has_filter("gblur") else "boxblur=10:2"


def _reframe_chain(plan: dict[str, Any], src: str, dst: str) -> list[str]:
    framing = plan["framing"]
    mode = framing["mode"]
    if mode == "full":
        return [f"{src}scale={TARGET_W}:{TARGET_H}:flags=lanczos,setsar=1{dst}"]
    if mode == "crop":
        off = _fmt(float(framing["offset"]))
        if framing["axis"] == "x":
            return [
                f"{src}scale=-2:{TARGET_H}:flags=lanczos,"
                f"crop={TARGET_W}:{TARGET_H}:(iw-{TARGET_W})*{off}:0,setsar=1{dst}"
            ]
        return [
            f"{src}scale={TARGET_W}:-2:flags=lanczos,"
            f"crop={TARGET_W}:{TARGET_H}:0:(ih-{TARGET_H})*{off},setsar=1{dst}"
        ]
    band_top = int(framing["band_top"])
    return [
        f"{src}split[fit_a][fit_b]",
        "[fit_a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
        f"{_blur()},scale={TARGET_W}:{TARGET_H}:flags=bilinear,lutyuv=y=val*0.62[fit_bg]",
        f"[fit_b]scale={TARGET_W}:-2:flags=lanczos[fit_fg]",
        f"[fit_bg][fit_fg]overlay=0:{band_top},setsar=1{dst}",
    ]


def _tonemap_chain(src: str, dst: str) -> str:
    return (
        f"{src}zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
        f"tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p{dst}"
    )


def _prepare_overlays(plan: dict[str, Any], layer_dir: Path) -> list[dict[str, Any]]:
    """Resolve each overlay to concrete inputs and geometry.

    `full` shows a tall picture or clip edge to edge, and a wide one whole over a blurred
    copy of itself. `card` floats it over the speaker with rounded corners.
    """
    from PIL import Image, ImageOps

    lowest = int(plan["caption_centre"]) - 130
    face = plan["framing"].get("face", {})
    if face.get("found"):
        card_centre = int((face["top"] + face["bottom"]) / 2 * TARGET_H)
    else:
        card_centre = (layout.SAFE_TOP + lowest) // 2
    ready: list[dict[str, Any]] = []
    for n, item in enumerate(plan["overlays"]):
        path = Path(item["file"])
        entry = dict(item)
        if item["kind"] == "image":
            with Image.open(path) as img:
                picture = ImageOps.exif_transpose(img).convert("RGB")
            width, height = picture.size
        else:
            info = media.probe(path)
            width, height = int(info["width"]), int(info["height"])
            picture = None
        mode = "full" if item["mode"] == "auto" else item["mode"]
        entry["mode"] = mode
        entry["tall"] = width / height <= 0.8
        if mode == "full":
            if picture is not None:
                out = layer_dir / f"overlay_{n}.png"
                size = (TARGET_W, TARGET_H)
                made = (
                    draw.cover_image(path, size)
                    if entry["tall"]
                    else draw.backdrop_image(path, size)
                )
                made.save(out)
                entry["layer"] = out.name
            else:
                entry["fit_height"] = max(2, round(TARGET_W * height / width / 2) * 2)
        else:
            geometry = draw.card_geometry(width, height, card_centre, lowest)
            shadow, mask, flat = draw.card_layers(geometry, picture)
            entry["geometry"] = geometry
            if flat is not None:
                out = layer_dir / f"overlay_{n}.png"
                flat.save(out)
                entry["layer"] = out.name
            else:
                shadow.save(layer_dir / f"overlay_{n}_shadow.png")
                mask.save(layer_dir / f"overlay_{n}_mask.png")
                entry["shadow"], entry["mask"] = f"overlay_{n}_shadow.png", f"overlay_{n}_mask.png"
        ready.append(entry)
    return ready


def render_dir(work_dir: Path, out_path: Path) -> Path:
    """Where the layers, plan and check report for one output file are kept."""
    return work_dir / "renders" / out_path.stem


def build(
    plan: dict[str, Any], work_dir: Path, out_path: Path, *, pop: bool = True
) -> tuple[list[str], dict[str, Any]]:
    """Create the layer files and the ffmpeg command. Returns (command, manifest)."""
    layer_dir = render_dir(work_dir, out_path) / "layers"
    if layer_dir.exists():
        shutil.rmtree(layer_dir)
    layer_dir.mkdir(parents=True)

    fps = float(plan["fps"])
    fps_s = media.fps_arg(fps)
    total = float(plan["duration"])
    has_audio = bool(plan["source"]["has_audio"])
    notes: list[str] = []

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostats", "-y"]
    graph: list[str] = []
    seg_lines, seg_inputs, next_input = _segment_chains(plan)
    for options in seg_inputs:
        cmd += options
    graph += seg_lines

    graph += _reframe_chain(plan, "[vcat]", "[vframed]")
    current = "[vframed]"
    tonemapped = False
    if plan["source"].get("hdr"):
        if media.has_filter("zscale") and media.has_filter("tonemap"):
            graph.append(_tonemap_chain(current, "[vsdr]"))
            current, tonemapped = "[vsdr]", True
        else:
            notes.append(
                "This is an HDR recording and this ffmpeg build cannot convert it, so colours "
                "may look washed out. Record in SDR, or install an ffmpeg build with zscale."
            )
    zoom_lines, current = _zoom_chains(plan, current)
    graph += zoom_lines
    graph.append(f"{current}format=yuv420p[vbase]")
    current = "[vbase]"

    overlays = _prepare_overlays(plan, layer_dir)
    for n, ov in enumerate(overlays):
        start, end = float(ov["start"]), float(ov["end"])
        length = max(0.3, end - start)
        fade = min(FADE, length / 3.0)
        fades = (
            f"fade=t=in:st=0:d={_fmt(fade)}:alpha=1,"
            f"fade=t=out:st={_fmt(length - fade)}:d={_fmt(fade)}:alpha=1,"
            f"setpts=PTS+{_fmt(start)}/TB"
        )
        enable = f"enable='between(t,{_fmt(start)},{_fmt(end)})'"
        if "layer" in ov:  # a prepared still, full frame
            cmd += ["-loop", "1", "-framerate", fps_s, "-t", _fmt(length), "-i", ov["layer"]]
            graph.append(f"[{next_input}:v]format=rgba,{fades}[ov{n}]")
            graph.append(f"{current}[ov{n}]overlay=0:0:eof_action=pass:{enable}[vov{n}]")
            next_input += 1
        elif ov["mode"] == "full":
            cmd += ["-t", _fmt(length), "-i", ov["file"]]
            cover = (
                f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
                f"crop={TARGET_W}:{TARGET_H},setsar=1"
            )
            src = f"[{next_input}:v:0]fps={fps_s},{_SQUARE_PIXELS}"
            if ov["tall"]:  # edge to edge
                graph.append(f"{src},{cover},format=rgba,{fades}[ov{n}]")
            else:  # the whole clip, over a blurred copy of itself
                top = draw.backdrop_top(int(ov["fit_height"]))
                graph.append(f"{src},split[ovb{n}][ovf{n}]")
                graph.append(
                    f"[ovb{n}]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
                    f"{_blur()},scale={TARGET_W}:{TARGET_H}:flags=bilinear,lutyuv=y=val*0.55[ovbg{n}]"
                )
                graph.append(f"[ovf{n}]scale={TARGET_W}:{ov['fit_height']}:flags=lanczos[ovfg{n}]")
                graph.append(
                    f"[ovbg{n}][ovfg{n}]overlay=0:{top},setsar=1,format=rgba,{fades}[ov{n}]"
                )
            graph.append(f"{current}[ov{n}]overlay=0:0:eof_action=pass:{enable}[vov{n}]")
            next_input += 1
        else:  # video card: shadow underneath, corners rounded by a mask
            g = ov["geometry"]
            cmd += ["-loop", "1", "-framerate", fps_s, "-t", _fmt(length), "-i", ov["shadow"]]
            cmd += ["-t", _fmt(length), "-i", ov["file"]]
            cmd += ["-loop", "1", "-framerate", fps_s, "-t", _fmt(length), "-i", ov["mask"]]
            sh, vid, mk = next_input, next_input + 1, next_input + 2
            graph.append(f"[{sh}:v]format=rgba,{fades}[ovs{n}]")
            graph.append(f"{current}[ovs{n}]overlay=0:0:eof_action=pass:{enable}[vovs{n}]")
            graph.append(
                f"[{vid}:v:0]fps={fps_s},scale={g['w']}:{g['h']},setsar=1,format=rgba[ovc{n}]"
            )  # a card is sized from the clip's display shape, so no pixel-shape step is needed
            graph.append(f"[{mk}:v]format=gray[ovm{n}]")
            graph.append(f"[ovc{n}][ovm{n}]alphamerge,{fades}[ov{n}]")
            graph.append(
                f"[vovs{n}][ov{n}]overlay={g['x']}:{g['y']}:eof_action=pass:{enable}[vov{n}]"
            )
            next_input += 3
        current = f"[vov{n}]"

    manifest: dict[str, Any] = {"title": None, "captions": None, "overlays": overlays}
    if plan.get("title"):
        info = dict(plan["title"])
        image, bbox = draw.title_image(info, plan["style"], plan.get("font"))
        title_png = layer_dir / "title.png"
        image.save(title_png)
        end = float(info["end"])
        whole = end >= total - 0.05
        cmd += [
            "-loop",
            "1",
            "-framerate",
            fps_s,
            "-t",
            _fmt(total if whole else end + 0.05),
            "-i",
            title_png.name,
        ]
        chain = "format=rgba"
        if not whole:
            chain += f",fade=t=out:st={_fmt(max(0.0, end - 0.3))}:d=0.3:alpha=1"
        graph.append(f"[{next_input}:v]{chain}[title]")
        graph.append(f"{current}[title]overlay=0:0:eof_action=pass[vtitle]")
        current = "[vtitle]"
        next_input += 1
        info.update({"png": title_png.name, "bbox": list(bbox)})
        manifest["title"] = info

    if plan["cues"]:
        captions = _caption_layers(plan, layer_dir, pop)
        cmd += ["-f", "concat", "-safe", "0", "-i", captions["playlist"]]
        top = int(plan["caption_centre"]) - draw.STRIP_H // 2
        graph.append(f"[{next_input}:v]fps={fps_s},format=rgba[caps]")
        graph.append(f"{current}[caps]overlay=0:{top}:eof_action=pass[vcaps]")
        current = "[vcaps]"
        next_input += 1
        captions["top"] = top
        manifest["captions"] = captions

    graph.append(f"{current}format=yuv420p[vout]")
    if has_audio:
        if plan.get("edit", {}).get("loudness") is False:
            graph.append("[acat]anull[aout]")  # asked to leave the sound exactly as recorded
        else:
            gain = float(plan.get("gain_db", 0.0))
            graph.append(
                f"[acat]highpass=f=70,volume={gain:.2f}dB,"
                "alimiter=limit=0.891:attack=5:release=60:level=0[aout]"
            )
    cmd += _graph_args(";\n".join(graph), layer_dir / "graph.txt") + ["-map", "[vout]"]
    if has_audio:
        cmd += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
    if tonemapped:
        cmd += ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    cmd += ["-r", fps_s, "-t", _fmt(total), "-movflags", "+faststart", str(out_path)]
    manifest.update({"notes": notes, "tonemapped": tonemapped})
    return cmd, manifest


def render(
    plan: dict[str, Any], work_dir: Path, out_path: Path, *, pop: bool = True
) -> dict[str, Any]:
    """Render the plan. Returns the manifest that `check` reads."""
    source = Path(plan["source"]["path"]).resolve()
    out_path = out_path.expanduser().resolve()
    if out_path == source:
        raise media.MediaError("The output path is the source file. Choose a different name.")
    if not source.is_file():
        raise media.MediaError(
            f"The clip this work folder was prepared from is no longer at {source}. Put it "
            "back, or run `reel.py prepare` on the clip where it is now."
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd, manifest = build(plan, work_dir, out_path, pop=pop)
    folder = render_dir(work_dir, out_path)
    # Layer files are named without their folder and ffmpeg runs inside it, so a "#", "?"
    # or "%" in the user's own folder names can never be read as part of a pattern or URL.
    media.run(cmd, what="render", cwd=folder / "layers")
    manifest.update({"output": str(out_path), "plan": plan})
    media.write_json(folder / "manifest.json", manifest)
    return manifest
