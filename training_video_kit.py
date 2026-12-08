"""Turn screenshots and a script into a captioned training video."""
import argparse
import asyncio
import json
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, CAPTION_HEIGHT = 1280, 720, 110
STAGE_HEIGHT = HEIGHT - CAPTION_HEIGHT
FPS, RATE = 30, 48000
BACKGROUND, CAPTION_BACKGROUND, ACCENT = "#e8ecef", "#17212b", "#f28c28"
STEP_KEYS = {"image", "say", "highlight", "zoom", "audio"}


class ProjectError(Exception):
    """A problem the user can fix in their project file."""


def is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def load_project(path):
    path = Path(path)
    try:
        project = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise ProjectError(f"Cannot read {path}: {error}") from error
    steps = project.get("steps") if isinstance(project, dict) else None
    if not isinstance(steps, list) or not steps:
        raise ProjectError('The project needs a non-empty "steps" list.')
    for number, step in enumerate(steps, 1):
        check_step(step, f"Step {number}", path.parent)
    return project


def check_step(step, label, folder):
    if not isinstance(step, dict):
        raise ProjectError(f"{label} must be an object.")
    unknown = set(step) - STEP_KEYS
    if unknown:
        raise ProjectError(f"{label} has unknown settings: {', '.join(sorted(unknown))}")
    for key in ("image", "say"):
        if not isinstance(step.get(key), str) or not step[key].strip():
            raise ProjectError(f'{label} needs "{key}" text.')
    for key in ("image", "audio"):
        if key in step:
            if not isinstance(step[key], str) or not (folder / step[key]).is_file():
                raise ProjectError(f"{label}: {key} file not found: {step[key]}")
    zoom = step.get("zoom", 1)
    if not is_number(zoom) or not 1 <= zoom <= 4:
        raise ProjectError(f"{label}: zoom must be a number from 1 to 4.")
    if "highlight" in step:
        box = step["highlight"]
        if (not isinstance(box, list) or len(box) != 4
                or not all(is_number(v) for v in box) or min(box[2:]) <= 0):
            raise ProjectError(f"{label}: highlight must be [x, y, width, height].")
        try:
            with Image.open(folder / step["image"]) as picture:
                width, height = picture.size
        except OSError as error:
            raise ProjectError(f"{label}: cannot open image: {error}") from error
        x, y, w, h = box
        if x < 0 or y < 0 or x + w > width or y + h > height:
            raise ProjectError(f"{label}: highlight is outside the {width}x{height} image.")


def split_captions(text, limit=75):
    """Split narration into short captions without breaking words."""
    captions, line = [], ""
    for word in text.split():
        if line and len(line) + len(word) + 1 > limit:
            captions.append(line)
            line = ""
        line = f"{line} {word}".strip()
        if word[-1] in ".!?" and len(line) > 25:
            captions.append(line)
            line = ""
    return captions + ([line] if line else [])


def time_captions(captions, duration):
    """Share the duration between captions by length: (start, end, text)."""
    total, start, timed = sum(map(len, captions)), 0.0, []
    for text in captions:
        end = start + duration * len(text) / total
        timed.append((start, end, text))
        start = end
    return timed


def srt_time(seconds):
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def load_font(path, size):
    if path:
        try:
            return ImageFont.truetype(path, size)
        except OSError as error:
            raise ProjectError(f"Cannot open font {path}: {error}") from error
    for name in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def prepare_image(path):
    """Pad a screenshot to the stage shape; return it with its offset."""
    try:
        with Image.open(path) as source:
            picture = source.convert("RGB")
    except OSError as error:
        raise ProjectError(f"Cannot open image {path}: {error}") from error
    ratio = WIDTH / STAGE_HEIGHT
    width = max(picture.width, round(picture.height * ratio))
    height = max(picture.height, round(width / ratio))
    offset = ((width - picture.width) // 2, (height - picture.height) // 2)
    stage = Image.new("RGB", (width, height), BACKGROUND)
    stage.paste(picture, offset)
    return stage, offset


def crop_box(size, centre, zoom):
    """The visible area at a zoom level, kept inside the picture."""
    width, height = size[0] / zoom, size[1] / zoom
    left = min(max(centre[0] - width / 2, 0), size[0] - width)
    top = min(max(centre[1] - height / 2, 0), size[1] - height)
    return left, top, left + width, top + height


def draw_frame(stage, box, zoom, caption, font):
    centre = ((box[0] + box[2] / 2, box[1] + box[3] / 2) if box
              else (stage.width / 2, stage.height / 2))
    crop = crop_box(stage.size, centre, zoom)
    frame = Image.new("RGB", (WIDTH, HEIGHT), CAPTION_BACKGROUND)
    view = stage.resize((WIDTH, STAGE_HEIGHT), Image.Resampling.BICUBIC, box=crop)
    if box:
        scale = WIDTH / (crop[2] - crop[0])
        x, y = (box[0] - crop[0]) * scale, (box[1] - crop[1]) * scale
        ImageDraw.Draw(view).rounded_rectangle(
            (x - 6, y - 6, x + box[2] * scale + 6, y + box[3] * scale + 6),
            radius=8, outline=ACCENT, width=5)
    frame.paste(view, (0, 0))
    draw, lines, line = ImageDraw.Draw(frame), [], ""
    for word in caption.split():
        trial = f"{line} {word}".strip()
        if line and draw.textlength(trial, font=font) > WIDTH - 100:
            lines.append(line)
            trial = word
        line = trial
    draw.multiline_text((WIDTH / 2, STAGE_HEIGHT + CAPTION_HEIGHT / 2),
                        "\n".join(lines + [line]), font=font, fill="white",
                        anchor="mm", align="center", spacing=8)
    return frame


def run_ffmpeg(arguments):
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, arguments)]
    result = subprocess.run(command, capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise ProjectError(f"ffmpeg failed: {result.stderr.strip()}")


def speak(text, voice, output):
    try:
        import edge_tts
    except ImportError as error:
        raise ProjectError("--voice needs edge-tts: pip install edge-tts") from error
    try:
        asyncio.run(edge_tts.Communicate(text, voice).save(str(output)))
    except Exception as error:
        raise ProjectError(f"Could not create narration: {error}") from error


def step_audio(step, folder, voice, work, number):
    """Return 16-bit mono sound for one step, or None for a silent step."""
    if "audio" in step:
        source = folder / step["audio"]
    elif voice:
        source = work / f"{number}.mp3"
        speak(step["say"], voice, source)
    else:
        return None
    output = work / f"{number}.wav"
    run_ffmpeg(["-i", source, "-vn", "-ac", 1, "-ar", RATE, "-c:a", "pcm_s16le", output])
    with wave.open(str(output)) as sound:
        return sound.readframes(sound.getnframes())


def render(project_path, output, voice=None, font_path=None):
    project_path, output = Path(project_path), Path(output)
    if output.suffix.lower() != ".mp4":
        raise ProjectError("The output file must end in .mp4")
    steps, folder = load_project(project_path)["steps"], project_path.parent
    font = load_font(font_path, 30)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        plan, subtitles, elapsed = [], [], 0.0
        with wave.open(str(work / "track.wav"), "wb") as track:
            track.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            for number, step in enumerate(steps, 1):
                sound = step_audio(step, folder, voice, work, number)
                # Silent steps are timed for reading at about 150 words a minute.
                spoken = len(sound) / 2 / RATE if sound else max(2.5, len(step["say"].split()) / 2.5)
                frames = math.ceil((spoken + 0.5) * FPS)
                track.writeframes((sound or b"").ljust(frames * RATE // FPS * 2, b"\0"))
                captions = time_captions(split_captions(step["say"]), spoken)
                subtitles += [(elapsed + a, elapsed + b, text) for a, b, text in captions]
                plan.append((step, frames, captions))
                elapsed += frames / FPS
        silent_video = work / "video.mp4"
        with open(work / "log.txt", "w+b") as log:
            encoder = subprocess.Popen(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
                 "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
                 "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", str(silent_video)],
                stdin=subprocess.PIPE, stderr=log)
            try:
                for step, frames, captions in plan:
                    write_step(encoder.stdin, step, frames, captions, folder, font)
                encoder.stdin.close()
            except BrokenPipeError:
                pass
            except BaseException:
                encoder.kill()
                encoder.wait()
                raise
            if encoder.wait():
                log.seek(0)
                raise ProjectError(f"ffmpeg failed: {log.read().decode(errors='replace')}")
        run_ffmpeg(["-i", silent_video, "-i", work / "track.wav", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", output])
    output.with_suffix(".srt").write_text("".join(
        f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n\n"
        for i, (a, b, text) in enumerate(subtitles, 1)), encoding="utf-8")
    return elapsed


def write_step(pipe, step, frames, captions, folder, font):
    stage, offset = prepare_image(folder / step["image"])
    box = step.get("highlight")
    if box:
        box = (box[0] + offset[0], box[1] + offset[1], box[2], box[3])
    previous, data = None, b""
    for index in range(frames):
        progress = min(index / FPS, 1)
        zoom = 1 + (step.get("zoom", 1) - 1) * progress * progress * (3 - 2 * progress)
        caption = next((c[2] for c in captions if index / FPS < c[1]), captions[-1][2])
        if (zoom, caption) != previous:
            data = draw_frame(stage, box, zoom, caption, font).tobytes()
            previous = (zoom, caption)
        pipe.write(data)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="path to the project .json file")
    parser.add_argument("-o", "--output", default="video.mp4")
    parser.add_argument("--voice", help="Edge voice, e.g. en-US-AriaNeural (sends text online)")
    parser.add_argument("--font", help="path to a .ttf font for captions")
    options = parser.parse_args(arguments)
    try:
        seconds = render(options.project, options.output, options.voice, options.font)
    except FileNotFoundError as error:
        sys.exit(f"Error: {error}. Is ffmpeg installed and on your PATH?")
    except ProjectError as error:
        sys.exit(f"Error: {error}")
    print(f"Saved {options.output} ({seconds:.1f} seconds) and its .srt captions")


if __name__ == "__main__":
    main()
