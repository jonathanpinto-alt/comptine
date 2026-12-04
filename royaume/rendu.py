"""Composition image par image (1080x1920, 30 i/s) et encodage.

Pour chaque image : décor 3D (mouvement de caméra, profondeur de champ),
personnages 3D (respiration, marche, vol, bouche synchronisée sur la voix,
clignements, expressions), effets (lucioles, brume, lumière magique, éclairs,
ombre géante, rayons, braises…), étalonnage cinéma (teinte, vignette, grain,
bloom), transitions, cartes de titre et de fin, sous-titres dynamiques.
"""
import json
import math
import os
import re
import subprocess
from functools import lru_cache
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import config as C
from .voix import sans_balises

W, H, FPS = C.LARGEUR, C.HAUTEUR, C.FPS
PERSOS_DIR = C.RENDUS / "persos"
PROPS_DIR = C.RENDUS / "props"
DECORS_DIR = C.RENDUS / "decors"

COUL = {"*": (255, 206, 64), "!": (255, 70, 70), "^": (110, 215, 255)}
COUL_PERSO = {"nar": (235, 235, 245), "neo": (255, 168, 80), "luna": (196, 160, 255), "morgan": (255, 196, 90)}
NOM_PERSO = {"neo": "NÉO", "luna": "LUNA", "morgan": "MORGAN"}


# ═══════════════════════════════════════════════════════════  outils
def lisse(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def melange(a, b, k):
    return a + (b - a) * k


@lru_cache(maxsize=None)
def police(taille, gras=True):
    return ImageFont.truetype(str(C.POLICE), taille)


@lru_cache(maxsize=None)
def meta_persos():
    m = {}
    for f in PERSOS_DIR.glob("meta_*.json"):
        m.update(json.loads(f.read_text()))
    return m


_IMG = {}


def image(chemin):
    if chemin not in _IMG:
        _IMG[chemin] = Image.open(chemin).convert("RGBA")
    return _IMG[chemin]


def sprite(perso, expr):
    p = PERSOS_DIR / f"{perso}_{expr}.png"
    if not p.exists():
        base = expr.replace("_parle", "")
        for alt in (f"{perso}_{base}.png", f"{perso}_neutre.png"):
            if (PERSOS_DIR / alt).exists():
                p = PERSOS_DIR / alt
                break
    return image(p)


@lru_cache(maxsize=64)
def decor_flou(nom, rayon):
    im = image(DECORS_DIR / f"decor_{nom}.png").convert("RGB")
    if rayon:
        im = im.filter(ImageFilter.GaussianBlur(rayon))
    return im


@lru_cache(maxsize=None)
def halo(r, couleur, puissance=2.0):
    """Disque lumineux (RGBA) à décroissance douce."""
    n = int(r * 2)
    y, x = np.mgrid[0:n, 0:n]
    d = np.sqrt((x - r) ** 2 + (y - r) ** 2) / r
    a = np.clip(1 - d, 0, 1) ** puissance
    arr = np.zeros((n, n, 4), np.uint8)
    arr[..., :3] = couleur
    arr[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def ajouter(fond, calque, pos, alpha=1.0):
    """Mélange additif (lumières)."""
    if alpha <= 0:
        return
    x, y = int(pos[0]), int(pos[1])
    w, h = calque.size
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    c = calque.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    arr = np.asarray(c, np.float32)
    rgb = arr[..., :3] * (arr[..., 3:4] / 255.0) * alpha
    zone = np.asarray(fond.crop((x0, y0, x1, y1)), np.float32)[..., :3]
    out = np.clip(zone + rgb, 0, 255).astype(np.uint8)
    fond.paste(Image.fromarray(out, "RGB"), (x0, y0))


def coller(fond, calque, pos, alpha=1.0):
    if alpha <= 0:
        return
    if alpha < 1:
        calque = calque.copy()
        a = calque.getchannel("A").point(lambda v: int(v * alpha))
        calque.putalpha(a)
    fond.paste(calque, (int(pos[0]), int(pos[1])), calque)


def bruit_valeur(t, seed):
    return (math.sin(t * 1.7 + seed) + math.sin(t * 2.9 + seed * 1.3) * 0.5) / 1.5


# ═══════════════════════════════════════════════════════════  état d'un plan à l'instant t
class Etat:
    """Ce qui est visible dans un plan à l'instant tp (secondes depuis le début du plan)."""

    def __init__(self, ep, pm, tp, t_abs, parole):
        self.ep, self.pm, self.p, self.tp, self.t = ep, pm, pm.plan, tp, t_abs
        self.parole = parole
        pl = self.p
        k = lisse(tp / max(0.01, pm.duree))
        z0, z1, c0, c1 = pl.cam
        self.zoom = melange(z0, z1, k)
        self.cx = melange(c0[0], c1[0], k)
        self.cy = melange(c0[1], c1[1], k)
        self.dx = self.dy = 0.0
        self.ralenti = 1.0
        if pl.proche:
            # gros plan : la caméra cadre le visage du personnage (au tiers supérieur de l'écran)
            for pe in pl.persos:
                if pe.nom == pl.proche:
                    nom = pe.nom + ("_vol" if pe.pose == "vol" else "")
                    m = meta_persos().get(nom)
                    if m and "tete" in m:
                        x, y, h = position_perso(pm, pe, tp)
                        tx = (1 - m["tete"][0]) if pe.flip else m["tete"][0]
                        self.cx = x + (tx - 0.5) * h
                        self.cy = y - (m["pieds"] - m["tete"][1]) * h + 0.07 / self.zoom
        for nom, ancre, prm in pl.fx:
            if nom == "tremble":
                t0 = pm.t(ancre)
                d = prm.get("d", 0.5)
                if t0 <= tp < t0 + d:
                    a = prm.get("a", 6) * (1 - (tp - t0) / d)
                    self.dx += a * math.sin(tp * 71) * 1.0
                    self.dy += a * math.cos(tp * 53) * 1.0

    def ecran(self, x, y):
        """Coordonnées scène (fractions) -> pixels écran, selon la caméra."""
        return ((x - self.cx) * self.zoom * W + W / 2 + self.dx, (y - self.cy) * self.zoom * H + H / 2 + self.dy)


def expression_courante(pm, perso, tp, parole_active):
    """Expression du personnage à tp : base, répliques, événements « expr »."""
    e = perso.expr
    flip = perso.flip
    evts = []
    for L in pm.lignes:
        if L.qui == perso.nom and L.expr:
            evts.append((L.debut - pm.debut - 0.15, L.expr, None))
    for nom, ancre, prm in pm.plan.fx:
        if nom == "expr" and prm.get("qui") == perso.nom:
            evts.append((pm.t(ancre), prm.get("expr"), prm.get("flip")))
        if nom == "bouge" and prm.get("qui") == perso.nom and "flip" in prm:
            evts.append((pm.t(ancre), None, prm["flip"]))
    for t0, ex, fl in sorted(evts, key=lambda v: v[0]):
        if tp >= t0:
            if ex:
                e = ex
            if fl is not None:
                flip = fl
    return e, flip


# ═══════════════════════════════════════════════════════════  personnages
def bouche_ouverte(parole, qui, t):
    """Amplitude de la voix du personnage (0..1) à l'instant t (lissée)."""
    env = parole.get(qui)
    if env is None:
        return 0.0
    i = int(t * 100)
    if 0 <= i < len(env):
        return env[i]
    return 0.0


def position_perso(pm, perso, tp):
    x, y, h = perso.x, perso.y, perso.h
    if perso.vers:
        v = perso.vers
        t0, t1 = pm.t(v.get("t0", 0)), pm.t(v.get("t1", "F"))
        k = lisse((tp - t0) / max(0.01, t1 - t0))
        x = melange(x, v.get("x", x), k)
        y = melange(y, v.get("y", y), k)
        h = melange(h, v.get("h", h), k)
    for nom, ancre, prm in pm.plan.fx:
        if nom == "bouge" and prm.get("qui") == perso.nom:
            t0, t1 = pm.t(ancre), pm.t(prm.get("t1", "F"))
            k = lisse((tp - t0) / max(0.01, t1 - t0))
            if "x" in prm:
                x = melange(x, x + prm["x"], k)
            if "y" in prm:
                y = melange(y, prm["y"], k)
    return x, y, h


def anim_courante(pm, perso, tp):
    a = perso.anim
    for nom, ancre, prm in pm.plan.fx:
        if nom == "bouge" and prm.get("qui") == perso.nom and "anim" in prm and tp >= pm.t(prm.get("t1", "F")):
            a = prm["anim"]
        elif nom == "bouge" and prm.get("qui") == perso.nom and pm.t(ancre) <= tp < pm.t(prm.get("t1", "F")):
            a = "marche"
    if perso.vers and pm.t(perso.vers.get("t0", 0)) <= tp < pm.t(perso.vers.get("t1", "F")) and a == "idle":
        a = "marche"
    return a


def silhouette(im):
    arr = np.asarray(im).copy()
    arr[..., :3] = (arr[..., :3] * 0.04).astype(np.uint8) + np.array([4, 4, 10], np.uint8)
    return Image.fromarray(arr, "RGBA")


@lru_cache(maxsize=256)
def sprite_redim(perso, expr, taille, flip, sil, teinte):
    im = sprite(perso, expr)
    im = im.resize((taille, taille), Image.LANCZOS)
    if flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    if sil:
        im = silhouette(im)
    elif teinte:
        arr = np.asarray(im).astype(np.float32)
        arr[..., :3] *= np.array(teinte, np.float32)
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    return im


def teinte_persos(decor, plan):
    base = {"foret_nuit": (0.82, 0.9, 1.08), "grand_arbre": (0.84, 0.92, 1.08), "foret_interdite": (0.85, 0.8, 1.05),
            "ruines": (0.85, 0.9, 1.05), "falaise": (0.82, 0.88, 1.08), "foret_detruite": (1.08, 0.78, 0.66),
            "royaume": (1.06, 0.98, 0.94)}.get(decor, (1, 1, 1))
    return tuple(round(v, 2) for v in base)


def dessiner_perso(img, et, perso, infos):
    pm, tp = et.pm, et.tp
    # apparition / disparition
    alpha = perso.alpha
    t_ent = pm.t(perso.t_entree) if perso.entree else 0
    if perso.entree and tp < t_ent:
        return
    k_ent = lisse((tp - t_ent) / 0.7) if perso.entree else 1.0
    if perso.sortie is not None:
        alpha *= 1 - lisse((tp - pm.t(perso.sortie)) / 0.6)
    for nom, ancre, prm in pm.plan.fx:
        if nom == "dissolution" and prm.get("qui") == perso.nom:
            t0 = pm.t(ancre)
            alpha *= 1 - lisse((tp - t0) / prm.get("d", 2.0))
    if alpha <= 0.01:
        return
    x, y, h = position_perso(pm, perso, tp)
    if perso.entree == "haut":
        y -= (1 - k_ent) * 0.5
    elif perso.entree == "gauche":
        x -= (1 - k_ent) * 0.6
    elif perso.entree == "droite":
        x += (1 - k_ent) * 0.6
    elif perso.entree == "fondu":
        alpha *= k_ent
    anim = anim_courante(pm, perso, tp)
    t = et.t * et.ralenti
    seed = hash(perso.nom) % 10
    # mouvements secondaires
    sx = sy = 1.0
    rot = 0.0
    dy = 0.0
    if anim in ("idle", "assis"):
        r = math.sin(t * 2 * math.pi / 3.2 + seed)
        sy = 1 + 0.012 * r
        sx = 1 - 0.006 * r
    elif anim == "marche":
        ph = t * 2 * math.pi * 1.8
        dy = -abs(math.sin(ph)) * 0.012
        rot = math.sin(ph) * 2.5
        sy = 1 + 0.02 * abs(math.cos(ph))
    elif anim == "vol":
        dy = math.sin(t * 2 * math.pi / 1.6 + seed) * 0.012
        rot = math.sin(t * 2 * math.pi / 3.1) * 2
    elif anim == "tremble":
        dy = math.sin(t * 60) * 0.002
        rot = math.sin(t * 47) * 1.2
    # sprite
    nom_sprite = perso.nom + ("_vol" if perso.pose == "vol" else "")
    expr, flip = expression_courante(pm, perso, tp, None)
    m = meta_persos().get(nom_sprite, {"pieds": 0.95})
    parle = False
    if not perso.silhouette:
        amp = bouche_ouverte(et.parole, perso.nom, et.t)
        parle = amp > 0.18
        # clignement (toutes les ~3,5 s, 0,13 s)
        cyc = (et.t + seed * 0.7) % 3.7
        if cyc < 0.13 and expr not in ("cligne", "dort") and not parle:
            expr_aff = "cligne"
        else:
            expr_aff = expr + ("_parle" if parle and expr not in ("cligne", "dort") else "")
            if expr in ("dort",) and parle:
                expr_aff = "triste_parle"
    else:
        expr_aff = "neutre"
    if perso.pose == "vol" and expr_aff.replace("_parle", "") not in ("neutre", "colere", "cligne"):
        expr_aff = ("colere" if "colere" in expr_aff else "neutre") + ("_parle" if parle else "")
    taille_ecran = h * et.zoom * H
    taille = max(8, int(taille_ecran * sy))
    larg = max(8, int(taille_ecran * sx))
    teinte = None if C.RENDUS is None else teinte_persos(pm.plan.decor, pm.plan)
    im = sprite_redim(nom_sprite, expr_aff, int(round(taille_ecran / 4)) * 4, flip, perso.silhouette, teinte)
    if (larg, taille) != im.size:
        im = im.resize((larg, taille), Image.BILINEAR)
    # ailes de Luna (derrière le corps), battement par écrasement horizontal
    px, py = et.ecran(x, y + dy)
    ox = px - larg / 2
    oy = py - m["pieds"] * taille
    if perso.nom == "luna" and not perso.silhouette:
        deploie = 1.0
        for nom, ancre, prm in pm.plan.fx:
            if nom == "ailes_deploie":
                deploie = lisse((tp - pm.t(ancre)) / 1.2)
        battement = 0.55 + 0.45 * abs(math.sin(t * 2 * math.pi * (1.4 if anim == "vol" else 0.35)))
        aile = sprite_redim("luna_ailes", "neutre", int(round(taille_ecran / 4)) * 4, flip, False, None)
        aw = max(4, int(aile.width * (0.25 + 0.75 * deploie) * battement))
        ah = max(4, int(aile.height * (0.6 + 0.4 * deploie)))
        aile = aile.resize((aw, ah), Image.BILINEAR)
        att = meta_persos().get("luna_ailes", {}).get("attache", [0.5, 0.55])
        ax = ox + (1 - att[0] if flip else att[0]) * larg
        ay = oy + att[1] * taille
        a_pos = (ax - aw / 2, ay - att[1] * ah)
        glow = aile.filter(ImageFilter.GaussianBlur(max(2, aw // 25)))
        ajouter(img, glow, a_pos, 0.8 * alpha * deploie)
        coller(img, aile, a_pos, 0.62 * alpha)
    if rot:
        im = im.rotate(-rot if not flip else rot, resample=Image.BICUBIC, center=(larg / 2, taille * m["pieds"]))
    coller(img, im, (ox, oy), alpha)
    # infos pour les effets (yeux, bouche, cou, tête) en pixels écran
    def pt(p):
        u = (1 - p[0]) if flip else p[0]
        return (ox + u * larg, oy + p[1] * taille)
    inf = {"centre": (px, py - taille * 0.4), "taille": taille, "alpha": alpha, "flip": flip}
    for cle in ("yeux", "tete", "bouche", "cou"):
        if cle in m:
            inf[cle] = [pt(p) for p in m[cle]] if cle == "yeux" else pt(m[cle])
    infos[perso.nom] = inf
    if perso.silhouette:
        infos[perso.nom]["silhouette"] = True


# ═══════════════════════════════════════════════════════════  effets
def particules(seed, n, t, img, zone=(0, 0, 1, 1), couleur=(255, 230, 140), taille=(4, 10), vitesse=0.02, montee=0.0,
               alpha=1.0, scintille=True):
    rng = np.random.default_rng(seed)
    xs = rng.uniform(zone[0], zone[2], n)
    ys = rng.uniform(zone[1], zone[3], n)
    ph = rng.uniform(0, 6.28, n)
    sz = rng.uniform(*taille, n)
    for i in range(n):
        x = (xs[i] + math.sin(t * 0.5 + ph[i]) * vitesse) % 1.0
        y = ys[i] + math.cos(t * 0.37 + ph[i] * 1.3) * vitesse - montee * t
        y = zone[1] + (y - zone[1]) % (zone[3] - zone[1])
        a = (0.5 + 0.5 * math.sin(t * 3 + ph[i] * 3)) if scintille else 1.0
        r = sz[i]
        ajouter(img, halo(int(r * 3), couleur, 1.8), (x * W - r * 3, y * H - r * 3), a * alpha)
        ajouter(img, halo(int(r), (255, 255, 255), 1.0), (x * W - r, y * H - r), a * alpha * 0.8)


def eclairer(img, et, x, y, r, couleur, force):
    sx, sy = et.ecran(x, y)
    rr = int(r * W * et.zoom)
    if rr < 4:
        return
    ajouter(img, halo(min(rr, 1400), couleur, 1.6), (sx - min(rr, 1400), sy - min(rr, 1400)), force)


def brume(img, t, couleur=(150, 170, 230), force=0.35, y0=0.55):
    """Nappes de brume qui dérivent lentement (bruit de valeur pré-calculé)."""
    nappe = nappe_brume()
    dx = int((t * 18) % W)
    arr = np.roll(nappe, dx, axis=1)
    arr2 = np.roll(nappe[::-1], -int((t * 11) % W), axis=1)
    a = (arr * 0.6 + arr2 * 0.4)
    prof = np.clip((np.arange(H)[:, None] / H - y0) / (1 - y0), 0, 1) ** 0.8
    a = a * prof * force
    base = np.asarray(img, np.float32)
    c = np.array(couleur, np.float32)
    out = base * (1 - a[..., None]) + c * a[..., None]
    img.paste(Image.fromarray(out.astype(np.uint8), "RGB"))


@lru_cache(maxsize=1)
def nappe_brume():
    rng = np.random.default_rng(5)
    acc = np.zeros((H, W), np.float32)
    for o, amp in ((8, 1.0), (16, 0.5), (32, 0.25)):
        g = rng.random((o * 2, o)).astype(np.float32)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
        acc += np.asarray(im, np.float32) / 255 * amp
    acc /= 1.75
    return np.clip((acc - 0.35) * 2.0, 0, 1)


@lru_cache(maxsize=1)
def texture_ombre():
    rng = np.random.default_rng(9)
    acc = np.zeros((H // 2, W // 2), np.float32)
    for o, amp in ((4, 1.0), (9, 0.6), (20, 0.35), (45, 0.2)):
        g = rng.random((o * 2, o)).astype(np.float32)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((W // 2, H // 2), Image.BICUBIC)
        acc += np.asarray(im, np.float32) / 255 * amp
    return acc / 2.15


def ombre_geante(img, t, hauteur, opac=1.0, rouge=True):
    """Masse de fumée noire qui s'élève du bas/du fond, avec deux yeux rouges."""
    tex = texture_ombre()
    dy = int(t * 40) % tex.shape[0]
    n = np.roll(tex, -dy, axis=0)
    n2 = np.roll(tex[:, ::-1], int(t * 25) % tex.shape[1], axis=1)
    m = n * 0.6 + n2 * 0.4
    yy = np.linspace(0, 1, H // 2)[:, None]
    xx = np.linspace(-1, 1, W // 2)[None, :]
    bord = 1 - hauteur + 0.18 * np.cos(xx * 2.2) * hauteur + (m - 0.5) * 0.35
    a = np.clip((yy - bord) * 6, 0, 1) * opac
    a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32) / 255
    base = np.asarray(img, np.float32)
    col = np.array([10, 4, 14], np.float32)
    out = base * (1 - a[..., None]) + col * a[..., None]
    img.paste(Image.fromarray(out.astype(np.uint8), "RGB"))
    if rouge and hauteur > 0.35:
        yo = (1 - hauteur + 0.12) * H
        for s in (-1, 1):
            ajouter(img, halo(70, (255, 40, 30), 1.3), (W / 2 + s * 120 - 70, yo - 70), opac)
            ajouter(img, halo(22, (255, 220, 200), 1.0), (W / 2 + s * 120 - 22, yo - 22), opac)


def oeil_rouge(img, k, t):
    """Immense œil rouge qui s'ouvre dans le ciel."""
    cx, cy = W / 2, H * 0.22
    rx, ry = 380, 210 * k
    if ry < 2:
        return
    calq = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    # amande
    pts = []
    for i in range(80):
        a = i / 79 * math.pi
        pts.append((cx - rx * math.cos(a), cy - ry * math.sin(a) ** 0.8))
    for i in range(80):
        a = i / 79 * math.pi
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a) ** 0.8))
    d.polygon(pts, fill=(255, 70, 30, 255))
    masque = Image.new("L", (W, H), 0)
    ImageDraw.Draw(masque).polygon(pts, fill=255)
    iris = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    di = ImageDraw.Draw(iris)
    ri = 170
    for r in range(ri, 0, -4):
        c = int(255 * (0.6 + 0.4 * r / ri))
        di.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(c, int(30 * r / ri), 10, 255))
    pw = 26 + 6 * math.sin(t * 2)
    di.ellipse((cx - pw, cy - 150, cx + pw, cy + 150), fill=(10, 0, 0, 255))
    calq.alpha_composite(iris)
    calq.putalpha(ImageChops.multiply(calq.getchannel("A"), masque))
    glow = calq.filter(ImageFilter.GaussianBlur(40))
    ajouter(img, glow, (0, 0), 1.6)
    img.paste(calq, (0, 0), calq)
    ajouter(img, halo(18, (255, 255, 255), 1.0), (cx - 60 - 18, cy - 50 - 18), 0.9 * k)


def rayon(img, a, b, couleur, largeur, k):
    calq = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    d.line([a, b], fill=couleur + (255,), width=int(largeur))
    d.line([a, b], fill=(255, 255, 255, 255), width=max(2, int(largeur * 0.35)))
    glow = calq.filter(ImageFilter.GaussianBlur(largeur * 1.2))
    ajouter(img, glow, (0, 0), 1.8 * k)
    ajouter(img, calq, (0, 0), k)
    ajouter(img, halo(int(largeur * 3), couleur, 1.5), (b[0] - largeur * 3, b[1] - largeur * 3), k * 1.2)


def appliquer_fx_fond(img, et):
    """Effets dessinés derrière les personnages."""
    pm, tp, t = et.pm, et.tp, et.t
    for nom, ancre, prm in pm.plan.fx:
        t0 = pm.t(ancre)
        if tp < t0:
            continue
        u = tp - t0
        if nom == "lumiere_bleue":
            pul = 0.75 + 0.25 * math.sin(t * 2 * math.pi / 1.0) ** 2
            eclairer(img, et, prm["x"], prm["y"], prm.get("r", 0.15) * 1.1, (50, 120, 255), 0.32 * pul)
            eclairer(img, et, prm["x"], prm["y"], prm.get("r", 0.15) * 0.35, (150, 220, 255), 0.45 * pul)
        elif nom == "etoile_filante" and u < 1.2:
            k = u / 1.2
            x0, y0 = 0.15 + 0.6 * k, 0.08 + 0.12 * k
            for j in range(12):
                kk = max(0, k - j * 0.012)
                ajouter(img, halo(10 - j * 0.6 if j < 12 else 2, (220, 235, 255), 1.5),
                        (W * (0.15 + 0.6 * kk) - 8, H * (0.08 + 0.12 * kk) - 8), (1 - j / 12) * math.sin(math.pi * k))
        elif nom == "ombre_envahit":
            ombre_geante(img, t, lisse(u / prm.get("d", 4)) * 1.1, 0.95, rouge=False)
        elif nom == "ombre_geante":
            if prm.get("fixe"):
                hgt = 0.62 + 0.04 * math.sin(t * 1.3)
            else:
                hgt = lisse(u / prm.get("d", 5)) * 0.75
            recul = 0
            for n2, a2, p2 in pm.plan.fx:
                if n2 == "rayon" and tp >= pm.t(a2) + 0.3:
                    recul = max(recul, lisse((tp - pm.t(a2) - 0.3) / 1.5) * 0.25)
            ombre_geante(img, t, hgt - recul, 0.97)
        elif nom == "ombre_haut":
            a = 1.0
            for n2, a2, p2 in pm.plan.fx:
                if n2 == "ombre_recule":
                    a *= 1 - lisse((tp - pm.t(a2)) / p2.get("d", 3.0))
            if a > 0.01:
                ombre_haut(img, t, a)
        elif nom == "yeux_arbres" and u > 0:
            k = lisse(u / 0.6)
            cl = 1 if (t % 2.6) > 0.12 else 0
            for s in (-1, 1):
                sx, sy = et.ecran(prm["x"] + s * 0.03, prm["y"])
                ajouter(img, halo(36, (255, 160, 30), 1.4), (sx - 36, sy - 36), k * cl)
                ajouter(img, halo(10, (255, 240, 200), 1.0), (sx - 10, sy - 10), k * cl)
        elif nom == "medaillon_sol":
            m = image(PROPS_DIR / "medaillon.png")
            sx, sy = et.ecran(prm["x"], prm["y"])
            s = int(0.09 * W * et.zoom)
            md = m.resize((s, s), Image.LANCZOS)
            md = md.resize((s, int(s * 0.55)), Image.LANCZOS)
            ajouter(img, halo(int(s * 0.9), (255, 200, 90), 1.6), (sx - s * 0.9, sy - s * 0.3 - s * 0.9),
                    0.45 + 0.15 * math.sin(t * 3))
            coller(img, md, (sx - s / 2, sy - s * 0.4))
        elif nom == "flashback":
            pass
        elif nom == "rayons_soleil":
            rayons_lumiere(img, t, (W * 0.5, H * 0.18), (255, 220, 160), 0.10)


def ombre_haut(img, t, opac=1.0):
    tex = texture_ombre()
    n = np.roll(tex, int(t * 30) % tex.shape[1], axis=1)
    yy = np.linspace(0, 1, H // 2)[:, None]
    bord = 0.30 + (n - 0.5) * 0.25 + 0.03 * np.sin(t)
    a = np.clip((bord - yy) * 5, 0, 1) * 0.92 * opac
    a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32) / 255
    base = np.asarray(img, np.float32)
    out = base * (1 - a[..., None]) + np.array([12, 4, 14], np.float32) * a[..., None]
    img.paste(Image.fromarray(out.astype(np.uint8), "RGB"))
    for s in (-1, 1):
        ajouter(img, halo(50, (255, 40, 30), 1.4), (W / 2 + s * 110 - 50, H * 0.14 - 50),
                (0.8 + 0.2 * math.sin(t * 3)) * opac)


def rayons_lumiere(img, t, centre, couleur, force):
    calq = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    for i in range(14):
        a = i / 14 * 2 * math.pi + t * 0.15
        L = 2200
        e = 0.06 + 0.03 * math.sin(t + i)
        p1 = (centre[0] + math.cos(a - e) * L, centre[1] + math.sin(a - e) * L)
        p2 = (centre[0] + math.cos(a + e) * L, centre[1] + math.sin(a + e) * L)
        d.polygon([centre, p1, p2], fill=couleur + (int(120 + 60 * math.sin(t * 2 + i)),))
    calq = calq.filter(ImageFilter.GaussianBlur(30))
    ajouter(img, calq, (0, 0), force)


def appliquer_fx_avant(img, et, infos):
    """Effets dessinés devant les personnages."""
    pm, tp, t = et.pm, et.tp, et.t
    for nom, ancre, prm in pm.plan.fx:
        t0 = pm.t(ancre)
        if tp < t0 and nom not in ("cage", "assombrir"):
            continue
        u = tp - t0
        if nom == "lucioles":
            n = prm.get("n", 30)
            particules(11 + n, n, t, img, zone=(0, 0.25, 1, 0.98), couleur=prm.get("couleur", (255, 230, 120)),
                       taille=(3 * et.zoom ** 0.5, 7 * et.zoom ** 0.5), vitesse=0.03, alpha=0.85)
        elif nom == "brume":
            col = (120, 100, 190) if pm.plan.decor == "foret_interdite" else (140, 165, 230)
            brume(img, t, col, 0.32, 0.45)
        elif nom == "cage":
            brise = pm.t(prm["brise"]) if "brise" in prm else None
            if brise is not None and tp >= brise:
                continue
            c = image(PROPS_DIR / "cage.png")
            hh = prm["h"] * et.zoom * H
            ww = hh * c.width / c.height
            cc = c.resize((int(ww), int(hh)), Image.LANCZOS)
            sx, sy = et.ecran(prm["x"], prm["y"])
            fiss = 0.0
            if brise is not None and tp > brise - 0.8:
                fiss = (tp - (brise - 0.8)) / 0.8
                sx += math.sin(t * 90) * 6 * fiss
            ajouter(img, cc.filter(ImageFilter.GaussianBlur(8)), (sx - ww / 2, sy - hh), 0.5 + 0.8 * fiss)
            coller(img, cc, (sx - ww / 2, sy - hh))
        elif nom == "eclats" and u < 1.6:
            sx, sy = et.ecran(prm["x"], prm["y"])
            rng = np.random.default_rng(3)
            for i in range(60):
                a = rng.uniform(0, 2 * math.pi)
                v = rng.uniform(300, 1100)
                x = sx + math.cos(a) * v * u
                y = sy + math.sin(a) * v * u + 600 * u * u
                r = rng.uniform(4, 12)
                ajouter(img, halo(int(r * 2.5), (120, 210, 255), 1.5), (x - r * 2.5, y - r * 2.5), 1 - u / 1.6)
        elif nom == "flash" and u < 0.6:
            k = (1 - u / 0.6) ** 2
            blanc = Image.new("RGB", (W, H), (255, 255, 255))
            img.paste(Image.blend(img, blanc, k))
        elif nom == "yeux_neo" and u < prm.get("d", 1.5) and "neo" in infos and "yeux" in infos["neo"]:
            k = math.sin(math.pi * min(1, u / prm.get("d", 1.5)))
            r = int(infos["neo"]["taille"] * 0.07)
            for p in infos["neo"]["yeux"]:
                ajouter(img, halo(r * 2, (60, 160, 255), 1.6), (p[0] - r * 2, p[1] - r * 2), k * 0.6)
                ajouter(img, halo(max(2, r // 2), (220, 245, 255), 1.0), (p[0] - r // 2, p[1] - r // 2), k * 0.6)
        elif nom == "yeux_silhouette":
            for qui, inf in infos.items():
                if inf.get("silhouette") and "yeux" in inf:
                    k = lisse(u / 0.5) * inf["alpha"]
                    r = max(6, int(inf["taille"] * 0.035))
                    for p in inf["yeux"]:
                        ajouter(img, halo(r * 4, (255, 150, 20), 1.5), (p[0] - r * 4, p[1] - r * 4), k)
                        ajouter(img, halo(r, (255, 240, 200), 1.0), (p[0] - r, p[1] - r), k)
        elif nom == "eclair" and u < 0.5:
            k = 1.0 if (u < 0.06 or 0.12 < u < 0.18) else max(0, 0.4 - u)
            blanc = Image.new("RGB", (W, H), (200, 215, 255))
            img.paste(Image.blend(img, blanc, min(0.85, k)))
        elif nom == "paillettes":
            n = prm.get("n", 40)
            particules(77, n, t, img, zone=(prm["x"] - 0.3, prm["y"] - 0.3, prm["x"] + 0.3, prm["y"] + 0.3),
                       couleur=(255, 220, 255), taille=(2, 6), vitesse=0.05, montee=0.01, alpha=min(1, u / 0.5))
        elif nom == "plumes" and u < 4:
            rng = np.random.default_rng(31)
            for i in range(prm.get("n", 15)):
                x0 = rng.uniform(0.2, 0.8)
                x = x0 + math.sin(u * 2 + i) * 0.05
                y = 0.25 + rng.uniform(-0.2, 0.2) + u * 0.12
                r = rng.uniform(10, 22)
                dessiner_plume(img, x * W, y * H, r, u * 3 + i, (25, 25, 40), 1 - u / 4)
        elif nom == "aura" and prm.get("qui") in infos:
            inf = infos[prm["qui"]]
            c = inf["centre"]
            r = int(inf["taille"] * 0.55)
            pul = 0.8 + 0.2 * math.sin(t * 8)
            ajouter(img, halo(r, (40, 140, 255), 1.6), (c[0] - r, c[1] - r), 0.28 * pul)
            particules(91, 40, t, img, zone=(c[0] / W - 0.18, c[1] / H - 0.2, c[0] / W + 0.18, c[1] / H + 0.15),
                       couleur=(100, 190, 255), taille=(3, 8), vitesse=0.02, montee=0.25)
            if "yeux" in inf:
                rr = int(inf["taille"] * 0.05)
                for p in inf["yeux"]:
                    ajouter(img, halo(rr * 2, (80, 180, 255), 1.6), (p[0] - rr * 2, p[1] - rr * 2), 0.45)
        elif nom == "rayons":
            rayons_lumiere(img, t, (W / 2, H * 0.55), (120, 190, 255), 0.35 * min(1, u / 0.8))
        elif nom == "rayon" and prm.get("de") in infos and u < prm.get("d", 2):
            inf = infos[prm["de"]]
            a = inf.get("tete", inf["centre"])
            b = (W * 0.5, H * 0.28)
            k = math.sin(math.pi * min(1, u / prm.get("d", 2))) ** 0.5
            rayon(img, a, b, prm.get("couleur", (90, 180, 255)), 22, k)
        elif nom == "vague_noire" and u < prm.get("d", 1.2) + 0.4:
            k = lisse(u / prm.get("d", 1.2))
            cx = W * (1.1 - 0.75 * k)
            calq = halo(700, (8, 2, 12), 0.8)
            coller(img, calq, (cx - 700, H * 0.55 - 700), min(1, k * 1.4))
        elif nom == "lumiere_or" and u < prm.get("d", 3):
            k = math.sin(math.pi * u / prm.get("d", 3))
            ajouter(img, halo(900, (255, 200, 90), 1.2), (W / 2 - 900, H * 0.5 - 900), k * 1.1)
            particules(55, 60, t, img, zone=(0.1, 0.2, 0.9, 0.9), couleur=(255, 210, 110), taille=(4, 10),
                       vitesse=0.03, montee=0.15, alpha=k)
        elif nom == "dissolution" and prm.get("qui") in infos:
            inf = infos[prm["qui"]]
            k = min(1, u / prm.get("d", 2.4))
            c = inf["centre"]
            rng = np.random.default_rng(8)
            for i in range(70):
                x0 = c[0] + rng.uniform(-0.6, 0.6) * inf["taille"] * 0.5
                y0 = c[1] + rng.uniform(-0.5, 0.6) * inf["taille"] * 0.5
                st = rng.uniform(0, 0.7)
                kk = max(0, k - st) / (1 - st)
                if kk <= 0:
                    continue
                x = x0 + math.sin(u * 2 + i) * 30 * kk
                y = y0 - kk * 900
                r = rng.uniform(5, 12)
                ajouter(img, halo(int(r * 3), (255, 205, 110), 1.6), (x - r * 3, y - r * 3), 1 - kk * 0.7)
        elif nom == "tentacules":
            tentacules(img, et, prm, t)
        elif nom == "larmes" and prm.get("qui") in infos and u < prm.get("d", 99):
            inf = infos[prm["qui"]]
            if "yeux" not in inf:
                continue
            r = max(3, int(inf["taille"] * 0.012))
            for j, p in enumerate(inf["yeux"]):
                ph = (t * 0.5 + j * 0.37) % 1.0
                x = p[0] + (1 if j else -1) * r * 2
                y = p[1] + r * 3 + ph * inf["taille"] * 0.12
                ajouter(img, halo(r * 2, (170, 220, 255), 1.2), (x - r * 2, y - r * 2), 0.9 * (1 - ph))
                ajouter(img, halo(r, (255, 255, 255), 1.0), (x - r, y - r), 0.8 * (1 - ph))
        elif nom == "braises":
            particules(201, 45 if not prm.get("doux") else 25, t, img, zone=(0, 0.2, 1, 1.05),
                       couleur=(255, 120, 40), taille=(2, 6), vitesse=0.03, montee=0.06, alpha=0.9)
        elif nom == "fumee":
            brume(img, t * 1.5, (60, 30, 30), 0.35, 0.35)
        elif nom == "poussiere" and u < 2:
            sx, sy = W * prm["x"], H * prm["y"]
            rng = np.random.default_rng(4)
            for i in range(30):
                a = rng.uniform(math.pi * 1.05, math.pi * 1.95)
                v = rng.uniform(80, 300)
                x = sx + math.cos(a) * v * u
                y = sy + math.sin(a) * v * u * 0.4 + 120 * u * u
                r = rng.uniform(8, 20)
                coller(img, halo(int(r), (180, 160, 140), 1.2), (x - r, y - r), 0.5 * (1 - u / 2))
        elif nom == "engloutir":
            k = lisse(u / prm.get("d", 1.5))
            ombre_geante(img, t, 0.75 + k * 0.6, 1.0)
        elif nom == "plume_or":
            x = 0.5 + math.sin(u * 1.3) * 0.12
            y = -0.05 + u * 0.09
            if y < 1.1:
                ajouter(img, halo(60, (255, 200, 90), 1.4), (x * W - 60, y * H - 60), 0.6)
                dessiner_plume(img, x * W, y * H, 34, math.sin(u * 1.3) * 0.6 + 0.4, (255, 205, 100), 1.0)
        elif nom == "cle_levee":
            if "luna" in infos:
                p = infos["luna"].get("cou", infos["luna"]["centre"])
                k = lisse(u / 0.6)
                ajouter(img, halo(220, (120, 210, 255), 1.3), (p[0] - 220, p[1] - 220), k * (0.8 + 0.2 * math.sin(t * 9)))
        elif nom == "oeil_rouge":
            k = lisse(u / 1.6)
            oeil_rouge(img, k, t)
        elif nom == "cle":
            cle_gros_plan(img, et, u, t)
        elif nom == "medaillon":
            medaillon_chute(img, et, u, t)
        elif nom == "lueur":
            k = math.sin(math.pi * min(1, u / prm.get("d", 2)))
            eclairer(img, et, prm["x"], prm["y"], 0.5, prm.get("couleur", (90, 170, 255)), 0.8 * k)


def dessiner_plume(img, x, y, r, ang, couleur, alpha):
    calq = Image.new("RGBA", (int(r * 4), int(r * 4)), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    d.ellipse((r * 1.6, r * 0.2, r * 2.4, r * 3.8), fill=couleur + (255,))
    d.line((r * 2, r * 0.4, r * 2, r * 3.9), fill=tuple(min(255, c + 60) for c in couleur) + (255,), width=2)
    calq = calq.rotate(math.degrees(ang), resample=Image.BICUBIC)
    coller(img, calq, (x - r * 2, y - r * 2), alpha)


def tentacules(img, et, prm, t):
    cx, cy = et.ecran(prm["x"], prm["y"])
    calq = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    for i in range(6):
        a0 = -math.pi / 2 + (i - 2.5) * 0.5
        pts = []
        for k in range(30):
            u = k / 29
            ang = a0 + math.sin(t * 2 + i + u * 4) * 0.5
            rr = 520 * (1 - u) + 60
            pts.append((cx + math.cos(ang) * rr * (1 if i % 2 else -1) * 0.6, cy + 380 * (1 - u) * 0.9 - 40 + math.sin(t * 3 + i) * 20 * u))
        for k in range(len(pts) - 1):
            wdt = int(38 * (1 - k / 30) + 6)
            d.line([pts[k], pts[k + 1]], fill=(12, 4, 18, 235), width=wdt)
    glow = calq.filter(ImageFilter.GaussianBlur(14))
    arr = np.asarray(glow).copy()
    arr[..., 0] = 120
    arr[..., 1] = 20
    arr[..., 2] = 160
    ajouter(img, Image.fromarray(arr, "RGBA"), (0, 0), 0.5)
    img.paste(calq, (0, 0), calq)


def cle_gros_plan(img, et, u, t):
    c = image(PROPS_DIR / "cle.png")
    s = int(W * 0.78)
    cc = c.resize((s, s), Image.LANCZOS)
    ang = math.sin(t * 0.9) * 8
    cc = cc.rotate(ang, resample=Image.BICUBIC)
    k = lisse(u / 0.8)
    y = H * 0.44 - s / 2 + (1 - k) * 80 + math.sin(t * 1.3) * 12
    ajouter(img, halo(int(s * 0.55), (90, 190, 255), 1.4), (W / 2 - s * 0.55, y + s * 0.25 - s * 0.55),
            0.6 * k * (0.8 + 0.2 * math.sin(t * 4)))
    coller(img, cc, (W / 2 - s / 2, y), k)


def medaillon_chute(img, et, u, t):
    m = image(PROPS_DIR / "medaillon.png")
    s = int(W * 0.62)
    tomb = 1.0
    if u < tomb:
        k = u / tomb
        y = -0.3 * H + (0.62 * H + 0.3 * H) * k * k
        ang = 200 * (1 - k)
        sc = 1.0
    else:
        k = u - tomb
        y = 0.62 * H - abs(math.sin(k * 9)) * 50 * math.exp(-k * 4)
        ang = math.sin(k * 7) * 8 * math.exp(-k * 2)
        sc = 1.0
    mm = m.resize((s, s), Image.LANCZOS).rotate(ang, resample=Image.BICUBIC)
    ajouter(img, halo(int(s * 0.6), (255, 190, 80), 1.6), (W / 2 - s * 0.6, y - s * 0.6), 0.5)
    coller(img, mm, (W / 2 - s / 2, y - s / 2))


# ═══════════════════════════════════════════════════════════  étalonnage
@lru_cache(maxsize=1)
def vignette():
    y, x = np.mgrid[0:H, 0:W]
    d = np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H / 2) / (H * 0.62)) ** 2)
    return np.clip(1 - (d - 0.55) * 0.9, 0.35, 1).astype(np.float32)


def etalonner(img, et, assomb=0.0, rouge=False):
    arr = np.asarray(img, np.float32)
    pl = et.p
    if pl.teinte:
        arr *= np.array(pl.teinte, np.float32)
    # flash-back : sépia + grain
    if any(n == "flashback" for n, _, _ in pl.fx):
        g = arr.mean(axis=2, keepdims=True)
        arr = (g * np.array([1.12, 0.86, 0.66]) * 0.7 + arr * 0.3) * 0.72
    if assomb:
        if rouge:
            arr = arr * (1 - assomb) + arr * np.array([0.9, 0.2, 0.25]) * assomb * 0.8
        else:
            arr *= (1 - assomb)
    # contraste en S doux
    x = arr / 255
    x = x + 0.10 * (x - 0.5) * (1 - np.abs(2 * x - 1))
    arr = x * 255
    arr *= vignette()[..., None]
    # grain
    rng = np.random.default_rng(int(et.t * FPS) % 997)
    arr += rng.normal(0, 2.2, (H // 4, W // 4, 1)).repeat(4, 0).repeat(4, 1)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def bloom(img, force=0.35):
    petit = img.resize((W // 6, H // 6), Image.BILINEAR)
    arr = np.asarray(petit, np.float32)
    lum = arr.max(axis=2, keepdims=True)
    arr = arr * np.clip((lum - 170) / 85, 0, 1)
    gl = Image.fromarray(arr.astype(np.uint8)).filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BILINEAR)
    out = np.clip(np.asarray(img, np.float32) + np.asarray(gl, np.float32) * force * 1.6, 0, 255)
    return Image.fromarray(out.astype(np.uint8), "RGB")


# ═══════════════════════════════════════════════════════════  textes
def texte_contour(d, pos, txt, f, fill, contour=8, ombre=True, ancre="mm", couleur_contour=(10, 8, 20)):
    x, y = pos
    if ombre:
        d.text((x + 5, y + 7), txt, font=f, fill=(0, 0, 0, 150), anchor=ancre, stroke_width=contour,
               stroke_fill=(0, 0, 0, 150))
    d.text((x, y), txt, font=f, fill=fill, anchor=ancre, stroke_width=contour, stroke_fill=couleur_contour)


def lignes_affichees(ligne):
    """Découpe une réplique en groupes de 2 à 4 mots (style TikTok)."""
    mots = ligne.mots
    groupes, cur, n = [], [], 0
    for m in mots:
        brut = sans_balises(m.texte)
        cur.append(m)
        n += len(brut) + 1
        fin_phrase = brut.endswith((".", "?", "!", "...", ",", "…"))
        if n > 17 or (fin_phrase and len(cur) >= 2) or len(cur) >= 4:
            groupes.append(cur)
            cur, n = [], 0
    if cur:
        if groupes and len(cur) == 1 and len(sans_balises(cur[0].texte)) < 6:
            groupes[-1] += cur
        else:
            groupes.append(cur)
    return groupes


OUVRE = re.compile(r"(?<!\w)([*!^])(?=\w)")
FERME = re.compile(r"(?<=\w)([*!^])")


def styles_mots(ligne):
    """Couleur de mise en valeur de chaque mot (balises *, !, ^, éventuellement sur plusieurs mots)."""
    out, ouvert = [], None
    for m in ligne.mots:
        o = OUVRE.search(m.texte)
        f = FERME.search(m.texte)
        st = ouvert or (o.group(1) if o else None)
        out.append(st)
        if f:
            ouvert = None
        elif o:
            ouvert = o.group(1)
    return out


def dessiner_sous_titres(img, ep, et):
    t = et.t
    actif = None
    for L in ep.lignes:
        if L.debut - 0.05 <= t <= L.fin + 0.25:
            actif = L
    if actif is None:
        return
    groupes = lignes_affichees(actif)
    styles = styles_mots(actif)
    idx_style = {id(m): s for m, s in zip(actif.mots, styles)}
    g = None
    for gr in groupes:
        if t >= gr[0].debut - 0.02:
            g = gr
    if g is None:
        return
    calq = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    lueur = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dg = ImageDraw.Draw(lueur)
    f = police(86)
    fpetit = police(40)
    ys = et.p.st_y * H
    # mesure
    textes = [sans_balises(m.texte).upper() for m in g]
    largeurs = [d.textlength(x + " ", font=f) for x in textes]
    total = sum(largeurs)
    lignes = [[]]
    larg_l = [0]
    for i, wdt in enumerate(largeurs):
        if larg_l[-1] + wdt > W * 0.84 and lignes[-1]:
            lignes.append([])
            larg_l.append(0)
        lignes[-1].append(i)
        larg_l[-1] += wdt
    hl = 100
    y0 = ys - (len(lignes) - 1) * hl / 2
    # nom du personnage (petit badge)
    if actif.qui in NOM_PERSO:
        coul = COUL_PERSO[actif.qui]
        nom = NOM_PERSO[actif.qui]
        wb = d.textlength(nom, font=fpetit) + 34
        yb = y0 - 92
        d.rounded_rectangle((W / 2 - wb / 2, yb - 26, W / 2 + wb / 2, yb + 26), radius=26, fill=coul + (235,))
        d.text((W / 2, yb), nom, font=fpetit, fill=(20, 14, 30), anchor="mm")
    for li, idxs in enumerate(lignes):
        x = W / 2 - larg_l[li] / 2
        y = y0 + li * hl
        for i in idxs:
            m = g[i]
            txt = textes[i]
            wdt = largeurs[i]
            age = t - m.debut
            # apparition « pop » mot par mot
            if age < -0.02:
                x += wdt
                continue
            k = lisse((age + 0.02) / 0.12)
            st = idx_style.get(id(m))
            parle = m.debut <= t <= m.fin + 0.05
            coul = COUL[st] if st else (255, 255, 255)
            if not st and parle:
                coul = (255, 236, 150) if actif.qui == "nar" else COUL_PERSO[actif.qui]
            taille = int(86 * (0.6 + 0.4 * k))
            ff = police(max(20, taille))
            cx = x + (wdt - d.textlength(" ", font=f)) / 2
            dy = (1 - k) * 25
            if st and parle:
                dy -= 6 * math.sin(min(1, age / 0.2) * math.pi)
            cont = (10, 8, 20)
            if st:
                dg.text((cx, y + dy), txt, font=ff, fill=COUL[st] + (int(200 * k),), anchor="mm", stroke_width=14,
                        stroke_fill=COUL[st] + (int(160 * k),))
            texte_contour(d, (cx, y + dy), txt, ff, coul + (int(255 * k),), contour=9, couleur_contour=cont)
            x += wdt
    # lueur colorée derrière les mots mis en valeur
    if lueur.getbbox():
        ajouter(img, lueur.filter(ImageFilter.GaussianBlur(16)), (0, 0), 0.9)
    img.paste(calq, (0, 0), calq)


def carte_titre(img, et):
    sur, titre = et.p.titre
    tp = et.tp
    k = lisse(tp / 0.5)
    sortie = 1 - lisse((tp - (et.pm.duree - 0.5)) / 0.5)
    a = min(k, sortie)
    calq = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    # bandeau sombre
    d.rectangle((0, H * 0.33, W, H * 0.62), fill=(0, 0, 10, int(120 * a)))
    f0 = police(46)
    f1 = police(72)
    f2 = police(108)
    sc = 1.0 + 0.04 * (1 - k)
    texte_contour(d, (W / 2, H * 0.38), C.TITRE.split(" DU ")[0], f1, (240, 230, 255, int(255 * a)), contour=6)
    texte_contour(d, (W / 2, H * 0.43), "DU " + C.TITRE.split(" DU ")[1], f1, (255, 210, 110, int(255 * a)), contour=6)
    d.line((W * 0.2, H * 0.475, W * 0.8, H * 0.475), fill=(255, 210, 110, int(200 * a)), width=4)
    texte_contour(d, (W / 2, H * 0.51), sur, f0, (150, 210, 255, int(255 * a)), contour=5)
    texte_contour(d, (W / 2, H * 0.565), titre, police(int(96 * sc)), (255, 255, 255, int(255 * a)), contour=8)
    glow = calq.filter(ImageFilter.GaussianBlur(18))
    ajouter(img, glow, (0, 0), 0.6 * a)
    img.paste(calq, (0, 0), calq)
    particules(5, 30, et.t, img, zone=(0.1, 0.33, 0.9, 0.62), couleur=(255, 220, 150), taille=(2, 5), vitesse=0.04,
               alpha=a)


def carte_fin(img, et):
    titre, question = et.p.fin
    duree_carte = 2.6
    tp = et.tp - (et.pm.duree - duree_carte)
    if tp < 0:
        return
    k = lisse(tp / 0.5)
    # assombrir
    arr = np.asarray(img, np.float32) * (1 - 0.55 * k)
    img.paste(Image.fromarray(arr.astype(np.uint8), "RGB"))
    calq = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    sc = 1.25 - 0.25 * lisse(tp / 0.35)
    taille = 104 if len(titre) < 14 else 78
    texte_contour(d, (W / 2, H * 0.42), titre, police(int(taille * sc)), (255, 225, 120, int(255 * k)), contour=9)
    k2 = lisse((tp - 0.5) / 0.4)
    # question pour les commentaires (retour à la ligne)
    mots = question.split()
    lignes, cur = [], ""
    for m in mots:
        if d.textlength((cur + " " + m).strip(), font=police(62)) > W * 0.84:
            lignes.append(cur)
            cur = m
        else:
            cur = (cur + " " + m).strip()
    lignes.append(cur)
    for i, l in enumerate(lignes):
        texte_contour(d, (W / 2, H * 0.50 + i * 78), l, police(62), (255, 255, 255, int(255 * k2)), contour=7)
    k3 = lisse((tp - 1.0) / 0.4)
    yb = H * 0.50 + len(lignes) * 78 + 50
    d.rounded_rectangle((W / 2 - 250, yb - 42, W / 2 + 250, yb + 42), radius=42, fill=(255, 60, 90, int(235 * k3)))
    d.text((W / 2, yb), "ABONNE-TOI", font=police(50), fill=(255, 255, 255, int(255 * k3)), anchor="mm")
    glow = calq.filter(ImageFilter.GaussianBlur(16))
    ajouter(img, glow, (0, 0), 0.5 * k)
    img.paste(calq, (0, 0), calq)


def badge_episode(img, ep, t):
    """Petit rappel « ÉPISODE N/4 » discret pendant les 2 premières secondes."""
    if t > 2.2:
        return
    a = 1 - lisse((t - 1.6) / 0.6)
    calq = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calq)
    txt = f"ÉPISODE {ep.num}/4"
    f = police(44)
    wb = d.textlength(txt, font=f) + 50
    d.rounded_rectangle((W / 2 - wb / 2, 272, W / 2 + wb / 2, 332), radius=30, fill=(10, 6, 30, int(190 * a)),
                        outline=(255, 210, 110, int(230 * a)), width=3)
    d.text((W / 2, 302), txt, font=f, fill=(255, 225, 150, int(255 * a)), anchor="mm")
    img.paste(calq, (0, 0), calq)


# ═══════════════════════════════════════════════════════════  image complète
def composer_plan(ep, pm, tp, t, parole):
    et = Etat(ep, pm, tp, t, parole)
    pl = pm.plan
    for nom, ancre, prm in pl.fx:
        if nom == "ralenti" and tp >= pm.t(ancre):
            et.ralenti = 0.35
    # décor (caméra)
    rayon = pl.flou_fond
    if et.zoom > 1.25 and not rayon:
        rayon = int((et.zoom - 1.25) * 3)
    dec = decor_flou(pl.decor, int(rayon))
    dw, dh = dec.size
    vis_w = dw / 1.2 / et.zoom
    vis_h = dh / 1.2 / et.zoom
    cx = et.cx * dw / 1.2 + (dw - dw / 1.2) / 2 - et.dx * vis_w / W
    cy = et.cy * dh / 1.2 + (dh - dh / 1.2) / 2 - et.dy * vis_h / H
    vis_w, vis_h = min(vis_w, dw), min(vis_h, dh)
    cx = min(max(cx, vis_w / 2), dw - vis_w / 2)
    cy = min(max(cy, vis_h / 2), dh - vis_h / 2)
    box = (cx - vis_w / 2, cy - vis_h / 2, cx + vis_w / 2, cy + vis_h / 2)
    img = dec.resize((W, H), Image.BILINEAR, box=box)
    appliquer_fx_fond(img, et)
    infos = {}
    persos = sorted(pl.persos, key=lambda p: p.y)
    for p in persos:
        dessiner_perso(img, et, p, infos)
    appliquer_fx_avant(img, et, infos)
    # assombrissement
    assomb, rouge = 0.0, False
    for nom, ancre, prm in pl.fx:
        if nom == "assombrir":
            assomb = max(assomb, prm.get("a", 0.3) * lisse((tp - pm.t(ancre)) / prm.get("d", 1.0)))
            rouge = prm.get("rouge", False)
        if nom == "ombre_recule":
            pass
    img = bloom(img, 0.10 if pl.decor == "royaume" else 0.30)
    img = etalonner(img, et, assomb, rouge)
    if pl.titre:
        carte_titre(img, et)
    return img, et


def image_episode(ep, t, parole):
    """Image de l'épisode à l'instant t, avec transitions entre plans."""
    plans = ep.plans
    idx = 0
    for i, pm in enumerate(plans):
        if pm.debut <= t < pm.fin:
            idx = i
            break
    else:
        idx = len(plans) - 1
    pm = plans[idx]
    tp = t - pm.debut
    img, et = composer_plan(ep, pm, tp, t, parole)
    # transition vers le plan suivant
    D = 0.45
    if idx + 1 < len(plans) and tp > pm.duree - D:
        k = (tp - (pm.duree - D)) / D
        tr = pm.plan.trans
        if tr == "fondu":
            nxt, _ = composer_plan(ep, plans[idx + 1], 0.0, t, parole)
            img = Image.blend(img, nxt, lisse(k))
        elif tr == "flash":
            img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), lisse(k) ** 1.5)
        elif tr == "noir":
            img = Image.blend(img, Image.new("RGB", (W, H), (0, 0, 0)), lisse(k))
    if idx > 0 and tp < D:
        tr = plans[idx - 1].plan.trans
        k = 1 - tp / D
        if tr == "flash":
            img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), k ** 2)
        elif tr == "noir":
            img = Image.blend(img, Image.new("RGB", (W, H), (0, 0, 0)), lisse(k))
    if t < 0.35:
        img = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), img, lisse(t / 0.35))
    if pm.plan.fin:
        carte_fin(img, et)
    dessiner_sous_titres(img, ep, et)
    badge_episode(img, ep, t)
    return img


# ═══════════════════════════════════════════════════════════  rendu parallèle
_CTX = {}


def _init(ep, parole):
    _CTX["ep"] = ep
    _CTX["parole"] = parole


def _rendre_lot(args):
    i0, i1, dossier = args
    ep, parole = _CTX["ep"], _CTX["parole"]
    for i in range(i0, i1):
        img = image_episode(ep, i / FPS, parole)
        img.save(os.path.join(dossier, f"{i:05d}.jpg"), quality=93)
    return i1 - i0


def rendre_video(ep, parole, audio, sortie, dossier, processus=None, images=None):
    dossier.mkdir(parents=True, exist_ok=True)
    for f in dossier.glob("*.jpg"):
        f.unlink()
    n = int(ep.duree * FPS) if images is None else images
    taille = 24
    lots = [(i, min(n, i + taille), str(dossier)) for i in range(0, n, taille)]
    processus = processus or os.cpu_count()
    with Pool(processus, initializer=_init, initargs=(ep, parole)) as pool:
        fait = 0
        for k in pool.imap_unordered(_rendre_lot, lots):
            fait += k
            if fait % (taille * 10) < taille:
                print(f"   {fait}/{n} images", flush=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(dossier / "%05d.jpg"),
                    "-i", str(audio), "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", "6M", "-bufsize", "12M",
                    "-pix_fmt", "yuv420p",
                    "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                    str(sortie)], check=True)


def apercu(ep, t, parole, chemin):
    _init(ep, parole)
    image_episode(ep, t, parole).save(chemin)
