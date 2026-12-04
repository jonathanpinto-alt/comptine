# 🦊 « Le Secret du Royaume Oublié » : mini-série TikTok générée par code

Une mini-série animée en 3D, en 4 épisodes de 45 à 60 secondes, au format vertical 9:16 (1080×1920, 30 i/s). Tout est produit par `python serie.py` :
- le scénario découpé en plans ;
- les voix des personnages et la voix off ;
- la musique originale ;
- les effets sonores ;
- les personnages et les décors 3D (Blender) ;
- l'animation, les effets visuels, les sous-titres dynamiques et le montage.

## Les épisodes (`sortie_serie/`)

| # | Titre | Fin de l'épisode |
|---|---|---|
| 1 | **La rencontre** | « Tu n'aurais jamais dû me réveiller… » : une silhouette aux yeux ambrés surgit derrière eux |
| 2 | **Le secret** | « Celui qui a détruit ce royaume… est bien plus proche de toi que tu ne le crois. » |
| 3 | **La trahison** | Une ombre immense se lève et engloutit la forêt |
| 4 | **Le sacrifice** | Un œil rouge géant s'ouvre dans le ciel : « L'histoire ne fait que commencer… » |

Pour chaque épisode, le dossier contient :

| Fichier | Contenu |
|---|---|
| `episode_N_<titre>.mp4` | la vidéo finale (H.264 + AAC, sonie −14 LUFS, comme le recommande TikTok) |
| `episode_N_<titre>.srt` | les sous-titres classiques |
| `episode_N_<titre>.ass` | les sous-titres karaoké, mot par mot, avec les couleurs de mise en valeur |
| `audio_epN.wav` | le mixage final (produit localement, non versionné) |
| `musique_epN.mid` | la partition (MIDI) |

Les sous-titres sont **incrustés** dans la vidéo. Les fichiers `.srt` et `.ass` servent à une autre plateforme ou à une retouche.

## Les personnages (identiques dans les 4 épisodes)

| | Apparence fixe |
|---|---|
| **Néo** | renard orange au ventre crème, oreilles à pointes brunes ; **yeux bleus lumineux** ; **écharpe bleue** fermée par une broche runique argentée |
| **Luna** | petite chatte lavande aux yeux violet et or (pupilles fendues) ; **ailes de fée lumineuses** cyan et rose ; croissant de lune sur le front ; **clé dorée** au cou |
| **Morgan** | grand corbeau noir bleuté aux yeux ambrés ; collerette de plumes argentées ; **médaillon de gardien fêlé** |

Les modèles 3D sont construits une seule fois, puis rendus dans chaque expression : neutre, joie, tristesse, peur, surprise, colère, yeux fermés, plus « pouvoir » pour Néo et « mourant » pour Morgan. Chaque expression a sa variante bouche ouverte pour la parole. Les couleurs, les accessoires et les proportions ne changent donc jamais d'un épisode à l'autre.

## Ce qui rend chaque épisode « TikTok »

- **Accroche dès la 1ʳᵉ seconde** : un plan choc, puis une carte de titre de moins de 3 s.
  - Ép. 1 : une lumière qui bat comme un cœur.
  - Ép. 2 : des yeux dans le noir.
  - Ép. 3 : un médaillon brisé qui tombe.
  - Ép. 4 : Néo à terre dans la forêt en feu.
- **Fin sur un suspense**, avec une carte « À SUIVRE… », une question pour les commentaires et un bouton « ABONNE-TOI ».
- **Sous-titres dynamiques** :
  - groupes de 2 à 4 mots en majuscules (police Fredoka) ;
  - chaque mot apparaît au moment où il est prononcé, avec un petit rebond ;
  - le nom du personnage s'affiche dans une pastille de sa couleur ;
  - les mots importants sont colorés : or pour les mots clés, rouge pour le danger, bleu lumineux pour la magie ;
  - les sous-titres sont placés hors des visages et hors de l'interface TikTok (bas et bord droit).
- **Aucun silence** : la musique, les ambiances (grillons, vent, feu, oiseaux) et les effets ne s'arrêtent jamais.
- **Musique adaptée à chaque plan**, autour d'un leitmotiv, « le thème du royaume » :
  - douce et magique pour les moments tendres ;
  - mystérieuse pour les découvertes ;
  - angoissante pour le suspense ;
  - épique pour les combats ;
  - triste pour le sacrifice ;
  - triomphale, en majeur, pour la renaissance du royaume.
- **Montées musicales** synchronisées avec les révélations (riser puis impact), et la musique qui baisse automatiquement sous les voix.
- **Effets sonores calés sur l'image** : cœur, pas, cage qui se brise, ailes, tonnerre, croassement, rugissement, rayons, explosion, chœur…
- **Mise en scène cinéma** :
  - travellings et zooms lents, gros plans sur les visages avec profondeur de champ ;
  - tremblements de caméra, ralenti ;
  - transitions en fondu, flash blanc ou noir ;
  - étalonnage par décor, bloom, vignette, grain, flash-back sépia.

## Installation

Testé sous Ubuntu 24.04 avec Python 3.13.

```bash
sudo apt install ffmpeg fluidsynth fluid-soundfont-gm espeak-ng blender
```

```bash
pip install kokoro-onnx onnx onnxruntime pyworld pretty_midi soundfile scipy numpy Pillow
```

Au premier lancement, le modèle de voix Kokoro (environ 350 Mo, licence Apache 2.0) est téléchargé dans `modeles/`. Les rendus 3D sont mis en cache dans `assets/royaume3d/`.

## Lancement

```bash
python serie.py                     # les 4 épisodes (environ 10 min par épisode sur 4 cœurs)
python serie.py --episodes 2        # un seul épisode
python serie.py --apercu 1:12.5     # une image PNG de l'épisode 1 à t = 12,5 s
python serie.py --audio-seulement   # voix, musique, mixage et sous-titres
python serie.py --refaire-3d        # refaire les modèles et décors 3D (environ 1 h)
python serie.py --4k                # ajoute une version 2160×3840 de chaque épisode (agrandissement)
```

Le script vérifie que chaque épisode dure entre 45 et 60 secondes.

## Fonctionnement

```
serie.py
royaume/
  scenario.py        les 4 épisodes, plan par plan : décor, caméra, personnages, répliques, effets, musique, sons
  voix.py            Kokoro (voix française) + WORLD : un timbre par personnage, minutage de chaque mot
  montage.py         durée des plans calée sur les voix, ancres de temps (« fin de la réplique 2 »…)
  musique.py         partition générée par plan autour du leitmotiv (MIDI → FluidSynth)
  sfx.py             effets sonores et ambiances synthétisés
  mixage.py          voix + musique baissée sous les voix + effets, sonie −14 LUFS
  blender_royaume.py personnages, accessoires et décors 3D construits par code (Blender, Eevee)
  rendu.py           composition image par image, effets, étalonnage, sous-titres, encodage
  soustitres.py      export .srt et .ass
```

### Voix

Kokoro ne propose qu'une voix française. `voix.py` donne à chaque personnage son propre timbre avec le vocodeur WORLD : hauteur, formants, intonation plus ou moins marquée, souffle et grain.
- **Narrateur** : grave et posé, avec une réverbération ample.
- **Néo** : voix jeune et vive.
- **Luna** : douce, légèrement soufflée.
- **Morgan** : très grave et rauque.

Le modèle ONNX est modifié pour exposer la durée de chaque phonème. On en déduit le début et la fin de chaque mot : les sous-titres et la bouche des personnages sont ainsi synchronisés sur la voix réelle.

### Limites

- **Résolution** : la vidéo est en 1080×1920, la résolution native de TikTok, qui recompresse de toute façon en 1080p. L'option `--4k` produit une version 2160×3840 par agrandissement (Lanczos + accentuation), sans détail supplémentaire. Un vrai rendu 4K de chaque image prendrait des dizaines d'heures sur un processeur sans carte graphique.
- **Animation** : les personnages 3D sont rendus dans chaque expression, puis animés au montage (respiration, marche, vol, bouche, clignements, battements d'ailes). C'est de l'animation « 2,5D », pas une animation squelettique image par image.
- **Voix** : elles sont synthétiques. Pour une diffusion professionnelle, on peut les remplacer par des comédiens : `voix.py` n'a besoin que d'un fichier WAV par réplique.
