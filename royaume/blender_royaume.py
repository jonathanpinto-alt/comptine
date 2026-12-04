"""Modélisation et rendu 3D (Blender, Eevee) de la série — exécuté DANS Blender.

    blender -b --factory-startup -P royaume/blender_royaume.py -- <dossier> <quoi> [echantillons]

<quoi> : perso:neo | perso:luna | perso:morgan | props | decor:<nom> | test:<perso>:<expr>

Tout est construit par code (ellipsoïdes, cônes, courbes, déplacements de bruit),
avec des matériaux doux (subsurface, légère texture de fourrure), des yeux
brillants à reflets et un éclairage cinéma (lumière principale, contre-jour bleu
lunaire). Les personnages sont rendus sur fond transparent, une image par
expression (et une variante « bouche ouverte » pour la parole). Les positions
des yeux, de la bouche, du cou… sont exportées dans un JSON pour les effets.
"""
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector

D2R = math.pi / 180


# ═══════════════════════════════════════════════════════════════  outils
def lin(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


_M = {}


def mat(nom, couleur, rough=0.5, sss=0.0, coat=0.0, em=0.0, metal=0.0, fourrure=0.0, alpha=1.0,
        em_couleur=None, sheen=0.0, spec=0.5):
    cle = (nom, couleur, rough, sss, coat, em, metal, fourrure, alpha, em_couleur, sheen)
    if cle in _M:
        return _M[cle]
    m = bpy.data.materials.new(nom)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(couleur)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = spec
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.45, 0.25)
        b.inputs["Subsurface Scale"].default_value = 0.06
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.12
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Roughness"].default_value = 0.4
    if em:
        b.inputs["Emission Color"].default_value = lin(em_couleur or couleur)
        b.inputs["Emission Strength"].default_value = em
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        m.blend_method = "BLEND"
        m.shadow_method = "NONE"
        m.show_transparent_back = False
    if fourrure:
        # micro-relief de fourrure : bruit fin étiré + variation de teinte
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (60, 60, 14)
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 3.0
        nz.inputs["Detail"].default_value = 8
        nz.inputs["Roughness"].default_value = 0.65
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = fourrure
        bump.inputs["Distance"].default_value = 0.02
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["Factor"].default_value = 0.0
        ramp = nt.nodes.new("ShaderNodeMapRange")
        ramp.inputs["From Min"].default_value = 0.35
        ramp.inputs["From Max"].default_value = 0.65
        ramp.inputs["To Min"].default_value = 0.0
        ramp.inputs["To Max"].default_value = 0.35
        nt.links.new(nz.outputs["Fac"], ramp.inputs["Value"])
        nt.links.new(ramp.outputs["Result"], mix.inputs["Factor"])
        c = lin(couleur)
        mix.inputs[6].default_value = c
        mix.inputs[7].default_value = tuple(min(1, x * 1.35 + 0.02) for x in c[:3]) + (1,)
        nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    _M[cle] = m
    return m


def lisse(o, niv=0):
    for p in o.data.polygons:
        p.use_smooth = True
    if niv:
        md = o.modifiers.new("sub", "SUBSURF")
        md.levels = md.render_levels = niv


def ell(nom, loc, r, m, rot=(0, 0, 0), seg=40):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=1, location=loc)
    o = bpy.context.object
    o.name = nom
    o.scale = r if isinstance(r, (tuple, list)) else (r, r, r)
    o.rotation_euler = [a * D2R for a in rot]
    lisse(o)
    o.data.materials.append(m)
    return o


def cone(nom, loc, r1, r2, h, m, rot=(0, 0, 0), sommets=40):
    bpy.ops.mesh.primitive_cone_add(vertices=sommets, radius1=r1, radius2=r2, depth=h, location=loc)
    o = bpy.context.object
    o.name = nom
    o.rotation_euler = [a * D2R for a in rot]
    lisse(o)
    o.data.materials.append(m)
    return o


def cyl(nom, loc, r, h, m, rot=(0, 0, 0), sommets=32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=sommets, radius=r, depth=h, location=loc)
    o = bpy.context.object
    o.name = nom
    o.rotation_euler = [a * D2R for a in rot]
    lisse(o)
    o.data.materials.append(m)
    return o


def tore(nom, loc, R, r, m, rot=(0, 0, 0), maj=48, mino=16):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=maj, minor_segments=mino,
                                     location=loc)
    o = bpy.context.object
    o.name = nom
    o.rotation_euler = [a * D2R for a in rot]
    lisse(o)
    o.data.materials.append(m)
    return o


def boite(nom, loc, dims, m, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = nom
    o.scale = dims
    o.rotation_euler = [a * D2R for a in rot]
    md = o.modifiers.new("b", "BEVEL")
    md.width = min(dims) * 0.15
    md.segments = 3
    o.data.materials.append(m)
    return o


def courbe(nom, pts, rayon, m, rayons=None, res=24, fermee=False):
    """Tube lisse le long de points (x, y, z) ; rayons : facteur par point."""
    cu = bpy.data.curves.new(nom, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = rayon
    cu.bevel_resolution = 6
    cu.resolution_u = res
    cu.use_fill_caps = True
    sp = cu.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (*p, 1)
        if rayons:
            sp.points[i].radius = rayons[i]
    sp.use_endpoint_u = True
    sp.order_u = min(4, len(pts))
    sp.use_cyclic_u = fermee
    o = bpy.data.objects.new(nom, cu)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(m)
    return o


def bosseler(o, force=0.15, taille=0.6, seed=0, niv=2):
    """Déforme un objet avec un bruit (feuillages, rochers organiques)."""
    if niv:
        md = o.modifiers.new("sub", "SUBSURF")
        md.levels = md.render_levels = niv
    t = bpy.data.textures.new(f"tx{seed}{o.name}", "CLOUDS")
    t.noise_scale = taille
    t.noise_depth = 2
    md = o.modifiers.new("disp", "DISPLACE")
    md.texture = t
    md.strength = force
    md.texture_coords = "GLOBAL"
    o.location.x += seed * 0.0001
    return o


def surf(c, r, az, el, retrait=0.0):
    """Point et normale sur un ellipsoïde (az = 0 : face avant -Y ; az > 0 vers +X)."""
    a, e = az * D2R, el * D2R
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    p = Vector((c[0] + d.x * r[0], c[1] + d.y * r[1], c[2] + d.z * r[2]))
    n = Vector((d.x / r[0], d.y / r[1], d.z / r[2])).normalized()
    return p - n * retrait, n


def oriente(o, n, roll=0.0):
    q = n.to_track_quat("-Y", "Z")
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = q @ Euler((0, roll * D2R, 0)).to_quaternion()


def vide(nom, loc=(0, 0, 0)):
    o = bpy.data.objects.new(nom, None)
    o.location = loc
    bpy.context.collection.objects.link(o)
    return o


def enfant(o, parent):
    o.parent = parent
    return o


def demi_sphere(nom, R, m, seg=40):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=R)
    o = bpy.context.object
    o.name = nom
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0),
                           plane_no=(0, 0, 1), clear_inner=True)
    bm.to_mesh(o.data)
    bm.free()
    lisse(o)
    md = o.modifiers.new("ep", "SOLIDIFY")
    md.thickness = R * 0.08
    o.data.materials.append(m)
    return o


def vider_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _M.clear()


# ═══════════════════════════════════════════════════════════  scène et rendu
def reglages(largeur, hauteur, ech=48, transparent=True, expo=0.0, look="AgX - Medium High Contrast"):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = largeur
    sc.render.resolution_y = hauteur
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = transparent
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    ee = sc.eevee
    ee.taa_render_samples = ech
    ee.use_gtao = True
    ee.gtao_distance = 0.6
    ee.use_bloom = True
    ee.bloom_threshold = 0.9
    ee.bloom_intensity = 0.06
    ee.bloom_radius = 5
    ee.use_soft_shadows = True
    ee.shadow_cube_size = "1024"
    ee.shadow_cascade_size = "2048"
    ee.use_ssr = True
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = look
    except TypeError:
        pass
    sc.view_settings.exposure = expo
    if sc.world is None:
        sc.world = bpy.data.worlds.new("monde")
    return sc


def monde(couleur, force=1.0, haut=None, brume=None, densite=0.02):
    w = bpy.context.scene.world
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    if brume:
        vol = nt.nodes.new("ShaderNodeVolumePrincipled")
        vol.inputs["Color"].default_value = lin(brume)
        vol.inputs["Density"].default_value = densite
        vol.inputs["Anisotropy"].default_value = 0.3
        nt.links.new(vol.outputs[0], nt.nodes["World Output"].inputs["Volume"])
        ee = bpy.context.scene.eevee
        ee.volumetric_start = 0.5
        ee.volumetric_end = 120
        ee.volumetric_tile_size = "8"
        ee.volumetric_samples = 48
        ee.use_volumetric_lights = True
    if haut:
        # dégradé vertical du ciel
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        nt.links.new(tc.outputs["Generated"], sep.inputs[0])
        nt.links.new(sep.outputs["Z"], ramp.inputs[0])
        ramp.color_ramp.elements[0].position = 0.45
        ramp.color_ramp.elements[0].color = lin(couleur)
        ramp.color_ramp.elements[1].position = 0.75
        ramp.color_ramp.elements[1].color = lin(haut)
        nt.links.new(ramp.outputs[0], bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = lin(couleur)
    bg.inputs["Strength"].default_value = force


def lumiere(nom, typ, loc, rot, energie, couleur="#ffffff", taille=1.0, ombre=True):
    ld = bpy.data.lights.new(nom, typ)
    ld.energy = energie
    ld.color = lin(couleur)[:3]
    if typ == "AREA":
        ld.size = taille
    elif typ in ("POINT", "SPOT"):
        ld.shadow_soft_size = taille
    elif typ == "SUN":
        ld.angle = taille * D2R
    ld.use_shadow = ombre
    o = bpy.data.objects.new(nom, ld)
    o.location = loc
    o.rotation_euler = [a * D2R for a in rot]
    bpy.context.collection.objects.link(o)
    return o


def camera(loc, rot, ortho=None, focale=35, cible=None, capteur_vertical=False):
    cd = bpy.data.cameras.new("cam")
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    else:
        cd.lens = focale
    if capteur_vertical:
        cd.sensor_fit = "VERTICAL"
    o = bpy.data.objects.new("cam", cd)
    o.location = loc
    o.rotation_euler = [a * D2R for a in rot]
    bpy.context.collection.objects.link(o)
    bpy.context.scene.camera = o
    if cible is not None:
        d = Vector(cible) - Vector(loc)
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = d.to_track_quat("-Z", "Y")
    return o


def rendre(chemin):
    bpy.context.scene.render.filepath = str(chemin)
    bpy.ops.render.render(write_still=True)


def eclairage_perso(rim="#7fb2ff", rim_force=1000, cle="#fff1e0", cle_force=900):
    lumiere("cle", "AREA", (-4.5, -6, 6.5), (55, 0, -35), cle_force, cle, taille=5)
    lumiere("remplissage", "AREA", (5, -5, 2.5), (75, 0, 45), 180, "#c8d8ff", taille=6, ombre=False)
    lumiere("contre", "AREA", (3.5, 5, 5.5), (-55, 0, 145), rim_force, rim, taille=3)
    lumiere("contre2", "AREA", (-4, 5, 4), (-60, 0, -140), rim_force * 0.5, rim, taille=3, ombre=False)
    monde("#28304a", 0.6)


# ═══════════════════════════════════════════════════════════  expressions
# paupière (0 ouvert … 1 fermé), inclinaison paupière/sourcil (+ : colère, - : tristesse),
# hauteur des sourcils, bouche, taille des pupilles, éclat des iris
EXPRESSIONS = {
    "neutre":        dict(lid=0.04, incl=0, sh=0.0, bouche="sourire_doux", pup=1.0, eclat=1.0),
    "joie":          dict(lid=0.05, incl=-4, sh=0.05, bouche="sourire", pup=1.12, eclat=1.2),
    "triste":        dict(lid=0.30, incl=-20, sh=0.03, bouche="triste", pup=1.05, eclat=0.9),
    "peur":          dict(lid=0.0, incl=-14, sh=0.10, bouche="peur", pup=0.72, eclat=1.0),
    "surpris":       dict(lid=0.0, incl=-3, sh=0.14, bouche="o", pup=0.85, eclat=1.1),
    "colere":        dict(lid=0.22, incl=20, sh=-0.03, bouche="serre", pup=0.9, eclat=1.2),
    "cligne":        dict(lid=1.0, incl=0, sh=0.0, bouche="sourire_doux", pup=1.0, eclat=1.0),
    "dort":          dict(lid=1.0, incl=-6, sh=0.0, bouche="plat", pup=1.0, eclat=1.0),
    "pouvoir":       dict(lid=0.12, incl=16, sh=0.0, bouche="serre", pup=0.8, eclat=6.0),
    "triste_faible": dict(lid=0.55, incl=-16, sh=0.0, bouche="triste", pup=1.0, eclat=0.6),
}
OUVERTES = {"sourire_doux": "parle", "sourire": "rire", "triste": "parle_triste", "peur": "cri",
            "o": "o_grand", "serre": "crie", "plat": "parle"}


def expression(nom):
    parle = nom.endswith("_parle")
    base = nom[:-6] if parle else nom
    e = dict(EXPRESSIONS[base])
    if parle:
        e["bouche"] = OUVERTES[e["bouche"]]
    return e


def oeil(nom, c, r, az, el, R, iris, pupille, lid_mat, e, cote, glow=1.0, fente=False, iris2=None,
         ecrase=0.62):
    """Œil de dessin animé : globe, iris (lumineux), pupille, reflets, paupière."""
    p, n = surf(c, r, az, el, retrait=R * 0.30)
    piv = vide(nom, p)
    oriente(piv, n)
    blanc = mat("blanc_oeil", "#f7f4f0", rough=0.15, coat=1.0)
    g = ell(nom + "_globe", (0, 0, 0), (R, R * ecrase, R * 1.05), blanc)
    enfant(g, piv)
    ir = ell(nom + "_iris", (0, -R * 0.44, 0), (R * 0.80, R * 0.24, R * 0.84),
             mat("iris_" + iris, iris, rough=0.2, coat=1.0, em=0.35 * glow * e["eclat"]))
    enfant(ir, piv)
    if iris2:
        i2 = ell(nom + "_iris2", (0, -R * 0.52, -R * 0.08), (R * 0.52, R * 0.16, R * 0.52),
                 mat("iris2_" + iris2, iris2, rough=0.2, em=0.5 * glow * e["eclat"]))
        enfant(i2, piv)
    ps = R * 0.40 * e["pup"]
    pu = ell(nom + "_pup", (0, -R * 0.60, 0), (ps * (0.42 if fente else 1), ps * 0.3, ps * (1.45 if fente else 1)),
             mat("pupille", "#06070c", rough=0.1, coat=1.0))
    enfant(pu, piv)
    refl = mat("reflet", "#ffffff", em=6.0)
    enfant(ell(nom + "_r1", (-R * 0.26 * cote, -R * 0.66, R * 0.30), R * 0.17, refl), piv)
    enfant(ell(nom + "_r2", (R * 0.22 * cote, -R * 0.66, -R * 0.24), R * 0.08, refl), piv)
    # paupière : demi-sphère qui pivote autour de l'axe horizontal de l'œil
    lid = demi_sphere(nom + "_lid", R * 1.07, lid_mat)
    lid.scale = (1.0, ecrase * 1.06, 1.05)
    ang = -80 + e["lid"] * 172
    lid.rotation_euler = (ang * D2R, -e["incl"] * cote * D2R, 0)
    enfant(lid, piv)
    return piv


def sourcil(nom, c, r, az, el, long, m, e, cote):
    p, n = surf(c, r, az, el + e["sh"] * 60, retrait=-0.01)
    o = ell(nom, p, (long, long * 0.28, long * 0.26), m)
    oriente(o, n, roll=e["incl"] * 1.4 * cote)
    return o


def bouche(nom, p, n, larg, e, roll=0.0, interieur="#5a1424", langue="#ff7d95"):
    """Bouche sur une surface : trait (fermée) ou cavité avec langue (ouverte)."""
    piv = vide(nom, p)
    oriente(piv, n, roll)
    b = e["bouche"]
    trait = mat("trait_bouche", "#2a1416", rough=0.4)
    if b in ("sourire_doux", "sourire", "triste", "plat", "serre"):
        k = {"sourire_doux": 0.35, "sourire": 0.6, "triste": -0.45, "plat": 0.0, "serre": -0.15}[b]
        w = larg * (1.15 if b == "sourire" else 0.9)
        pts = [(-w, 0, w * k * 0.9), (-w * 0.5, -0.01, w * k * 0.15), (0, -0.015, 0), (w * 0.5, -0.01, w * k * 0.15),
               (w, 0, w * k * 0.9)]
        o = courbe(nom + "_t", pts, larg * 0.07, trait)
        enfant(o, piv)
        return piv
    forme = {"parle": (0.55, 0.42, 0.0), "rire": (0.85, 0.62, 0.12), "parle_triste": (0.5, 0.36, -0.08),
             "cri": (0.55, 0.72, 0.0), "o": (0.36, 0.42, 0.0), "o_grand": (0.42, 0.62, 0.0),
             "crie": (0.8, 0.5, -0.05), "peur": (0.5, 0.35, 0.0)}[b]
    lx, lz, dz = forme
    cav = ell(nom + "_cav", (0, 0.0, dz * larg), (larg * lx, larg * 0.25, larg * lz),
              mat("cavite", interieur, rough=0.6))
    enfant(cav, piv)
    lg = ell(nom + "_langue", (0, -larg * 0.10, dz * larg - larg * lz * 0.55), (larg * lx * 0.7, larg * 0.18, larg * lz * 0.42),
             mat("langue", langue, rough=0.4, sss=0.2))
    enfant(lg, piv)
    if b in ("rire", "crie"):
        dents = ell(nom + "_dents", (0, -larg * 0.06, dz * larg + larg * lz * 0.72), (larg * lx * 0.8, larg * 0.12, larg * lz * 0.2),
                    mat("dents", "#fbf8f2", rough=0.2))
        enfant(dents, piv)
    return piv


# ═══════════════════════════════════════════════════════════  NÉO (renard)
def neo(e, rot=16):
    orange = mat("neo_fourrure", "#ef7a22", rough=0.62, sss=0.12, fourrure=0.35, sheen=0.4)
    creme = mat("neo_creme", "#fff3e2", rough=0.65, sss=0.15, fourrure=0.3, sheen=0.4)
    brun = mat("neo_brun", "#4a2a1f", rough=0.6, fourrure=0.3, sheen=0.3)
    nez = mat("neo_nez", "#1a1012", rough=0.15, coat=1.0)
    rose = mat("neo_rose", "#ffb3a1", rough=0.5, sss=0.3)
    echarpe = mat("neo_echarpe", "#2a62ff", rough=0.55, sheen=0.6, fourrure=0.2)
    argent = mat("neo_argent", "#dfe7ff", rough=0.2, metal=1.0)
    rune = mat("neo_rune", "#7fd4ff", em=8.0)
    objs = []
    A = objs.append
    # corps assis
    A(ell("corps", (0, 0.05, 0.95), (0.70, 0.62, 0.86), orange))
    A(ell("ventre", (0, -0.30, 0.92), (0.46, 0.38, 0.62), creme))
    A(ell("cuisse_g", (-0.48, -0.05, 0.42), (0.36, 0.48, 0.38), orange))
    A(ell("cuisse_d", (0.48, -0.05, 0.42), (0.36, 0.48, 0.38), orange))
    A(ell("patte_ar_g", (-0.52, -0.42, 0.10), (0.22, 0.30, 0.12), brun))
    A(ell("patte_ar_d", (0.52, -0.42, 0.10), (0.22, 0.30, 0.12), brun))
    A(ell("patte_g", (-0.24, -0.46, 0.34), (0.17, 0.18, 0.38), orange))
    A(ell("patte_d", (0.24, -0.46, 0.34), (0.17, 0.18, 0.38), orange))
    A(ell("pied_g", (-0.22, -0.56, 0.08), (0.17, 0.2, 0.11), brun))
    A(ell("pied_d", (0.22, -0.56, 0.08), (0.17, 0.2, 0.11), brun))
    # queue touffue (vers la droite, remonte derrière)
    pts = [(0.3, 0.45, 0.25), (0.85, 0.55, 0.30), (1.15, 0.35, 0.75), (1.1, 0.15, 1.3), (0.85, 0.05, 1.6)]
    q = courbe("queue", pts, 0.34, orange, rayons=[0.5, 0.95, 1.05, 0.85, 0.45])
    A(q)
    A(ell("queue_bout", (0.86, 0.05, 1.62), (0.2, 0.2, 0.26), creme, rot=(0, -25, 0)))
    # tête
    H = (0, -0.10, 2.05)
    Hr = (0.80, 0.70, 0.68)
    A(ell("tete", H, Hr, orange))
    A(ell("joue_g", (-0.50, -0.36, 1.78), (0.30, 0.26, 0.24), creme, rot=(0, 0, 25)))
    A(ell("joue_d", (0.50, -0.36, 1.78), (0.30, 0.26, 0.24), creme, rot=(0, 0, -25)))
    A(ell("museau_haut", (0, -0.62, 1.92), (0.26, 0.50, 0.22), orange, rot=(-6, 0, 0)))
    A(ell("museau", (0, -0.70, 1.80), (0.27, 0.48, 0.20), creme, rot=(-4, 0, 0)))
    A(ell("nez", (0, -1.17, 1.92), (0.10, 0.08, 0.075), nez))
    A(ell("nez_refl", (-0.03, -1.23, 1.95), 0.022, mat("reflet_nez", "#ffffff", em=3)))
    # oreilles
    for s in (-1, 1):
        o = cone("oreille", (0.46 * s, -0.02, 2.75), 0.30, 0.02, 0.78, orange, rot=(-8, 18 * s, 0))
        A(o)
        A(cone("oreille_bout", (0.585 * s, -0.04, 3.08), 0.115, 0.01, 0.22, brun, rot=(-8, 18 * s, 0)))
        A(cone("oreille_int", (0.44 * s, -0.17, 2.70), 0.19, 0.01, 0.56, creme, rot=(-10, 18 * s, 0)))
    # yeux, sourcils
    for s in (-1, 1):
        oeil(f"oeil{s}", H, Hr, 34 * s, 14, 0.29, "#1f86ff", 1.0, orange, e, s, glow=1.8, iris2="#6fd8ff")
        A(sourcil(f"sourcil{s}", H, Hr, 34 * s, 40, 0.12, brun, e, s))
    # bouche sous le nez
    p, n = surf((0, -0.70, 1.80), (0.27, 0.48, 0.20), 0, -38, retrait=0.01)
    bouche("bouche", p, n, 0.21, e)
    # écharpe bleue + broche runique
    ech = tore("echarpe", (0, -0.12, 1.46), 0.58, 0.13, echarpe, rot=(8, 0, 0))
    ech.scale = (1, 1, 0.72)
    pan = courbe("echarpe_pan", [(0.22, -0.62, 1.42), (0.3, -0.68, 1.2), (0.26, -0.62, 0.98)], 0.11, echarpe,
                 rayons=[1, 0.95, 0.8])
    A(pan)
    A(tore("broche", (-0.24, -0.66, 1.44), 0.08, 0.025, argent, rot=(80, 0, 0)))
    A(ell("broche_rune", (-0.24, -0.68, 1.44), (0.045, 0.02, 0.045), rune))
    return dict(tete=H, hr=Hr, oeil_az=30, oeil_el=10, bouche=p, cou=(-0.24, -0.66, 1.44), rot=rot, haut=3.25)


# ═══════════════════════════════════════════════════════════  LUNA (chat ailé)
def luna(e, rot=16, ailes=False, corps=True):
    fourr = mat("luna_fourrure", "#e2d8ff", rough=0.6, sss=0.15, fourrure=0.3, sheen=0.5)
    violet = mat("luna_violet", "#8a68e6", rough=0.6, sss=0.1, fourrure=0.3, sheen=0.4)
    blanc = mat("luna_blanc", "#fbf8ff", rough=0.65, sss=0.15, fourrure=0.3, sheen=0.5)
    rose = mat("luna_rose", "#ffb0d0", rough=0.5, sss=0.3)
    ruban = mat("luna_ruban", "#1f2a6b", rough=0.5, sheen=0.5)
    or_ = mat("or", "#ffcf5a", rough=0.18, metal=1.0)
    gemme = mat("gemme_bleue", "#44c8ff", rough=0.05, em=5.0)
    lune = mat("luna_lune", "#4fe0ff", em=6.0)
    info = dict(rot=rot, haut=3.3)
    if corps:
        A = lambda o: o
        A(ell("corps", (0, 0.05, 0.85), (0.56, 0.5, 0.74), fourr))
        A(ell("ventre", (0, -0.26, 0.82), (0.36, 0.3, 0.52), blanc))
        for s in (-1, 1):
            A(ell("cuisse", (0.38 * s, -0.02, 0.36), (0.30, 0.40, 0.32), fourr))
            A(ell("patte", (0.18 * s, -0.40, 0.28), (0.12, 0.13, 0.30), fourr))
            A(ell("pied", (0.18 * s, -0.48, 0.07), (0.14, 0.17, 0.09), blanc))
        # queue fine, ondulante, bout lumineux
        q = courbe("queue", [(-0.2, 0.45, 0.2), (-0.8, 0.6, 0.3), (-1.0, 0.4, 0.9), (-0.8, 0.3, 1.4), (-0.95, 0.2, 1.75)],
                   0.12, fourr, rayons=[1, 0.9, 0.85, 0.8, 0.7])
        A(ell("queue_bout", (-0.96, 0.2, 1.82), 0.13, mat("luna_bout", "#bff4ff", em=4.0)))
        H = (0, -0.05, 1.98)
        Hr = (0.78, 0.68, 0.66)
        A(ell("tete", H, Hr, fourr))
        A(ell("museau", (0, -0.60, 1.80), (0.30, 0.18, 0.18), blanc))
        A(ell("nez", (0, -0.76, 1.88), (0.07, 0.04, 0.05), rose))
        for s in (-1, 1):
            A(cone("oreille", (0.46 * s, 0.0, 2.62), 0.30, 0.03, 0.62, fourr, rot=(-6, 22 * s, 0)))
            A(cone("oreille_int", (0.44 * s, -0.12, 2.58), 0.18, 0.01, 0.44, rose, rot=(-8, 22 * s, 0)))
            A(cone("oreille_bout", (0.565 * s, -0.02, 2.86), 0.11, 0.01, 0.18, violet, rot=(-6, 22 * s, 0)))
            # moustaches
            for k in range(2):
                A(courbe("moust", [(0.18 * s, -0.66, 1.82 - 0.05 * k), (0.5 * s, -0.68, 1.84 - 0.08 * k),
                                   (0.8 * s, -0.6, 1.88 - 0.14 * k)], 0.008, mat("moust", "#ffffff", rough=0.3)))
            oeil(f"oeil{s}", H, Hr, 31 * s, 8, 0.26, "#8b5cff", 1.0, fourr, e, s, glow=1.2, fente=True,
                 iris2="#ffc23d")
            sourcil(f"sourcil{s}", H, Hr, 31 * s, 34, 0.11, violet, e, s)
        # croissant de lune lumineux sur le front
        cr = tore("croissant", (0, -0.60, 2.36), 0.12, 0.028, lune, rot=(80, 0, 0))
        bpy.context.view_layer.objects.active = cr
        cache = ell("cache_lune", (0.06, -0.66, 2.39), (0.1, 0.06, 0.1), fourr)
        md = cr.modifiers.new("cut", "BOOLEAN")
        md.object = cache
        md.operation = "DIFFERENCE"
        cache.hide_render = True
        p, n = surf((0, -0.60, 1.80), (0.30, 0.18, 0.18), 0, -40, retrait=0.0)
        bouche("bouche", p, n, 0.13, e)
        # ruban et clé dorée
        tore("ruban", (0, -0.08, 1.42), 0.46, 0.06, ruban, rot=(10, 0, 0))
        K = (0, -0.56, 1.22)
        tore("cle_anneau", (K[0], K[1], K[2] + 0.08), 0.07, 0.022, or_, rot=(80, 0, 0))
        cyl("cle_tige", (K[0], K[1] - 0.01, K[2] - 0.08), 0.022, 0.24, or_, rot=(-10, 0, 0))
        boite("cle_dent", (K[0] + 0.05, K[1] - 0.04, K[2] - 0.17), (0.07, 0.03, 0.035), or_, rot=(-10, 0, 0))
        ell("cle_gemme", (K[0], K[1] - 0.04, K[2] + 0.08), 0.035, gemme)
        info.update(tete=H, hr=Hr, oeil_az=31, oeil_el=8, bouche=p, cou=K)
    if ailes:
        # ailes de fée translucides, nervures lumineuses
        aile = mat("aile", "#8fe4ff", rough=0.2, em=3.5, em_couleur="#7fd8ff")
        aile2 = mat("aile2", "#ffb8f0", rough=0.2, em=3.5, em_couleur="#ff9fe8")
        nerv = mat("nervure", "#e8fbff", em=6.0)
        for s in (-1, 1):
            for k, (ang, L, W, z) in enumerate([(35, 1.55, 0.62, 1.55), (-10, 1.1, 0.45, 1.05)]):
                o = ell("aile", (0, 0, 0), (L * 0.5, 0.02, W * 0.5), aile)
                o.location = (s * (0.25 + L * 0.42 * math.cos(ang * D2R)), 0.45, z + L * 0.42 * math.sin(ang * D2R))
                o.rotation_euler = (0, -ang * s * D2R, s * -12 * D2R)
                o2 = ell("aile_bout", (0, 0, 0), (L * 0.22, 0.025, W * 0.3), aile2)
                o2.location = (s * (0.25 + L * 0.72 * math.cos(ang * D2R)), 0.44, z + L * 0.72 * math.sin(ang * D2R))
                o2.rotation_euler = o.rotation_euler
                c = courbe("nerv", [(0, 0, 0), (L * 0.45, 0, W * 0.05), (L * 0.92, 0, 0)], 0.012, nerv)
                c.location = (s * 0.25, 0.44, z)
                c.rotation_euler = (0, -ang * s * D2R if s > 0 else (180 - ang) * D2R, s * -12 * D2R)
                if s < 0:
                    c.rotation_euler = (0, (180 + ang) * D2R, 12 * D2R)
        info.update(attache=(0, 0.45, 1.3))
    return info


# ═══════════════════════════════════════════════════════════  MORGAN (corbeau)
def morgan(e, rot=34, vol=False):
    e = dict(e)
    e["lid"] = max(e["lid"], 0.24)            # regard plus sombre, paupières mi-closes
    e["incl"] = e["incl"] + 6
    plume = mat("morgan_plume", "#1b1e2e", rough=0.5, coat=0.25, metal=0.1, sheen=0.8, fourrure=0.6)
    plume2 = mat("morgan_plume2", "#262b44", rough=0.45, coat=0.3, metal=0.15, sheen=0.7, fourrure=0.5)
    argent = mat("morgan_argent", "#9aa3b8", rough=0.45, sheen=0.5, fourrure=0.25)
    bec = mat("morgan_bec", "#2d2e36", rough=0.22, coat=1.0)
    pattes = mat("morgan_pattes", "#3a3438", rough=0.4)
    or_ = mat("or", "#ffcf5a", rough=0.18, metal=1.0)
    gemme = mat("gemme_bleue", "#44c8ff", rough=0.05, em=5.0)
    fente = mat("fissure", "#120a05", rough=0.8)
    zc = 0.4 if vol else 0.0
    ell("corps", (0, 0.15, 1.15 + zc), (0.72, 0.68, 0.95), plume, rot=(-12, 0, 0))
    ell("poitrail", (0, -0.30, 1.25 + zc), (0.52, 0.36, 0.7), plume2)
    # collerette de plumes argentées
    for k in range(9):
        a = (k - 4) * 22
        p = (math.sin(a * D2R) * 0.5, -0.32 - math.cos(a * D2R) * 0.12, 1.78 + zc - abs(k - 4) * 0.02)
        ell("collerette", p, (0.13, 0.08, 0.26), argent, rot=(15, a * 0.6, -a * 0.4))
    # médaillon fêlé du gardien
    M = (0, -0.66, 1.48 + zc)
    cyl("medaillon", M, 0.17, 0.05, or_, rot=(80, 0, 0))
    tore("medaillon_bord", M, 0.17, 0.025, or_, rot=(80, 0, 0))
    ell("medaillon_gemme", (M[0], M[1] - 0.05, M[2]), 0.05, gemme)
    courbe("fissure", [(M[0] + 0.03, M[1] - 0.04, M[2] + 0.15), (M[0] - 0.04, M[1] - 0.045, M[2] + 0.06),
                        (M[0] + 0.05, M[1] - 0.045, M[2] - 0.04), (M[0] - 0.02, M[1] - 0.04, M[2] - 0.15)], 0.009, fente)
    # tête
    H = (0, -0.12, 2.35 + zc)
    Hr = (0.58, 0.55, 0.55)
    ell("tete", H, Hr, plume)
    # huppe
    for k in range(3):
        ell("huppe", (0.06 * (k - 1), 0.05 + k * 0.08, 2.88 + zc - k * 0.05), (0.07, 0.24, 0.07), plume,
            rot=(55 - k * 10, 0, (k - 1) * 12))
    # bec (s'ouvre pour parler)
    ouvert = e["bouche"] in ("parle", "rire", "parle_triste", "cri", "o_grand", "crie")
    ang = {"parle": 14, "rire": 16, "parle_triste": 10, "cri": 24, "o_grand": 20, "crie": 22}.get(e["bouche"], 0)
    sup = cone("bec_sup", (0, -0.98, 2.30 + zc), 0.22, 0.0, 1.05, bec, rot=(100, 0, 0))
    sup.scale = (1.0, 0.75, 1.0)
    inf = cone("bec_inf", (0, -0.86, 2.16 + zc), 0.16, 0.0, 0.80, bec, rot=(95 - ang * (1 if ouvert else 0), 0, 0))
    inf.scale = (0.9, 0.6, 1.0)
    if ouvert:
        ell("gorge", (0, -0.56, 2.22 + zc), (0.1, 0.12, 0.06), mat("cavite", "#5a1424", rough=0.6))
    for s in (-1, 1):
        oeil(f"oeil{s}", H, Hr, 40 * s, 16, 0.19, "#ff9a12", 1.0, plume, e, s, glow=3.0, iris2="#ffd760", ecrase=0.7)
        sourcil(f"sourcil{s}", H, Hr, 38 * s, 36, 0.13, argent, e, s)
    # ailes
    if not vol:
        for s in (-1, 1):
            w = ell("aile", (0.66 * s, 0.25, 1.15), (0.24, 0.62, 0.85), plume, rot=(-18, 6 * s, 0))
            for k in range(4):
                ell("remige", (0.70 * s, 0.55 + k * 0.08, 0.45 - k * 0.07), (0.12, 0.1, 0.5), plume2,
                    rot=(-35 - k * 6, 8 * s, 0))
    else:
        for s in (-1, 1):
            ell("epaule", (0.6 * s, 0.15, 1.75), (0.35, 0.3, 0.32), plume)
            for k in range(9):
                a = 18 + k * 9
                L = 1.0 + k * 0.12
                x = s * (0.7 + math.cos(a * D2R) * L * 0.95)
                z = 1.85 + math.sin(a * D2R) * L * 0.55 - k * 0.04
                ell("plume_aile", (x, 0.25 + k * 0.01, z), (L * 0.55, 0.06, 0.15), plume if k % 2 else plume2,
                    rot=(0, -s * (a - 8) * 0.8, 0))
            for k in range(6):
                ell("couverture", (s * (0.9 + k * 0.22), 0.18, 1.95 - k * 0.02), (0.32, 0.08, 0.22), plume,
                    rot=(0, -s * 15, 0))
    # queue
    for k in range(5):
        ell("queue", ((k - 2) * 0.11, 0.6, 0.35 + zc), (0.1, 0.5, 0.06), plume2, rot=(-40, 0, (k - 2) * 10))
    # pattes
    for s in (-1, 1):
        cyl("jambe", (0.22 * s, -0.05, 0.25 + zc), 0.05, 0.4, pattes)
        for k in (-1, 0, 1):
            ell("griffe", (0.22 * s + k * 0.08, -0.22, 0.05 + zc), (0.035, 0.18, 0.035), pattes, rot=(0, 0, k * 25))
    p, n = surf(H, Hr, 0, -28)
    return dict(tete=H, hr=Hr, oeil_az=40, oeil_el=14, bouche=(0, -0.95, 2.28 + zc), cou=M, rot=rot,
                haut=3.2 + zc)


# ═══════════════════════════════════════════════════════════  rendu des personnages
CADRES = {  # ortho_scale, centre z de la caméra
    "neo": (4.3, 1.75), "luna": (4.3, 1.6), "morgan": (4.6, 1.75), "morgan_vol": (6.6, 2.0), "luna_ailes": (4.3, 1.6),
}
TAILLE = 1200


def poser(nom_cadre, rot):
    """Tourne le personnage (3/4) et place la caméra orthographique."""
    racine = vide("racine")
    for o in list(bpy.context.scene.objects):
        if o.parent is None and o.type in ("MESH", "CURVE", "EMPTY") and o.name != "racine":
            o.parent = racine
    racine.rotation_euler = (0, 0, rot * D2R)
    bpy.context.view_layer.update()
    ortho, zc = CADRES[nom_cadre]
    cam = camera((0, -20, zc), (90, 0, 0), ortho=ortho)
    return racine, cam


def projeter(cam, racine, pt):
    sc = bpy.context.scene
    w = racine.matrix_world @ Vector(pt)
    v = world_to_camera_view(sc, cam, w)
    return [round(v.x, 4), round(1 - v.y, 4)]


def points_yeux(cam, racine, info):
    out = []
    for s in (-1, 1):
        p, _ = surf(info["tete"], info["hr"], info["oeil_az"] * s, info["oeil_el"])
        out.append(projeter(cam, racine, p))
    return out


def rendre_perso(dossier, perso, expr, ech, meta):
    vider_scene()
    reglages(TAILLE, TAILLE, ech)
    eclairage_perso()
    e = expression(expr)
    if perso == "neo":
        info = neo(e)
        cadre = "neo"
    elif perso == "luna":
        info = luna(e)
        cadre = "luna"
    elif perso == "luna_ailes":
        info = luna(e, ailes=True, corps=False)
        cadre = "luna_ailes"
    elif perso == "morgan_vol":
        info = morgan(e, vol=True)
        cadre = "morgan_vol"
    else:
        info = morgan(e)
        cadre = "morgan"
    racine, cam = poser(cadre, info["rot"])
    nom = f"{perso}_{expr}"
    rendre(Path(dossier) / f"{nom}.png")
    if perso not in meta:
        m = {"pieds": projeter(cam, racine, (0, 0, 0))[1]}
        if "tete" in info:
            m["yeux"] = points_yeux(cam, racine, info)
            m["tete"] = projeter(cam, racine, info["tete"])
            m["bouche"] = projeter(cam, racine, tuple(info["bouche"]))
            m["cou"] = projeter(cam, racine, info["cou"])
            m["sommet"] = projeter(cam, racine, (0, 0, info["haut"]))[1]
        if "attache" in info:
            m["attache"] = projeter(cam, racine, info["attache"])
        meta[perso] = m


LISTES = {
    "neo": ["neutre", "joie", "triste", "peur", "surpris", "colere", "pouvoir"],
    "luna": ["neutre", "joie", "triste", "peur", "surpris", "colere"],
    "morgan": ["neutre", "joie", "triste", "peur", "surpris", "colere", "triste_faible"],
}


def rendre_persos(dossier, qui, ech):
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    fmeta = dossier / f"meta_{qui}.json"
    meta = {}
    exprs = []
    for x in LISTES[qui]:
        exprs += [x, x + "_parle"]
    exprs.append("cligne")
    if qui == "luna":
        exprs.append("dort")
    for x in exprs:
        rendre_perso(dossier, qui, x, ech, meta)
    if qui == "luna":
        rendre_perso(dossier, "luna_ailes", "neutre", ech, meta)
    if qui == "morgan":
        for x in ("neutre", "neutre_parle", "colere", "colere_parle", "cligne"):
            rendre_perso(dossier, "morgan_vol", x, ech, meta)
    fmeta.write_text(json.dumps(meta, indent=1))


# ═══════════════════════════════════════════════════════════  ACCESSOIRES
def rendre_props(dossier, ech):
    dossier = Path(dossier)
    # cage magique (barreaux translucides, runes lumineuses)
    vider_scene()
    reglages(1000, 1300, ech)
    eclairage_perso(rim="#7fd0ff", rim_force=700)
    metal = mat("cage_metal", "#2b3550", rough=0.3, metal=0.9)
    rune = mat("cage_rune", "#62d8ff", em=7.0)
    barreau = mat("cage_barreau", "#8fe6ff", rough=0.1, em=1.6, alpha=0.75)
    cyl("socle", (0, 0, 0.08), 1.25, 0.16, metal, sommets=64)
    tore("socle_bord", (0, 0, 0.16), 1.25, 0.05, metal, maj=64)
    tore("haut", (0, 0, 2.6), 1.15, 0.06, metal, maj=64)
    ell("dome", (0, 0, 2.6), (1.15, 1.15, 0.55), metal)
    cone("pointe", (0, 0, 3.3), 0.12, 0.0, 0.5, metal)
    ell("orbe", (0, 0, 3.6), 0.13, rune)
    for k in range(14):
        a = k / 14 * 2 * math.pi
        x, y = math.cos(a) * 1.15, math.sin(a) * 1.15
        if y > 0.4:
            continue  # pas de barreaux à l'arrière (Luna doit rester visible)
        cyl("barreau", (x, y, 1.38), 0.035, 2.44, barreau)
        for z in (0.7, 1.4, 2.1):
            tore("anneau_rune", (x, y, z), 0.06, 0.014, rune, rot=(0, 0, 0))
    tore("rune_cercle", (0, 0, 0.18), 0.9, 0.018, rune, maj=64)
    camera((0, -20, 1.75), (90, 0, 0), ortho=4.2 * 1.3 * 0.77)
    bpy.context.scene.camera.data.sensor_fit = "VERTICAL"
    bpy.context.scene.camera.data.ortho_scale = 4.2
    rendre(dossier / "cage.png")

    # la clé (gros plan)
    vider_scene()
    reglages(1000, 1000, ech)
    eclairage_perso(rim="#9fdcff", rim_force=800)
    or_ = mat("or", "#ffcf5a", rough=0.15, metal=1.0)
    gemme = mat("gemme_bleue", "#44c8ff", rough=0.05, em=6.0)
    tore("anneau", (0, 0, 1.0), 0.55, 0.12, or_, rot=(90, 0, 0))
    for k in range(6):
        a = k / 6 * 2 * math.pi
        ell("perle", (math.cos(a) * 0.55, -0.1, 1.0 + math.sin(a) * 0.55), 0.07, gemme)
    ell("gemme", (0, -0.05, 1.0), (0.3, 0.16, 0.3), gemme)
    cyl("tige", (0, 0, -0.2), 0.11, 1.9, or_)
    tore("bague", (0, 0, 0.35), 0.15, 0.04, or_)
    tore("bague2", (0, 0, -0.3), 0.15, 0.04, or_)
    boite("dent1", (0.22, 0, -0.95), (0.35, 0.12, 0.14), or_)
    boite("dent2", (0.17, 0, -0.7), (0.24, 0.12, 0.12), or_)
    bpy.context.scene.objects["dent1"].rotation_euler = (0, 0, 0)
    camera((0, -20, 0.35), (90, 0, 0), ortho=3.2)
    for o in list(bpy.context.scene.objects):
        if o.type == "MESH":
            o.rotation_euler.z += 20 * D2R
    rendre(dossier / "cle.png")

    # médaillon du gardien (fêlé)
    vider_scene()
    reglages(1000, 1000, ech)
    eclairage_perso(rim="#ffd9a0", rim_force=600)
    or_ = mat("or", "#ffcf5a", rough=0.18, metal=1.0)
    or_sombre = mat("or_sombre", "#b0802a", rough=0.3, metal=1.0)
    gemme = mat("gemme_bleue", "#44c8ff", rough=0.05, em=5.0)
    cyl("disque", (0, 0, 0), 1.0, 0.18, or_, rot=(90, 0, 0), sommets=96)
    tore("bord", (0, 0, 0), 1.0, 0.09, or_, rot=(90, 0, 0), maj=96)
    tore("bord2", (0, -0.1, 0), 0.8, 0.03, or_sombre, rot=(90, 0, 0), maj=96)
    # emblème : deux ailes de corbeau stylisées et une clé
    for s in (-1, 1):
        for k in range(4):
            ell("aile_emb", (s * (0.18 + k * 0.1), -0.11, 0.1 + k * 0.06), (0.22 - k * 0.02, 0.03, 0.06), or_sombre,
                rot=(0, -s * (20 + k * 12), 0))
    cyl("cle_emb", (0, -0.12, -0.15), 0.035, 0.6, or_sombre, rot=(0, 0, 0))
    ell("gemme", (0, -0.15, 0.25), (0.13, 0.08, 0.13), gemme)
    fis = mat("fissure", "#120a05", rough=0.8)
    courbe("fissure", [(0.15, -0.13, 0.95), (-0.05, -0.14, 0.6), (0.12, -0.15, 0.3), (-0.08, -0.15, -0.1),
                       (0.1, -0.14, -0.5), (-0.02, -0.13, -0.95)], 0.025, fis)
    tore("belliere", (0, 0, 1.12), 0.12, 0.04, or_, rot=(0, 90, 0))
    camera((0, -20, 0.05), (90, 0, 0), ortho=2.6)
    for o in list(bpy.context.scene.objects):
        if o.type in ("MESH", "CURVE"):
            o.rotation_euler.z += 12 * D2R
    rendre(dossier / "medaillon.png")


# ═══════════════════════════════════════════════════════════  DÉCORS
LD, HD = 1296, 2304   # 1,2 x 1080x1920 (marge pour les mouvements de caméra)


def arbre_stylise(loc, haut, tronc, feuillage, couleur_tronc, couleur_feuilles, seed, em=0.0, tordu=0.3,
                  boules=5, rayon=1.0):
    rnd = random.Random(seed)
    mt = mat(f"tronc{couleur_tronc}", couleur_tronc, rough=0.8, fourrure=0.6)
    x, y, z = loc
    pts = [(x, y, z - 0.3)]
    for k in range(1, 5):
        pts.append((x + rnd.uniform(-tordu, tordu) * k * 0.3, y + rnd.uniform(-0.2, 0.2), z + haut * k / 4))
    courbe("tronc", pts, tronc, mt, rayons=[1.4, 1.0, 0.8, 0.65, 0.5])
    if feuillage:
        mf = mat(f"feuilles{couleur_feuilles}{em}", couleur_feuilles, rough=0.7, sss=0.1, em=em, fourrure=0.4)
        top = pts[-1]
        for k in range(boules):
            a = rnd.uniform(0, 2 * math.pi)
            d = rnd.uniform(0.2, 0.9) * rayon
            r = rnd.uniform(0.75, 1.2) * rayon
            o = ell("feuillage", (top[0] + math.cos(a) * d, top[1] + math.sin(a) * d * 0.6,
                                  top[2] + rnd.uniform(-0.3, 0.6) * rayon), r, mf, seg=24)
            bosseler(o, force=0.35 * rayon, taille=0.45 * rayon, seed=seed * 10 + k, niv=2)
    return pts[-1]


def champignon(loc, s, couleur, em=3.0):
    pied = mat("pied_champi", "#e8e2d6", rough=0.6, sss=0.2)
    cyl("pied", (loc[0], loc[1], loc[2] + 0.2 * s), 0.07 * s, 0.4 * s, pied)
    chap = ell("chapeau", (loc[0], loc[1], loc[2] + 0.42 * s), (0.25 * s, 0.25 * s, 0.13 * s),
               mat(f"champi{couleur}", couleur, rough=0.3, sss=0.3, em=em))
    return chap


def sol(couleur, taille=80, z=0.0, bosses=0.4, seed=1):
    bpy.ops.mesh.primitive_plane_add(size=taille, location=(0, taille * 0.35, z))
    o = bpy.context.object
    o.name = "sol"
    md = o.modifiers.new("sub", "SUBSURF")
    md.subdivision_type = "SIMPLE"
    md.levels = md.render_levels = 6
    t = bpy.data.textures.new("sol_tx", "CLOUDS")
    t.noise_scale = 3.0
    md = o.modifiers.new("disp", "DISPLACE")
    md.texture = t
    md.strength = bosses
    o.data.materials.append(mat(f"sol{couleur}", couleur, rough=0.85, fourrure=0.8))
    lisse(o)
    return o


def ciel_etoile(rayon=60, n=500, seed=4, couleur="#ffffff", zmin=8):
    rnd = random.Random(seed)
    m = mat(f"etoile{couleur}", couleur, em=12.0)
    for _ in range(n):
        a = rnd.uniform(-1.1, 1.1)
        e = rnd.uniform(0.05, 0.9)
        p = (math.sin(a) * rayon, math.cos(a) * rayon, zmin + math.sin(e) * rayon * 0.9)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rnd.uniform(0.04, 0.13), location=p)
        bpy.context.object.data.materials.append(m)


def lune_astre(loc, r, couleur="#f4f1ff", halo=True):
    ell("lune", loc, r, mat("lune", couleur, em=4.0))


def rocher(loc, r, couleur, seed):
    o = ell("rocher", loc, r, mat(f"roche{couleur}", couleur, rough=0.85, fourrure=1.0), seg=20)
    bosseler(o, force=0.3 * max(r) if isinstance(r, tuple) else 0.3 * r, taille=0.5, seed=seed, niv=2)
    return o


def cam_decor(z=1.6, y=-9.0, cible=(0, 6, 2.2), focale=30):
    return camera((0, y, z), (0, 0, 0), focale=focale, cible=cible, capteur_vertical=True)


def decor_foret_nuit(rnd):
    monde("#2a55b0", 1.0, haut="#0a1748", brume="#6f8fe0", densite=0.007)
    sol("#2c5a58", bosses=0.35)
    lune_astre((-6, 45, 30), 3.2)
    ciel_etoile()
    lumiere("lune", "SUN", (0, 0, 10), (50, 0, 160), 4.0, "#a8c0ff", taille=2)
    lumiere("ambiance", "AREA", (0, -6, 8), (20, 0, 0), 1500, "#5a7cff", taille=14, ombre=False)
    for i in range(34):
        x = rnd.uniform(-16, 16)
        y = rnd.uniform(7, 32)
        if abs(x) < 3.0 and y < 11:
            x += 6 * (1 if x >= 0 else -1)
        fonce = min(1, (y - 6) / 24)
        cf = "#2f7a78" if fonce < 0.5 else "#2f5f8a"
        arbre_stylise((x, y, 0), rnd.uniform(5, 8), 0.35, True, "#4a3a48", cf, seed=i, boules=5,
                      rayon=rnd.uniform(1.6, 2.4))
    # arbres de premier plan (cadre)
    arbre_stylise((-4.6, 1.5, 0), 9, 0.55, True, "#3a2c3e", "#1f5a58", seed=91, boules=6, rayon=2.4)
    arbre_stylise((4.8, 2.5, 0), 9, 0.55, True, "#3a2c3e", "#1f5a58", seed=92, boules=6, rayon=2.4)
    for i in range(26):
        x, y = rnd.uniform(-5, 5), rnd.uniform(-2, 14)
        champignon((x, y, 0.05), rnd.uniform(0.3, 0.6), rnd.choice(["#4fd8ff", "#7d8bff", "#5fffd2"]), em=1.6)
    for i in range(14):
        x, y = rnd.uniform(-6, 6), rnd.uniform(-2, 10)
        fl = mat("fleur_lum", rnd.choice(["#ff8fe0", "#9fe8ff", "#fff38f"]), em=5.0)
        ell("fleur", (x, y, 0.25), 0.07, fl)
        cyl("tige", (x, y, 0.12), 0.012, 0.25, mat("tige", "#2f6a4a"))
    rocher((0.0, 2.2, 0.0), (1.1, 0.8, 0.55), "#3b4256", 7)       # rocher où Néo s'assoit
    for i in range(6):
        rocher((rnd.uniform(-5, 5), rnd.uniform(3, 12), 0), rnd.uniform(0.3, 0.7), "#343b4f", 20 + i)
    return cam_decor(z=1.9, y=-6.5, cible=(0, 6, 2.6))


def decor_grand_arbre(rnd):
    monde("#2a4aa8", 1.0, haut="#08133f", brume="#6a86d8", densite=0.006)
    sol("#2a5254", bosses=0.3)
    ciel_etoile(seed=8)
    lune_astre((10, 50, 34), 2.6)
    lumiere("lune", "SUN", (0, 0, 10), (55, 0, -160), 3.5, "#a6bcff", taille=2)
    lumiere("ambiance", "AREA", (0, -6, 8), (20, 0, 0), 1400, "#5a7cff", taille=14, ombre=False)
    lumiere("cage_lum", "POINT", (0.8, 5.5, 0.8), (0, 0, 0), 1200, "#4fb8ff", taille=0.5)
    tronc = mat("vieux_tronc", "#5a4552", rough=0.85, fourrure=1.2)
    # tronc massif et tordu
    courbe("tronc", [(-3.4, 9.0, -0.5), (-3.7, 9.1, 3), (-3.1, 9.3, 6), (-3.9, 9.5, 9), (-3.5, 9.7, 12)], 1.6, tronc,
           rayons=[1.5, 1.05, 0.9, 0.8, 0.6])
    # racines
    for k in range(7):
        a = -150 + k * 40 + rnd.uniform(-10, 10)
        dx, dy = math.cos(a * D2R), math.sin(a * D2R)
        courbe("racine", [(-3.4 + dx * 0.8, 9.0 + dy * 0.6, 1.2), (-3.4 + dx * 2.2, 9.0 + dy * 1.5, 0.5),
                          (-3.4 + dx * 3.8, 9.0 + dy * 2.4, 0.05)], 0.55, tronc, rayons=[1, 0.7, 0.3])
    # branches
    for k, (dx, z) in enumerate([(-6, 9), (5, 10), (-4, 12), (4, 12.5)]):
        courbe("branche", [(-3.6, 9.5, z - 1), (-3.6 + dx * 0.5, 9.5, z + 0.6), (-3.6 + dx, 9.8, z + 1.8)], 0.5,
               tronc, rayons=[1, 0.6, 0.3])
        o = ell("feuillage", (-3.6 + dx, 9.8, z + 2.4), 2.4, mat("feuilles_ga", "#2a7a7e", rough=0.7, fourrure=0.4),
                seg=24)
        bosseler(o, force=0.8, taille=1.0, seed=50 + k)
    o = ell("feuillage", (-3.5, 9.9, 14.5), 3.6, mat("feuilles_ga", "#2a7a7e", rough=0.7, fourrure=0.4), seg=24)
    bosseler(o, force=1.0, taille=1.2, seed=60)
    # lianes lumineuses
    for k in range(10):
        x = rnd.uniform(-8, 1)
        z0 = rnd.uniform(8, 12)
        courbe("liane", [(x, 8.5, z0), (x + 0.2, 8.4, z0 - 1.5), (x - 0.1, 8.3, z0 - 3)], 0.03,
               mat("liane", "#4fae9a", em=0.6))
    for i in range(22):
        x, y = rnd.uniform(-4.5, 4.5), rnd.uniform(-1, 9)
        if abs(x - 0.8) < 1.3 and abs(y - 5.5) < 1.3:
            continue
        champignon((x, y, 0.05), rnd.uniform(0.3, 0.6), rnd.choice(["#4fd8ff", "#7d8bff", "#5fffd2"]), em=1.6)
    for i in range(34):
        x = rnd.uniform(-18, 18)
        y = rnd.uniform(14, 36)
        arbre_stylise((x, y, 0), rnd.uniform(5, 8), 0.35, True,
                      "#4a3a48", rnd.choice(["#2f7a78", "#2f5f8a"]), seed=100 + i, boules=5, rayon=2.0)
    # dalle runique sous la cage
    tore("cercle_rune", (0.8, 5.5, 0.06), 1.0, 0.025, mat("rune_sol", "#62d8ff", em=5.0), maj=64)
    ANCRES["cage"] = (0.8, 5.5, 0.0)
    return cam_decor(z=1.6, y=-5.0, cible=(0, 6, 4.2), focale=20)


def decor_foret_interdite(rnd):
    monde("#4a2a8a", 1.0, haut="#12062e", brume="#7a5ab0", densite=0.012)
    sol("#2e2840", bosses=0.4)
    ciel_etoile(n=200, seed=12, couleur="#e7d0ff")
    lune_astre((-12, 55, 28), 2.4, couleur="#d8c4ff")
    lumiere("lune", "SUN", (0, 0, 10), (55, 0, 150), 2.5, "#b49cff", taille=2)
    lumiere("ambiance", "AREA", (0, -6, 8), (20, 0, 0), 1000, "#7a4cff", taille=14, ombre=False)
    lumiere("verte", "POINT", (3, 6, 1.5), (0, 0, 0), 600, "#7dff9a", taille=1)
    tronc = mat("tronc_noir", "#2a2232", rough=0.8, fourrure=1.0)
    for i in range(22):
        x = rnd.uniform(-12, 12)
        y = rnd.uniform(3, 26)
        if abs(x) < 3 and y < 10:
            continue
        pts = [(x, y, -0.3)]
        for k in range(1, 6):
            pts.append((x + rnd.uniform(-1.2, 1.2), y + rnd.uniform(-0.4, 0.4), k * rnd.uniform(1.5, 2.2)))
        courbe("tronc_tordu", pts, rnd.uniform(0.3, 0.5), tronc, rayons=[1.5, 1.0, 0.75, 0.55, 0.4, 0.2])
        for b in range(4):
            p = pts[rnd.randint(2, 4)]
            d = rnd.choice([-1, 1])
            courbe("branche_epine", [p, (p[0] + d * 1.2, p[1], p[2] + 0.8), (p[0] + d * 2.4, p[1] + 0.2, p[2] + 0.4),
                                     (p[0] + d * 3.0, p[1], p[2] + 1.2)], 0.12, tronc, rayons=[1, 0.6, 0.35, 0.1])
    # branche haute à droite (yeux de Morgan)
    courbe("branche_morgan", [(6, 4, 5), (3.5, 4.2, 6.6), (2.0, 4.0, 7.2), (0.8, 4.1, 7.0)], 0.22, tronc,
           rayons=[1, 0.8, 0.5, 0.2])
    for i in range(30):
        x, y = rnd.uniform(-6, 6), rnd.uniform(-1, 14)
        ell("spore", (x, y, rnd.uniform(0.05, 0.3)), rnd.uniform(0.04, 0.1),
            mat("spore", rnd.choice(["#b06bff", "#6bffb0", "#ff6bd8"]), em=6.0))
    for i in range(10):
        rocher((rnd.uniform(-6, 6), rnd.uniform(2, 14), 0), rnd.uniform(0.3, 0.8), "#2a2638", 30 + i)
    for i in range(16):
        champignon((rnd.uniform(-5, 5), rnd.uniform(0, 10), 0.05), rnd.uniform(0.4, 0.8), "#9b5cff", em=3.0)
    return cam_decor(z=1.8, y=-6.0, cible=(0, 6, 2.8))


def decor_ruines(rnd):
    monde("#2a4a9a", 1.0, haut="#08123a", brume="#7088c8", densite=0.006)
    sol("#3c4448", bosses=0.25)
    ciel_etoile(seed=21)
    lune_astre((4, 50, 30), 3.4)
    lumiere("lune", "SUN", (0, 0, 10), (50, 0, -150), 4.0, "#b0c4ff", taille=2)
    lumiere("ambiance", "AREA", (0, -6, 8), (20, 0, 0), 1300, "#5a7cff", taille=14, ombre=False)
    pierre = mat("pierre", "#7c8090", rough=0.85, fourrure=1.5)
    pierre2 = mat("pierre2", "#5f6476", rough=0.9, fourrure=1.5)
    lierre = mat("lierre", "#2f6a4a", rough=0.7, fourrure=0.5)
    # arche brisée au fond
    for s in (-1, 1):
        cyl("colonne_arche", (s * 3.0, 12, 3.5), 0.6, 7, pierre)
    courbe("arche", [(-3.0, 12, 7), (-2.0, 12, 9.2), (0, 12, 10), (1.2, 12, 9.6)], 0.55, pierre)
    # colonne brisée à droite (perchoir de Morgan)
    cyl("colonne_morgan", (1.5, 6.0, 1.6), 0.5, 3.2, pierre)
    cyl("chapiteau", (1.5, 6.0, 3.25), 0.66, 0.22, pierre2)
    ANCRES["perchoir"] = (1.5, 6.0, 3.36)
    # colonnes et blocs épars
    for i in range(7):
        x = rnd.choice([-1, 1]) * rnd.uniform(3.5, 9)
        y = rnd.uniform(5, 22)
        h = rnd.uniform(1.5, 6)
        cyl("colonne", (x, y, h / 2), rnd.uniform(0.45, 0.65), h, pierre)
    for i in range(14):
        boite("bloc", (rnd.uniform(-6, 6), rnd.uniform(1, 16), 0.25), (rnd.uniform(0.5, 1.4), rnd.uniform(0.5, 1.2),
                                                                         rnd.uniform(0.4, 0.8)),
              rnd.choice([pierre, pierre2]), rot=(0, 0, rnd.uniform(0, 90)))
    # lierre sur les colonnes
    for s_ in (-1, 1):
        o = ell("mousse", (s_ * 3.0, 11.9, 0.6), (0.9, 0.9, 0.7), lierre, seg=16)
        bosseler(o, force=0.3, taille=0.4, seed=77 + s_)
    # murs effondrés au fond
    for i in range(5):
        boite("mur", (rnd.uniform(-12, 12), rnd.uniform(16, 26), 1.2), (rnd.uniform(3, 6), 0.8, rnd.uniform(1.5, 3.5)),
              pierre2, rot=(0, rnd.uniform(-8, 8), rnd.uniform(-20, 20)))
    for i in range(10):
        arbre_stylise((rnd.choice([-1, 1]) * rnd.uniform(8, 16), rnd.uniform(14, 34), 0), rnd.uniform(5, 8), 0.35, True,
                      "#4a3a48", "#2f6a7a", seed=200 + i, boules=5, rayon=2.0)
    for i in range(16):
        x, y = rnd.uniform(-5, 5), rnd.uniform(0, 10)
        ell("fleur", (x, y, 0.2), 0.06, mat("fleur_lum", rnd.choice(["#9fe8ff", "#fff38f"]), em=5.0))
    ANCRES["medaillon"] = (1.0, 2.0, 0.0)
    return cam_decor(z=1.6, y=-5.0, cible=(0, 6, 3.6), focale=20)


def decor_falaise(rnd):
    monde("#2c4a9e", 1.0, haut="#070d30", brume="#6a80c8", densite=0.004)
    ciel_etoile(n=700, seed=31)
    lune_astre((0, 70, 22), 6.0)
    lumiere("lune", "SUN", (0, 0, 10), (70, 0, 180), 3.5, "#b8c8ff", taille=2)
    lumiere("ambiance", "AREA", (0, -6, 8), (20, 0, 0), 1300, "#5a7cff", taille=14, ombre=False)
    roche = mat("falaise", "#6a7290", rough=0.9, fourrure=1.4)
    # plateau rocheux au premier plan
    o = ell("plateau", (0.0, 0.0, -1.5), (6.5, 4.0, 1.6), roche, seg=48)
    bosseler(o, force=0.3, taille=0.8, seed=3, niv=3)
    for k in range(4):
        o = ell("roc_bord", ((k - 1.5) * 2.6, 3.6, -1.6 - k * 0.3), (1.6, 1.0, 1.8), roche, seg=24)
        bosseler(o, force=0.35, taille=0.6, seed=9 + k)
    ANCRES["assis"] = (0.0, 1.2, 0.1)
    ell("herbe_plateau", (0.0, 0.2, 0.02), (5.0, 3.0, 0.12), mat("herbe_nuit", "#3a6a5a", rough=0.8, fourrure=1.0))
    # vallée et forêt en contrebas
    sol("#1c3350", taille=300, z=-14, bosses=2.0, seed=5)
    for i in range(70):
        x = rnd.uniform(-50, 50)
        y = rnd.uniform(14, 80)
        arbre_stylise((x, y, -14), rnd.uniform(4, 7), 0.3, True, "#2a2a36", "#2a5a6a", seed=300 + i, boules=3,
                      rayon=1.8)
    # montagnes lointaines
    for i, (x, y, rx, rz, c) in enumerate([(-60, 150, 50, 22, "#2e4382"), (40, 160, 60, 28, "#2e4382"),
                                           (-20, 110, 40, 12, "#25386e"), (55, 105, 35, 14, "#25386e")]):
        ell("colline", (x, y, -14), (rx, 12, rz), mat(f"colline{c}", c, rough=0.9), seg=48)
    return cam_decor(z=1.8, y=-5.5, cible=(0, 10, 1.4), focale=22)


def decor_foret_detruite(rnd):
    monde("#a8341a", 1.3, haut="#2a0610", brume="#c0502a", densite=0.010)
    sol("#2a1814", bosses=0.45)
    lumiere("feu", "SUN", (0, 0, 10), (60, 0, 20), 2.0, "#ff7a3a", taille=4)
    lumiere("ambiance", "AREA", (0, -6, 8), (20, 0, 0), 300, "#ff4a2a", taille=12, ombre=False)
    lumiere("brasier", "POINT", (0, 12, 2), (0, 0, 0), 4000, "#ff6a20", taille=3)
    noir = mat("calcine", "#24181a", rough=0.9, fourrure=1.0)
    braise = mat("braise", "#ff5a1a", em=8.0)
    for i in range(22):
        x = rnd.uniform(-12, 12)
        y = rnd.uniform(3, 28)
        if abs(x) < 2.5 and y < 9:
            continue
        pts = [(x, y, -0.3)]
        h = rnd.uniform(2, 9)
        for k in range(1, 4):
            pts.append((x + rnd.uniform(-0.6, 0.6), y, h * k / 3))
        courbe("tronc_brule", pts, rnd.uniform(0.25, 0.45), noir, rayons=[1.4, 1.0, 0.7, 0.4])
        if rnd.random() < 0.6:
            p = pts[2]
            d = rnd.choice([-1, 1])
            courbe("branche_brulee", [p, (p[0] + d * 1.5, p[1], p[2] + 1.0), (p[0] + d * 2.2, p[1], p[2] + 0.7)], 0.1,
                   noir, rayons=[1, 0.5, 0.2])
    # arbres tombés
    for i in range(5):
        x, y = rnd.uniform(-6, 6), rnd.uniform(2, 12)
        a = rnd.uniform(0, 180)
        cyl("tronc_tombe", (x, y, 0.3), 0.3, rnd.uniform(3, 6), noir, rot=(90, 0, a))
    for i in range(70):
        x, y = rnd.uniform(-8, 8), rnd.uniform(-1, 18)
        ell("braise", (x, y, 0.05), rnd.uniform(0.03, 0.09), braise, seg=8)
    for i in range(8):
        rocher((rnd.uniform(-6, 6), rnd.uniform(1, 14), 0), rnd.uniform(0.3, 0.8), "#2a1c1c", 40 + i)
    return cam_decor(z=1.8, y=-6.0, cible=(0, 6, 2.6))


def decor_royaume(rnd):
    monde("#ff9a6a", 0.9, haut="#5a6cf0", brume="#ffc8a0", densite=0.0015)
    lumiere("soleil", "SUN", (0, 0, 10), (75, 0, 180), 3.5, "#ffd2a0", taille=3)
    lumiere("ambiance", "AREA", (0, -6, 8), (20, 0, 0), 300, "#ffe0f0", taille=12, ombre=False)
    ell("soleil", (0, 120, 16), 7, mat("soleil", "#fff0c0", em=8.0))
    sol("#5fbf6a", bosses=0.3)
    colline = ell("colline", (0, 32, -6), (26, 14, 10), mat("colline", "#4caf62", rough=0.8, fourrure=0.8), seg=48)
    blanc = mat("pierre_blanche", "#e2dcf4", rough=0.4, sss=0.1)
    toit = mat("toit_cristal", "#5aa8ff", rough=0.1, coat=1.0, em=0.4)
    toit2 = mat("toit_violet", "#9a6bff", rough=0.1, coat=1.0, em=0.4)
    or_ = mat("or", "#ffcf5a", rough=0.18, metal=1.0)
    cristal = mat("cristal", "#9ff1ff", rough=0.05, em=3.0, alpha=0.85)
    cx, cy, cz = 0, 30, 3.5
    boite("muraille", (cx, cy - 1.5, cz + 1.5), (12, 2, 3), blanc)
    for k, (dx, h, r, t) in enumerate([(0, 14, 1.6, toit), (-3.6, 10, 1.1, toit2), (3.6, 10, 1.1, toit2),
                                        (-6.2, 7, 0.9, toit), (6.2, 7, 0.9, toit), (-1.8, 11.5, 0.8, toit),
                                        (1.8, 11.5, 0.8, toit)]):
        cyl("tour", (cx + dx, cy, cz + h / 2), r, h, blanc)
        cone("toit", (cx + dx, cy, cz + h + r * 1.4), r * 1.35, 0.0, r * 2.8, t)
        tore("anneau_or", (cx + dx, cy, cz + h), r * 1.02, 0.08, or_)
        ell("fenetre", (cx + dx, cy - r * 0.98, cz + h * 0.7), (0.25, 0.05, 0.4), mat("fenetre", "#ffd27a", em=4.0))
    for k in range(9):
        a = rnd.uniform(0, 2 * math.pi)
        cone("cristal", (cx + rnd.uniform(-8, 8), cy - 3 + rnd.uniform(-2, 2), cz + rnd.uniform(0, 2)),
             rnd.uniform(0.3, 0.6), 0, rnd.uniform(1.5, 3), cristal, rot=(rnd.uniform(-20, 20), rnd.uniform(-20, 20), 0))
    # drapeaux
    for dx in (-3.6, 3.6, 0):
        cyl("mat", (cx + dx, cy, cz + (14 if dx == 0 else 10) + 3.6), 0.04, 2.0, or_)
    for i in range(14):
        arbre_stylise((rnd.choice([-1, 1]) * rnd.uniform(5, 18), rnd.uniform(8, 26), 0), rnd.uniform(3, 5), 0.3,
                      True, "#7a4a3a", rnd.choice(["#3fae5a", "#58c26a", "#2f9a52"]), seed=400 + i, boules=4,
                      rayon=1.5)
    for i in range(60):
        x, y = rnd.uniform(-7, 7), rnd.uniform(-1, 10)
        c = rnd.choice(["#ff6b9a", "#ffd23f", "#ffffff", "#9b7bff", "#ff8f3f"])
        ell("fleur", (x, y, 0.2), 0.08, mat(f"fleur{c}", c, rough=0.4, sss=0.3))
        cyl("tige", (x, y, 0.1), 0.012, 0.2, mat("tige", "#2f8a4a"))
    # cascade de lumière
    return cam_decor(z=1.6, y=-6.0, cible=(0, 6, 3.4))


ANCRES = {}


DECORS = {"foret_nuit": decor_foret_nuit, "grand_arbre": decor_grand_arbre, "foret_interdite": decor_foret_interdite,
          "ruines": decor_ruines, "falaise": decor_falaise, "foret_detruite": decor_foret_detruite,
          "royaume": decor_royaume}


def rendre_decor(dossier, nom, ech):
    vider_scene()
    reglages(LD, HD, ech, transparent=False, look="AgX - High Contrast")
    import os
    if os.environ.get("APERCU"):
        bpy.context.scene.render.resolution_percentage = 25
        bpy.context.scene.eevee.taa_render_samples = 4
    rnd = random.Random(hash(nom) % 1000)
    ANCRES.clear()
    cam = DECORS[nom](random.Random(len(nom) * 7))
    rendre(Path(dossier) / f"decor_{nom}.png")
    if ANCRES:
        bpy.context.view_layer.update()
        sc = bpy.context.scene
        out = {}
        for k, p in ANCRES.items():
            v = world_to_camera_view(sc, cam, Vector(p))
            # coordonnées dans le cadre visible 1080x1920 (le rendu a 20 % de marge)
            out[k] = [round((v.x - 1 / 12) * 1.2, 4), round(((1 - v.y) - 1 / 12) * 1.2, 4)]
        (Path(dossier) / f"ancres_{nom}.json").write_text(json.dumps(out))


# ═══════════════════════════════════════════════════════════  point d'entrée
if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    dossier, quoi = argv[0], argv[1]
    ech = int(argv[2]) if len(argv) > 2 else 48
    Path(dossier).mkdir(parents=True, exist_ok=True)
    if quoi.startswith("perso:"):
        rendre_persos(dossier, quoi.split(":")[1], ech)
    elif quoi == "props":
        rendre_props(dossier, ech)
    elif quoi.startswith("decor:"):
        rendre_decor(dossier, quoi.split(":")[1], ech)
    elif quoi.startswith("test:"):
        _, qui, exprs = quoi.split(":")
        for expr in exprs.split(","):
            rendre_perso(dossier, qui, expr, ech, {})
