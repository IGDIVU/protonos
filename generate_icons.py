"""
Icon generator — Amar ERP ke liye 192x192 aur 512x512 icons banata hai.
Run: python generate_icons.py
"""
from PIL import Image, ImageDraw, ImageFont
import os

os.makedirs("static", exist_ok=True)

def make_icon(size, out_path):
    # Purple gradient background
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Gradient: #6366f1 (top-left) -> #8b5cf6 (bottom-right)
    for y in range(size):
        for x in range(size):
            # linear interpolation
            t = (x + y) / (2 * size)
            r = int(99 + (139 - 99) * t)   # 99 -> 139
            g = int(102 + (92 - 102) * t)  # 102 -> 92
            b = int(241 + (246 - 241) * t) # 241 -> 246
            draw.point((x, y), fill=(r, g, b, 255))

    # Rounded corners mask
    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    radius = int(size * 0.22)  # 22% rounded
    mask_draw.rounded_rectangle([0, 0, size, size], radius=radius, fill=255)
    img.putalpha(mask)

    # "A" text center mein
    try:
        font_size = int(size * 0.55)
        font = ImageFont.truetype("arial.ttf", font_size)
    except OSError:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(size * 0.55))
        except OSError:
            font = ImageFont.load_default()

    text = "A"
    # text bbox
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (size - tw) / 2 - bbox[0]
    ty = (size - th) / 2 - bbox[1] - int(size * 0.02)
    draw.text((tx, ty), text, font=font, fill=(255, 255, 255, 255))

    img.save(out_path, "PNG")
    print(f"✅ {out_path} ({size}x{size})")

make_icon(192, "static/icon-192.png")
make_icon(512, "static/icon-512.png")
print("🎉 Icons ready! Ab PWA install ho jayega.")
