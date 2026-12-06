#!/usr/bin/env python3
"""Build link-preview pages and images for every piece in index.html.

Facebook, Instagram, WhatsApp and Pinterest do not run the shop's JavaScript, so a
link like ?piece=ruby-ring always showed the general shop preview. This script
creates, for each piece and language, a small static page with the piece's own
title, description and image:

    p/<lang>/<piece-id>/index.html   ->  https://gwelsnluxus.netlify.app/p/de/<piece-id>/
    share-images/<piece-id>.jpg      ->  1200 x 630 preview image

Visitors who open a share page are sent straight to the shop with the piece open.
Any ?from=... tag on the link is passed along, so you still see where they came from.

Run it again after adding, removing or changing a piece:

    python3 tools/build_share_pages.py

Needs: Python 3 with Pillow, and Node.js (used only to read the product list).
"""
import html
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://gwelsnluxus.netlify.app/"
LANGUAGES = {"de": "de_CH", "en": "en_GB", "fr": "fr_CH", "it": "it_CH"}
HTML_LANG = {"de": "de-CH", "en": "en", "fr": "fr-CH", "it": "it-CH"}
OPENING = {"de": "Schmuckstück wird geöffnet …", "en": "Opening the piece …",
           "fr": "Ouverture du bijou …", "it": "Apertura del gioiello …"}
LINK_TEXT = {"de": "Zum Schmuckstück", "en": "View the piece",
             "fr": "Voir le bijou", "it": "Vedi il gioiello"}
AVAILABILITY = {
    "de": ("Auf Lager", "Vorbestellung"), "en": ("In stock", "Pre-order"),
    "fr": ("En stock", "Précommande"), "it": ("Disponibile", "Preordine"),
}

# Reads the product list and translations straight from index.html, so the shop
# stays the single place where pieces are edited.
NODE_READER = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("const listings = [");
const lineStart = source.indexOf("const productTranslations");
const end = source.indexOf("\n", lineStart);
if (start < 0 || lineStart < 0) throw new Error("Product list not found in index.html");
const code = source.slice(start, end).replace(/^const /gm, "var ");
const context = {location: {search: ""}, URLSearchParams};
vm.runInNewContext(code, context);
process.stdout.write(JSON.stringify({listings: context.listings, products: context.productTranslations}));
"""


def read_listings():
    output = subprocess.run(["node", "-e", NODE_READER, str(ROOT / "index.html")],
                            check=True, capture_output=True, text=True).stdout
    data = json.loads(output)
    return data["listings"], data["products"]


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default(size)


SERIF = "/usr/share/fonts/truetype/crosextra/Caladea-Regular.ttf"
SANS_BOLD = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
SANS = "/usr/share/fonts/opentype/inter/Inter-Medium.otf"


def swiss_price(price):
    return "CHF " + f"{price:,}".replace(",", "’")


def share_image(listing, target):
    """1200x630: blurred photo behind, the cover photo on the left, brand and price on the right."""
    width, height = 1200, 630
    cover = Image.open(ROOT / listing["photos"][0]).convert("RGB")
    background = cover.resize((width, width)).crop((0, (width - height) // 2, width, (width + height) // 2))
    background = background.filter(ImageFilter.GaussianBlur(28))
    shade = Image.new("RGB", (width, height), (20, 17, 15))
    canvas = Image.blend(background, shade, 0.72)
    # Purple glow on the right, matching the site's hero
    glow = Image.new("L", (width, height), 0)
    ImageDraw.Draw(glow).ellipse((760, -260, 1500, 560), fill=150)
    canvas.paste((100, 19, 86), mask=glow.filter(ImageFilter.GaussianBlur(120)))

    photo_size = 560
    photo = cover.resize((photo_size, photo_size), Image.LANCZOS)
    left, top = 40, (height - photo_size) // 2
    canvas.paste(photo, (left, top))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((left - 1, top - 1, left + photo_size, top + photo_size), outline=(198, 165, 107), width=2)

    logo = Image.open(ROOT / "favicon-96.png").convert("RGBA").resize((92, 92), Image.LANCZOS)
    x = 660
    canvas.paste(logo, (x, 120), logo)
    draw.text((x, 240), "Gwels N’ Luxus", font=font(SERIF, 56), fill=(232, 214, 179))
    draw.line((x, 322, x + 90, 322), fill=(196, 0, 168), width=4)
    draw.text((x, 352), swiss_price(listing["price"]), font=font(SANS_BOLD, 64), fill=(255, 255, 255))
    draw.text((x, 448), "Baden · Schweiz · Suisse · Svizzera", font=font(SANS, 26), fill=(232, 214, 179))
    canvas.save(target, "JPEG", quality=84, optimize=True, progressive=True)


def short(text, limit=200):
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0] + " …"


def share_page(listing, products, lang):
    name, spec = products.get(lang, {}).get(listing["id"], [listing["name"], listing["spec"]])
    in_stock = listing.get("inStock") is True
    status = AVAILABILITY[lang][0 if in_stock else 1]
    page_url = f"{SITE}p/{lang}/{listing['id']}/"
    shop_query = ("" if lang == "de" else f"lang={lang}&") + f"piece={listing['id']}"
    shop_url = f"{SITE}?{shop_query}"
    image_url = f"{SITE}share-images/{listing['id']}.jpg"
    title = f"{name} – {swiss_price(listing['price'])}"
    description = f"{status} · {short(spec)}"
    e = lambda value: html.escape(value, quote=True)
    alternates = "\n".join(
        f'<link rel="alternate" hreflang="{HTML_LANG[code]}" href="{SITE}p/{code}/{listing["id"]}/">'
        for code in LANGUAGES)
    locale_alternates = "\n".join(
        f'<meta property="og:locale:alternate" content="{locale}">'
        for code, locale in LANGUAGES.items() if code != lang)
    return f"""<!doctype html>
<html lang="{HTML_LANG[lang]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | Gwels N’ Luxus</title>
<meta name="description" content="{e(description)}">
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{e(shop_url)}">
{alternates}
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<meta property="og:type" content="product">
<meta property="og:site_name" content="Gwels N’ Luxus">
<meta property="og:url" content="{e(page_url)}">
<meta property="og:locale" content="{LANGUAGES[lang]}">
{locale_alternates}
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:image" content="{e(image_url)}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(name)}">
<meta property="product:price:amount" content="{listing['price']}">
<meta property="product:price:currency" content="CHF">
<meta property="product:availability" content="{'in stock' if in_stock else 'preorder'}">
<meta name="twitter:card" content="summary_large_image">
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#14110f;color:#e8d6b3;font:16px/1.5 system-ui,sans-serif;text-align:center}}a{{color:#fff}}</style>
<script>
// Send visitors to the piece in the shop, keeping any ?from=... tag for the WhatsApp message.
(function () {{
  var target = new URL({json.dumps(shop_url)});
  new URLSearchParams(location.search).forEach(function (value, key) {{ target.searchParams.set(key, value); }});
  location.replace(target.href);
}})();
</script>
</head>
<body>
<p>{e(OPENING[lang])}<br><a href="{e(shop_url)}">{e(LINK_TEXT[lang])}: {e(name)}</a></p>
</body>
</html>
"""


def main():
    listings, products = read_listings()
    for folder in ("p", "share-images"):
        shutil.rmtree(ROOT / folder, ignore_errors=True)
    (ROOT / "share-images").mkdir()
    for listing in listings:
        share_image(listing, ROOT / "share-images" / f"{listing['id']}.jpg")
        for lang in LANGUAGES:
            folder = ROOT / "p" / lang / listing["id"]
            folder.mkdir(parents=True)
            (folder / "index.html").write_text(share_page(listing, products, lang), encoding="utf-8")
    print(f"Built {len(listings)} preview images and {len(listings) * len(LANGUAGES)} share pages.")


if __name__ == "__main__":
    main()
