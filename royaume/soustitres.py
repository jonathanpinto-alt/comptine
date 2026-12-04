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


def ecrire_srt(ep, chemin):
    out, k = [], 1
    for L in ep.lignes:
        for g in lignes_affichees(L):
            txt = " ".join(sans_balises(m.texte) for m in g)
            if L.qui in NOM_PERSO and g is lignes_affichees(L)[0]:
                pass
            out.append(f"{k}\n{_ts_srt(g[0].debut)} --> {_ts_srt(g[-1].fin + 0.15)}\n{txt}\n")
            k += 1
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
    for pm in ep.plans:
        for L in pm.lignes:
            styles = dict(zip([id(m) for m in L.mots], styles_mots(L)))
            y = int(pm.plan.st_y * 1920)
            for g in lignes_affichees(L):
                parts = []
                for m in g:
                    c = ASS_COUL.get(styles.get(id(m)))
                    mot = sans_balises(m.texte).upper()
                    dur = max(1, int(round((m.fin - m.debut) * 100)))
                    parts.append((f"{{\\c{c}}}" if c else "{\\c&H00FFFFFF&}") + f"{{\\k{dur}}}" + mot)
                txt = f"{{\\pos(540,{y})\\fad(60,80)}}" + " ".join(parts)
                lignes.append(f"Dialogue: 0,{_ts_ass(g[0].debut)},{_ts_ass(g[-1].fin + 0.2)},TikTok,{L.qui},0,0,0,,{txt}")
    chemin.write_text(tete + "\n".join(lignes) + "\n", encoding="utf-8")
