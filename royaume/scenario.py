"""Le scénario des 4 épisodes, plan par plan.

Chaque plan décrit : le décor, la caméra, les personnages (position, taille,
expression, mouvement), les répliques, les effets visuels, la musique et les
effets sonores. La durée d'un plan est calculée à partir de la durée réelle des
voix (pre + répliques + pauses + post), avec un minimum.

Balises dans le texte des répliques (sous-titres) :
  *mot*  -> mot important (or)
  !mot!  -> danger, émotion forte (rouge)
  ^mot^  -> magie, mystère (bleu lumineux)

Temps des événements (effets, sons) : un nombre (secondes depuis le début du
plan) ou une ancre : "L2" (début de la réplique 2), "E2" (fin de la réplique 2),
"F" (fin du plan), avec un décalage facultatif : "E1+0.4", "F-1.5".

Personnages : neo, luna, morgan. x = centre (fraction de largeur), y = bas des
pieds (fraction de hauteur), h = hauteur du personnage (fraction de hauteur).
"""
from dataclasses import dataclass, field


@dataclass
class L:
    """Réplique. qui : nar | neo | luna | morgan."""
    qui: str
    texte: str
    expr: str = None          # expression du personnage pendant (et après) la réplique
    pause: float = 0.28       # silence après la réplique
    vitesse: float = None     # débit (sinon celui du personnage)
    off: bool = False         # voix hors champ (pas de bouche animée)


@dataclass
class Perso:
    nom: str
    x: float
    y: float
    h: float
    expr: str = "neutre"
    flip: bool = False        # regarde vers la gauche (sprites rendus de 3/4 vers la droite)
    pose: str = ""            # "" | "vol" (Morgan ailes ouvertes)
    anim: str = "idle"        # idle | marche | vol | tremble | assis
    vers: dict = None         # mouvement : {"x":..,"y":..,"h":..,"t0":..,"t1":..}
    entree: str = None        # fondu | haut | gauche | droite
    t_entree: object = 0.0
    sortie: object = None     # temps de sortie (fondu)
    silhouette: bool = False  # silhouette noire aux yeux brillants
    alpha: float = 1.0


@dataclass
class Plan:
    decor: str
    persos: list = field(default_factory=list)
    lignes: list = field(default_factory=list)
    cam: tuple = (1.0, 1.06, (0.5, 0.5), (0.5, 0.5))   # zoom début, zoom fin, centre début, centre fin
    fx: list = field(default_factory=list)              # (nom, t, {params})
    sfx: list = field(default_factory=list)             # (nom, t, {params})
    mus: str = "mystere"
    trans: str = "fondu"      # transition vers le plan suivant : fondu | flash | noir | coupe | souffle
    min: float = 3.0
    pre: float = 0.5
    post: float = 0.55
    teinte: tuple = None      # étalonnage (r, g, b) multiplicatif
    flou_fond: float = 0.0    # profondeur de champ (rayon de flou du décor)
    st_y: float = 0.70        # hauteur des sous-titres (fraction)
    titre: tuple = None       # carte de titre (surtitre, titre)
    fin: tuple = None         # carte de fin (titre, question)
    proche: str = None        # gros plan sur le visage de ce personnage (pour la caméra)


# ════════════════════════════════════════════════════════════  ÉPISODE 1
EP1 = dict(num=1, titre="LA RENCONTRE", plans=[
    # Accroche : la lumière bleue qui bat comme un cœur, sous les racines
    Plan("grand_arbre", cam=(1.75, 1.95, (0.63, 0.83), (0.64, 0.83)), mus="mystere", trans="flash",
         lignes=[L("nar", "Certaines ^lumières^... ne devraient jamais être *trouvées*.", pause=0.2)],
         fx=[("lumiere_bleue", 0, {"x": 0.64, "y": 0.83, "r": 0.22}), ("lucioles", 0, {"n": 30})],
         sfx=[("coeur", 0.0), ("coeur", 1.0), ("coeur", 2.0), ("coeur", 3.0), ("montee", "F", {"d": 1.6})],
         pre=0.6, post=0.5, min=3.6, teinte=(0.85, 0.95, 1.15)),
    Plan("foret_nuit", cam=(1.0, 1.08, (0.5, 0.48), (0.5, 0.5)), mus="theme", trans="fondu",
         titre=("ÉPISODE 1", "LA RENCONTRE"), min=2.7, pre=0, post=0,
         fx=[("lucioles", 0, {"n": 50}), ("etoile_filante", 1.2, {})],
         sfx=[("titre", 0.0)]),
    # Néo, seul dans la forêt enchantée
    Plan("foret_nuit", cam=(1.05, 1.18, (0.5, 0.60), (0.5, 0.64)), mus="emotion",
         persos=[Perso("neo", 0.5, 0.86, 0.34, expr="triste", anim="assis")],
         lignes=[L("nar", "Néo vivait seul, au cœur de la *forêt enchantée*."),
                 L("nar", "Chaque soir, il regardait les étoiles... en rêvant d'avoir *un ami*.", pause=0.5)],
         fx=[("lucioles", 0, {"n": 45}), ("etoile_filante", "L1+1.0", {})],
         sfx=[("soupir", "E1+0.1")], st_y=0.30),
    Plan("foret_nuit", cam=(1.55, 1.7, (0.5, 0.62), (0.52, 0.62)), mus="mystere", proche="neo",
         persos=[Perso("neo", 0.5, 0.86, 0.34, expr="triste", anim="assis")],
         lignes=[L("neo", "Hein ? C'est quoi, cette ^lumière^ ?", expr="surpris")],
         fx=[("lueur", 0.2, {"x": 1.05, "y": 0.55, "couleur": (90, 170, 255), "d": 2.5}), ("lucioles", 0, {"n": 30})],
         sfx=[("scintille", 0.2), ("oreilles", 0.35)], pre=0.8, flou_fond=6, st_y=0.80),
    # Il s'approche du grand arbre
    Plan("grand_arbre", cam=(1.0, 1.12, (0.5, 0.55), (0.5, 0.62)), mus="mystere",
         persos=[Perso("neo", 0.12, 0.95, 0.26, expr="surpris", anim="marche",
                       vers={"x": 0.34, "y": 0.93, "h": 0.27, "t0": 0, "t1": "F-0.4"})],
         lignes=[L("nar", "Une lumière bleue... qui battait comme *un cœur*.", pause=0.4)],
         fx=[("lumiere_bleue", 0, {"x": 0.64, "y": 0.83, "r": 0.16}), ("lucioles", 0, {"n": 40}), ("brume", 0, {})],
         sfx=[("pas", 0.3), ("pas", 0.8), ("pas", 1.3), ("pas", 1.8), ("pas", 2.3), ("coeur", 0.6), ("coeur", 1.6),
              ("coeur", 2.6), ("montee", "F", {"d": 2.0})], st_y=0.30),
    # Révélation : la cage
    Plan("grand_arbre", cam=(1.22, 1.32, (0.5, 0.73), (0.52, 0.73)), mus="mystere",
         persos=[Perso("luna", 0.64, 0.89, 0.17, expr="dort", anim="idle"),
                 Perso("neo", 0.30, 0.93, 0.27, expr="surpris")],
         lignes=[L("neo", "Une *cage* ?! Il y a quelqu'un là-dedans !", expr="peur")],
         fx=[("cage", 0, {"x": 0.64, "y": 0.90, "h": 0.25}), ("lumiere_bleue", 0, {"x": 0.64, "y": 0.83, "r": 0.13}),
             ("lucioles", 0, {"n": 25})],
         sfx=[("boom", 0.0), ("bourdon_magique", 0.0, {"d": 4.0})], pre=0.6, st_y=0.32),
    # Gros plan : Luna ouvre les yeux
    Plan("grand_arbre", cam=(2.3, 2.45, (0.64, 0.80), (0.64, 0.80)), mus="emotion", proche="luna",
         persos=[Perso("luna", 0.64, 0.89, 0.17, expr="dort")],
         lignes=[L("luna", "Aide-moi... s'il te plaît.", expr="triste", vitesse=0.85, pause=0.5)],
         fx=[("cage", 0, {"x": 0.64, "y": 0.90, "h": 0.25}), ("lumiere_bleue", 0, {"x": 0.64, "y": 0.83, "r": 0.10}),
             ("lucioles", 0, {"n": 15})],
         sfx=[("scintille", "L0-0.3")], pre=1.0, flou_fond=8, st_y=0.84),
    # Néo libère Luna : premier signe de son pouvoir
    Plan("grand_arbre", cam=(1.3, 1.45, (0.46, 0.73), (0.52, 0.74)), mus="epique", trans="flash",
         persos=[Perso("luna", 0.64, 0.89, 0.17, expr="triste"),
                 Perso("neo", 0.30, 0.93, 0.27, expr="colere",
                       vers={"x": 0.42, "y": 0.93, "h": 0.28, "t0": "E0", "t1": "E0+0.6"})],
         lignes=[L("neo", "Tiens bon. Je vais te *sortir de là* !", expr="colere", pause=1.6)],
         fx=[("cage", 0, {"x": 0.64, "y": 0.90, "h": 0.25, "brise": "E0+1.1"}),
             ("yeux_neo", "E0+0.3", {"d": 1.4}), ("tremble", "E0+0.5", {"d": 0.7, "a": 6}),
             ("flash", "E0+1.1", {}), ("eclats", "E0+1.1", {"x": 0.64, "y": 0.82}),
             ("lumiere_bleue", 0, {"x": 0.64, "y": 0.83, "r": 0.13})],
         sfx=[("montee", "E0+1.1", {"d": 1.2}), ("craque", "E0+0.6"), ("verre", "E0+1.1"), ("boom", "E0+1.1")],
         post=0.3, st_y=0.32),
    # Luna libérée : les ailes s'illuminent
    Plan("grand_arbre", cam=(1.25, 1.35, (0.52, 0.69), (0.52, 0.67)), mus="magique",
         persos=[Perso("luna", 0.64, 0.87, 0.18, expr="joie", anim="vol",
                       vers={"x": 0.64, "y": 0.81, "h": 0.19, "t0": 0, "t1": 1.5}),
                 Perso("neo", 0.40, 0.93, 0.28, expr="joie")],
         lignes=[L("neo", "Waouh... Tu as des ^ailes^ !", expr="joie"),
                 L("luna", "Merci... Néo.", expr="joie", pause=0.5),
                 L("neo", "Attends... comment tu connais *mon nom* ?", expr="surpris")],
         fx=[("ailes_deploie", 0, {}), ("paillettes", 0, {"x": 0.64, "y": 0.70}), ("lucioles", 0, {"n": 40})],
         sfx=[("magie", 0.0), ("ailes", 0.4)], pre=0.8, st_y=0.33),
    # « Tu n'aurais jamais dû me réveiller... »
    Plan("grand_arbre", cam=(2.1, 2.3, (0.64, 0.73), (0.64, 0.73)), mus="angoisse", proche="luna",
         persos=[Perso("luna", 0.64, 0.81, 0.19, expr="peur", anim="vol")],
         lignes=[L("luna", "Tu n'aurais jamais dû...", expr="peur", vitesse=0.8, pause=0.45),
                 L("luna", "!me réveiller!.", expr="peur", vitesse=0.75, pause=0.6)],
         fx=[("assombrir", 0, {"d": 3.0, "a": 0.35})],
         sfx=[("vent", 0.0, {"d": 5.0}), ("coeur", "E0"), ("coeur", "E0+0.8")],
         pre=0.5, flou_fond=8, st_y=0.84),
    # La silhouette apparaît derrière eux
    Plan("grand_arbre", cam=(1.12, 1.0, (0.5, 0.58), (0.5, 0.55)), mus="choc", trans="noir",
         persos=[Perso("morgan", 0.5, 0.66, 0.55, pose="vol", silhouette=True, entree="fondu", t_entree=0.6),
                 Perso("neo", 0.36, 0.95, 0.27, expr="peur", anim="tremble"),
                 Perso("luna", 0.64, 0.89, 0.18, expr="peur", anim="vol")],
         fx=[("eclair", 0.5, {}), ("assombrir", 0, {"d": 0.1, "a": 0.4}), ("yeux_silhouette", 1.2, {})],
         sfx=[("tonnerre", 0.5), ("boom", 0.6), ("drone", 0.6, {"d": 6})],
         fin=("À SUIVRE...", "Qui se cache derrière eux ? Dis-le en commentaire"), min=6.0, pre=0, post=0),
])

# ════════════════════════════════════════════════════════════  ÉPISODE 2
EP2 = dict(num=2, titre="LE SECRET", plans=[
    # Accroche : deux yeux ambrés dans le noir
    Plan("foret_interdite", cam=(1.6, 1.75, (0.5, 0.40), (0.5, 0.40)), mus="angoisse", trans="flash",
         persos=[Perso("morgan", 0.5, 0.75, 0.62, silhouette=True)],
         lignes=[L("nar", "Depuis cette nuit-là... *quelqu'un* les observait.", pause=0.3)],
         fx=[("assombrir", 0, {"d": 0.1, "a": 0.55}), ("yeux_silhouette", 0.5, {}), ("brume", 0, {})],
         sfx=[("corbeau", 0.3), ("drone", 0, {"d": 5}), ("montee", "F", {"d": 1.5})], pre=0.7, post=0.4, flou_fond=5,
         st_y=0.80),
    Plan("foret_interdite", cam=(1.0, 1.08, (0.5, 0.5), (0.5, 0.47)), mus="theme",
         titre=("ÉPISODE 2", "LE SECRET"), min=2.7, pre=0, post=0,
         fx=[("brume", 0, {}), ("lucioles", 0, {"n": 20, "couleur": (190, 120, 255)})], sfx=[("titre", 0.0)]),
    # La forêt interdite
    Plan("foret_interdite", cam=(1.1, 1.22, (0.5, 0.62), (0.5, 0.66)), mus="mystere",
         persos=[Perso("neo", 0.36, 0.90, 0.27, expr="peur", anim="marche"),
                 Perso("luna", 0.64, 0.80, 0.18, expr="neutre", anim="vol", flip=True)],
         lignes=[L("neo", "Pourquoi on l'appelle la *forêt interdite* ?", expr="peur"),
                 L("luna", "Ceux qui y entrent... n'en ressortent pas toujours.", expr="neutre", pause=0.4),
                 L("neo", "Super. Très rassurant.", expr="peur")],
         fx=[("brume", 0, {}), ("lucioles", 0, {"n": 20, "couleur": (190, 120, 255)})],
         sfx=[("pas", 0.3), ("pas", 0.9), ("pas", 1.5), ("hibou", "E0+0.2"), ("pas", "L2"), ("pas", "L2+0.6")],
         st_y=0.33),
    # Luna révèle son secret
    Plan("foret_interdite", cam=(1.45, 1.55, (0.52, 0.66), (0.52, 0.64)), mus="emotion",
         persos=[Perso("neo", 0.34, 0.90, 0.28, expr="neutre"),
                 Perso("luna", 0.66, 0.80, 0.19, expr="triste", anim="vol", flip=True)],
         lignes=[L("luna", "Néo... je dois te dire la *vérité*.", expr="triste"),
                 L("luna", "Je viens d'un royaume qui a ^disparu^... en une seule nuit.", expr="triste", pause=0.35),
                 ],
         fx=[("brume", 0, {}), ("lucioles", 0, {"n": 15, "couleur": (190, 120, 255)})],
         sfx=[("bourdon_magique", 0, {"d": 6})], st_y=0.33),
    # Gros plan sur la clé
    Plan("foret_interdite", cam=(1.0, 1.0, (0.5, 0.5), (0.5, 0.5)), mus="magique",
         lignes=[L("luna", "Et cette ^clé^... est la seule chose capable de le *retrouver*.",
                   expr="neutre", off=True, pause=0.4)],
         fx=[("assombrir", 0, {"d": 0.1, "a": 0.35}), ("cle", 0, {}), ("paillettes", 0.3, {"x": 0.5, "y": 0.45})],
         sfx=[("magie", 0.2)], flou_fond=14, st_y=0.74, pre=0.6),
    # Une voix dans les arbres
    Plan("foret_interdite", cam=(1.15, 1.25, (0.5, 0.55), (0.55, 0.5)), mus="angoisse",
         persos=[Perso("neo", 0.34, 0.90, 0.27, expr="neutre"),
                 Perso("luna", 0.62, 0.80, 0.18, expr="neutre", anim="vol", flip=True)],
         lignes=[L("morgan", "Elle ne te dit pas *tout*, petit renard.", off=True, pause=0.6)],
         fx=[("yeux_arbres", 0.4, {"x": 0.80, "y": 0.30}), ("brume", 0, {}),
             ("expr", "L0+0.3", {"qui": "neo", "expr": "peur"}), ("expr", "L0+0.5", {"qui": "luna", "expr": "peur"})],
         sfx=[("branche", 0.1), ("montee", "F", {"d": 2.2})], pre=0.6, st_y=0.70),
    # Morgan se pose
    Plan("foret_interdite", cam=(1.05, 1.12, (0.5, 0.52), (0.5, 0.55)), mus="epique",
         persos=[Perso("morgan", 0.58, 0.72, 0.50, pose="vol", expr="neutre", entree="haut", t_entree=0.0),
                 Perso("luna", 0.80, 0.86, 0.16, expr="peur", anim="vol", flip=True),
                 Perso("neo", 0.30, 0.94, 0.28, expr="colere",
                       vers={"x": 0.36, "y": 0.94, "h": 0.29, "t0": 0.6, "t1": 1.2})],
         lignes=[L("neo", "Qui es-tu ? !Reste loin d'elle! !", expr="colere"),
                 L("morgan", "Je suis *Morgan*. Et je connais la vérité sur la ^disparition du royaume^.", expr="neutre")],
         fx=[("plumes", 0.2, {"n": 18}), ("tremble", 0.3, {"d": 0.4, "a": 8}), ("brume", 0, {})],
         sfx=[("boom", 0.0), ("ailes", 0.0), ("ailes", 0.4), ("vent", 0.0, {"d": 2})], pre=1.1, st_y=0.30),
    Plan("foret_interdite", cam=(1.6, 1.7, (0.4, 0.62), (0.42, 0.62)), mus="mystere",
         persos=[Perso("morgan", 0.64, 0.86, 0.40, expr="neutre", flip=True),
                 Perso("luna", 0.30, 0.78, 0.19, expr="colere", anim="vol")],
         lignes=[L("luna", "Alors dis-la-nous !", expr="colere"),
                 L("morgan", "Certaines vérités... !détruisent! ceux qui les entendent.", expr="triste", pause=0.5)],
         fx=[("brume", 0, {})], sfx=[], flou_fond=4, st_y=0.30),
    # La phrase qui glace le sang
    Plan("foret_interdite", cam=(1.9, 2.05, (0.55, 0.50), (0.55, 0.50)), mus="angoisse", proche="morgan",
         persos=[Perso("morgan", 0.55, 0.86, 0.50, expr="colere")],
         lignes=[L("morgan", "Souviens-toi, Néo...", expr="neutre", pause=0.4),
                 L("morgan", "Celui qui a détruit ce royaume... est bien plus *proche de toi* que tu ne le crois.",
                   expr="colere", vitesse=0.9, pause=0.35)],
         fx=[("brume", 0, {}), ("assombrir", "L1", {"d": 2.0, "a": 0.3})],
         sfx=[("drone", 0, {"d": 9}), ("montee", "E1", {"d": 3.0}), ("boom", "E1")], flou_fond=8, st_y=0.80),
    # Néo regarde Luna... qui détourne le regard
    Plan("foret_interdite", cam=(1.5, 1.65, (0.5, 0.64), (0.5, 0.64)), mus="choc", trans="noir",
         persos=[Perso("neo", 0.33, 0.90, 0.28, expr="peur"),
                 Perso("luna", 0.67, 0.80, 0.19, expr="triste", anim="vol", flip=True)],
         lignes=[L("neo", "... Luna ?", expr="peur", vitesse=0.85, pause=0.3)],
         fx=[("expr", "E0+0.3", {"qui": "luna", "flip": False}), ("brume", 0, {})],
         sfx=[("coeur", 0.2), ("coeur", 0.9), ("coeur", 1.6), ("coeur", 2.3)],
         fin=("À SUIVRE...", "Qui a détruit le royaume ? Dis-le en commentaire"), min=5.8, pre=0.6, post=0,
         st_y=0.33),
])

# ════════════════════════════════════════════════════════════  ÉPISODE 3
EP3 = dict(num=3, titre="LA TRAHISON", plans=[
    # Accroche : un médaillon brisé tombe dans la poussière
    Plan("ruines", cam=(1.0, 1.0, (0.5, 0.5), (0.5, 0.5)), mus="mystere", trans="flash",
         lignes=[L("nar", "Toute trahison commence... par *un secret*.", pause=0.3)],
         fx=[("assombrir", 0, {"d": 0.1, "a": 0.3}), ("medaillon", 0, {}), ("poussiere", 1.0, {"x": 0.5, "y": 0.62})],
         sfx=[("chute", 0.0), ("metal", 1.0), ("montee", "F", {"d": 1.4})], flou_fond=12, pre=1.3, post=0.4,
         st_y=0.80),
    Plan("ruines", cam=(1.0, 1.08, (0.5, 0.5), (0.5, 0.47)), mus="theme",
         titre=("ÉPISODE 3", "LA TRAHISON"), min=2.7, pre=0, post=0,
         fx=[("lucioles", 0, {"n": 30})], sfx=[("titre", 0.0)]),
    # Néo trouve le symbole
    Plan("ruines", cam=(1.3, 1.15, (0.45, 0.68), (0.5, 0.58)), mus="mystere",
         persos=[Perso("neo", 0.38, 0.92, 0.28, expr="surpris"),
                 Perso("morgan", 0.74, 0.525, 0.30, expr="triste", flip=True, entree="fondu", t_entree="E0+0.1")],
         lignes=[L("neo", "Ce symbole... c'est le même que sur le collier de *Morgan*.", expr="surpris", pause=0.5),
                 L("morgan", "Oui. J'étais le *gardien* du royaume.", expr="triste"),
                 L("neo", "Le gardien ?!", expr="surpris")],
         fx=[("medaillon_sol", 0, {"x": 0.62, "y": 0.88}), ("lucioles", 0, {"n": 25})],
         sfx=[("ailes", "E0"), ("bourdon_magique", "E0", {"d": 4})], st_y=0.30),
    # Flash-back : la porte ouverte
    Plan("royaume", cam=(1.1, 1.25, (0.5, 0.5), (0.5, 0.45)), mus="triste", teinte=(1.0, 0.82, 0.74),
         lignes=[L("morgan", "Une nuit, une voix m'a promis... tout ce que je désirais.", off=True, pause=0.3),
                 L("morgan", "Alors j'ai ^ouvert la porte^.", off=True, vitesse=0.85, pause=0.3),
                 L("nar", "Et l'obscurité a !tout englouti!.", pause=0.6)],
         fx=[("flashback", 0, {}), ("ombre_envahit", "L1", {"d": 4.5})],
         sfx=[("grondement", "L1", {"d": 5.0}), ("souffle_noir", "L2")], st_y=0.72),
    # Néo se sent trahi
    Plan("ruines", cam=(1.4, 1.5, (0.5, 0.66), (0.5, 0.66)), mus="triste",
         persos=[Perso("neo", 0.34, 0.92, 0.28, expr="colere"),
                 Perso("luna", 0.67, 0.80, 0.19, expr="triste", anim="vol", flip=True)],
         lignes=[L("neo", "Tu le savais ?! Et tu ne m'as !rien dit! !", expr="colere"),
                 L("luna", "Attends... je voulais te *protéger* !", expr="triste"),
                 L("neo", "Je croyais que tu étais *mon amie*.", expr="triste", vitesse=0.92, pause=0.4)],
         fx=[("lucioles", 0, {"n": 15}),
             ("bouge", "E2+0.1", {"qui": "neo", "x": -0.25, "t1": "F", "flip": True})],
         sfx=[("pas", "E2+0.3"), ("pas", "E2+0.8"), ("pas", "E2+1.3")], post=1.0, st_y=0.33),
    # Seul sur la falaise
    Plan("falaise", cam=(1.0, 1.1, (0.5, 0.55), (0.5, 0.6)), mus="triste",
         persos=[Perso("neo", 0.5, 0.80, 0.22, expr="triste", anim="assis")],
         lignes=[L("nar", "Néo avait enfin trouvé *une amie*... et il venait de la !perdre!.", vitesse=0.9, pause=0.5)],
         fx=[("larmes", 0.5, {"qui": "neo"}), ("lucioles", 0, {"n": 15})],
         sfx=[("vent", 0, {"d": 7})], st_y=0.30),
    # Luna le rejoint : le pouvoir de Néo
    Plan("falaise", cam=(1.45, 1.6, (0.5, 0.66), (0.5, 0.64)), mus="emotion",
         persos=[Perso("neo", 0.40, 0.84, 0.26, expr="triste", anim="assis"),
                 Perso("luna", 0.66, 0.78, 0.17, expr="triste", anim="vol", flip=True, entree="haut")],
         lignes=[L("luna", "Seul un pouvoir pouvait ouvrir ma cage, Néo... ^Le tien^.", expr="triste", pause=0.3),
                 L("neo", "Mon pouvoir ? Moi ?", expr="surpris"),
                 L("luna", "Regarde tes yeux. Ils brillent comme ceux des ^anciens rois^.", expr="joie")],
         fx=[("yeux_neo", "L2+0.8", {"d": 3.0}), ("lucioles", 0, {"n": 20}), ("larmes", 0, {"qui": "neo", "d": 4})],
         sfx=[("ailes", 0.1), ("magie", "L2+0.8"), ("montee", "F", {"d": 2.5})], st_y=0.32),
    # CHOC : l'ombre immense
    Plan("falaise", cam=(1.05, 1.2, (0.5, 0.55), (0.5, 0.45)), mus="choc", trans="noir",
         persos=[Perso("neo", 0.36, 0.86, 0.24, expr="peur"),
                 Perso("luna", 0.62, 0.80, 0.16, expr="peur", anim="vol", flip=True),
                 Perso("morgan", 0.78, 0.50, 0.32, pose="vol", expr="colere", entree="droite", t_entree="L0-0.6",
                       flip=True)],
         lignes=[L("morgan", "!Elle est revenue! ! *Courez* !", expr="colere", vitesse=1.1, pause=0.3)],
         fx=[("ombre_geante", 0, {"d": 2.6}), ("tremble", 0.0, {"d": 6.0, "a": 10}), ("braises", 1.0, {}),
             ("engloutir", "E0+0.6", {"d": 1.6})],
         sfx=[("grondement", 0, {"d": 6}), ("rugissement", 0.5), ("explosion", 1.6), ("explosion", "E0+0.8"),
              ("boom", "E0+1.8")], pre=1.4, post=1.9, st_y=0.30),
    Plan("foret_detruite", cam=(1.15, 1.0, (0.5, 0.5), (0.5, 0.52)), mus="choc_fin", trans="noir",
         fx=[("braises", 0, {}), ("fumee", 0, {})], sfx=[("feu", 0, {"d": 5})],
         fin=("À SUIVRE...", "Néo pourra-t-il sauver ses amis ? Dis-le en commentaire"), min=4.4, pre=0, post=0),
])

# ════════════════════════════════════════════════════════════  ÉPISODE 4
EP4 = dict(num=4, titre="LE SACRIFICE", plans=[
    # Accroche : Néo à terre dans la forêt détruite
    Plan("foret_detruite", cam=(1.35, 1.5, (0.5, 0.72), (0.5, 0.70)), mus="angoisse", trans="flash",
         persos=[Perso("neo", 0.5, 0.92, 0.26, expr="cligne", anim="assis")],
         lignes=[L("nar", "Quand tout semble perdu... c'est là que naissent *les héros*.", pause=0.3)],
         fx=[("braises", 0, {}), ("fumee", 0, {}), ("ombre_haut", 0, {})],
         sfx=[("feu", 0, {"d": 5}), ("coeur", 0.4), ("coeur", 1.4), ("coeur", 2.4), ("montee", "F", {"d": 1.4})],
         pre=0.7, post=0.4, st_y=0.33),
    Plan("foret_detruite", cam=(1.0, 1.08, (0.5, 0.5), (0.5, 0.47)), mus="theme",
         titre=("ÉPISODE 4", "LE SACRIFICE"), min=2.7, pre=0, post=0,
         fx=[("braises", 0, {})], sfx=[("titre", 0.0)]),
    # Luna prisonnière de l'ombre
    Plan("foret_detruite", cam=(1.2, 1.3, (0.5, 0.62), (0.5, 0.62)), mus="angoisse",
         persos=[Perso("luna", 0.66, 0.70, 0.18, expr="peur", anim="tremble"),
                 Perso("neo", 0.32, 0.92, 0.27, expr="cligne", anim="assis")],
         lignes=[L("luna", "Néo ! !Relève-toi! !", expr="peur"),
                 L("neo", "Je ne fuirai... ^plus jamais^.", expr="colere", vitesse=0.9, pause=0.35)],
         fx=[("tentacules", 0, {"x": 0.66, "y": 0.66, "jusque": "F"}), ("braises", 0, {}), ("ombre_haut", 0, {}),
             ("expr", "E0+0.2", {"qui": "neo", "expr": "colere"}),
             ("bouge", "E0+0.3", {"qui": "neo", "y": 0.92, "t1": "E0+0.9", "anim": "idle"})],
         sfx=[("grondement", 0, {"d": 6})], st_y=0.33),
    # Le pouvoir s'éveille
    Plan("foret_detruite", cam=(1.7, 1.95, (0.5, 0.66), (0.5, 0.64)), mus="epique", trans="flash", proche="neo",
         persos=[Perso("neo", 0.5, 0.92, 0.34, expr="pouvoir")],
         lignes=[L("nar", "Le pouvoir des ^anciens rois^ s'éveillait enfin.", pause=0.8)],
         fx=[("aura", 0, {"qui": "neo"}), ("rayons", 0.5, {}), ("tremble", "E0", {"d": 1.0, "a": 7}),
             ("flash", "F-0.1", {})],
         sfx=[("pouvoir", 0.0, {"d": 4.0}), ("montee", "F", {"d": 3.0}), ("boom", "F")], flou_fond=6, st_y=0.84),
    # Combat : tous ensemble
    Plan("foret_detruite", cam=(1.0, 1.12, (0.5, 0.55), (0.5, 0.52)), mus="epique",
         persos=[Perso("neo", 0.28, 0.92, 0.26, expr="pouvoir"),
                 Perso("luna", 0.56, 0.84, 0.16, expr="colere", anim="vol"),
                 Perso("morgan", 0.80, 0.56, 0.30, pose="vol", expr="colere", flip=True, entree="droite",
                       t_entree=0.6)],
         lignes=[L("morgan", "Tous ensemble ! *Maintenant* !", expr="colere", vitesse=1.05, pause=0.3)],
         fx=[("ombre_geante", 0, {"d": 9, "fixe": True}), ("aura", 0, {"qui": "neo"}),
             ("rayon", "E0+0.2", {"de": "neo", "d": 2.4}), ("rayon", "E0+0.5", {"de": "luna", "d": 2.1, "couleur": (255, 210, 120)}),
             ("rayon", "E0+0.8", {"de": "morgan", "d": 1.8, "couleur": (255, 170, 60)}),
             ("tremble", "E0+0.2", {"d": 2.4, "a": 8}), ("braises", 0, {})],
         sfx=[("rugissement", 0.1), ("laser", "E0+0.2"), ("laser", "E0+0.5"), ("laser", "E0+0.8"),
              ("explosion", "E0+1.4")], post=2.0, st_y=0.33),
    # L'ombre contre-attaque : Morgan s'interpose
    Plan("foret_detruite", cam=(1.15, 1.3, (0.5, 0.6), (0.5, 0.6)), mus="choc_fin",
         persos=[Perso("neo", 0.30, 0.92, 0.26, expr="peur"),
                 Perso("luna", 0.52, 0.84, 0.16, expr="peur", anim="vol"),
                 Perso("morgan", 0.85, 0.50, 0.30, pose="vol", expr="colere", flip=True,
                       vers={"x": 0.70, "y": 0.66, "h": 0.36, "t0": 0.3, "t1": 1.0})],
         lignes=[L("neo", "MORGAN, !NON! !", expr="peur", vitesse=1.0, pause=0.8)],
         fx=[("ombre_geante", 0, {"fixe": True}), ("vague_noire", 0.6, {"d": 1.2}), ("flash", 1.2, {}),
             ("plumes", 1.2, {"n": 30}),
             ("ralenti", 1.2, {}), ("tremble", 1.2, {"d": 0.8, "a": 12})],
         sfx=[("souffle_noir", 0.5), ("impact", 1.2), ("sub", 1.25)], pre=1.3, post=1.0, st_y=0.33),
    # Les derniers mots de Morgan
    Plan("foret_detruite", cam=(1.55, 1.7, (0.5, 0.70), (0.5, 0.70)), mus="triste",
         persos=[Perso("morgan", 0.62, 0.90, 0.30, expr="triste_faible", flip=True),
                 Perso("neo", 0.30, 0.92, 0.26, expr="triste"),
                 Perso("luna", 0.45, 0.80, 0.15, expr="triste", anim="vol")],
         lignes=[L("morgan", "C'est moi qui ai ouvert la porte...", expr="triste_faible", vitesse=0.9, pause=0.35),
                 L("morgan", "Laisse-moi la *refermer*.", expr="triste_faible", vitesse=0.9, pause=0.45),
                 L("morgan", "Prends soin d'elle... petit ^gardien^.", expr="triste_faible", vitesse=0.88, pause=0.4)],
         fx=[("ombre_haut", 0, {}), ("larmes", 0.3, {"qui": "neo"}), ("larmes", 0.6, {"qui": "luna"}),
             ("braises", 0, {"doux": True})],
         sfx=[], st_y=0.33),
    # Morgan se sacrifie en lumière
    Plan("foret_detruite", cam=(1.2, 1.05, (0.5, 0.62), (0.5, 0.5)), mus="sacrifice",
         persos=[Perso("morgan", 0.62, 0.90, 0.30, expr="triste_faible", flip=True, sortie=2.6),
                 Perso("neo", 0.30, 0.92, 0.26, expr="triste"),
                 Perso("luna", 0.45, 0.80, 0.15, expr="triste", anim="vol")],
         lignes=[L("neo", "Merci... *Morgan*.", expr="triste", vitesse=0.8, pause=0.8)],
         fx=[("ombre_haut", 0, {}), ("dissolution", 0.4, {"qui": "morgan", "d": 2.4}), ("lumiere_or", 2.2, {"d": 3.0}),
             ("ombre_recule", 2.4, {"d": 3.0}), ("larmes", 0, {"qui": "neo"})],
         sfx=[("magie", 0.4), ("choeur", 1.0, {"d": 5}), ("souffle_noir", 3.0)], pre=3.0, post=1.0, st_y=0.33),
    Plan("foret_detruite", cam=(1.5, 1.7, (0.42, 0.66), (0.44, 0.64)), mus="epique", trans="flash",
         persos=[Perso("neo", 0.34, 0.92, 0.28, expr="pouvoir"),
                 Perso("luna", 0.58, 0.80, 0.18, expr="colere", anim="vol", flip=True)],
         lignes=[L("neo", "Pour *Morgan* !", expr="pouvoir", pause=0.6)],
         fx=[("aura", 0, {"qui": "neo"}), ("cle_levee", 0.2, {}), ("rayons", 0.5, {}), ("flash", "F-0.15", {})],
         sfx=[("pouvoir", 0, {"d": 3}), ("montee", "F", {"d": 2.0}), ("boom", "F")], post=1.0, st_y=0.33),
    # Le royaume renaît
    Plan("royaume", cam=(1.2, 1.0, (0.5, 0.62), (0.5, 0.5)), mus="renaissance", teinte=(0.9, 0.88, 0.9),
         persos=[Perso("neo", 0.36, 0.93, 0.25, expr="joie"),
                 Perso("luna", 0.62, 0.84, 0.16, expr="joie", anim="vol", flip=True)],
         lignes=[L("nar", "Et le royaume oublié... ^revit le jour^.", pause=0.4),
                 L("luna", "Tu as réussi, Néo. On est *chez nous*.", expr="joie"),
                 L("neo", "Il serait fier de nous.", expr="joie", pause=0.4)],
         fx=[("paillettes", 0, {"x": 0.5, "y": 0.4, "n": 60}), ("plume_or", "L2", {}), ("rayons_soleil", 0, {}),
             ("larmes", 0, {"qui": "luna", "d": 3})],
         sfx=[("magie", 0.1), ("oiseaux", 1.0, {"d": 7})], st_y=0.32),
    # L'œil rouge
    Plan("royaume", cam=(1.0, 1.15, (0.5, 0.4), (0.5, 0.32)), mus="final", trans="noir", teinte=(0.9, 0.88, 0.9),
         persos=[Perso("neo", 0.36, 0.93, 0.25, expr="peur"),
                 Perso("luna", 0.62, 0.84, 0.16, expr="peur", anim="vol", flip=True)],
         lignes=[L("nar", "Mais l'histoire... ne fait que !commencer!.", vitesse=0.78, pause=0.4)],
         fx=[("assombrir", 0, {"d": 2.0, "a": 0.72, "rouge": True}), ("oeil_rouge", 0.9, {})],
         sfx=[("drone", 0, {"d": 9}), ("oeil", 0.9), ("boom", 1.4)], pre=2.2, post=0.3, min=6.6,
         fin=("FIN DE LA SAISON 1", "Abonne-toi pour découvrir la suite"), st_y=0.80),
])

EPISODES = [EP1, EP2, EP3, EP4]
