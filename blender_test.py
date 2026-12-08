"""블렌더 시험: 우리 모형 설계도(parts)를 블렌더로 그려 사진으로 저장 + 한 장당 걸린 시간 측정.
실행: blender -b --factory-startup -P blender_test.py -- 출력폴더 모형.json ...
좌표: 우리는 y가 위, 블렌더는 z가 위 → (x, y, z) → (x, -z, y)"""
import bpy, json, math, sys, time, pathlib, colorsys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = pathlib.Path(argv[0]); OUT.mkdir(parents=True, exist_ok=True)
ENGINE = argv[1]  # cycles / eevee / workbench (방식마다 따로 실행: 하나가 죽어도 나머지는 그려짐)
FILES = argv[2:]


def B(x, y, z):
    return Vector((x, -z, y))


def hexcol(v):
    s = str(v or "#C8C8C8")
    if s.startswith("#") and len(s) == 7:
        r, g, b = (int(s[i:i + 2], 16) / 255 for i in (1, 3, 5))
    else:
        r, g, b = 0.78, 0.78, 0.78
    h, l, sat = colorsys.rgb_to_hls(r, g, b)  # 너무 쨍한 색은 살짝 차분하게
    if sat > 0.55:
        sat = 0.55 + (sat - 0.55) * 0.45
    r, g, b = colorsys.hls_to_rgb(h, l, sat)
    return (r ** 2.2, g ** 2.2, b ** 2.2, 1.0)  # sRGB → 선형


_MATS = {}


def mat(col, glassy=False):
    key = (col, glassy)
    if key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.new("m"); m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = hexcol(col)
    c_ = hexcol(col)
    gray = max(c_[:3]) - min(c_[:3]) < 0.06 and c_[0] > 0.2  # 무채색 밝은 색 = 금속(철사·뚜껑)
    p.inputs["Roughness"].default_value = 0.28 if gray else 0.45
    p.inputs["Metallic"].default_value = 0.85 if gray else 0.0
    if glassy:
        try:
            p.inputs["Transmission Weight"].default_value = 0.35
        except KeyError:
            pass
    _MATS[key] = m
    return m


def finish(o, col, bevel=0.015):
    o.data.materials.append(mat(col))
    try:
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
    except Exception:
        for p in o.data.polygons:
            p.use_smooth = True
    if bevel:
        m = o.modifiers.new("bv", "BEVEL"); m.width = bevel; m.segments = 2; m.limit_method = "ANGLE"
    o.select_set(False)
    return o


def rod(p0, p1, r, col, seg=12):
    a, b = B(*p0), B(*p1)
    d = b - a
    if d.length < 1e-6:
        return
    bpy.ops.mesh.primitive_cylinder_add(vertices=seg, radius=r, depth=d.length, location=(a + b) / 2)
    o = bpy.context.object
    o.rotation_mode = "QUATERNION"; o.rotation_quaternion = d.to_track_quat("Z", "Y")
    finish(o, col, bevel=0)


def build(parts):
    for pt in parts[:40]:
        try:
            shp = str(pt.get("shape", "box")).lower()
            px, py, pz = [float(v) for v in (pt.get("pos") or [0, 0, 0])[:3]]
            sz = [abs(float(v)) for v in (pt.get("size") or [0.5, 0.5, 0.5])]
            col = pt.get("color")
            if shp == "box":
                w, h, d = (sz + [0.5, 0.5, 0.5])[:3]
                bpy.ops.mesh.primitive_cube_add(size=1, location=B(px, py + h / 2, pz))
                o = bpy.context.object; o.scale = (w, d, h); bpy.ops.object.transform_apply(scale=True)
                finish(o, col, bevel=min(0.04, min(w, h, d) * 0.15))
            elif shp in ("cyl", "cylinder", "cone"):
                r, h = (sz + [0.3, 0.5])[:2]
                rt = 0.0 if shp == "cone" else float(pt.get("r_top", r))
                bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=r, radius2=rt, depth=h, location=B(px, py + h / 2, pz))
                finish(bpy.context.object, col, bevel=min(0.03, r * 0.1))
            elif shp in ("ball", "sphere"):
                r = sz[0] if sz else 0.3; sq = float(pt.get("squash", 1.0))
                bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20, radius=r, location=B(px, py + r * sq, pz))
                o = bpy.context.object; o.scale = (1, 1, sq); finish(o, col, bevel=0)
            elif shp == "disc":
                r = sz[0] if sz else 0.4; th = sz[1] if len(sz) > 1 else 0.05
                bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r, depth=th, location=B(px, py + r, pz), rotation=(math.radians(90), 0, 0))
                finish(bpy.context.object, col, bevel=min(0.02, th * 0.3))
            elif shp in ("rod", "tube", "wire", "handle"):
                to = [float(v) for v in (pt.get("to") or [px, py + 1, pz])[:3]]
                rod((px, py, pz), to, sz[0] if sz else 0.04, col, seg=16 if (sz and sz[0] > 0.06) else 10)
            elif shp in ("wirebox", "mesh", "basket"):
                w, h, d = (sz + [1, 1, 1])[:3]
                gap = float(pt.get("gap", 0.2)); r = float(pt.get("r", 0.025))
                x0, x1, z0, z1, y0, y1 = px - w / 2, px + w / 2, pz - d / 2, pz + d / 2, py, py + h
                k = 0
                while k * gap <= w + 1e-6:
                    xx = x0 + min(w, k * gap)
                    rod((xx, y0, z0), (xx, y1, z0), r, col, 8); rod((xx, y0, z1), (xx, y1, z1), r, col, 8)
                    if pt.get("bottom", True):
                        rod((xx, y0, z0), (xx, y0, z1), r, col, 8)
                    k += 1
                k = 0
                while k * gap <= d + 1e-6:
                    zz = z0 + min(d, k * gap)
                    rod((x0, y0, zz), (x0, y1, zz), r, col, 8); rod((x1, y0, zz), (x1, y1, zz), r, col, 8)
                    k += 1
                for yy, rr in ((y0, r), (y0 + h * 0.5, r), (y1, r * 1.8)):
                    for a_, b_ in (((x0, yy, z0), (x1, yy, z0)), ((x1, yy, z0), (x1, yy, z1)), ((x1, yy, z1), (x0, yy, z1)), ((x0, yy, z1), (x0, yy, z0))):
                        rod(a_, b_, rr, col, 10)
            elif shp == "wheel":
                r, th = (sz + [0.3, 0.12])[:2]
                rot = (0, math.radians(90), 0) if str(pt.get("axis", "x")) == "x" else (math.radians(90), 0, 0)
                bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=r, depth=th, location=B(px, py + r, pz), rotation=rot)
                finish(bpy.context.object, col, bevel=min(0.02, th * 0.3))
        except Exception as e:
            print("부품 건너뜀:", pt.get("shape"), e)


def scene_setup(engine):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _MATS.clear()
    sc = bpy.context.scene
    sc.render.engine = engine
    sc.render.resolution_x, sc.render.resolution_y = 1080, 1350
    sc.render.film_transparent = False
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.018, 0.045, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    # 바닥(그림자 받는 판): 배경과 같은 남색
    bpy.ops.mesh.primitive_plane_add(size=2000, location=(0, 0, 0))
    g = bpy.context.object
    gm = bpy.data.materials.new("g"); gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.018, 0.026, 0.06, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    g.data.materials.append(gm)
    # 조명: 주광(앞 왼쪽 위) + 보조광 + 뒤 테두리빛
    for loc, en, size, col in (((-4, -5, 7), 900, 5, (1, 0.97, 0.92)), ((5, -3, 3), 250, 6, (0.75, 0.85, 1.0)), ((2, 6, 5), 500, 4, (0.6, 0.75, 1.0))):
        ld = bpy.data.lights.new("l", "AREA"); ld.energy = en; ld.size = size; ld.color = col
        lo = bpy.data.objects.new("l", ld); sc.collection.objects.link(lo); lo.location = loc
        tc = lo.constraints.new("TRACK_TO"); tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
        tgt = bpy.data.objects.new("t", None); sc.collection.objects.link(tgt); tgt.location = (0, 0, 1)
        tc.target = tgt
    return sc


def add_camera(sc, parts):
    import bmesh  # noqa
    pts = [o.matrix_world @ Vector(c) for o in sc.objects if o.type == "MESH" and o.name != "Plane" for c in o.bound_box]
    pts = [p for p in pts if abs(p.x) < 50 and abs(p.y) < 50]
    if not pts:
        pts = [Vector((0, 0, 0)), Vector((0, 0, 2))]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c = (lo + hi) / 2; size = max((hi - lo).length, 1.0)
    cam = bpy.data.cameras.new("c"); cam.lens = 50
    co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
    az, el, dist = math.radians(-35), math.radians(18), size * 2.6
    co.location = c + Vector((math.sin(az) * math.cos(el) * dist, -math.cos(az) * math.cos(el) * dist, math.sin(el) * dist))
    tgt = bpy.data.objects.new("ct", None); sc.collection.objects.link(tgt); tgt.location = c
    tc = co.constraints.new("TRACK_TO"); tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"; tc.target = tgt


def render(path, parts, engine):
    sc = scene_setup(engine)
    if engine == "CYCLES":
        sc.cycles.device = "CPU"; sc.cycles.samples = 48; sc.cycles.use_denoising = True
        try:
            sc.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:
            pass
    elif engine == "BLENDER_WORKBENCH":
        sh = sc.display.shading
        sh.light = "STUDIO"; sh.color_type = "MATERIAL"; sh.show_cavity = True; sh.show_shadows = True
        sh.show_object_outline = True; sh.cavity_type = "BOTH"
    else:
        try:
            sc.eevee.taa_render_samples = 32
            sc.eevee.use_shadows = True
        except Exception:
            pass
    build(parts)
    add_camera(sc, parts)
    sc.render.filepath = str(path)
    t = time.time()
    bpy.ops.render.render(write_still=True)
    return time.time() - t


ENG = {"cycles": "CYCLES", "eevee": "BLENDER_EEVEE_NEXT", "workbench": "BLENDER_WORKBENCH"}[ENGINE]
for f in FILES:
    spec = json.load(open(f, encoding="utf-8"))
    parts = spec.get("parts", [])
    name = pathlib.Path(f).stem
    try:
        sec = render(OUT / f"{name}_{ENGINE}.png", parts, ENG)
        line = f"{name} {ENGINE}: {sec:.1f}초"
    except Exception as e:
        line = f"{name} {ENGINE}: 실패 ({str(e)[:80]})"
    print(line)
    with open(OUT / "report.txt", "a", encoding="utf-8") as fp:  # 한 장 끝날 때마다 바로 적음
        fp.write(line + "\n")
