"""Chronologie d'un épisode : durée des plans à partir des voix, ancres de temps."""
import re
from dataclasses import dataclass, field

from . import config as C
from .scenario import Plan


@dataclass
class LigneMinutee:
    qui: str
    texte: str
    debut: float          # temps absolu dans l'épisode
    fin: float
    mots: list            # Mot avec temps absolus
    voix: object
    expr: str = None
    off: bool = False


@dataclass
class PlanMinute:
    plan: Plan
    debut: float
    fin: float
    lignes: list = field(default_factory=list)
    index: int = 0

    @property
    def duree(self):
        return self.fin - self.debut

    def t(self, ancre):
        """Ancre (\"L1+0.3\", \"E0\", \"F-1\", 2.5) -> temps relatif au début du plan."""
        if isinstance(ancre, (int, float)):
            return float(ancre)
        m = re.fullmatch(r"([LEF])(\d*)([+-][\d.]+)?", ancre.replace(" ", ""))
        if not m:
            raise ValueError(f"ancre invalide : {ancre}")
        typ, num, dec = m.groups()
        dec = float(dec) if dec else 0.0
        if typ == "F":
            base = self.duree
        else:
            L = self.lignes[int(num)]
            base = (L.debut if typ == "L" else L.fin) - self.debut
        return base + dec


@dataclass
class Episode:
    num: int
    titre: str
    plans: list
    lignes: list
    duree: float


def minuter(ep, doubleur):
    plans, toutes = [], []
    t = 0.0
    for i, p in enumerate(ep["plans"]):
        pm = PlanMinute(p, t, t, index=i)
        cur = t + p.pre
        for L in p.lignes:
            v = doubleur.dire(L.qui, L.texte, L.vitesse)
            from .voix import Mot
            mots = [Mot(m.texte, cur + m.debut, cur + m.fin) for m in v.mots]
            lm = LigneMinutee(L.qui, L.texte, cur, cur + v.duree, mots, v, L.expr, L.off)
            pm.lignes.append(lm)
            toutes.append(lm)
            cur += v.duree + L.pause
        fin = max(cur + p.post, t + p.min)
        pm.fin = fin
        plans.append(pm)
        t = fin
    return Episode(ep["num"], ep["titre"], plans, toutes, t)
