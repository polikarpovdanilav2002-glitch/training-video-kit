# Training Video Kit

Turn screenshots and a short script into a narrated, captioned training video.
You describe each step in a small JSON file. The kit zooms in, draws a highlight
box, adds captions and saves an MP4 plus an SRT subtitle file.

This is an early first version.

## Install

You need Python 3.10 or newer and [FFmpeg](https://ffmpeg.org/download.html) on your PATH.

```
pip install -r requirements.txt
```

## Try the demo

The demo app and its data are made up.

```
python training_video_kit.py examples/demo/project.json -o out/demo.mp4
```

This makes a silent video with captions. To add a computer voice:

```
pip install edge-tts
python training_video_kit.py examples/demo/project.json -o out/demo.mp4 --voice en-US-AriaNeural
```

**Privacy:** `--voice` sends your script text to Microsoft's online speech service.
Don't use it with confidential text. Without it, everything runs on your computer.

## Make your own

```json
{
  "steps": [
    {
      "image": "screen.png",
      "say": "Click Save in the top right corner.",
      "highlight": [1300, 115, 240, 60],
      "zoom": 1.8
    }
  ]
}
```

| Setting | Needed | Meaning |
|---|---|---|
| `image` | yes | Screenshot, relative to the JSON file |
| `say` | yes | Narration and caption text |
| `highlight` | no | `[x, y, width, height]` in screenshot pixels |
| `zoom` | no | 1 (none) to 4, centred on the highlight |
| `audio` | no | Your own recording for this step; replaces the computer voice |

Use `--font path/to/font.ttf` if captions in your language show empty boxes.
Caption timing is estimated from text length, so it may drift slightly from the voice.

Remove personal or confidential information from screenshots before sharing a video.

## Run the tests

```
python tests/test_kit.py
```

## Contributing

Bug reports and pull requests are welcome. Please use made-up data in examples.

## License

[MIT](LICENSE)
