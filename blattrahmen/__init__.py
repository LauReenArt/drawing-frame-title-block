"""
Blattrahmen & Stempelfeld — Blender Add-on
Lageplan-Rahmen für die Straßenplanung (HOAI/RAS-konformes Stempelfeld)

Installation:
  Blender → Einstellungen → Add-ons → Installieren → blattrahmen.zip auswählen
  Add-on aktivieren → 3D Viewport → N-Panel → Tab „Blattrahmen"

Getestet: Blender 3.6 LTS / 4.x (Legacy-Add-on)
"""

bl_info = {
    "name":        "Blattrahmen & Stempelfeld",
    "author":      "LauReenArt",
    "version":     (0, 1, 0),
    "blender":     (3, 6, 0),
    "location":    "3D Viewport → N-Panel → Blattrahmen",
    "description": "DIN-Blattrahmen mit HOAI/RAS-Stempelfeld für Lagepläne (Straßenplanung)",
    "category":    "Add Mesh",
}

import bpy
import bmesh


# ==============================================================================
#  KONSTANTEN
# ==============================================================================

DIN_FORMATE = {
    "A0": (841.0, 1189.0),
    "A1": (594.0,  841.0),
    "A2": (420.0,  594.0),
    "A3": (297.0,  420.0),
    "A4": (210.0,  297.0),
}

# Rahmenabstände in mm (Heftrand links größer)
RAND_LINKS  = 20.0
RAND_RECHTS = 10.0
RAND_OBEN   = 10.0
RAND_UNTEN  = 10.0


# ==============================================================================
#  HILFSFUNKTIONEN
# ==============================================================================

def u(mm: float) -> float:
    """Millimeter → Blender-Einheiten (1 BU = 1 m)."""
    return mm * 0.001


def loesche_sammlung(name: str):
    if name in bpy.data.collections:
        s = bpy.data.collections[name]
        for obj in list(s.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(s)


def neue_sammlung(name: str) -> bpy.types.Collection:
    s = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(s)
    return s


def in_sammlung(obj: bpy.types.Object, sammlung: bpy.types.Collection):
    sammlung.objects.link(obj)
    root = bpy.context.scene.collection
    if obj.name in root.objects:
        root.objects.unlink(obj)


def erstelle_material(name: str, farbe: tuple) -> bpy.types.Material:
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


# ==============================================================================
#  GEOMETRIE-PRIMITIVEN
# ==============================================================================

def erstelle_gefuelltes_rechteck(
    name: str, x: float, y: float, b: float, h: float, z: float = 0.0
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_m")
    bm = bmesh.new()
    v0 = bm.verts.new((u(x),     u(y),     z))
    v1 = bm.verts.new((u(x + b), u(y),     z))
    v2 = bm.verts.new((u(x + b), u(y + h), z))
    v3 = bm.verts.new((u(x),     u(y + h), z))
    bm.faces.new([v0, v1, v2, v3])
    bm.to_mesh(mesh)
    bm.free()
    return bpy.data.objects.new(name, mesh)


def erstelle_poly_kurve(
    name: str, punkte: list, ls_mm: float,
    geschlossen: bool = False, z: float = 0.001,
) -> bpy.types.Object:
    """Poly-Kurve mit einstellbarer Linienstärke (Bevel)."""
    kdata = bpy.data.curves.new(name + "_k", type="CURVE")
    kdata.dimensions = "2D"
    kdata.fill_mode = "NONE"
    kdata.bevel_depth = u(ls_mm / 2.0)
    kdata.bevel_resolution = 0  # rechteckiger Querschnitt

    spline = kdata.splines.new("POLY")
    spline.points.add(len(punkte) - 1)
    for i, (px, py) in enumerate(punkte):
        spline.points[i].co = (u(px), u(py), z, 1.0)
    spline.use_cyclic_u = geschlossen

    return bpy.data.objects.new(name, kdata)


def erstelle_rechteck_kurve(
    name: str, x: float, y: float, b: float, h: float,
    ls_mm: float, z: float = 0.001,
) -> bpy.types.Object:
    punkte = [(x, y), (x + b, y), (x + b, y + h), (x, y + h)]
    return erstelle_poly_kurve(name, punkte, ls_mm, geschlossen=True, z=z)


def erstelle_linie(
    name: str, x1: float, y1: float, x2: float, y2: float,
    ls_mm: float, z: float = 0.001,
) -> bpy.types.Object:
    return erstelle_poly_kurve(name, [(x1, y1), (x2, y2)], ls_mm, z=z)


def erstelle_text(
    name: str, inhalt: str, x: float, y: float,
    schrift_mm: float, z: float = 0.003,
) -> bpy.types.Object:
    """Flaches 2D-Textobjekt."""
    kdata = bpy.data.curves.new(name + "_t", type="FONT")
    kdata.body = inhalt
    kdata.size = u(schrift_mm)
    kdata.align_x = "LEFT"
    kdata.align_y = "BOTTOM"
    kdata.extrude = 0.0
    kdata.bevel_depth = 0.0
    obj = bpy.data.objects.new(name, kdata)
    obj.location = (u(x), u(y), z)
    return obj


# ==============================================================================
#  STEMPELFELD  (Titelblock — HOAI/RAS + Revision + Behörden)
# ==============================================================================

def baue_stempelfeld(
    sammlung: bpy.types.Collection,
    sx: float, sy: float, sw: float, sh: float,
    mat_linie: bpy.types.Material,
    mat_text: bpy.types.Material,
    ls_stempel: float,
):
    """
    Stempelfeld-Raster (von unten nach oben):
      Z1  10 mm  Plannummer | Maßstab | Datum | Revision
      Z2  10 mm  Bearbeiter | Geprüft | Freigegeben
      Z3   8 mm  Baulastträger
      Z4   8 mm  Gemeinde | Landkreis | Bundesland
      Z5  10 mm  Planinhalt
      Z6  rest   Auftraggeber (50 %) | Projektnummer / Projekttitel (50 %)
    """
    z_l = 0.002   # Z-Ebene Linien
    z_t = 0.003   # Z-Ebene Text
    pad    = 1.5  # mm Innenabstand
    lbl_sz = 2.2  # mm Schrift Beschriftung
    val_sz = 3.5  # mm Schrift Wert

    z1h = 10.0
    z2h = 10.0
    z3h = 8.0
    z4h = 8.0
    z5h = 10.0
    z6h = sh - z1h - z2h - z3h - z4h - z5h

    z1_y = sy
    z2_y = z1_y + z1h
    z3_y = z2_y + z2h
    z4_y = z3_y + z3h
    z5_y = z4_y + z4h
    z6_y = z5_y + z5h

    def add_l(obj):
        weise_material_zu(obj, mat_linie)
        in_sammlung(obj, sammlung)

    def add_t(obj):
        weise_material_zu(obj, mat_text)
        in_sammlung(obj, sammlung)

    def hline(tag, y):
        add_l(erstelle_linie(f"St_H_{tag}", sx, y, sx + sw, y, ls_stempel, z_l))

    def vline(tag, x, y0, y1):
        add_l(erstelle_linie(f"St_V_{tag}", x, y0, x, y1, ls_stempel, z_l))

    def lbl(tag, text, x, y):
        add_t(erstelle_text(f"Lbl_{tag}", text, x, y, lbl_sz, z_t))

    def val(tag, text, x, y):
        add_t(erstelle_text(f"Val_{tag}", text, x, y, val_sz, z_t))

    # Horizontale Trennlinien
    for ry in [z2_y, z3_y, z4_y, z5_y, z6_y]:
        hline(f"{ry:.0f}", ry)

    # ---- Z1: Plannummer | Maßstab | Datum | Revision ----
    for i, (cx_n, beschr, beispiel) in enumerate([
        (0.00, "Plannummer", "XXX-000-L-001"),
        (0.30, "Maßstab",    "1 : 500"),
        (0.55, "Datum",      "JJJJ-MM-TT"),
        (0.80, "Revision",   "00"),
    ]):
        cx = sx + sw * cx_n
        if i > 0:
            vline(f"Z1_{i}", cx, z1_y, z2_y)
        lbl(f"Z1_{i}_L", beschr + ":",  cx + pad, z2_y - lbl_sz - pad)
        val(f"Z1_{i}_V", beispiel,      cx + pad, z1_y + pad)

    # ---- Z2: Bearbeiter | Geprüft | Freigegeben ----
    for i, (cx_n, beschr) in enumerate([
        (0.00, "Bearbeiter"),
        (0.40, "Geprüft"),
        (0.70, "Freigegeben"),
    ]):
        cx = sx + sw * cx_n
        if i > 0:
            vline(f"Z2_{i}", cx, z2_y, z3_y)
        lbl(f"Z2_{i}_L", beschr + ":", cx + pad, z3_y - lbl_sz - pad)

    # ---- Z3: Baulastträger ----
    lbl("Z3_L", "Baulastträger:",              sx + pad, z4_y - lbl_sz - pad)
    val("Z3_V", "Landesbetrieb Straßenbau NRW", sx + pad, z3_y + pad)

    # ---- Z4: Gemeinde | Landkreis | Bundesland ----
    for i, (cx_n, beschr) in enumerate([
        (0.00, "Gemeinde"),
        (0.40, "Landkreis"),
        (0.70, "Bundesland"),
    ]):
        cx = sx + sw * cx_n
        if i > 0:
            vline(f"Z4_{i}", cx, z4_y, z5_y)
        lbl(f"Z4_{i}_L", beschr + ":", cx + pad, z5_y - lbl_sz - pad)

    # ---- Z5: Planinhalt ----
    lbl("Z5_L", "Planinhalt:",                     sx + pad, z6_y - lbl_sz - pad)
    val("Z5_V", "Lageplan — Straßenentwurf K 42n", sx + pad, z5_y + pad)

    # ---- Z6: Auftraggeber (links) | Projektnummer + -titel (rechts) ----
    vdiv = sx + sw * 0.50
    vline("Z6_M", vdiv, z6_y, z6_y + z6h)
    lbl("Z6_AG_L", "Auftraggeber:",  sx   + pad, z6_y + z6h - lbl_sz - pad)
    lbl("Z6_PN_L", "Projektnummer:", vdiv + pad, z6_y + z6h - lbl_sz - pad)
    val("Z6_PT_V", "Musterstraße K 42n", vdiv + pad, z6_y + pad)


# ==============================================================================
#  KAMERA
# ==============================================================================

def richte_kamera_ein(pw: float, ph: float):
    name = "Kamera_Blattrahmen"
    if name in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)

    kdata = bpy.data.cameras.new(name)
    kdata.type = "ORTHO"
    kdata.ortho_scale = u(max(pw, ph)) * 1.05

    kobj = bpy.data.objects.new(name, kdata)
    bpy.context.scene.collection.objects.link(kobj)
    kobj.location = (u(pw / 2.0), u(ph / 2.0), 1.0)
    kobj.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.scene.camera = kobj

    ppm = 5  # Pixel pro Millimeter
    bpy.context.scene.render.resolution_x = int(pw * ppm)
    bpy.context.scene.render.resolution_y = int(ph * ppm)
    bpy.context.scene.render.resolution_percentage = 100


# ==============================================================================
#  HAUPTBAUER
# ==============================================================================

def erstelle_blattrahmen(
    format_din: str,
    querformat: bool,
    stempel_hoehe: float,
    ls_rahmen: float,
    ls_stempel: float,
    ls_rand: float,
):
    bpy.context.scene.unit_settings.scale_length = 0.001
    bpy.context.scene.unit_settings.length_unit  = "MILLIMETERS"

    pw, ph = DIN_FORMATE[format_din]
    if querformat:
        pw, ph = ph, pw

    ix = RAND_LINKS
    iy = RAND_UNTEN
    iw = pw - RAND_LINKS - RAND_RECHTS
    ih = ph - RAND_UNTEN - RAND_OBEN

    loesche_sammlung("Blattrahmen")
    s = neue_sammlung("Blattrahmen")

    mat_papier  = erstelle_material("mat_papier",  (1.00, 1.00, 0.98, 1.0))
    mat_linie   = erstelle_material("mat_linie",   (0.00, 0.00, 0.00, 1.0))
    mat_stempel = erstelle_material("mat_stempel", (0.93, 0.93, 0.93, 1.0))
    mat_text    = erstelle_material("mat_text",    (0.00, 0.00, 0.00, 1.0))

    def add(obj, mat=None):
        if mat:
            weise_material_zu(obj, mat)
        in_sammlung(obj, s)

    add(erstelle_gefuelltes_rechteck("Papier", 0, 0, pw, ph, z=-0.002), mat_papier)
    add(erstelle_rechteck_kurve("Blattrand",     0,  0,  pw, ph, ls_rand,   z=0.000), mat_linie)
    add(erstelle_rechteck_kurve("Zeichenrahmen", ix, iy, iw, ih, ls_rahmen, z=0.001), mat_linie)

    st_h = stempel_hoehe
    add(erstelle_gefuelltes_rechteck("Stempel_BG",    ix, iy, iw, st_h, z=0.001), mat_stempel)
    add(erstelle_rechteck_kurve("Stempel_Rahmen",     ix, iy, iw, st_h, ls_stempel, z=0.002), mat_linie)

    baue_stempelfeld(s, ix, iy, iw, st_h, mat_linie, mat_text, ls_stempel)
    richte_kamera_ein(pw, ph)

    ori = "Querformat" if querformat else "Hochformat"
    print(f"[Blattrahmen] {format_din} {ori} {pw:.0f}×{ph:.0f} mm — fertig.")


# ==============================================================================
#  ADD-ON: EIGENSCHAFTEN
# ==============================================================================

class BlattrahmenEigenschaften(bpy.types.PropertyGroup):
    format_din: bpy.props.EnumProperty(
        name="DIN-Format",
        description="Papierformat nach DIN 476",
        items=[
            ("A0", "DIN A0  (841 × 1189 mm)", ""),
            ("A1", "DIN A1  (594 × 841 mm)",  ""),
            ("A2", "DIN A2  (420 × 594 mm)",  ""),
            ("A3", "DIN A3  (297 × 420 mm)",  ""),
            ("A4", "DIN A4  (210 × 297 mm)",  ""),
        ],
        default="A1",
    )
    querformat: bpy.props.BoolProperty(
        name="Querformat",
        description="Blatt quer (Landscape) statt hoch (Portrait)",
        default=False,
    )
    stempel_hoehe: bpy.props.FloatProperty(
        name="Stempelhöhe (mm)",
        description="Gesamthöhe des Stempelfelds in Millimeter",
        default=60.0, min=40.0, max=120.0,
        step=100, precision=0,
    )
    ls_rahmen: bpy.props.FloatProperty(
        name="Zeichenrahmen (mm)",
        description="Linienstärke des inneren Zeichenrahmens",
        default=0.50, min=0.10, max=2.00,
        step=5, precision=2,
    )
    ls_stempel: bpy.props.FloatProperty(
        name="Stempel-Raster (mm)",
        description="Linienstärke der Stempelfeld-Trennlinien",
        default=0.35, min=0.10, max=2.00,
        step=5, precision=2,
    )
    ls_rand: bpy.props.FloatProperty(
        name="Blattrand (mm)",
        description="Linienstärke der äußeren Blattkante",
        default=0.25, min=0.10, max=1.00,
        step=5, precision=2,
    )


# ==============================================================================
#  ADD-ON: OPERATOR
# ==============================================================================

class BLATTRAHMEN_OT_Erstellen(bpy.types.Operator):
    bl_idname  = "blattrahmen.erstellen"
    bl_label   = "Blattrahmen erstellen"
    bl_description = "Erzeugt DIN-Blattrahmen mit Stempelfeld in der aktuellen Szene"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        p = context.scene.blattrahmen

        if p.stempel_hoehe > (DIN_FORMATE[p.format_din][1] * 0.5):
            self.report({"WARNING"}, "Stempelhöhe ist mehr als 50 % der Blattlänge.")

        erstelle_blattrahmen(
            format_din    = p.format_din,
            querformat    = p.querformat,
            stempel_hoehe = p.stempel_hoehe,
            ls_rahmen     = p.ls_rahmen,
            ls_stempel    = p.ls_stempel,
            ls_rand       = p.ls_rand,
        )
        return {"FINISHED"}


# ==============================================================================
#  ADD-ON: PANEL  (N-Panel im 3D Viewport)
# ==============================================================================

class BLATTRAHMEN_PT_Panel(bpy.types.Panel):
    bl_label      = "Blattrahmen"
    bl_idname     = "BLATTRAHMEN_PT_Panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category   = "Blattrahmen"

    def draw(self, context):
        layout = self.layout
        p = context.scene.blattrahmen

        # --- Format ---
        box = layout.box()
        box.label(text="Papierformat", icon="FILE")
        row = box.row(align=True)
        row.prop(p, "format_din", text="")
        row.prop(p, "querformat", icon="FILE_REFRESH", text="Quer")

        # --- Stempelfeld ---
        box = layout.box()
        box.label(text="Stempelfeld", icon="TEXT")
        box.prop(p, "stempel_hoehe")

        # --- Linienstärken ---
        box = layout.box()
        box.label(text="Linienstärken (mm)", icon="SNAP_EDGE")
        col = box.column(align=True)
        col.prop(p, "ls_rahmen")
        col.prop(p, "ls_stempel")
        col.prop(p, "ls_rand")

        # --- Aktion ---
        layout.separator()
        layout.operator(
            "blattrahmen.erstellen",
            text="Blattrahmen erstellen",
            icon="FILE_NEW",
        )


# ==============================================================================
#  REGISTER / UNREGISTER
# ==============================================================================

_KLASSEN = [
    BlattrahmenEigenschaften,
    BLATTRAHMEN_OT_Erstellen,
    BLATTRAHMEN_PT_Panel,
]


def register():
    for cls in _KLASSEN:
        bpy.utils.register_class(cls)
    bpy.types.Scene.blattrahmen = bpy.props.PointerProperty(
        type=BlattrahmenEigenschaften
    )


def unregister():
    for cls in reversed(_KLASSEN):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.blattrahmen
