"""Sous-titres : .srt (classique) et .ass (karaoké mot par mot, couleurs de mise en valeur)."""
from .rendu import NOM_PERSO, lignes_affichees, styles_mots
from .voix import sans_balises

ASS_COUL = {"*": "&H0040CEFF&", "!": "&H004646FF&", "^": "&H00FFD76E&"}


def _ts_srt(t):
    h, r = divmod(max(0, t), 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)) % 1000:03d}"


def _ts_ass(t):
    h, r = divmod(max(0, t), 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def groupes_minutes(ep):
    """(ligne, groupe, début, fin) : chaque groupe s'efface au plus tard quand le suivant apparaît."""
    tous = []
    for pm in ep.plans:
        for L in pm.lignes:
            for g in lignes_affichees(L):
                tous.append([L, g, g[0].debut, g[-1].fin + 0.2, pm])
    for i in range(len(tous) - 1):
        tous[i][3] = min(tous[i][3], tous[i + 1][2] - 0.01)
    return tous


def ecrire_srt(ep, chemin):
    out = []
    for k, (L, g, d, f, pm) in enumerate(groupes_minutes(ep), 1):
        txt = " ".join(sans_balises(m.texte) for m in g)
        out.append(f"{k}\n{_ts_srt(d)} --> {_ts_srt(f)}\n{txt}\n")
    chemin.write_text("\n".join(out), encoding="utf-8")


def ecrire_ass(ep, chemin):
    tete = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: TikTok,Fredoka,86,&H00FFFFFF,&H00FFFFFF,&H00140810,&H96000000,-1,0,0,0,100,100,0,0,1,8,4,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lignes = []
    styles = {}
    for pm in ep.plans:
        for L in pm.lignes:
            styles.update(dict(zip([id(m) for m in L.mots], styles_mots(L))))
    for L, g, d, f, pm in groupes_minutes(ep):
        y = int(pm.plan.st_y * 1920)
        parts = []
        for i, m in enumerate(g):
            c = ASS_COUL.get(styles.get(id(m)))
            mot = sans_balises(m.texte).upper()
            suivant = g[i + 1].debut if i + 1 < len(g) else m.fin
            dur = max(1, int(round((suivant - m.debut) * 100)))
            parts.append((f"{{\\c{c}}}" if c else "{\\c&H00FFFFFF&}") + f"{{\\k{dur}}}" + mot)
        txt = f"{{\\pos(540,{y})\\fad(60,80)}}" + " ".join(parts)
        lignes.append(f"Dialogue: 0,{_ts_ass(d)},{_ts_ass(f)},TikTok,{L.qui},0,0,0,,{txt}")
    chemin.write_text(tete + "\n".join(lignes) + "\n", encoding="utf-8")
