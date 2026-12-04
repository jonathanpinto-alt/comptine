"""Mixage d'un épisode : voix, musique (baissée sous les voix), effets, ambiances.

Renvoie aussi, pour chaque personnage, l'enveloppe de sa voix (100 valeurs par
seconde) qui pilote l'ouverture de la bouche à l'image.
"""
import subprocess

import numpy as np
import soundfile as sf
from scipy import signal

from . import config as C
from . import sfx

SR = C.SR


def _ajouter(piste, x, t, g=1.0, pan=0.0):
    i = int(t * SR)
    if i < 0:
        x = x[-i:]
        i = 0
    n = min(len(x), len(piste) - i)
    if n <= 0:
        return
    if piste.ndim == 2:
        gl = g * np.sqrt(0.5 * (1 - pan))
        gr = g * np.sqrt(0.5 * (1 + pan))
        piste[i:i + n, 0] += x[:n] * gl * 1.41
        piste[i:i + n, 1] += x[:n] * gr * 1.41
    else:
        piste[i:i + n] += x[:n] * g


def enveloppe(x, lissage=0.04):
    """Enveloppe d'amplitude à 100 Hz, normalisée."""
    hop = SR // 100
    n = len(x) // hop
    e = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1))
    k = max(1, int(lissage * 100))
    e = np.convolve(e, np.ones(k) / k, mode="same")
    return e / (np.percentile(e[e > 0], 95) + 1e-9) if np.any(e > 0) else e


def mixer(ep, musique, sortie):
    n = int(ep.duree * SR) + SR // 2
    voix = np.zeros(n, np.float32)
    perso_env = {}
    persos_par_qui = {}
    for L in ep.lignes:
        _ajouter(voix, L.voix.audio, L.debut, 1.0)
        if not L.off and L.qui != "nar":
            persos_par_qui.setdefault(L.qui, np.zeros(n, np.float32))
            _ajouter(persos_par_qui[L.qui], L.voix.audio, L.debut, 1.0)
    for qui, x in persos_par_qui.items():
        perso_env[qui] = np.clip(enveloppe(x, 0.05), 0, 1).astype(np.float32)

    # ducking : la musique baisse de ~9 dB quand quelqu'un parle
    act = enveloppe(voix, 0.25)
    act = np.clip(act * 3, 0, 1)
    act = np.convolve(act, np.ones(30) / 30, mode="same")
    gain_m = 1.0 - 0.62 * np.clip(act, 0, 1)
    gain_m = np.interp(np.arange(n) / SR, np.arange(len(gain_m)) / 100, gain_m)
    m = musique[:n] if len(musique) >= n else np.pad(musique, ((0, n - len(musique)), (0, 0)))
    m = m * 0.55 * gain_m[:, None]

    # effets sonores
    fx = np.zeros((n, 2), np.float32)
    for pm in ep.plans:
        for ev in pm.plan.sfx:
            nom, ancre = ev[0], ev[1]
            prm = ev[2] if len(ev) > 2 else {}
            t = pm.debut + pm.t(ancre)
            x, g = sfx.generer(nom, **prm)
            if nom == "montee":
                t -= len(x) / SR            # le riser s'arrête pile sur l'instant visé
            pan = prm.get("pan", 0.0)
            _ajouter(fx, x, t, g, pan)
        # ambiance du décor, en fondu sur le plan
        d = pm.duree + 0.6
        amb = sfx.ambiance(pm.plan.decor, d, seed=pm.index)
        f = int(0.3 * SR)
        amb[:f] *= np.linspace(0, 1, f)
        amb[-f:] *= np.linspace(1, 0, f)
        _ajouter(fx, amb, pm.debut - 0.1, 0.28, 0.0)

    v = np.stack([voix, voix], 1) * 0.95
    mix = v + m + fx * 0.75
    # limiteur doux
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    brut = sortie.with_suffix(".brut.wav")
    sf.write(brut, mix.astype(np.float32), SR)
    # normalisation de sonie (TikTok ~ -14 LUFS, crête -1,5 dB)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(brut), "-af",
                    "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", str(SR), str(sortie)], check=True)
    brut.unlink()
    return perso_env
