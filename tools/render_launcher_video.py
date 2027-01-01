"""Offline export. Requires ffmpeg with libx264 on the artist's machine only."""
import argparse
from pathlib import Path
import subprocess
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from texturequest_painting import Painting
from texturequest_video import MOVIE, FPS, FRAME_COUNT, SIZE, Video


def render(ffmpeg, target):
    if target.exists():
        raise FileExistsError(target)
    with Image.open(MOVIE.with_suffix(".png")) as image:
        scene = Painting(image.convert("RGB"))
    w, h = SIZE
    # One complete cycle. Do not repeat the end point or add an audio stream.
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-n",
           "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{w}x{h}",
           "-framerate", str(FPS), "-i", "pipe:0", "-an", "-c:v", "libx264",
           "-preset", "slow", "-crf", "13", "-pix_fmt", "yuv420p",
           "-g", str(FRAME_COUNT), "-sc_threshold", "0", "-movflags", "+faststart", str(target)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        with process.stdin:
            for index in range(FRAME_COUNT):
                frame = scene.frame(index / FRAME_COUNT)
                assert frame.size == SIZE and frame.mode == "RGB"
                process.stdin.write(frame.tobytes())
        if process.wait() != 0:
            raise RuntimeError("Video export failed")
    with Video(target) as video:
        first = video.next()
        for _ in range(FRAME_COUNT - 1):
            video.next()
        if not (video.next() == first).all():
            raise ValueError("Decoder failed to wrap to the first frame")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--output", type=Path, default=MOVIE)
    args = parser.parse_args()
    render(args.ffmpeg, args.output)
