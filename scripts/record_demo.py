"""Record the offline sample. From the repository root run python scripts/record_demo.py."""

import argparse
from array import array
from collections.abc import Iterator
from contextlib import contextmanager
from html import escape
import json
from math import cos, sin, tau
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import time
from typing import TypedDict
from urllib.error import URLError
from urllib.request import urlopen
import wave

from openpyxl import load_workbook
from PIL import ImageFont
from playwright.sync_api import Locator, Page, expect, sync_playwright

if __package__:
    from .capture_screenshots import ROW_HEIGHT, SIZE, open_sample, settle, visible_grids
else:
    from capture_screenshots import ROW_HEIGHT, SIZE, open_sample, settle, visible_grids

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "exports/demo_work"
MEDIA = ROOT / "docs/media"
STAGING = ROOT.parent / "_staging"
FPS = 30


class Scene(TypedDict):
    id: str
    action: str
    narration: str
    caption: str
    start: float
    end: float
    narration_seconds: float


def ffmpeg(*args: object, report: bool = False) -> str:
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel",
         "info" if report else "error", *map(str, args)],
        cwd=WORK, check=True, text=True, stderr=subprocess.PIPE if report else None,
    ).stderr or ""


def duration(path: Path) -> float:
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", path,
    ]))


def narrate(voice: str) -> list[Scene]:
    scenes = json.loads((ROOT / "scripts/demo_narration.json").read_text())
    model = Path(voice)
    if not model.is_file():
        model = STAGING / "voices" / model.with_suffix(".onnx")
    piper = STAGING / "tts/bin/piper"
    # Piper writes one timestamped file per line. Load the model only once.
    with TemporaryDirectory(dir=WORK) as tmp:
        subprocess.run([
            piper if piper.exists() else "piper", "-m", model.resolve(),
            "-d", tmp, "--sentence-silence", "0.13", "--noise-w-scale", "0",
        ], input="\n".join(s["narration"] for s in scenes), text=True, check=True)
        clips = sorted(Path(tmp).glob("*.wav"), key=lambda p: int(p.stem))
        seconds = sum(map(duration, clips))
        # Allow for different speaking rates while keeping the pauses natural.
        padding = .8 * len(scenes)
        tempo = 1 if 62 <= seconds + padding <= 88 else seconds / (76 - padding)
        with wave.open(str(WORK / "voice.wav"), "wb") as track:
            track.setparams((1, 2, 48000, 0, "NONE", ""))
            frame = 0
            for scene, clip in zip(scenes, clips, strict=True):
                if len(scene["caption"]) > 65:
                    raise ValueError(f"Caption too long in {scene['id']}")
                path = WORK / f"{scene['id']}.wav"
                ffmpeg("-i", clip, "-af", f"atempo={tempo}" if tempo != 1 else "anull",
                       "-ar", 48000, "-ac", 1, path)
                with wave.open(str(path)) as wav:
                    n = wav.getnframes()
                    frames = round((n / 48000 + .8) * FPS)
                    scene.update(start=frame / FPS, end=(frame + frames) / FPS,
                                 narration_seconds=n / 48000)
                    frame += frames
                    lead = 14400  # 300 ms
                    track.writeframes(bytes(lead * 2))
                    track.writeframes(wav.readframes(n))
                    track.writeframes(bytes((frames * (48000 // FPS) - lead - n) * 2))
    (WORK / "timeline.json").write_text(json.dumps(scenes, indent=2) + "\n")
    return scenes


def music() -> None:
    """One seamless loop. Overlap the last two seconds of each chord with the next."""
    rate = 24000
    chords = [(48, 55, 59, 64), (45, 52, 55, 60), (41, 48, 57, 64), (43, 50, 55, 59)]
    samples = array("h", [0]) * (20 * rate)
    for index, chord in enumerate(chords):
        notes = [tau * 440 * 2 ** ((key - 69) / 12) for key in chord]
        for i in range(7 * rate):
            t = i / rate
            ramp = min(t, 2, 7 - t) / 2
            envelope = (1 - cos(tau / 2 * ramp)) / 2
            sound = sum(sin(f * t) + .09 * sin(2 * f * t) for f in notes)
            samples[(index * 5 * rate + i) % len(samples)] += round(850 * envelope * sound)
    with wave.open(str(WORK / "pad.wav"), "wb") as pad:
        pad.setparams((1, 2, rate, 0, "NONE", ""))
        pad.writeframes(samples.tobytes())


LOUDNESS = "loudnorm=I=-16:TP=-2.5:LRA=9"


def measure(path: Path | str) -> dict[str, str]:
    log = ffmpeg("-i", path, "-vn", "-af", LOUDNESS + ":print_format=json",
                 "-f", "null", "-", report=True)
    return json.loads(log[log.rindex("{"):log.rindex("}") + 1])


def mix_audio(total: float) -> dict[str, str]:
    music()
    graph = (
        "[0:a]highpass=f=75,pan=stereo|c0=c0|c1=c0,asplit[voice][key];"
        f"[1:a]atrim=duration={total},lowpass=f=600,pan=stereo|c0=c0|c1=c0,"
        f"adelay=0|17,afade=in:d=2,afade=out:st={total-3}:d=3[pad];"
        "[pad][key]sidechaincompress=threshold=0.045:ratio=3:attack=40:release=650[bed];"
        "[voice][bed]amix=inputs=2:duration=first:normalize=0"
    )
    ffmpeg("-i", "voice.wav", "-stream_loop", -1, "-i", "pad.wav",
           "-filter_complex", graph, "-ar", 48000, "-c:a", "pcm_f32le", "mix.wav")
    levels = measure("mix.wav")
    params = ":".join(f"measured_{key}={levels['input_' + key.lower()]}"
                      for key in ("I", "TP", "LRA", "thresh"))
    ffmpeg("-i", "mix.wav", "-af",
           f"{LOUDNESS}:{params}:offset={levels['target_offset']}:linear=true",
           "-ar", 48000, "-ac", 2, "-c:a", "aac", "-b:a", "160k", "audio.m4a")
    return measure("audio.m4a")


@contextmanager
def serve() -> Iterator[str]:
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
    except PermissionError:
        raise SystemExit("Recording needs a local TCP port. This environment blocks loopback sockets.") from None
    url = f"http://127.0.0.1:{port}"
    with (WORK / "streamlit.log").open("w") as log:
        process = subprocess.Popen([
            ROOT / ".venv/bin/streamlit", "run", "app/streamlit_app.py",
            "--server.port", str(port), "--server.address", "127.0.0.1",
            "--browser.gatherUsageStats", "false", "--server.headless", "true", "--server.fileWatcherType", "none",
        ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    break
                try:
                    with urlopen(url + "/_stcore/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError(f"Streamlit startup timed out. See {log.name}")
            if process.poll() is not None:
                raise RuntimeError(f"Streamlit failed to start. See {log.name}")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def workbook_card(path: Path) -> str:
    """Preview the downloaded income statement and the actual workbook tabs."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = book["Income statement"].values
        headers = "".join(f"<th>{escape(str(label))}</th>" for label in next(rows))
        table = [f"<strong>{escape(path.name)}</strong><table><tr>{headers}</tr>"]
        for label, *amounts in rows:
            cells = [f"<td>{escape(label)}</td>"]
            for amount in amounts:
                value = f"A${abs(amount):,.0f}"
                cells.append(f"<td>({value})</td>" if amount < 0 else f"<td>{value}</td>")
            table.append("<tr>" + "".join(cells) + "</tr>")
        tabs = "".join(f"<span>{escape(name)}</span>" for name in book.sheetnames)
        return "".join(table) + f"</table><small>{tabs}</small>"
    finally:
        book.close()


def scroll(container: Locator, top: float, ms: int = 1000) -> None:
    container.evaluate("""(el, [top, ms]) => new Promise(resolve => {
        const from = el.scrollTop, start = performance.now();
        const to = Math.min(top, el.scrollHeight - el.clientHeight);
        function tick(now) {
            const t = Math.min(1, Math.max(0, (now-start)/ms));
            el.scrollTop = from + (to-from) * (1-Math.cos(Math.PI*t))/2;
            if (t < 1) requestAnimationFrame(tick);
            else resolve();
        }
        requestAnimationFrame(tick);
    })""", [top, ms])


class Walkthrough:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.main = page.get_by_test_id("stMain")
        self.sidebar = page.get_by_test_id("stSidebarContent")
        self.pointer = (395, 185)
        self.sample = self.sidebar.get_by_role("combobox")
        # Start on the other sample behind the title so the selection is a real change.
        self.sample.click()
        page.get_by_role("option").filter(has_text="Fy24").click()
        expect(self.sample).to_have_value("Sample Financial Statements Fy24")
        settle(page)
        page.evaluate("""() => {
            const pointer = document.querySelector('#demo-pointer');
            document.addEventListener('mousemove', e => {
                pointer.style.transform = 'translate('+e.clientX+'px,'+e.clientY+'px)';
            }, true);
            document.addEventListener('mousedown', e => {
                const dot = document.createElement('div');
                dot.style.cssText = 'position:fixed;width:32px;height:32px;background:#00786e55;'
                    + 'border:2px solid #00786e;border-radius:50%;pointer-events:none;z-index:2147483644';
                dot.style.left = e.clientX-16+'px';
                dot.style.top = e.clientY-16+'px';
                document.body.append(dot);
                dot.animate([{transform:'scale(.5)'},{transform:'scale(1.5)',opacity:0}],
                            430).finished.then(() => dot.remove());
            }, true);
        }""")
        page.mouse.move(*self.pointer)
        page.wait_for_timeout(500)

    def move(self, x: float, y: float, ms: int = 650) -> None:
        x0, y0 = self.pointer
        start = time.monotonic()
        while True:
            t = min(1, (time.monotonic() - start) * 1000 / ms)
            k = (1 - cos(t * tau / 2)) / 2
            self.page.mouse.move(x0 + (x-x0)*k, y0 + (y-y0)*k)
            if t == 1:
                break
            self.page.wait_for_timeout(24)
        self.pointer = (x, y)

    def point(self, target: Locator, ms: int = 600, fraction: float = .5) -> None:
        target.wait_for(state="visible")
        box = target.bounding_box()
        assert box is not None
        self.move(box["x"] + box["width"] * fraction, box["y"] + box["height"]/2, ms)

    def click(self, target: Locator, ms: int = 600) -> None:
        self.point(target, ms)
        self.page.wait_for_timeout(160)
        target.click(delay=100)

    def card(self, name: str, html: str = "") -> None:
        self.page.evaluate("""([name, html]) => {
            const card = document.querySelector('#demo-card');
            card.querySelector('section').innerHTML = html;
            card.className = name;
            card.style.opacity = '1';
        }""", [name, html])

    def title(self) -> None:
        self.page.locator("#demo-sync").evaluate("el => el.remove()")

    def choose_sample(self) -> None:
        self.page.locator("#demo-card").evaluate("el => el.style.opacity = '0'")
        self.page.wait_for_timeout(750)
        self.click(self.sample)
        self.page.wait_for_timeout(550)
        self.click(self.page.get_by_role("option").filter(has_text="Fy25"))
        expect(self.sample).to_have_value("Sample Financial Statements Fy25")
        settle(self.page)
        metrics = self.main.get_by_test_id("stMetricValue")
        expect(metrics).to_have_text(["25", "0", "0"])
        self.point(metrics.first, 900, .15)

    def tab(self, name: str) -> Locator:
        self.click(self.main.get_by_role("tab", name=name, exact=True))
        settle(self.page)
        return visible_grids(self.page).first

    def cell(self, grid: Locator, row: int, fraction: float, ms: int = 850) -> None:
        """Point within the canvas by visible row (zero is the header) and width."""
        box = grid.bounding_box()
        assert box is not None
        self.move(box["x"] + box["width"] * fraction, box["y"] + (row + .5) * ROW_HEIGHT, ms)

    def show_tables(self) -> None:
        grid = self.tab("Raw tables")
        self.cell(grid, 3, .38)
        self.page.wait_for_timeout(650)
        second = self.main.get_by_role("heading", name="Page 2")
        scroll(self.main, second.evaluate("el => el.getBoundingClientRect().top - 235"), 1400)
        self.cell(visible_grids(self.page).nth(1), 2, .56)
        self.page.wait_for_timeout(800)
        scroll(self.main, 0, 1150)

    def show_mapping(self) -> None:
        grid = self.tab("Mapping")
        self.cell(grid, 0, .60)
        self.cell(grid, 0, .92)
        self.page.wait_for_timeout(650)
        # The receivables match is row 12. Leave it on visible row five.
        scroll(grid.locator(".dvn-scroller"), 7 * ROW_HEIGHT, 1200)
        self.cell(grid, 5, .40)
        self.page.wait_for_timeout(1250)
        self.cell(grid, 5, .61)

    def show_checks(self) -> None:
        grid = self.tab("Validation")
        self.cell(grid, 2, .27)
        self.page.wait_for_timeout(650)
        scroll(grid.locator(".dvn-scroller"), 7 * ROW_HEIGHT, 1050)
        self.cell(grid, 5, .31)
        self.cell(grid, 5, .81, 1350)
        self.page.wait_for_timeout(850)
        self.point(self.main.get_by_test_id("stMetricValue").last, 850, .13)

    def compare_years(self) -> None:
        grid = self.tab("Statements")
        self.cell(grid, 1, .17)
        self.cell(grid, 1, .74, 1150)
        self.page.wait_for_timeout(1950)
        self.cell(grid, 1, .42, 1150)

    def show_cash(self) -> None:
        scroll(self.main, self.main.evaluate("el => el.scrollHeight"), 1650)
        grid = visible_grids(self.page).last
        self.cell(grid, 1, .20)
        self.cell(grid, 1, .74, 950)
        self.page.wait_for_timeout(1050)
        self.cell(grid, 1, .42)

    def download_excel(self) -> None:
        scroll(self.main, 0, 1250)
        button = self.main.get_by_role("button", name="Download Excel workbook", exact=True)
        expect(button).to_be_in_viewport()
        self.point(button, 750)
        self.page.wait_for_timeout(350)
        with self.page.expect_download() as download:
            button.click(delay=160)
        path = WORK / "sample_financial_statements_fy25.xlsx"
        download.value.save_as(path)
        self.page.wait_for_timeout(550)
        self.card("workbook", workbook_card(path))
        self.page.wait_for_timeout(3200)

    def credits(self) -> None:
        self.card("credits")


def record(url: str, scenes: list[Scene]) -> tuple[int, list[float]]:
    with sync_playwright() as api:
        browser = api.chromium.launch()
        context = browser.new_context(
            viewport=SIZE, device_scale_factor=1, accept_downloads=True,
            record_video_dir=WORK, record_video_size=SIZE, record_video_fps=FPS,
        )
        # Cover the dashboard as soon as the parser creates the body, before
        # Streamlit paints. Keep the card in place throughout the cold start.
        overlay = (ROOT / "scripts/demo_overlay.html").read_text()
        context.add_init_script(script="""
            if (window === window.top) {
                const observer = new MutationObserver(() => {
                    if (!document.body) return;
                    observer.disconnect();
                    document.body.insertAdjacentHTML('beforeend', %s);
                });
                observer.observe(document, {childList: true, subtree: true});
            }
        """ % json.dumps(overlay))
        page = context.new_page()
        video = page.video
        try:
            open_sample(page, url)
            tour = Walkthrough(page)
            # Record actual boundaries too. A long rerun can borrow time within
            # its own shot without pushing all subsequent actions out of sync.
            start = time.monotonic()
            boundaries = [0.]
            for scene in scenes:
                print(f"Recording {scene['id']}", flush=True)
                getattr(tour, scene["action"])()
                budget = scene["end"] - scene["start"]
                remaining = start + boundaries[-1] + budget - time.monotonic()
                page.wait_for_timeout(max(250, remaining * 1000))
                boundaries.append(time.monotonic() - start)
            # Keep a still tail past Playwright's minimum final frame hold.
            page.wait_for_timeout(1250)
        finally:
            context.close()
            browser.close()
        path = video.path()
    path = path.replace(WORK / "capture.webm")
    return first_title_frame(path), boundaries


def first_title_frame(path: Path) -> int:
    """Find the first clean frame after the grey corner marker disappears."""
    # Decode the actual recording at its native frame rate. Browser startup,
    # static-frame holds and encoder shutdown don't share the action clock.
    pixels = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path), "-vf",
        "crop=32:32:8:8,scale=1:1,format=gray", "-fps_mode", "passthrough",
        "-f", "rawvideo", "-",
    ])
    marked = 0
    for frame, level in enumerate(pixels):
        if marked >= 3 and level > 200:
            return frame
        marked = marked + 1 if 70 <= level <= 90 else 0
    raise RuntimeError("Opening card timing marker missing from capture")


def ass_time(seconds: float) -> str:
    minutes, ticks = divmod(round(seconds * 100), 6000)
    return f"0:{minutes:02}:{ticks//100:02}.{ticks%100:02}"


def captions(scenes: list[Scene]) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1600
PlayResY: 1000
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,42,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    # libass scales DejaVu Sans to its line height (42 units ≈ 36 px em).
    font = ImageFont.truetype("DejaVuSans.ttf", 36)
    with (WORK / "captions.ass").open("w", encoding="utf-8") as file:
        file.write(header)
        for scene in scenes:
            text = scene["caption"]
            if not text:
                continue
            start, end = ass_time(scene["start"] + .12), ass_time(scene["end"] - .1)
            event = f"{start},{end},Default,,0,0,0,,"
            # Two layers keep the capsule translucent and the lettering opaque.
            w = round(font.getlength(text)) + 84
            if w > SIZE["width"] - 40:
                raise ValueError(f"Caption exceeds frame width in {scene['id']}")
            shape = (f"m 34 0 l {w-34} 0 b {w+11} 0 {w+11} 68 {w-34} 68 "
                     "l 34 68 b -11 68 -11 0 34 0")
            file.write(rf"Dialogue: 0,{event}{{\an7\pos({800-w//2},891)\fad(160,160)"
                       rf"\1c&H462D10&\1a&H18&\p1}}{shape}" + "\n")
            file.write(rf"Dialogue: 1,{event}{{\pos(800,925)\fad(160,160)}}{text}" + "\n")


def render(scenes: list[Scene], first_frame: int, boundaries: list[float]) -> Path:
    # Compress only overruns, linearly within each affected scene.
    pts = "PTS-STARTPTS"
    for scene, a, b in zip(scenes, boundaries[:-1], boundaries[1:], strict=True):
        extra = b - a - (scene["end"] - scene["start"])
        if abs(extra) > .001:
            pts += f"-({extra:.6f}/TB)*clip((T-STARTT-{a:.6f})/{b-a:.6f},0,1)"
    total = scenes[-1]["end"]
    filters = (f"trim=start_frame={first_frame},setpts='{pts}',fps={FPS},tpad=stop_mode=clone:stop_duration=1,"
               f"ass=captions.ass,fade=out:st={total-.45}:d=0.45")
    path = WORK / "demo.mp4"
    for crf in (23, 26, 29, 32):
        ffmpeg("-i", "capture.webm", "-i", "audio.m4a",
               "-vf", filters, "-t", total, "-c:v", "libx264", "-crf", crf,
               "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", path)
        if path.stat().st_size < 10_000_000:
            return path
    raise RuntimeError("MP4 exceeds 10 MB")


def preview(movie: Path, scenes: list[Scene]) -> Path:
    # Open on the title, then show the source, the checks and the download.
    timeline = {s["id"]: s for s in scenes}
    inputs = []
    for key, offset in (("intro", 0), ("tables", 1.4), ("validation", 2.1), ("export", 2.0)):
        scene = timeline[key]
        start = min(scene["start"] + offset, scene["end"] - 3)
        inputs.extend(["-ss", start, "-t", 3, "-i", movie])
    path = WORK / "demo-preview.gif"
    for width, colours in [(800, 256), (800, 128), (760, 96)]:
        graph = (
            "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0,fps=10,"
            f"scale={width}:-1:flags=lanczos,split[p][v];"
            f"[p]palettegen=max_colors={colours}:stats_mode=diff[map];"
            "[v][map]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
        )
        ffmpeg(*inputs, "-filter_complex", graph, "-an", "-loop", 0, path)
        if path.stat().st_size < 8_000_000:
            return path
    raise RuntimeError("Preview exceeds 8 MB")


def check_stills(movie: Path, scenes: list[Scene]) -> None:
    """Sample the encoded movie, including frame zero and the downloaded workbook."""
    folder = WORK / "stills"
    folder.mkdir(exist_ok=True)
    times = {s["id"]: s for s in scenes}
    for i, key in enumerate(("intro", "tables", "mapping", "validation", "export", "outro"), 1):
        scene = times[key]
        at = scene["end"] - 1.5
        if key == "intro":
            at = 0
        elif key == "tables":
            at = scene["start"] + .68 * (scene["end"] - scene["start"])
        ffmpeg("-ss", at, "-i", movie, "-frames:v", 1, folder / f"{i:02}-{key}.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", default="en_GB-alba-medium",
                        help="Piper model name in ../_staging/voices or a local .onnx path")
    parser.add_argument("--audio-only", action="store_true",
                        help="Prepare narration, captions and music without opening a browser")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    scenes = narrate(args.voice)
    total = scenes[-1]["end"]
    if not 60 <= total <= 90:
        raise RuntimeError(f"Narration outside the 60–90 second window ({total:.1f}s)")
    captions(scenes)
    for scene in scenes:
        print(f"{scene['start']:5.2f} – {scene['end']:5.2f}s  {scene['id']}  "
              f"{scene['narration']}", flush=True)
    levels = mix_audio(total)
    print(f"AAC mix {levels['input_i']} LUFS, {levels['input_tp']} dBTP", flush=True)
    if abs(float(levels["input_i"]) + 16) > 1 or float(levels["input_tp"]) > -1.5:
        raise RuntimeError("Encoded audio outside the target loudness range")
    if args.audio_only:
        print(WORK / "audio.m4a")
        return
    with serve() as url:
        first_frame, boundaries = record(url, scenes)
    movie = render(scenes, first_frame, boundaries)
    check_stills(movie, scenes)
    gif = preview(movie, scenes)
    MEDIA.mkdir(parents=True, exist_ok=True)
    for path in (movie, gif):
        shutil.copyfile(path, MEDIA / path.name)
        print(f"docs/media/{path.name}  {duration(path):.2f}s  {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
