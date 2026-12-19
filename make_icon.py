"""Generuje wielorozdzielczościową ikonę PDF Studio (.ico i .png)."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def generate_icon() -> None:
    assets_dir = Path(__file__).resolve().parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Cień dokumentu
    draw.rounded_rectangle([74, 42, 438, 486], radius=44, fill=(15, 23, 42, 45))

    # Biała kartka z zagiętym rogiem
    page_poly = [
        (68, 30),
        (338, 30),
        (432, 124),
        (432, 474),
        (68, 474),
    ]
    draw.polygon(page_poly, fill=(255, 255, 255, 255))
    draw.line(page_poly + [page_poly[0]], fill=(203, 213, 225, 255), width=8)

    # Zagięty róg
    fold_poly = [(338, 30), (338, 124), (432, 124)]
    draw.polygon(fold_poly, fill=(226, 232, 240, 255))
    draw.line([(338, 30), (338, 124), (432, 124)], fill=(148, 163, 184, 255), width=6)

    # Czerwony baner "PDF"
    draw.rounded_rectangle([42, 168, 388, 308], radius=28, fill=(220, 38, 38, 255))

    # Tekst "PDF"
    font = None
    for fpath in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        if Path(fpath).exists():
            font = ImageFont.truetype(fpath, 108)
            break
    if font is None:
        font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), "PDF", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = 42 + (346 - tw) // 2
    ty = 168 + (140 - th) // 2 - 14
    draw.text((tx, ty), "PDF", fill=(255, 255, 255, 255), font=font)

    # Linie imitujące tekst dokumentu + niebieski akcent podpisu
    draw.rounded_rectangle([106, 344, 340, 360], radius=8, fill=(203, 213, 225, 255))
    draw.rounded_rectangle([106, 380, 275, 396], radius=8, fill=(203, 213, 225, 255))

    # Stylizowany podpis (fala długopisu) na dole strony
    sig_pts = [(110, 440), (145, 412), (175, 444), (215, 416), (255, 438), (305, 422)]
    draw.line(sig_pts, fill=(37, 99, 235, 255), width=12, joint="curve")

    # Zapis PNG i wielorozdzielczościowego ICO
    png_path = assets_dir / "pdf_studio.png"
    ico_path = assets_dir / "pdf_studio.ico"
    img.resize((256, 256), Image.Resampling.LANCZOS).save(png_path, "PNG")
    img.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"Wygenerowano ikony: {ico_path} oraz {png_path}")


if __name__ == "__main__":
    generate_icon()
