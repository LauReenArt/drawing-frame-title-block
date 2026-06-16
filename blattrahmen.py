"""
Blattrahmen mit Stempelfeld für Lageplan (Straßenplanung)
Blender Python Script (bpy) — Proof of Concept

Verwendung:
  Blender öffnen → Scripting-Workspace → Datei laden → Ausführen (Run Script)

Getestet: Blender 3.6 LTS / 4.x
"""

import bpy
import bmesh

# ==============================================================================
#  KONFIGURATION
# ==============================================================================

# Zielformat (Schlüssel aus DIN_FORMATE)
PAPIERFORMAT = "A1"

# Orientierung: False = Hochformat, True = Querformat
QUERFORMAT = False

# Linienstärken in mm
LINIENSTAERKE_RAHMEN   = 0.50   # Äußerer Zeichenrahmen
LINIENSTAERKE_STEMPEL  = 0.35   # Stempelfeld-Raster
LINIENSTAERKE_RAND     = 0.25   # Blattrand (Außenkante)

# Stempelfeld-Höhe in mm (Gesamthöhe des Titelblocks)
STEMPEL_HOEHE = 60.0

# ==============================================================================
#  DIN-FORMATE  (Breite × Höhe in mm, immer Hochformat)
# ==============================================================================

DIN_FORMATE = {
    "A0": (841.0, 1189.0),
    "A1": (594.0,  841.0),
    "A2": (420.0,  594.0),
    "A3": (297.0,  420.0),
    "A4": (210.0,  297.0),
}

# Rahmenabstände vom Blattrand in mm
RAND_LINKS   = 20.0   # vergrößert für Heftrand
RAND_RECHTS  = 10.0
RAND_OBEN    = 10.0
RAND_UNTEN   = 10.0

# ==============================================================================
#  HILFSFUNKTIONEN
# ==============================================================================

def u(mm_wert: float) -> float:
    """Millimeter → Blender-Einheiten (1 BU = 1 m)"""
    return mm_wert * 0.001


def loesche_sammlung(name: str):
    """Löscht eine vorhandene Sammlung mit allen Objekten."""
    if name in bpy.data.collections:
        sammlung = bpy.data.collections[name]
        for obj in list(sammlung.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(sammlung)


def neue_sammlung(name: str) -> bpy.types.Collection:
    """Erstellt eine neue Sammlung und verknüpft sie mit der Szene."""
    sammlung = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(sammlung)
    return sammlung


def in_sammlung(obj: bpy.types.Object, sammlung: bpy.types.Collection):
    """Fügt Objekt der Sammlung hinzu (entfernt aus Root-Sammlung)."""
    sammlung.objects.link(obj)
    root = bpy.context.scene.collection
    if obj.name in root.objects:
        root.objects.unlink(obj)


def erstelle_material(name: str, farbe: tuple) -> bpy.types.Material:
    """Erstellt oder gibt ein Material mit Principled BSDF zurück."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = farbe
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Metallic"].default_value = 0.0
    out = nodes.new("ShaderNodeOutputMaterial")
    mat.node_tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def weise_material_zu(obj: bpy.types.Object, mat: bpy.types.Material):
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


# ------------------------------------------------------------------------------
#  Geometrie-Primitiven
# ------------------------------------------------------------------------------

def erstelle_gefuelltes_rechteck(
    name: str, x: float, y: float, b: float, h: float, z: float = 0.0
) -> bpy.types.Object:
    """Erzeugt eine gefüllte Fläche (Hintergrundplane)."""
    mesh = bpy.data.meshes.new(name + "_m")
    bm = bmesh.new()
    v0 = bm.verts.new((u(x),     u(y),     z))
    v1 = bm.verts.new((u(x + b), u(y),     z))
    v2 = bm.verts.new((u(x + b), u(y + h), z))
    v3 = bm.verts.new((u(x),     u(y + h), z))
    bm.faces.new([v0, v1, v2, v3])
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    return obj


def erstelle_poly_kurve(
    name: str,
    punkte: list,
    linienstaerke_mm: float,
    geschlossen: bool = False,
    z: float = 0.001,
) -> bpy.types.Object:
    """
    Erzeugt eine Poly-Kurve (Linie oder Rechteck).
    linienstaerke_mm steuert die Bevel-Breite → sichtbare Linienstärke beim Rendern.
    """
    kdata = bpy.data.curves.new(name + "_k", type="CURVE")
    kdata.dimensions = "2D"
    kdata.fill_mode = "NONE"
    kdata.bevel_depth = u(linienstaerke_mm / 2.0)
    kdata.bevel_resolution = 0  # rechteckiger Querschnitt

    spline = kdata.splines.new("POLY")
    spline.points.add(len(punkte) - 1)
    for i, (px, py) in enumerate(punkte):
        spline.points[i].co = (u(px), u(py), z, 1.0)
    spline.use_cyclic_u = geschlossen

    obj = bpy.data.objects.new(name, kdata)
    return obj


def erstelle_rechteck_kurve(
    name: str, x: float, y: float, b: float, h: float,
    linienstaerke_mm: float, z: float = 0.001
) -> bpy.types.Object:
    """Erzeugt ein geschlossenes Rechteck als Kurve."""
    punkte = [(x, y), (x + b, y), (x + b, y + h), (x, y + h)]
    return erstelle_poly_kurve(name, punkte, linienstaerke_mm, geschlossen=True, z=z)


def erstelle_linie(
    name: str, x1: float, y1: float, x2: float, y2: float,
    linienstaerke_mm: float, z: float = 0.001
) -> bpy.types.Object:
    """Erzeugt eine einzelne Linie als Kurve."""
    return erstelle_poly_kurve(name, [(x1, y1), (x2, y2)], linienstaerke_mm, z=z)


def erstelle_text(
    name: str,
    inhalt: str,
    x: float,
    y: float,
    schriftgroesse_mm: float,
    z: float = 0.003,
) -> bpy.types.Object:
    """Erzeugt ein flaches 2D-Text-Objekt."""
    kdata = bpy.data.curves.new(name + "_t", type="FONT")
    kdata.body = inhalt
    kdata.size = u(schriftgroesse_mm)
    kdata.align_x = "LEFT"
    kdata.align_y = "BOTTOM"
    kdata.extrude = 0.0
    kdata.bevel_depth = 0.0
    obj = bpy.data.objects.new(name, kdata)
    obj.location = (u(x), u(y), z)
    return obj


# ==============================================================================
#  STEMPELFELD (Titelblock)
# ==============================================================================

def baue_stempelfeld(
    sammlung: bpy.types.Collection,
    sx: float, sy: float,       # Startposition (links unten, in mm)
    sw: float, sh: float,       # Breite / Höhe des Stempelfelds
    mat_linie: bpy.types.Material,
    mat_text: bpy.types.Material,
):
    """
    Erzeugt das Stempelfeld-Raster mit allen Feldern.

    Zeilenstruktur (von unten nach oben):
      Z1  10 mm  Plannummer | Maßstab | Datum | Revision
      Z2  10 mm  Bearbeiter | Geprüft | Freigegeben
      Z3   8 mm  Baulastträger
      Z4   8 mm  Gemeinde | Landkreis | Bundesland
      Z5  10 mm  Planinhalt
      Z6  rest   Auftraggeber (50%) | Projektnummer / Projekttitel (50%)
    """
    z_linie = 0.002
    z_text  = 0.003
    pad     = 1.5   # mm Textabstand zum Rand
    lbl_sz  = 2.2   # Schriftgröße Beschriftung (klein)
    val_sz  = 3.5   # Schriftgröße Wert (größer)

    # ---------- Zeilenhöhen ----------
    z1h = 10.0
    z2h = 10.0
    z3h = 8.0
    z4h = 8.0
    z5h = 10.0
    z6h = sh - z1h - z2h - z3h - z4h - z5h  # Rest ≈ 14 mm

    # Unterkanten der Zeilen
    z1_y = sy
    z2_y = z1_y + z1h
    z3_y = z2_y + z2h
    z4_y = z3_y + z3h
    z5_y = z4_y + z4h
    z6_y = z5_y + z5h

    def add(obj):
        in_sammlung(obj, sammlung)

    def add_linie(obj):
        weise_material_zu(obj, mat_linie)
        add(obj)

    def add_text_obj(obj):
        weise_material_zu(obj, mat_text)
        add(obj)

    def hline(tag, y):
        add_linie(erstelle_linie(f"St_H_{tag}", sx, y, sx + sw, y,
                                  LINIENSTAERKE_STEMPEL, z_linie))

    def vline(tag, x, y_bot, y_top):
        add_linie(erstelle_linie(f"St_V_{tag}", x, y_bot, x, y_top,
                                  LINIENSTAERKE_STEMPEL, z_linie))

    def lbl(tag, text, x, y):
        add_text_obj(erstelle_text(f"Lbl_{tag}", text, x, y, lbl_sz, z_text))

    def val(tag, text, x, y):
        add_text_obj(erstelle_text(f"Val_{tag}", text, x, y, val_sz, z_text))

    # Horizontale Trennlinien
    for rz in [z2_y, z3_y, z4_y, z5_y, z6_y]:
        hline(f"{rz:.0f}", rz)

    # ---- Z1: Plannummer | Maßstab | Datum | Revision ----
    # Spaltenbreiten: 30% | 25% | 25% | 20%
    z1_cols = [
        (0.00, "Plannummer",  "XXX-000-L-001"),
        (0.30, "Maßstab",     "1 : 500"),
        (0.55, "Datum",       "2026-06-16"),
        (0.80, "Revision",    "00"),
    ]
    for i, (cx_norm, beschriftung, beispiel) in enumerate(z1_cols):
        cx = sx + sw * cx_norm
        if i > 0:
            vline(f"Z1_{i}", cx, z1_y, z2_y)
        lbl(f"Z1_{i}_L", beschriftung + ":", cx + pad, z2_y - lbl_sz - pad)
        val(f"Z1_{i}_V", beispiel,           cx + pad, z1_y + pad)

    # ---- Z2: Bearbeiter | Geprüft | Freigegeben ----
    z2_cols = [
        (0.00, "Bearbeiter"),
        (0.40, "Geprüft"),
        (0.70, "Freigegeben"),
    ]
    for i, (cx_norm, beschriftung) in enumerate(z2_cols):
        cx = sx + sw * cx_norm
        if i > 0:
            vline(f"Z2_{i}", cx, z2_y, z3_y)
        lbl(f"Z2_{i}_L", beschriftung + ":", cx + pad, z3_y - lbl_sz - pad)

    # ---- Z3: Baulastträger ----
    lbl("Z3_L", "Baulastträger:",         sx + pad, z4_y - lbl_sz - pad)
    val("Z3_V", "Landesbetrieb Straßenbau NRW", sx + pad, z3_y + pad)

    # ---- Z4: Gemeinde | Landkreis | Bundesland ----
    z4_cols = [
        (0.00, "Gemeinde"),
        (0.40, "Landkreis"),
        (0.70, "Bundesland"),
    ]
    for i, (cx_norm, beschriftung) in enumerate(z4_cols):
        cx = sx + sw * cx_norm
        if i > 0:
            vline(f"Z4_{i}", cx, z4_y, z5_y)
        lbl(f"Z4_{i}_L", beschriftung + ":", cx + pad, z5_y - lbl_sz - pad)

    # ---- Z5: Planinhalt ----
    lbl("Z5_L", "Planinhalt:", sx + pad, z6_y - lbl_sz - pad)
    val("Z5_V", "Lageplan — Straßenentwurf K 42n", sx + pad, z5_y + pad)

    # ---- Z6: Auftraggeber (links) | Projektnummer / -titel (rechts) ----
    vdiv = sx + sw * 0.50
    vline("Z6_M", vdiv, z6_y, z6_y + z6h)

    lbl("Z6_AG_L", "Auftraggeber:",  sx    + pad, z6_y + z6h - lbl_sz - pad)
    lbl("Z6_PN_L", "Projektnummer:", vdiv  + pad, z6_y + z6h - lbl_sz - pad)
    val("Z6_PT_L", "Musterstraße K 42n",
        vdiv  + pad, z6_y + pad)


# ==============================================================================
#  HAUPTFUNKTION
# ==============================================================================

def erstelle_blattrahmen():
    # ---- Szene vorbereiten ----
    bpy.context.scene.unit_settings.scale_length = 0.001
    bpy.context.scene.unit_settings.length_unit  = "MILLIMETERS"

    # ---- Papierformat ----
    pw, ph = DIN_FORMATE[PAPIERFORMAT]
    if QUERFORMAT:
        pw, ph = ph, pw

    # Zeichenrahmen (innen)
    ix = RAND_LINKS
    iy = RAND_UNTEN
    iw = pw - RAND_LINKS - RAND_RECHTS
    ih = ph - RAND_UNTEN - RAND_OBEN

    # ---- Sammlung ----
    loesche_sammlung("Blattrahmen")
    s = neue_sammlung("Blattrahmen")

    # ---- Materialien ----
    mat_papier  = erstelle_material("mat_papier",  (1.00, 1.00, 0.98, 1.0))
    mat_linie   = erstelle_material("mat_linie",   (0.00, 0.00, 0.00, 1.0))
    mat_stempel = erstelle_material("mat_stempel", (0.93, 0.93, 0.93, 1.0))
    mat_text    = erstelle_material("mat_text",    (0.00, 0.00, 0.00, 1.0))

    def add(obj, mat=None):
        if mat:
            weise_material_zu(obj, mat)
        in_sammlung(obj, s)

    # ---- Papierhintergrund ----
    add(erstelle_gefuelltes_rechteck("Papier", 0, 0, pw, ph, z=-0.002), mat_papier)

    # ---- Blattrand ----
    add(erstelle_rechteck_kurve("Blattrand", 0, 0, pw, ph,
                                LINIENSTAERKE_RAND, z=0.0), mat_linie)

    # ---- Zeichenrahmen ----
    add(erstelle_rechteck_kurve("Zeichenrahmen", ix, iy, iw, ih,
                                LINIENSTAERKE_RAHMEN, z=0.001), mat_linie)

    # ---- Stempelfeld ----
    st_h = STEMPEL_HOEHE
    st_x = ix
    st_y = iy
    st_w = iw

    add(erstelle_gefuelltes_rechteck("Stempel_BG", st_x, st_y, st_w, st_h,
                                     z=0.001), mat_stempel)
    add(erstelle_rechteck_kurve("Stempel_Rahmen", st_x, st_y, st_w, st_h,
                                LINIENSTAERKE_STEMPEL, z=0.002), mat_linie)

    baue_stempelfeld(s, st_x, st_y, st_w, st_h, mat_linie, mat_text)

    # ---- Kamera ----
    richte_kamera_ein(pw, ph)

    print(
        f"[Blattrahmen] {PAPIERFORMAT}"
        f" {'Quer' if QUERFORMAT else 'Hoch'}format"
        f" {pw:.0f}×{ph:.0f} mm — fertig."
    )


# ==============================================================================
#  KAMERA
# ==============================================================================

def richte_kamera_ein(pw: float, ph: float):
    """Richtet eine orthografische Draufsicht-Kamera auf das Blatt aus."""
    name = "Kamera_Blattrahmen"
    if name in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)

    kdata = bpy.data.cameras.new(name)
    kdata.type = "ORTHO"
    kdata.ortho_scale = u(max(pw, ph)) * 1.05

    kobj = bpy.data.objects.new(name, kdata)
    bpy.context.scene.collection.objects.link(kobj)
    kobj.location = (u(pw / 2), u(ph / 2), 1.0)
    kobj.rotation_euler = (0.0, 0.0, 0.0)

    bpy.context.scene.camera = kobj

    # Renderauflösung proportional (5 px/mm)
    ppm = 5
    bpy.context.scene.render.resolution_x = int(pw * ppm)
    bpy.context.scene.render.resolution_y = int(ph * ppm)
    bpy.context.scene.render.resolution_percentage = 100


# ==============================================================================
#  EINSTIEGSPUNKT
# ==============================================================================

if __name__ == "__main__":
    erstelle_blattrahmen()
