"""Voix des personnages : Kokoro (TTS neuronal, voix française) + vocodeur WORLD.

Kokoro n'a qu'une voix française (ff_siwis). Chaque personnage reçoit son propre
timbre en modifiant la hauteur (F0) et les formants avec WORLD :
  - narrateur : grave et chaleureux, posé, réverbération ample ;
  - Néo : jeune, vif (plus aigu, formants remontés) ;
  - Luna : douce et mystérieuse, légèrement soufflée ;
  - Morgan : très grave, rauque (formants abaissés, léger grain).

Le modèle est modifié pour exposer la durée prédite de chaque phonème : on en
déduit le début et la fin de chaque mot, pour des sous-titres synchronisés.
"""
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from math import gcd

import numpy as np
import pyworld as pw
import soundfile as sf
from scipy import signal

from . import config as C

SR_K = 24000
MODELE = C.MODELES / "kokoro-v1.0.onnx"
MODELE_DUREES = C.MODELES / "kokoro-v1.0-durees.onnx"
VOIX_BIN = C.MODELES / "voices-v1.0.bin"
URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"

# hauteur (facteur F0), formants (alpha), débit, réverb (durée, mix), souffle, grain, pente F0 expressive
PERSONNAGES = {
    "nar":    dict(f0=0.80, alpha=0.90, vitesse=0.95, rev=(1.6, 0.20), souffle=0.0, grain=0.0, expressif=1.15),
    "neo":    dict(f0=1.18, alpha=1.10, vitesse=1.05, rev=(0.6, 0.10), souffle=0.0, grain=0.0, expressif=1.25),
    "luna":   dict(f0=1.06, alpha=1.05, vitesse=1.0, rev=(0.9, 0.14), souffle=0.06, grain=0.0, expressif=1.10),
    "morgan": dict(f0=0.62, alpha=0.84, vitesse=0.94, rev=(1.4, 0.18), souffle=0.0, grain=0.35, expressif=1.0),
}
# prononciation (le texte affiché reste celui du scénario)
PRONONCE = {"Néo": "Néo", "Neo": "Néo", "Luna": "Louna", "dis-la-nous": "dis-la nous"}
BALISES = re.compile(r"(?<=\w)[*!^]|[*!^](?=\w)")


@dataclass
class Mot:
    texte: str        # avec balises éventuelles (*, !, ^)
    debut: float
    fin: float


@dataclass
class Voix:
    audio: np.ndarray  # 44,1 kHz mono
    mots: list
    duree: float


def sans_balises(t):
    """Retire les balises collées à un mot (la ponctuation « ! » isolée reste)."""
    return BALISES.sub("", t)


def decouper_mots(texte):
    """Mots affichés (avec balises) ; la ponctuation isolée se colle au mot précédent."""
    bruts = texte.split()
    mots = []
    for b in bruts:
        if mots and not re.search(r"\w", b):
            mots[-1] += " " + b if b in ("?", "!", "?!", "!!", ":", ";") else b
        else:
            mots.append(b)
    return mots


def pour_tts(texte):
    t = sans_balises(texte)
    for a, b in PRONONCE.items():
        t = re.sub(rf"\b{a}\b", b, t)
    return t


def telecharger():
    C.MODELES.mkdir(exist_ok=True)
    for f in (MODELE, VOIX_BIN):
        if not f.exists():
            print(f"   téléchargement de {f.name}…", flush=True)
            subprocess.run(["curl", "-sSL", "--fail", "-o", str(f), URL + f.name], check=True)
    if not MODELE_DUREES.exists():
        import onnx
        from onnx import TensorProto, helper
        m = onnx.load(str(MODELE))
        for n in m.graph.node:
            n.output[:] = ["duration" if o == "/encoder/Cast_output_0" else o for o in n.output]
            n.input[:] = ["duration" if i == "/encoder/Cast_output_0" else i for i in n.input]
        m.graph.output.append(helper.make_tensor_value_info("duration", TensorProto.INT64, None))
        onnx.save(m, str(MODELE_DUREES))


def resample(x, a, b):
    g = gcd(a, b)
    return signal.resample_poly(x, b // g, a // g).astype(np.float32)


def reverb(x, sr, duree, mix, seed=3):
    if mix <= 0:
        return x
    rng = np.random.default_rng(seed)
    n = int(sr * duree)
    ir = rng.standard_normal(n) * np.exp(-np.linspace(0, 6, n))
    ir = signal.lfilter([1], [1, -0.7], ir)
    ir[: int(sr * 0.012)] = 0                      # pré-délai
    ir /= np.sqrt(np.sum(ir ** 2))
    humide = signal.fftconvolve(x, ir)[: len(x)]
    return (1 - mix) * x + mix * humide


def decaler_formants(sp, alpha):
    n = sp.shape[1]
    src = np.clip(np.arange(n) / alpha, 0, n - 1)
    i0 = np.floor(src).astype(int)
    i1 = np.minimum(i0 + 1, n - 1)
    w = src - i0
    return sp[:, i0] * (1 - w) + sp[:, i1] * w


def transformer(x, p, seed):
    """Timbre du personnage (WORLD) : hauteur, formants, expressivité, souffle, grain."""
    x = x.astype(np.float64)
    f0, t = pw.harvest(x, SR_K, f0_floor=70, f0_ceil=600, frame_period=5.0)
    sp = pw.cheaptrick(x, f0, t, SR_K)
    ap = pw.d4c(x, f0, t, SR_K)
    voise = f0 > 0
    if voise.any():
        moy = np.exp(np.mean(np.log(f0[voise])))
        lf = np.log(np.where(voise, f0, moy))
        lf = np.log(moy) + (lf - np.log(moy)) * p["expressif"]      # intonation plus marquée
        f0 = np.where(voise, np.exp(lf) * p["f0"], 0)
    if p["grain"]:
        rng = np.random.default_rng(seed)
        jit = signal.lfilter([1], [1, -0.9], rng.standard_normal(len(f0))) * 0.012 * p["grain"]
        f0 = np.where(f0 > 0, f0 * (1 + jit), 0)
        ap = np.clip(ap + 0.10 * p["grain"], 0, 1)
    if p["souffle"]:
        ap = np.clip(ap + p["souffle"], 0, 1)
    sp = decaler_formants(sp, p["alpha"])
    y = pw.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(sp), np.ascontiguousarray(ap), SR_K, frame_period=5.0)
    return y.astype(np.float32)


class Doubleur:
    def __init__(self):
        telecharger()
        from kokoro_onnx import Kokoro
        self.k = Kokoro(str(MODELE_DUREES), str(VOIX_BIN))
        self.cache = C.TMP / "voix"
        self.cache.mkdir(parents=True, exist_ok=True)

    def dire(self, qui, texte, vitesse=None):
        p = PERSONNAGES[qui]
        v = vitesse or p["vitesse"]
        cle = hashlib.md5(json.dumps([qui, texte, v, p, 3]).encode()).hexdigest()[:16]
        wav, js = self.cache / f"{cle}.wav", self.cache / f"{cle}.json"
        if wav.exists() and js.exists():
            a, _ = sf.read(wav, dtype="float32")
            d = json.loads(js.read_text())
            return Voix(a, [Mot(**m) for m in d["mots"]], len(a) / C.SR)

        brut = pour_tts(texte)
        audio, sr, timings = self.k.create_timed(brut, voice="ff_siwis", speed=v, lang="fr-fr")
        y = transformer(audio, p, seed=len(texte))
        y = resample(y, SR_K, C.SR)
        b, a = signal.butter(2, 80 / (C.SR / 2), "high")
        y = signal.lfilter(b, a, y)
        y = reverb(y, C.SR, *p["rev"])
        y = y / (np.max(np.abs(y)) + 1e-9) * 0.9
        y = y.astype(np.float32)

        mots = self.minuter(texte, brut, timings, len(y) / C.SR)
        sf.write(wav, y, C.SR)
        js.write_text(json.dumps({"mots": [m.__dict__ for m in mots]}, ensure_ascii=False))
        return Voix(y, mots, len(y) / C.SR)

    def minuter(self, texte, brut, timings, duree):
        """Début/fin de chaque mot affiché, à partir des phonèmes minutés."""
        affiches = decouper_mots(texte)
        # mots phonétiques : groupes séparés par les espaces, en ignorant la ponctuation seule
        groupes, cur = [], []
        for tm in timings:
            if tm.phoneme == " ":
                if cur:
                    groupes.append(cur)
                cur = []
            else:
                cur.append(tm)
        if cur:
            groupes.append(cur)
        ponct = set(".,;:!?…«»\"'—-")
        groupes = [g for g in groupes if any(t.phoneme not in ponct for t in g)]
        bornes = []
        for g in groupes:
            vrais = [t for t in g if t.phoneme not in ponct]
            bornes.append((vrais[0].start, vrais[-1].end))
        if len(bornes) == len(affiches):
            return [Mot(m, d, f) for m, (d, f) in zip(affiches, bornes)]
        # repli : répartition proportionnelle à la longueur des mots
        d0 = bornes[0][0] if bornes else 0.05
        d1 = bornes[-1][1] if bornes else duree - 0.05
        poids = np.array([len(sans_balises(m)) + 2 for m in affiches], float)
        cum = np.concatenate([[0], np.cumsum(poids)]) / poids.sum()
        return [Mot(m, d0 + (d1 - d0) * cum[i], d0 + (d1 - d0) * cum[i + 1]) for i, m in enumerate(affiches)]
