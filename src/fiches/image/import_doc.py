"""Import : PDF ou photo -> une image en niveaux de gris par page."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image, ImageOps

EXTENSIONS_PHOTO = {".jpg", ".jpeg", ".png"}
DPI_RENDU = 300


@dataclass
class PageImage:
    numero: int            # 1, 2, ...
    image: np.ndarray      # niveaux de gris, uint8
    dpi: float
    source: str            # "image_native", "rendu_300dpi" ou "photo"


def empreinte_sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def _page_pdf(doc: pymupdf.Document, page: pymupdf.Page, numero: int) -> PageImage:
    """Si la page est une seule image qui couvre la page (scan), on extrait
    l'image native : la rééchantillonner à 300 dpi n'ajouterait aucun détail."""
    images = page.get_images(full=True)
    if len(images) == 1:
        xref = images[0][0]
        rects = page.get_image_rects(xref)
        if rects and rects[0].width >= 0.95 * page.rect.width and rects[0].height >= 0.95 * page.rect.height:
            pix = pymupdf.Pixmap(doc, xref)
            if pix.n - pix.alpha != 1:
                pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, : pix.width]
            dpi = pix.width / (page.rect.width / 72.0)
            return PageImage(numero, np.ascontiguousarray(arr), round(dpi, 1), "image_native")
    pix = page.get_pixmap(dpi=DPI_RENDU, colorspace=pymupdf.csGRAY)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, : pix.width]
    return PageImage(numero, np.ascontiguousarray(arr), DPI_RENDU, "rendu_300dpi")


def charger_document(chemin: Path) -> list[PageImage]:
    ext = chemin.suffix.lower()
    if ext == ".pdf":
        with pymupdf.open(chemin) as doc:
            return [_page_pdf(doc, p, i + 1) for i, p in enumerate(doc)]
    if ext in EXTENSIONS_PHOTO:
        im = ImageOps.exif_transpose(Image.open(chemin)).convert("L")
        dpi = (im.info.get("dpi") or (0, 0))[0] or 0
        return [PageImage(1, np.array(im), float(dpi), "photo")]
    raise ValueError(f"Format non pris en charge : {chemin.name} (PDF, JPG ou PNG attendus)")
