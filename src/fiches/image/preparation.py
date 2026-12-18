"""Préparation : binarisation, redressement d'après les traits horizontaux,
correction de perspective pour les photos."""
from __future__ import annotations

import cv2
import numpy as np


def binariser(gris: np.ndarray) -> np.ndarray:
    """Encre = 255, fond = 0. Seuil adaptatif : tolère un éclairage inégal."""
    return cv2.adaptiveThreshold(gris, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)


def masque_traits(binaire: np.ndarray, longueur: int, horizontal: bool) -> np.ndarray:
    k = (longueur, 1) if horizontal else (1, longueur)
    return cv2.morphologyEx(binaire, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, k))


def angle_inclinaison(gris: np.ndarray) -> float | None:
    """Angle médian (degrés) des longs traits horizontaux. None si introuvable."""
    b = binariser(gris)
    h = masque_traits(b, max(40, gris.shape[1] // 20), horizontal=True)
    lignes = cv2.HoughLinesP(h, 1, np.pi / 3600, 200, minLineLength=gris.shape[1] // 4, maxLineGap=10)
    if lignes is None:
        return None
    angles = [np.degrees(np.arctan2(y2 - y1, x2 - x1)) for x1, y1, x2, y2 in lignes.reshape(-1, 4)]
    angles = [a for a in angles if abs(a) < 10]
    return float(np.median(angles)) if angles else None


def tourner(gris: np.ndarray, angle: float) -> np.ndarray:
    hauteur, largeur = gris.shape
    m = cv2.getRotationMatrix2D((largeur / 2, hauteur / 2), angle, 1.0)
    return cv2.warpAffine(gris, m, (largeur, hauteur), flags=cv2.INTER_CUBIC, borderValue=255)


def _ordonner_coins(pts: np.ndarray) -> np.ndarray:
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], dtype=np.float32)


def corriger_perspective(gris: np.ndarray) -> tuple[np.ndarray, bool]:
    """Photo : cherche le contour du papier (grand quadrilatère clair) et le remet à plat.
    Renvoie (image, corrigée ?). Ne fait rien si aucun contour fiable n'est trouvé."""
    flou = cv2.GaussianBlur(gris, (5, 5), 0)
    _, papier = cv2.threshold(flou, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(papier, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return gris, False
    c = max(contours, key=cv2.contourArea)
    aire = cv2.contourArea(c)
    if aire < 0.3 * gris.size or aire > 0.98 * gris.size:
        return gris, False
    approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
    if len(approx) != 4:
        return gris, False
    coins = _ordonner_coins(approx.reshape(4, 2).astype(np.float32))
    largeur = int(max(np.linalg.norm(coins[0] - coins[1]), np.linalg.norm(coins[3] - coins[2])))
    hauteur = int(max(np.linalg.norm(coins[0] - coins[3]), np.linalg.norm(coins[1] - coins[2])))
    dst = np.array([[0, 0], [largeur - 1, 0], [largeur - 1, hauteur - 1], [0, hauteur - 1]], dtype=np.float32)
    m = cv2.getPerspectiveTransform(coins, dst)
    return cv2.warpPerspective(gris, m, (largeur, hauteur), flags=cv2.INTER_CUBIC, borderValue=255), True


def preparer(gris: np.ndarray, est_photo: bool) -> tuple[np.ndarray, dict]:
    infos: dict = {"perspective_corrigee": False, "angle_redressement": 0.0}
    if est_photo:
        gris, infos["perspective_corrigee"] = corriger_perspective(gris)
    angle = angle_inclinaison(gris)
    if angle is not None and abs(angle) > 0.05:
        gris = tourner(gris, angle)
        infos["angle_redressement"] = round(angle, 3)
    return gris, infos
