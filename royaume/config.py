"""Constantes de la série."""
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ASSETS = RACINE / "assets"
RENDUS = ASSETS / "royaume3d"          # rendus Blender mis en cache
SORTIE = RACINE / "sortie_serie"
TMP = SORTIE / "tmp"
MODELES = RACINE / "modeles"
POLICE = ASSETS / "fonts" / "Fredoka.ttf"
SOUNDFONT = Path("/usr/share/sounds/sf2/FluidR3_GM.sf2")

LARGEUR, HAUTEUR, FPS = 1080, 1920, 30   # vertical 9:16
SR = 44100
DUREE_MIN, DUREE_MAX = 45.0, 60.0
TITRE = "LE SECRET DU ROYAUME OUBLIÉ"
