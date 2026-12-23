# The Cat Clearly Did Not Knock Over That Mug

A make.fun entry: one square picture of a house cat sitting calmly beside a
knocked-over coffee mug, looking completely innocent.

An orange tabby sits bolt upright on a wooden table, front paws together,
tail curled neatly, a golden halo floating over its head and wide green eyes
glancing up and away from the scene of the crime. To its right a teal mug
lies on its side in a glossy coffee spill, steam still rising. The evidence
is damning — a trail of coffee paw-prints leads from the spill to the cat,
and one front paw is stained brown — but the cat's expression denies
everything.

## How it is made

`main.py` is a deterministic, stdlib-only procedural renderer (Python 3.13,
no network, no assets, no randomness). A tiny supersampled rasteriser draws
the scene from ellipses, polygons, capsules and bezier strokes at 2048x2048,
box-downsamples to 1024x1024, and encodes the PNG with a hand-written
encoder. Every run produces byte-identical output (64,968 bytes).

## Run

```sh
python3 main.py            # writes /output/entry.png
python3 main.py out.png    # writes to a chosen path
```

## License

MIT
