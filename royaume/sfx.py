"""Effets sonores synthétisés (numpy/scipy) : cœur, souffles, impacts, magie,
tonnerre, ailes, verre brisé, feu, rugissement… et ambiances de décor."""
import numpy as np
from scipy import signal

from . import config as C

SR = C.SR


def _t(d):
    return np.arange(int(d * SR)) / SR


def _bruit(d, seed=0):
    return np.random.default_rng(seed).standard_normal(int(d * SR)).astype(np.float32)


def _passe_bas(x, f, ordre=2):
    b, a = signal.butter(ordre, min(f, SR / 2 - 100) / (SR / 2), "low")
    return signal.lfilter(b, a, x)


def _passe_haut(x, f, ordre=2):
    b, a = signal.butter(ordre, f / (SR / 2), "high")
    return signal.lfilter(b, a, x)


def _passe_bande(x, f1, f2, ordre=2):
    b, a = signal.butter(ordre, [f1 / (SR / 2), min(f2, SR / 2 - 100) / (SR / 2)], "band")
    return signal.lfilter(b, a, x)


def _env(n, att, dec, forme=3.0):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(att, 1e-4)) * np.exp(-np.maximum(0, t - att) * forme / max(dec, 1e-3))
    return e


def _norm(x, g=0.8):
    return (x / (np.max(np.abs(x)) + 1e-9) * g).astype(np.float32)


def _reverb(x, d=1.5, mix=0.3, seed=2):
    rng = np.random.default_rng(seed)
    n = int(SR * d)
    ir = rng.standard_normal(n) * np.exp(-np.linspace(0, 6, n))
    ir = _passe_bas(ir, 6000)
    ir /= np.sqrt(np.sum(ir ** 2))
    w = signal.fftconvolve(x, ir)[: len(x) + n // 2]
    y = np.zeros(len(w))
    y[: len(x)] = x * (1 - mix)
    return y + w * mix


def coeur(**k):
    t = _t(0.7)
    def batt(t0, f, a):
        tt = np.maximum(0, t - t0)
        return a * np.sin(2 * np.pi * f * tt * (1 - tt * 0.8)) * np.exp(-tt * 18) * (t >= t0)
    x = batt(0, 55, 1.0) + batt(0.22, 50, 0.7)
    return _norm(_passe_bas(x, 180), 0.9)


def montee(d=2.0, **k):
    """Riser : bruit filtré qui monte + sinus en glissando, s'arrête net sur le temps."""
    t = _t(d)
    p = (t / d) ** 2
    br = _bruit(d, 3)
    sweep = np.zeros_like(br)
    for i, (f0, f1) in enumerate([(300, 5000)]):
        # filtre glissant par blocs
        nb = 40
        L = len(br) // nb
        for b in range(nb):
            f = f0 + (f1 - f0) * ((b + 0.5) / nb) ** 2
            seg = br[b * L:(b + 1) * L]
            sweep[b * L:(b + 1) * L] = _passe_bande(seg, f * 0.7, f * 1.3)
    ph = 2 * np.pi * np.cumsum(80 + 600 * p ** 1.5) / SR
    ton = np.sin(ph) * 0.35 + np.sin(ph * 1.5) * 0.2
    x = (sweep * 1.2 + ton) * p ** 1.3
    return _norm(x, 0.55)


def titre(**k):
    """Souffle + impact grave + scintillement pour la carte de titre."""
    w = souffle(0.9)
    b = boom()
    s = scintille() * 0.5
    n = max(len(w), len(b) + int(0.25 * SR), len(s))
    x = np.zeros(n)
    x[: len(w)] += w * 0.7
    x[int(0.25 * SR):int(0.25 * SR) + len(b)] += b
    x[: len(s)] += s
    return _norm(x, 0.85)


def souffle(d=0.8, seed=5, **k):
    t = _t(d)
    br = _bruit(d, seed)
    e = np.sin(np.pi * t / d) ** 2
    x = _passe_bande(br, 400, 2500) * e
    return _norm(x, 0.6)


def soupir(**k):
    return souffle(1.1, 9) * 0.5


def boom(**k):
    t = _t(2.5)
    f = 70 * np.exp(-t * 1.5) + 30
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.2)
    x += _passe_bas(_bruit(2.5, 11), 300) * np.exp(-t * 6) * 0.5
    return _norm(_reverb(x, 2.0, 0.25), 0.95)


def sub(**k):
    t = _t(2.0)
    f = 55 * np.exp(-t * 0.8) + 25
    return _norm(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.5), 0.9)


def impact(**k):
    x = boom()
    cr = _passe_haut(_bruit(0.4, 12), 1500) * _env(int(0.4 * SR), 0.001, 0.15)
    x[: len(cr)] += cr * 0.8
    return _norm(x, 0.95)


def scintille(seed=1, **k):
    rng = np.random.default_rng(seed)
    d = 1.6
    t = _t(d)
    x = np.zeros_like(t)
    for i in range(14):
        t0 = rng.uniform(0, 0.9)
        f = rng.choice([1760, 2093, 2349, 2637, 3136, 3520, 4186])
        tt = np.maximum(0, t - t0)
        x += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 5) * (t >= t0) * rng.uniform(0.3, 1)
    return _norm(_reverb(x, 1.2, 0.35), 0.45)


def magie(**k):
    a = scintille(4)
    t = _t(2.0)
    f = 400 + 1200 * t / 2
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / 2) * 0.3
    n = max(len(a), len(s))
    x = np.zeros(n)
    x[: len(a)] += a
    x[: len(s)] += s
    return _norm(_reverb(x, 1.5, 0.3), 0.55)


def oreilles(**k):
    x = _passe_bande(_bruit(0.12, 6), 2000, 6000) * _env(int(0.12 * SR), 0.005, 0.05)
    return _norm(x, 0.25)


def pas(seed=None, **k):
    s = seed if seed is not None else np.random.randint(1000)
    d = 0.22
    x = _passe_bande(_bruit(d, s), 300, 3500) * _env(int(d * SR), 0.004, 0.08)
    x += _passe_bas(_bruit(d, s + 1), 200) * _env(int(d * SR), 0.002, 0.05) * 0.8
    return _norm(x, 0.35)


def bourdon_magique(d=4.0, **k):
    t = _t(d)
    x = sum(np.sin(2 * np.pi * f * t + np.sin(2 * np.pi * 0.3 * t) * 2) for f in (110, 165, 220.5, 330))
    x *= np.minimum(1, t / 0.8) * np.minimum(1, (d - t) / 0.8)
    return _norm(x, 0.25)


def craque(**k):
    d = 0.6
    x = np.zeros(int(d * SR))
    rng = np.random.default_rng(14)
    for i in range(10):
        p = int(rng.uniform(0, 0.45) * SR)
        L = int(0.02 * SR)
        x[p:p + L] += _passe_haut(_bruit(0.02, i), 800) * np.exp(-np.arange(L) / (0.004 * SR))
    return _norm(x, 0.6)


def verre(**k):
    d = 2.0
    t = _t(d)
    rng = np.random.default_rng(21)
    x = _passe_haut(_bruit(d, 22), 2500) * np.exp(-t * 6) * 0.8
    for i in range(30):
        t0 = rng.uniform(0, 0.8)
        f = rng.uniform(2500, 7000)
        tt = np.maximum(0, t - t0)
        x += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 12) * (t >= t0) * rng.uniform(0.1, 0.4)
    return _norm(_reverb(x, 1.0, 0.25), 0.8)


def ailes(**k):
    d = 0.9
    t = _t(d)
    x = np.zeros_like(t)
    for i, t0 in enumerate((0.0, 0.3, 0.6)):
        tt = np.maximum(0, t - t0)
        x += _passe_bas(_bruit(d, 30 + i), 900) * np.exp(-tt * 9) * (t >= t0) * np.minimum(1, tt / 0.04)
    return _norm(x, 0.5)


def vent(d=5.0, seed=8, **k):
    t = _t(d)
    br = _bruit(d, seed)
    mod = 0.6 + 0.4 * np.sin(2 * np.pi * 0.25 * t + 1) * np.sin(2 * np.pi * 0.11 * t)
    x = _passe_bande(br, 200, 1200) * mod
    x *= np.minimum(1, t / 1.0) * np.minimum(1, (d - t) / 1.0)
    return _norm(x, 0.35)


def tonnerre(**k):
    d = 4.0
    t = _t(d)
    x = _passe_bas(_bruit(d, 40), 400) * np.exp(-t * 0.9)
    cr = _passe_haut(_bruit(0.3, 41), 1000) * np.exp(-_t(0.3) * 12)
    x[: len(cr)] += cr * 1.5
    x += _passe_bas(_bruit(d, 42), 120) * np.exp(-t * 0.6) * 2
    return _norm(_reverb(x, 2.5, 0.3), 0.95)


def drone(d=6.0, **k):
    t = _t(d)
    x = sum(np.sin(2 * np.pi * f * t + 0.5 * np.sin(2 * np.pi * 0.2 * t * (i + 1))) for i, f in enumerate((41.2, 43.65, 82.4, 87.3)))
    x += _passe_bas(_bruit(d, 50), 200) * 0.5
    x *= np.minimum(1, t / 1.5) * np.minimum(1, (d - t) / 1.0)
    return _norm(x, 0.45)


def corbeau(**k):
    """Croassement : formants nasillards sur une fondamentale descendante."""
    out = []
    for c in range(2):
        d = 0.38
        t = _t(d)
        f0 = 480 - 160 * t / d
        src = signal.sawtooth(2 * np.pi * np.cumsum(f0) / SR) + _bruit(d, 60 + c) * 0.6
        x = _passe_bande(src, 900, 2600) + _passe_bande(src, 2600, 3800) * 0.5
        x *= np.sin(np.pi * t / d) ** 0.5
        out.append(x)
        out.append(np.zeros(int(0.12 * SR)))
    return _norm(_reverb(np.concatenate(out), 1.8, 0.35), 0.6)


def hibou(**k):
    out = []
    for f, d in ((420, 0.35), (0, 0.15), (400, 0.6)):
        t = _t(d)
        out.append(np.sin(2 * np.pi * f * t) * np.sin(np.pi * t / d) if f else np.zeros_like(t))
    return _norm(_reverb(np.concatenate(out), 2.0, 0.45), 0.35)


def branche(**k):
    x = craque() * 1.2
    b = _passe_bas(_bruit(0.3, 70), 600) * _env(int(0.3 * SR), 0.002, 0.08)
    x[: len(b)] += b
    return _norm(x, 0.8)


def chute(**k):
    d = 1.0
    t = _t(d)
    f = 2000 - 1500 * t
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.15 * t + souffle(d, 71) * 0.6
    return _norm(x, 0.4)


def metal(**k):
    d = 2.5
    t = _t(d)
    x = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * dd) for f, dd in ((523, 1.5), (1311, 2.5), (2207, 3.5), (3420, 5)))
    x += _passe_haut(_bruit(d, 72), 2000) * np.exp(-t * 30)
    return _norm(_reverb(x, 1.5, 0.3), 0.7)


def grondement(d=5.0, **k):
    t = _t(d)
    x = _passe_bas(_bruit(d, 80), 90) * 3 + _passe_bas(_bruit(d, 81), 300) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t))
    x *= np.minimum(1, t / 0.8) * np.minimum(1, (d - t) / 1.0)
    return _norm(x, 0.8)


def souffle_noir(**k):
    d = 1.8
    t = _t(d)
    br = _bruit(d, 90)
    x = _passe_bas(br, 800) * np.sin(np.pi * t / d) ** 2
    f = 200 - 120 * t / d
    x += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / d) * 0.5
    return _norm(_reverb(x, 2.0, 0.3), 0.8)


def rugissement(**k):
    d = 2.6
    t = _t(d)
    f0 = 70 + 40 * np.sin(np.pi * t / d)
    src = signal.sawtooth(2 * np.pi * np.cumsum(f0 * (1 + 0.05 * _passe_bas(_bruit(d, 91), 30))) / SR)
    x = _passe_bande(src + _bruit(d, 92) * 0.5, 100, 1500)
    x *= np.minimum(1, t / 0.3) * np.minimum(1, (d - t) / 0.8)
    x += _passe_bas(_bruit(d, 93), 150) * 1.5 * np.sin(np.pi * t / d)
    return _norm(_reverb(x, 2.5, 0.35), 0.95)


def explosion(**k):
    d = 3.0
    t = _t(d)
    x = _passe_bas(_bruit(d, 100), 1200) * np.exp(-t * 2) + _passe_bas(_bruit(d, 101), 150) * np.exp(-t * 1.2) * 2
    x[: int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))
    return _norm(_reverb(x, 2.0, 0.3), 0.95)


def feu(d=5.0, **k):
    t = _t(d)
    x = _passe_bas(_bruit(d, 110), 500) * 0.6
    rng = np.random.default_rng(111)
    for i in range(int(d * 25)):
        p = int(rng.uniform(0, d - 0.02) * SR)
        L = int(0.01 * SR)
        x[p:p + L] += _passe_haut(_bruit(0.01, 200 + i), 1500) * np.exp(-np.arange(L) / (0.002 * SR)) * rng.uniform(0.3, 1.2)
    x *= np.minimum(1, t / 0.5) * np.minimum(1, (d - t) / 0.8)
    return _norm(x, 0.45)


def pouvoir(d=4.0, **k):
    t = _t(d)
    p = t / d
    f = 100 + 500 * p ** 2
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3.01 * ph)) * p
    x += _passe_bande(_bruit(d, 120), 1000, 6000) * p ** 2 * 0.6
    x *= np.minimum(1, (d - t) / 0.1)
    return _norm(_reverb(x, 1.5, 0.3), 0.6)


def laser(**k):
    d = 1.4
    t = _t(d)
    f = 1800 * np.exp(-t * 3) + 300
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2) + _passe_haut(_bruit(d, 130), 3000) * np.exp(-t * 4) * 0.4
    x += np.sin(2 * np.pi * 60 * t) * np.exp(-t * 3)
    return _norm(_reverb(x, 1.2, 0.3), 0.7)


def choeur(d=5.0, **k):
    """« Ahh » céleste : voyelle synthétique (formants) en accord majeur."""
    t = _t(d)
    x = np.zeros_like(t)
    for f in (293.7, 370, 440, 587.3):
        vib = 1 + 0.006 * np.sin(2 * np.pi * 5 * t)
        src = signal.sawtooth(2 * np.pi * np.cumsum(f * vib) / SR)
        x += _passe_bande(src, 600, 1200) + 0.5 * _passe_bande(src, 1000, 1400)
    x *= np.minimum(1, t / 1.5) * np.minimum(1, (d - t) / 1.5)
    return _norm(_reverb(x, 3.0, 0.5), 0.4)


def oeil(**k):
    """Ouverture de l'œil : craquement grave et souffle qui gonfle."""
    d = 3.0
    t = _t(d)
    x = _passe_bas(_bruit(d, 140), 300) * np.sin(np.pi * t / d) * 1.5
    for i in range(40):
        p = int((0.2 + i * 0.03) * SR)
        L = int(0.015 * SR)
        x[p:p + L] += _passe_bande(_bruit(0.015, 300 + i), 200, 1500) * np.exp(-np.arange(L) / (0.004 * SR)) * 0.6
    x += np.sin(2 * np.pi * 36 * t) * np.sin(np.pi * t / d) * 1.2
    return _norm(_reverb(x, 2.5, 0.35), 0.9)


def oiseaux(d=6.0, **k):
    t = _t(d)
    x = np.zeros_like(t)
    rng = np.random.default_rng(150)
    for i in range(int(d * 2.5)):
        t0 = rng.uniform(0, d - 0.4)
        dd = rng.uniform(0.08, 0.2)
        f0 = rng.uniform(2500, 4500)
        n0 = int(t0 * SR)
        tt = np.arange(int(dd * SR)) / SR
        ch = np.sin(2 * np.pi * np.cumsum(f0 + 1500 * np.sin(2 * np.pi * tt / dd * rng.uniform(1, 3))) / SR)
        x[n0:n0 + len(tt)] += ch * np.sin(np.pi * tt / dd) * rng.uniform(0.2, 0.6)
    x *= np.minimum(1, t / 1.0) * np.minimum(1, (d - t) / 1.0)
    return _norm(_reverb(x, 1.0, 0.3), 0.3)


def grillons(d, seed=160):
    t = _t(d)
    rng = np.random.default_rng(seed)
    x = np.zeros_like(t)
    for k in range(3):
        f = rng.uniform(4200, 5200)
        rate = rng.uniform(14, 20)
        burst = (np.sin(2 * np.pi * rate * t + k) > 0.3) * (np.sin(2 * np.pi * 0.4 * t + k * 2) > -0.2)
        x += np.sin(2 * np.pi * f * t) * burst * 0.3
    return _passe_bas(x, 7000).astype(np.float32)


AMBIANCES = {"foret_nuit": "nuit", "grand_arbre": "nuit", "ruines": "nuit", "falaise": "vent",
             "foret_interdite": "interdite", "foret_detruite": "feu", "royaume": "jour"}


def _l(x, n):
    x = np.asarray(x, np.float32)
    return x[:n] if len(x) >= n else np.pad(x, (0, n - len(x)))


def ambiance(decor, d, seed=0):
    n = int(d * SR)
    x = _ambiance(decor, d, seed)
    return _l(x, n)


def _ambiance(decor, d, seed=0):
    n = int(d * SR)
    oiseaux_, vent_, grillons_, drone_, feu_, grondement_ = (lambda *a: _l(oiseaux(*a), n)), \
        (lambda *a: _l(vent(*a), n)), (lambda *a: _l(grillons(*a), n)), (lambda *a: _l(drone(*a), n)), \
        (lambda *a: _l(feu(*a), n)), (lambda *a: _l(grondement(*a), n))
    typ = AMBIANCES.get(decor, "nuit")
    if typ == "nuit":
        x = grillons_(d, 160 + seed) * 0.5 + vent_(d, 170 + seed) * 0.25
    elif typ == "vent":
        x = vent_(d, 171 + seed) * 0.8 + grillons_(d, 161) * 0.15
    elif typ == "interdite":
        x = vent_(d, 172 + seed) * 0.6 + drone_(d) * 0.25
    elif typ == "feu":
        x = feu_(d) * 0.9 + grondement_(d) * 0.2
    else:
        x = oiseaux_(d) * 0.7 + vent_(d, 173) * 0.2
    return x.astype(np.float32)


SONS = {f.__name__: f for f in (coeur, montee, titre, souffle, soupir, boom, sub, impact, scintille, magie, oreilles,
                                pas, bourdon_magique, craque, verre, ailes, vent, tonnerre, drone, corbeau, hibou,
                                branche, chute, metal, grondement, souffle_noir, rugissement, explosion, feu, pouvoir,
                                laser, choeur, oeil, oiseaux)}
# niveau de chaque son dans le mixage
NIVEAUX = {"coeur": 0.9, "montee": 0.55, "titre": 0.8, "boom": 0.85, "pas": 0.45, "scintille": 0.5, "magie": 0.55,
           "tonnerre": 0.9, "drone": 0.5, "vent": 0.5, "corbeau": 0.6, "hibou": 0.4, "rugissement": 0.85,
           "explosion": 0.8, "feu": 0.5, "grondement": 0.7, "choeur": 0.45, "oiseaux": 0.4, "bourdon_magique": 0.4,
           "laser": 0.6, "impact": 0.9, "sub": 0.8, "souffle_noir": 0.7, "oeil": 0.85, "pouvoir": 0.6, "verre": 0.7,
           "craque": 0.6, "ailes": 0.55, "metal": 0.6, "chute": 0.4, "branche": 0.7, "oreilles": 0.4, "soupir": 0.3}


def generer(nom, **params):
    """Son mono -> (signal, niveau). « montee » se cale pour finir à l'instant donné."""
    x = SONS[nom](**params)
    return np.asarray(x, np.float32), NIVEAUX.get(nom, 0.6)
