"""Prepara anúncios da descoberta Shopee com links oficiais e fotos verificadas."""
import argparse
import hashlib
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from afiliados import ApiError, Shopee, brl, quoted, short_link, tokens, categoria_coerente

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "_data/shopee_gamer_publicados.json"
PHOTOS = ROOT / "_data/shopee_fotos_locais.json"
MAX_NEW = 12
MIN_SALES, MIN_RATING = 50, 4.5  # abaixo disso o anúncio não entra na vitrine
IMAGE_HOSTS = {"cf.shopee.com.br", "down-br.img.susercontent.com", "sg-live-01.slatic.net"}


def image_allowed(url):
    try:
        parts = urlsplit(url or "")
        return parts.scheme == "https" and parts.hostname in IMAGE_HOSTS and not parts.username
    except ValueError:
        return False


def boa_reputacao(node):
    try:
        return int(node.get("sales") or 0) >= MIN_SALES and float(node.get("ratingStar") or 0) >= MIN_RATING
    except (TypeError, ValueError):
        return False


def photo_bytes(url):
    from PIL import Image
    if not image_allowed(url):
        raise ValueError("host de imagem não autorizado")
    with urlopen(Request(url, headers={"User-Agent": "MiraDesconto/1.0"}), timeout=20) as response:
        if not image_allowed(response.geturl()):
            raise ValueError("redirecionamento de imagem não autorizado")
        raw = response.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError("imagem grande demais")
    with Image.open(io.BytesIO(raw)) as image:
        if min(image.size) < 250 or max(image.size) > 6000:
            raise ValueError("dimensões inadequadas")
        image.load()
        out = io.BytesIO()
        image.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
        return out.getvalue()


def prepare(preview, bundle):
    api = Shopee(os.getenv("SHOPEE_APP_ID", ""), os.getenv("SHOPEE_APP_SECRET", ""))
    existing = {str(row["item_id"]) for row in json.loads(DATA.read_text(encoding="utf-8"))}
    snapshot = json.loads(preview.read_text(encoding="utf-8"))
    bundle.mkdir(parents=True, exist_ok=True)
    rows = []
    for candidate in snapshot["discovery"]["keyword_results"]:
        if len(rows) >= MAX_NEW:
            break
        item, shop = str(candidate["item_id"]), str(candidate["shop_id"])
        if item in existing or not item.isdigit() or not shop.isdigit():
            continue
        try:
            node = next((n for n in api.products(itemId=int(item), limit=1)
                         if str(n.get("itemId")) == item and str(n.get("shopId")) == shop), None)
            if not node:
                raise ValueError("anúncio não confirmado")
            title = node.get("productName") or ""
            keyword = candidate["matched_keyword"]
            if not tokens(keyword) or not categoria_coerente(keyword, title):
                raise ValueError("categoria divergente")
            if not boa_reputacao(node):
                raise ValueError("vendas ou avaliação abaixo do mínimo")
            low, high = brl(node.get("priceMin")), brl(node.get("priceMax"))
            if not low or not high or float(low) > float(high) or not title.strip():
                raise ValueError("preço inválido")
            image = node.get("imageUrl")
            photo = photo_bytes(image)
            url = f"https://shopee.com.br/product/{shop}/{item}"
            link = short_link(api.call("generateShortLink", "shortLink", mutation=True,
                                       input=f"{{originUrl: {quoted(url)}}}"))
            digest = hashlib.sha256(photo).hexdigest()[:24]
            filename = digest + ".jpg"
            (bundle / filename).write_bytes(photo)
            rows.append({"item_id": item, "shop_id": shop, "title": title,
                         "merchant": node.get("shopName"), "price_min_brl": low,
                         "price_max_brl": high, "image_url": image, "keyword": keyword,
                         "checked_at": datetime.now(timezone.utc).isoformat(),
                         "affiliate_url": link, "sales": node.get("sales"),
                         "photo_file": filename})
            existing.add(item)
        except (ApiError, ValueError, OSError, TimeoutError) as error:
            print(f"{item}: não preparado ({type(error).__name__})", flush=True)
    (bundle / "manifest.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(rows)} anúncios preparados.", flush=True)


def apply(bundle):
    rows = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    data = json.loads(DATA.read_text(encoding="utf-8"))
    photos = json.loads(PHOTOS.read_text(encoding="utf-8"))
    existing = {str(row["item_id"]) for row in data}
    assets = ROOT / "assets/ofertas"
    assets.mkdir(parents=True, exist_ok=True)
    added = 0
    for raw in rows:
        row = dict(raw)
        filename = row.pop("photo_file")
        if str(row["item_id"]) in existing:
            continue
        if len(filename) != 28 or not filename.endswith(".jpg") or not all(
                c in "0123456789abcdef" for c in filename[:-4]):
            raise ValueError("nome de foto inválido")
        photo = (bundle / filename).read_bytes()
        if hashlib.sha256(photo).hexdigest()[:24] + ".jpg" != filename or not photo.startswith(bytes.fromhex("ffd8")):
            raise ValueError("foto inválida")
        if urlsplit(row["affiliate_url"]).hostname != "s.shopee.com.br" or not image_allowed(row["image_url"]):
            raise ValueError("link inválido")
        (assets / filename).write_bytes(photo)
        photos[str(row["item_id"])] = "/assets/ofertas/" + filename
        data.append(row)
        existing.add(str(row["item_id"]))
        added += 1
    if added:
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        PHOTOS.write_text(json.dumps(photos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{added} anúncios adicionados ao catálogo Shopee.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.apply:
        apply(args.bundle)
    elif args.preview:
        prepare(args.preview, args.bundle)
    else:
        parser.error("--preview é necessário para preparar")
