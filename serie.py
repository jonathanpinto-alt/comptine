#!/usr/bin/env python3
"""« Le Secret du Royaume Oublié » : génère la mini-série TikTok (4 épisodes, 9:16).

    python serie.py                     # les 4 épisodes
    python serie.py --episodes 1,3      # certains épisodes
    python serie.py --apercu 1:12.5     # une image PNG de l'épisode 1 à t = 12,5 s
    python serie.py --audio-seulement   # voix, musique, mixage et sous-titres
    python serie.py --refaire-3d        # refaire les rendus Blender (sinon en cache)
    python serie.py --4k                # ajoute une version 2160x3840 de chaque épisode
"""
import argparse
import json
import shutil
import subprocess
import sys
import time

from royaume import config as C


def duree_media(chemin):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(chemin)],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def rendus_3d(forcer=False, ech_persos=40, ech_decors=32):
    """Lance Blender pour les personnages, accessoires et décors manquants."""
    script = C.RACINE / "royaume" / "blender_royaume.py"
    taches = []
    for q in ("neo", "luna", "morgan"):
        if forcer or not (C.RENDUS / "persos" / f"meta_{q}.json").exists():
            taches.append(("persos", f"perso:{q}", ech_persos))
    if forcer or not (C.RENDUS / "props" / "medaillon.png").exists():
        taches.append(("props", "props", 48))
    for d in ("foret_nuit", "grand_arbre", "foret_interdite", "ruines", "falaise", "foret_detruite", "royaume"):
        if forcer or not (C.RENDUS / "decors" / f"decor_{d}.png").exists():
            taches.append(("decors", f"decor:{d}", ech_decors))
    if not taches:
        print("   rendus 3D déjà présents (assets/royaume3d) — --refaire-3d pour les refaire")
        return
    if not shutil.which("blender"):
        sys.exit("Blender est nécessaire (apt install blender)")
    for dossier, quoi, ech in taches:
        print(f"   Blender : {quoi}…", flush=True)
        r = subprocess.run(["blender", "-b", "--factory-startup", "-P", str(script), "--", str(C.RENDUS / dossier), quoi,
                            str(ech)], capture_output=True, text=True)
        if r.returncode != 0 or "Traceback" in r.stdout + r.stderr:
            print(r.stdout[-2000:], r.stderr[-2000:])
            sys.exit(f"échec du rendu Blender ({quoi})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--episodes", default="1,2,3,4")
    ap.add_argument("--apercu", help="EP:T — écrit une image PNG")
    ap.add_argument("--audio-seulement", action="store_true")
    ap.add_argument("--refaire-3d", action="store_true")
    ap.add_argument("--processus", type=int, default=None)
    ap.add_argument("--images", type=int, default=None, help="(test) nombre d'images à rendre")
    ap.add_argument("--4k", dest="uhd", action="store_true",
                    help="ajoute une version 2160x3840 (agrandissement Lanczos + accentuation)")
    args = ap.parse_args()

    for p in ("ffmpeg", "ffprobe", "fluidsynth", "espeak-ng"):
        if not shutil.which(p):
            sys.exit(f"programme manquant : {p} (voir README_SERIE.md)")

    from royaume import mixage, montage, musique, rendu, scenario, soustitres, voix

    C.SORTIE.mkdir(exist_ok=True)
    C.TMP.mkdir(exist_ok=True)
    print("▶ Rendus 3D (Blender)")
    rendus_3d(args.refaire_3d)
    doubleur = voix.Doubleur()

    if args.apercu:
        e, t = args.apercu.split(":")
        ep = montage.minuter(scenario.EPISODES[int(e) - 1], doubleur)
        mus, _ = musique.composer(ep, C.TMP)
        env = mixage.mixer(ep, mus, C.TMP / f"audio_ep{ep.num}.wav")
        chemin = C.SORTIE / f"apercu_ep{e}_{float(t):.1f}s.png"
        rendu.apercu(ep, float(t), env, chemin)
        print(f"   → {chemin}")
        return

    bilan = []
    for num in [int(x) for x in args.episodes.split(",")]:
        t0 = time.time()
        ep = montage.minuter(scenario.EPISODES[num - 1], doubleur)
        print(f"\n▶ Épisode {num} — {ep.titre} : {ep.duree:.1f} s, {len(ep.plans)} plans, {len(ep.lignes)} répliques")
        if not C.DUREE_MIN <= ep.duree <= C.DUREE_MAX:
            sys.exit(f"✗ durée hors cible ({C.DUREE_MIN}–{C.DUREE_MAX} s)")
        print("   musique (MIDI → FluidSynth)…", flush=True)
        mus, mid = musique.composer(ep, C.TMP)
        shutil.copy(mid, C.SORTIE / mid.name)
        audio = C.SORTIE / f"audio_ep{num}.wav"
        print("   mixage (voix, musique, effets, ambiances)…", flush=True)
        env = mixage.mixer(ep, mus, audio)
        base = C.SORTIE / f"episode_{num}_{ep.titre.lower().replace(' ', '_').replace('é', 'e')}"
        soustitres.ecrire_srt(ep, base.with_suffix(".srt"))
        soustitres.ecrire_ass(ep, base.with_suffix(".ass"))
        if args.audio_seulement:
            continue
        print("   images 1080x1920…", flush=True)
        video = base.with_suffix(".mp4")
        rendu.rendre_video(ep, env, audio, video, C.TMP / f"images_ep{num}", args.processus, args.images)
        dv = duree_media(video)
        bilan.append((num, ep.titre, dv))
        if args.uhd:
            uhd = base.parent / (base.name + "_4k.mp4")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf",
                            "scale=2160:3840:flags=lanczos,unsharp=5:5:0.6", "-c:v", "libx264", "-preset", "slow",
                            "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(uhd)],
                           check=True)
            print(f"   ✓ {uhd.name} (2160x3840)")
        print(f"   ✓ {video.name} : {dv:.1f} s ({(time.time() - t0) / 60:.1f} min)")
        shutil.rmtree(C.TMP / f"images_ep{num}", ignore_errors=True)
    for num, titre, dv in bilan:
        print(f"Épisode {num} « {titre} » : {dv:.1f} s " + ("✓" if C.DUREE_MIN <= dv <= C.DUREE_MAX + 0.5 else "✗"))


if __name__ == "__main__":
    main()
