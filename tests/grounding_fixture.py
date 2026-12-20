from dive.grounding import locate
from dive.desktop import Capture
from PIL import Image, ImageDraw, ImageFont
from time import monotonic

im = Image.new("RGB", (960, 540), "#eeeeee")
d = ImageDraw.Draw(im)
f = ImageFont.load_default(size=24)
d.rounded_rectangle((600, 380, 800, 440), radius=8, fill="#285bb4")
d.text((655, 395), "Save", font=f, fill="white")
d.rounded_rectangle((100, 380, 300, 440), radius=8, fill="#c9c9c9")
d.text((140, 395), "Cancel", font=f, fill="black")
shot = Capture(im, (0, 0), im.size)
start = monotonic()
p = locate(shot, "Save button", use_ocr=False)
print("Deixis result", p, "seconds", round(monotonic() - start, 2))
start = monotonic()
print("OCR", locate(shot, "Save"), "seconds", round(monotonic() - start, 2))
