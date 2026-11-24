from PIL import Image, ImageDraw, ImageFont
import os

os.makedirs("static", exist_ok=True)

def make_icon(size, out_path):
    img = Image.new("RGBA", (size, size), (99, 102, 241, 255))  # #6366f1
    draw = ImageDraw.Draw(img)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size, size], radius=int(size*0.22), fill=255)
    img.putalpha(mask)
    try:
        font = ImageFont.truetype("arial.ttf", int(size*0.55))
    except:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), "A", font=font)
    x = (size - (bbox[2]-bbox[0]))/2 - bbox[0]
    y = (size - (bbox[3]-bbox[1]))/2 - bbox[1]
    draw.text((x, y), "A", font=font, fill=(255,255,255,255))
    img.save(out_path, "PNG")
    print(f"✅ {out_path}")

make_icon(192, "static/icon-192.png")
make_icon(512, "static/icon-512.png")
