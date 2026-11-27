"""Generate original, explicitly synthetic media for pipeline validation."""
import math
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from signal_studio.media import ffmpeg, run, spawn


def main():
    from PIL import Image, ImageDraw, ImageFont
    folder = Path("samples").resolve()
    folder.mkdir(exist_ok=True)
    font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 23)
    small = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 13)
    tiny = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 11)
    video = folder / "synthetic-video.mp4"
    process = spawn([ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x360", "-r", "24", "-i", "pipe:0", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-threads", "2", video], stdin=subprocess.PIPE)
    for frame in range(32 * 24):
        t = frame / 24
        active = 4 <= t < 28
        image = Image.new("RGB", (640, 360), "#101c2c")
        draw = ImageDraw.Draw(image)
        for y in range(60, 320):
            draw.line((0, y, 640, y), fill=(18, int(28 + (y-60)*0.10), int(42 + (y-60)*0.13)))
        for i in range(16):
            x = (i * 71 - int(t * 49 if active else 0)) % 740 - 40
            h = 32 + (i * 23) % 76
            draw.rectangle((x, 214-h, x+39, 310), fill="#243a4c", outline="#385268")
        for y in range(218, 337, 20):
            draw.line((0, y, 640, y), fill="#2a4859")
        for x in range(-200, 900, 42):
            draw.line((320+(x-320)*0.45, 216, x, 337), fill="#2a4859")
        draw.ellipse((142, 140, 498, 320), outline="#507f8d", width=3)
        if active:
            # Large motion is intentionally obvious to the generic detector.
            a = t * 1.7
            x, y = 320 + 190 * math.sin(a), 216 + 50 * math.cos(a*1.4)
            x2, y2 = 320 + 175 * math.sin(a+2), 216 + 42 * math.cos(a*1.4+2)
            draw.ellipse((x-38, y-42, x+38, y+25), fill="#b4efd0", outline="#f1ffdd", width=3)
            draw.rectangle((x2-31, y2-40, x2+31, y2+25), fill="#f9a968", outline="#ffe0a1", width=3)
            for j in range(18):
                theta = j * math.tau/18 + t * 2
                radius = 30 + (t * 90 + j*17) % 150
                sx, sy = 320+math.cos(theta)*radius, 220+math.sin(theta)*radius*0.6
                draw.rectangle((sx-3, sy-3, sx+3, sy+3), fill="#ffd785")
            if int(t*3) % 3 == 0:
                draw.line((x, y, x2, y2), fill="#fff4a8", width=8)
            draw.text((24, 282), "MOTION / SCENE / AUDIO", font=small, fill="#9dbecc")
        else:
            draw.text((206, 161), "SYNTHETIC ARENA", font=font, fill="#dbefef")
            draw.text((235, 196), "Static interval / test fixture", font=small, fill="#9dbecc")
        draw.rectangle((0, 0, 640, 58), fill="#111b26")
        draw.text((22, 12), "SIGNAL / ENGINE VALIDATION", font=font, fill="#daf4e5")
        draw.rounded_rectangle((457, 16, 615, 42), radius=5, fill="#3c4938")
        draw.text((467, 21), "SYNTHETIC FOOTAGE", font=tiny, fill="#d9f3c0")
        draw.rectangle((0, 337, 640, 360), fill="#111b26")
        draw.text((20, 341), "Original procedural animation. Not gameplay. No performance or engagement claims.", font=tiny, fill="#a1b1bd")
        process.stdin.write(image.tobytes())
    process.stdin.close()
    if process.wait():
        raise RuntimeError("Synthetic source encode failed")
    # Two distinct audio tracks test track selection and speech alignment.
    args = [ffmpeg(), "-y", "-loglevel", "error", "-i", video,
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=32",
            "-i", str(folder / "english-synthetic.wav"),
            "-filter_complex", "[1:a]volume='if(between(t,4,28),0.25,0.01)':eval=frame[game];[2:a]adelay=5000:all=1,apad,atrim=duration=32[speech]",
            "-map", "0:v", "-map", "[game]", "-map", "[speech]", "-c:v", "copy", "-c:a", "aac",
            "-metadata:s:a:0", "title=Synthetic game tone", "-metadata:s:a:1", "title=Synthetic English speech",
            "-t", "32", folder / "synthetic-arena.mkv"]
    run(args)
    print(folder / "synthetic-arena.mkv")


if __name__ == "__main__":
    main()
