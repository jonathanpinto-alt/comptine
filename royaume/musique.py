"""Musique originale de chaque épisode, composée plan par plan (MIDI -> FluidSynth).

Tout tourne autour d'un leitmotiv, « le thème du royaume » (ré mineur), décliné
selon l'émotion du plan :
  mystere     nappe, célesta épars, cordes graves, boîte à musique
  theme       carte de titre : chœur, cuivres, timbales, cymbale
  emotion     piano en arpèges, cordes chaleureuses
  magique     célesta, harpe en glissandos, cordes aiguës
  angoisse    trémolos graves dissonants, pulsation de timbales, chœur sombre
  epique      ostinato de cordes, cuivres, timbales, chœur
  triste      piano seul et violoncelle, thème au ralenti
  sacrifice   chœur et cordes qui s'élèvent, thème en majeur
  renaissance tutti en ré majeur, harpe, célesta
  choc        coup d'orchestre puis bourdon grave
  final       bourdon, chœur dissonant, gong
"""
import random
import subprocess

import numpy as np
import pretty_midi as pm
import soundfile as sf

from . import config as C

GM = {"piano": 0, "celesta": 8, "boite": 10, "cordes": 48, "cordes_lentes": 49, "tremolo": 44, "pizz": 45,
      "harpe": 46, "timbales": 47, "choeur": 52, "voix": 53, "cuivres": 61, "cor": 60, "violoncelle": 42,
      "nappe": 89, "nappe2": 95, "flute": 73, "contrebasse": 43, "atmos": 99}

# accords (notes MIDI) — ré mineur et relatifs
ACC = {
    "Dm": [50, 57, 62, 65, 69], "Bb": [46, 53, 58, 62, 65], "Gm": [43, 50, 55, 58, 62], "A": [45, 52, 57, 61, 64],
    "F": [41, 53, 57, 60, 65], "C": [48, 55, 60, 64, 67], "Am": [45, 52, 57, 60, 64], "Eb": [51, 55, 58, 63, 67],
    "D": [50, 57, 62, 66, 69], "G": [43, 50, 55, 59, 62], "Bm": [47, 54, 59, 62, 66], "Em": [40, 52, 55, 59, 64],
    "Dsus": [50, 57, 62, 64, 69],
}
# leitmotiv : (degré MIDI, durée en temps)
THEME = [(74, 1), (69, 0.5), (77, 1.5), (76, 1), (74, 0.5), (72, 0.5), (74, 2)]
THEME_MAJ = [(74, 1), (69, 0.5), (78, 1.5), (76, 1), (74, 0.5), (73, 0.5), (74, 2)]
GAMME = [62, 64, 65, 67, 69, 70, 72, 74, 76, 77, 79, 81, 82, 84, 86]
GAMME_MAJ = [62, 64, 66, 67, 69, 71, 73, 74, 76, 78, 79, 81, 83, 85, 86]

PROGRESSIONS = {
    "mystere": (["Dm", "Bb", "Gm", "A"], 2.8),
    "theme": (["Dm", "Bb", "C", "Dm"], 0.9),
    "emotion": (["F", "C", "Dm", "Bb"], 2.2),
    "magique": (["F", "Am", "Bb", "C"], 1.8),
    "angoisse": (["Dm", "Eb", "Dm", "Eb"], 2.4),
    "epique": (["Dm", "Bb", "C", "A"], 1.2),
    "triste": (["Dm", "Bb", "F", "C"], 2.6),
    "sacrifice": (["Bb", "F", "C", "Dm", "Bb", "C", "D"], 1.6),
    "renaissance": (["D", "A", "Bm", "G"], 1.9),
    "choc": (["Dm", "Eb"], 3.0),
    "choc_fin": (["Dm", "Eb"], 3.0),
    "final": (["Dm", "Eb", "Dm"], 2.2),
}


class Partition:
    def __init__(self):
        self.midi = pm.PrettyMIDI(initial_tempo=90)
        self.inst = {}
        self.rnd = random.Random(7)

    def i(self, nom):
        if nom not in self.inst:
            if nom == "batterie":
                ins = pm.Instrument(0, is_drum=True, name=nom)
            else:
                ins = pm.Instrument(GM[nom], name=nom)
            self.inst[nom] = ins
            self.midi.instruments.append(ins)
        return self.inst[nom]

    def n(self, nom, p, t0, t1, v):
        if t1 - t0 < 0.03:
            return
        self.i(nom).notes.append(pm.Note(int(np.clip(v, 1, 127)), int(p), float(t0), float(t1)))

    def perc(self, p, t, v, d=0.3):
        self.n("batterie", p, t, t + d, v)


def env(t, t0, t1, ent=1.0, sor=1.0):
    """Facteur 0..1 : fondu d'entrée et de sortie du plan."""
    a = min(1.0, (t - t0) / ent) if ent > 0 else 1.0
    b = min(1.0, (t1 - t) / sor) if sor > 0 else 1.0
    return max(0.15, min(a, b))


def accords(prog, dur, t0, t1):
    out = []
    t, k = t0, 0
    while t < t1 - 0.05:
        out.append((prog[k % len(prog)], t, min(t + dur, t1)))
        t += dur
        k += 1
    return out


def theme(P, nom, t0, temps, v, transpo=0, maj=False, limite=None):
    t = t0
    for p, d in (THEME_MAJ if maj else THEME):
        if limite and t >= limite:
            break
        fin = t + d * temps
        if limite:
            fin = min(fin, limite)
        P.n(nom, p + transpo, t, fin * 0.98 + t * 0.02, v)
        t += d * temps
    return t


def plan_musique(P, mood, t0, t1, prochain=None):
    r = P.rnd
    prog, dur = PROGRESSIONS.get(mood, PROGRESSIONS["mystere"])
    ch = accords(prog, dur, t0, t1 + 0.4)
    T1 = t1 + 0.4                                   # léger chevauchement vers le plan suivant

    if mood == "mystere":
        for nom, t, u in ch:
            a = ACC[nom]
            P.n("nappe", a[0] + 12, t, u + 0.3, 58)
            for p in a[2:]:
                P.n("nappe", p, t, u + 0.3, 50)
            P.n("contrebasse", a[0] - 12, t, u, 62)
            P.n("cordes_lentes", a[1], t, u + 0.2, 45)
        t = t0 + 0.4
        while t < T1 - 0.3:
            P.n("celesta", r.choice(GAMME[4:]) + 12, t, t + 0.6, r.randint(38, 58))
            t += r.choice([0.55, 0.85, 1.1])
        if t1 - t0 > 4:
            theme(P, "boite", t0 + 1.0, 0.45, 50, limite=T1)

    elif mood == "theme":
        P.perc(49, t0, 110, 2)
        P.perc(57, t0 + 0.02, 90, 2)
        P.n("timbales", 38, t0, t0 + 1.5, 120)
        for nom, t, u in ch:
            a = ACC[nom]
            for p in a:
                P.n("choeur", p + 12, t, u, 85)
                P.n("cordes", p, t, u, 90)
            P.n("contrebasse", a[0] - 12, t, u, 100)
            P.n("timbales", a[0] - 12 if a[0] > 47 else a[0], t, t + 0.4, 95)
        theme(P, "cuivres", t0 + 0.1, 0.32, 105, transpo=-12, limite=T1)
        theme(P, "cordes", t0 + 0.1, 0.32, 95, limite=T1)

    elif mood == "emotion":
        for nom, t, u in ch:
            a = ACC[nom]
            P.n("cordes_lentes", a[0], t, u + 0.3, 62)
            P.n("cordes_lentes", a[2] + 12, t, u + 0.3, 50)
            P.n("violoncelle", a[0] - 12, t, u + 0.2, 60)
            arp = [a[0] + 12, a[2] + 12, a[3] + 12, a[4] + 12, a[3] + 12, a[2] + 12]
            k, x = 0, t
            while x < u - 0.05:
                P.n("piano", arp[k % len(arp)], x, x + 0.6, int(60 * env(x, t0, T1)))
                x += dur / 6
                k += 1
        if t1 - t0 > 5:
            theme(P, "flute", t0 + 1.2, 0.5, 62, transpo=-12, limite=T1 - 0.5)

    elif mood == "magique":
        for nom, t, u in ch:
            a = ACC[nom]
            for p in a[1:]:
                P.n("cordes_lentes", p + 12, t, u + 0.2, 52)
            P.n("contrebasse", a[0] - 12, t, u, 55)
            # glissando de harpe
            for k, p in enumerate(sorted(set([x + 12 * o for x in a[1:] for o in (0, 1)]))):
                P.n("harpe", p, t + k * 0.05, t + k * 0.05 + 1.2, 62)
        t = t0 + 0.2
        while t < T1 - 0.2:
            P.n("celesta", r.choice(GAMME[5:]) + 12, t, t + 0.4, r.randint(50, 72))
            t += r.choice([0.22, 0.33, 0.44])
        theme(P, "celesta", t0 + 0.6, 0.38, 70, limite=T1)

    elif mood in ("angoisse", "final"):
        P.n("tremolo", 38, t0, T1, 72)
        P.n("tremolo", 39, t0 + 0.6, T1, 55)
        P.n("choeur", 50, t0, T1, 55)
        P.n("choeur", 51, t0 + 1.0, T1, 40)
        P.n("cordes_lentes", 87, t0 + 0.5, T1, 30)       # harmonique aiguë dissonante
        P.n("atmos", 62, t0, T1, 50)
        t = t0 + 0.2
        while t < T1 - 0.3:
            P.n("timbales", 38, t, t + 0.3, int(70 + 30 * (t - t0) / max(1, T1 - t0)))
            t += 0.85
        if mood == "final":
            P.perc(52, t0 + 0.9, 110, 3)                  # cymbale chinoise
            P.n("cuivres", 38, t0 + 0.9, T1, 70)
            P.n("cuivres", 39, t0 + 1.4, T1, 60)
            theme(P, "boite", t0 + 3.0, 0.6, 55, limite=T1)

    elif mood == "epique":
        P.perc(49, t0, 105, 2)
        P.n("timbales", 38, t0, t0 + 0.8, 120)
        for nom, t, u in ch:
            a = ACC[nom]
            for p in a:
                P.n("cuivres", p, t, u, 92)
                P.n("choeur", p + 12, t, u, 80)
            P.n("contrebasse", a[0] - 12, t, u, 100)
            x = t
            while x < u - 0.02:
                P.n("cordes", a[0] + 12, x, x + 0.12, 96)          # ostinato
                P.n("cordes", a[2] + 12, x + 0.15, x + 0.27, 86)
                x += 0.3
            P.n("timbales", 38, t, t + 0.25, 110)
            P.n("timbales", 38, t + dur / 2, t + dur / 2 + 0.25, 95)
            P.perc(38, t, 70)
        theme(P, "cor", t0 + 0.3, 0.3, 100, transpo=-12, limite=T1)

    elif mood == "triste":
        for nom, t, u in ch:
            a = ACC[nom]
            P.n("cordes_lentes", a[0], t, u + 0.4, 50)
            P.n("cordes_lentes", a[3], t, u + 0.4, 42)
            P.n("violoncelle", a[0] - 12, t, u + 0.3, 62)
            P.n("piano", a[0] - 12, t, u, 55)
            P.n("piano", a[2], t + 0.4, u, 45)
            P.n("piano", a[3], t + 0.8, u, 42)
        theme(P, "piano", t0 + 0.5, 0.75, 66, limite=T1 - 0.3)

    elif mood == "sacrifice":
        for k, (nom, t, u) in enumerate(ch):
            a = ACC[nom]
            v = 50 + int(50 * k / max(1, len(ch) - 1))
            for p in a:
                P.n("choeur", p + 12, t, u + 0.3, v)
                P.n("cordes_lentes", p, t, u + 0.3, v)
            P.n("contrebasse", a[0] - 12, t, u, v)
        theme(P, "cordes", t0 + 0.8, 0.7, 95, maj=False, limite=T1)
        theme(P, "cor", t0 + 0.8, 0.7, 70, transpo=-12, limite=T1)

    elif mood == "renaissance":
        P.perc(49, t0, 95, 2)
        for nom, t, u in ch:
            a = ACC[nom]
            for p in a:
                P.n("cordes", p + 12, t, u + 0.2, 80)
                P.n("choeur", p, t, u + 0.2, 65)
            P.n("contrebasse", a[0] - 12, t, u, 85)
            for k, p in enumerate(a[1:] + [x + 12 for x in a[1:]]):
                P.n("harpe", p + 12, t + k * 0.06, t + k * 0.06 + 1.0, 66)
        theme(P, "cuivres", t0 + 0.6, 0.55, 95, transpo=-12, maj=True, limite=T1)
        theme(P, "celesta", t0 + 0.6, 0.55, 75, transpo=12, maj=True, limite=T1)

    elif mood in ("choc", "choc_fin"):
        P.perc(49, t0, 120, 3)
        P.perc(57, t0, 110, 3)
        P.n("timbales", 38, t0, t0 + 2, 127)
        for p in (38, 45, 50, 51):
            P.n("cuivres", p, t0, t0 + 0.7, 118)
            P.n("cordes", p + 12, t0, t0 + 0.7, 118)
        P.n("tremolo", 38, t0 + 0.5, T1, 75)
        P.n("tremolo", 39, t0 + 0.8, T1, 60)
        P.n("choeur", 50, t0 + 0.5, T1, 55)
        P.n("atmos", 50, t0 + 0.5, T1, 60)


def composer(episode, dossier):
    """Écrit musique_epN.mid et renvoie le signal stéréo (44,1 kHz)."""
    P = Partition()
    plans = episode.plans
    for k, pmn in enumerate(plans):
        plan_musique(P, pmn.plan.mus, pmn.debut, pmn.fin)
    # crescendo d'expression (CC11) sur les fins de plans qui mènent à une transition « flash »
    for ins in P.midi.instruments:
        if ins.is_drum:
            continue
        ins.control_changes.append(pm.ControlChange(7, 100, 0))
        ins.control_changes.append(pm.ControlChange(91, 70, 0))   # réverbération
    mid = dossier / f"musique_ep{episode.num}.mid"
    P.midi.write(str(mid))
    wav = dossier / f"musique_ep{episode.num}.wav"
    subprocess.run(["fluidsynth", "-ni", "-q", "-F", str(wav), "-r", str(C.SR), "-g", "0.6",
                    "-R", "1", "-C", "1", str(C.SOUNDFONT), str(mid)], check=True, capture_output=True)
    x, sr = sf.read(wav, dtype="float32")
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    n = int(episode.duree * C.SR) + C.SR
    if len(x) < n:
        x = np.concatenate([x, np.zeros((n - len(x), 2), np.float32)])
    return x[:n], mid
