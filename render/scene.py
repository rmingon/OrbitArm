"""OrbitArm: studio render, motion animation and exploded view.

Run headless with Blender 4.2+ (tested on 5.1):

    blender -b -P render/scene.py -- --range 0 449 --out render/frames
    blender -b -P render/scene.py -- --frames 0,300 --scale 50 --out /tmp/test

Meshes come from Fusion (see export_fusion.py), in centimetres, Fusion axes (Y up).
The whole kinematic chain is rebuilt here: 4 axes, each one driven through a
planetary gear set (sun 12T, planets 24T, ring 60T, carrier fixed -> 5:1).
"""
import bpy, os, sys, json, math
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
MESH = os.path.join(HERE, 'meshes')
FPS = 30
DURATION = 15.0            # seconds, loops seamlessly
SUN_T, PLANET_T, RING_T = 12, 24, 60

# ----------------------------------------------------------------------------- args
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def arg(name, default=None, n=1):
    if name in argv:
        i = argv.index(name)
        return argv[i + 1] if n == 1 else argv[i + 1:i + 1 + n]
    return default
OUT = os.path.abspath(arg('--out', os.path.join(HERE, 'frames')))
SCALE = int(arg('--scale', 100))
SAMPLES = int(arg('--samples', 48))
if arg('--frames'):
    FRAMES = [int(x) for x in arg('--frames').split(',')]
else:
    a, b = arg('--range', ['0', str(int(DURATION * FPS) - 1)], n=2)
    FRAMES = list(range(int(a), int(b) + 1, int(arg('--step', 1))))
RES = (int(arg('--width', 1280)), int(arg('--height', 960)))

# ----------------------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
col = sc.collection

def setp(obj, name, value):
    if hasattr(obj, name):
        try:
            setattr(obj, name, value)
            return True
        except Exception as e:
            print('WARN', name, e)
    else:
        print('WARN missing', type(obj).__name__, name)
    return False

for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.resolution_percentage = SCALE
sc.render.fps = FPS
sc.render.image_settings.file_format = 'PNG'
sc.render.film_transparent = False
ee = sc.eevee
setp(ee, 'taa_render_samples', SAMPLES)
setp(ee, 'use_raytracing', True)
setp(ee, 'use_shadows', True)
setp(ee, 'shadow_ray_count', 2)
setp(ee, 'shadow_step_count', 8)
if hasattr(ee, 'ray_tracing_options'):
    setp(ee.ray_tracing_options, 'resolution_scale', '1')
    setp(ee.ray_tracing_options, 'use_denoise', True)
setp(ee, 'use_fast_gi', True)
setp(ee, 'fast_gi_method', 'GLOBAL_ILLUMINATION')
setp(sc.view_settings, 'view_transform', 'AgX')
for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
    try:
        sc.view_settings.look = look
        break
    except TypeError:
        pass

BG = (0.0075, 0.0085, 0.011)

# ----------------------------------------------------------------------------- materials
def principled(name, color, rough=0.5, metal=0.0, coat=0.0, coat_rough=0.1, alpha=1.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Coat Roughness'].default_value = coat_rough
    b.inputs['Specular IOR Level'].default_value = spec
    b.inputs['Alpha'].default_value = alpha
    if alpha < 1:
        setp(m, 'surface_render_method', 'BLENDED')
        setp(m, 'use_transparency_overlap', False)
        setp(m, 'use_backface_culling', True)
    return m

MAT = {
    'shell':   principled('shell',   (0.80, 0.80, 0.78), rough=0.36, coat=0.25, coat_rough=0.25),
    'dark':    principled('dark',    (0.020, 0.022, 0.026), rough=0.5, coat=0.08, coat_rough=0.3, spec=0.3),
    'planet':  principled('planet',  (1.0, 0.23, 0.012), rough=0.38, coat=0.15),
    'sun':     principled('sun',     (0.78, 0.78, 0.80), rough=0.24, metal=1.0),
    'carrier': principled('carrier', (0.20, 0.21, 0.23), rough=0.30, metal=1.0),
    'smoke':   principled('smoke',   (0.10, 0.125, 0.15), rough=0.12, alpha=0.40, spec=1.0),
}

# ----------------------------------------------------------------------------- meshes
def load(name):
    bpy.ops.wm.obj_import(filepath=os.path.join(MESH, name + '.obj'), forward_axis='Y', up_axis='Z')
    o = bpy.context.selected_objects[0]
    o.name = name
    return o

def clone(src, name, M):
    o = src.copy()
    o.data = src.data.copy()
    o.name = name
    col.objects.link(o)
    o.data.transform(M)
    return o

def flip(p_from, dir_from, p_to, dir_to, cx):
    """Rigid 180 deg turn that maps one link onto the next one: X is mirrored
    (x -> cx - x) and, in the YZ plane, the pocket p_from/direction dir_from land
    on p_to/dir_to. Links alternate sides along the chain, so this is how a part
    bolted on link N is carried over to link N+1."""
    a = (Vector(dir_from).normalized() + Vector(dir_to).normalized()).normalized()
    R = Matrix(((2 * a[0] * a[0] - 1, 2 * a[0] * a[1]), (2 * a[0] * a[1], 2 * a[1] * a[1] - 1)))
    t = Vector(p_to) - R @ Vector(p_from)
    return Matrix(((-1, 0, 0, cx),
                   (0, R[0][0], R[0][1], t[0]),
                   (0, R[1][0], R[1][1], t[1]),
                   (0, 0, 0, 1)))

# joint axes, Fusion coordinates in cm (y, z); every pivot runs along X except the yaw (Y)
SHOULDER = (11.9, -2.0)
ELBOW = (-8.1, -1.996)
WRIST = (-20.96, 13.32)
YAW_X, YAW_Z = -0.334, -2.004
d_link2 = (Vector(WRIST) - Vector(ELBOW)).normalized()
M12 = flip(SHOULDER, (-1, 0), ELBOW, d_link2, -0.764)     # link 1 -> link 2
M23 = flip(ELBOW, d_link2, WRIST, (-1, 0), -0.684)        # link 2 -> link 3

# ----------------------------------------------------------------------------- rig
ROOT = bpy.data.objects.new('ARM', None)
col.objects.link(ROOT)
# Fusion (cm, Y up, mounting plate on top) -> Blender (m, Z up, mounting plate on the floor)
ROOT.matrix_world = (Matrix.Translation((-YAW_X * 0.01, -YAW_Z * 0.01, 0.211))
                     @ Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
                     @ Matrix.Scale(0.01, 4))

NODES = []
DELAY_MAX = 0.55

class Node:
    def __init__(self, name, parent=None, pivot=None, axis=None, explode=(0, 0, 0), delay=0.0):
        self.parent = parent
        self.pivot = Vector(pivot) if pivot is not None else (parent.pivot.copy() if parent else Vector())
        self.rest = self.pivot - (parent.pivot if parent else Vector())
        self.axis = axis
        self.explode = Vector(explode)
        self.delay = delay
        self.angle = 0.0
        self.e = bpy.data.objects.new(name, None)
        col.objects.link(self.e)
        self.e.parent = parent.e if parent else ROOT
        NODES.append(self)

    def add(self, obj, mat):
        obj.parent = self.e
        obj.location = -self.pivot
        obj.data.materials.clear()
        obj.data.materials.append(MAT[mat])
        return self

    def apply(self, E):
        k = ease(E * (1 + DELAY_MAX) - self.delay)
        self.e.location = self.rest + k * self.explode
        r = [0.0, 0.0, 0.0]
        if self.axis is not None:
            r[self.axis] = math.radians(self.angle)
        self.e.rotation_euler = r

def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (x * 6 - 15) + 10)

meta = json.load(open(os.path.join(MESH, 'meta.json')))
def com(name):
    return meta[name]['com']

X, Y = 0, 1
GEARSETS = []   # (planet nodes, sun node, joint getter sign)

def gearset(parent, planets, sun, carrier, explode_gears, explode_carrier, M=None, tag=''):
    """Planets and sun spin on their own axes; the carrier is bolted on `parent`."""
    spin = Y if parent is None else X
    def get(name):
        o = load(name) if M is None else clone(SRC[name], name + tag, M)
        c = Vector(com(name))
        if M is not None:
            c = (M @ c.to_4d()).to_3d()
        return o, c
    pn = []
    for p in planets:
        o, c = get(p)
        pn.append(Node(o.name + '_n', parent, c, spin, explode_gears, 0.38).add(o, 'planet'))
    o, c = get(sun)
    sn = Node(o.name + '_n', parent, c, spin, explode_gears, 0.38).add(o, 'sun')
    o, c = get(carrier)
    Node(o.name + '_n', parent, None, None, explode_carrier, 0.26).add(o, 'carrier')
    return pn, sn

SRC = {}
def keep(name):
    SRC[name] = load(name)
    return SRC[name]

# --- base: plate on the floor, carrier bolted on it, ring gear cut in the turning housing
Node('plate').add(load('Corps42'), 'dark')
g_base = gearset(None, ['Corps31', 'Corps32', 'Corps33'], 'Corps30', 'Corps43', (0, -6.0, 0), (0, -2.5, 0))
yaw = Node('yaw', None, (YAW_X, 0, YAW_Z), Y, (0, -10.5, 0), 0.12)
Node('housing', yaw).add(load('Corps41'), 'dark')
Node('lid', yaw, explode=(0, -2.0, 0), delay=0.06).add(load('Corps22'), 'dark')
c11 = Node('bracket', yaw, explode=(0, -4.5, 0), delay=0.0).add(load('Composant11_1'), 'shell')
Node('cap_shoulder', c11, explode=(-4.5, 0, 0), delay=0.0).add(load('Corps27'), 'smoke')

# --- shoulder
shoulder = Node('shoulder', c11, (0, *SHOULDER), X, (12, 0, 0), 0.14)
shoulder.add(load('Composant13_1'), 'shell')
cover1 = keep('Corps6')
Node('cover1', shoulder, explode=(3.5, 0, 0)).add(cover1, 'dark')
g_sh = gearset(shoulder, ['Composant7_1', 'Composant8_1', 'Composant12_1'], 'Composant10_1', 'Composant9_1',
               (-7.5, 0, 0), (-4.5, 0, 0))
cap2 = keep('Corps46')
Node('cap_elbow', shoulder, explode=(4.5, 0, 0)).add(cap2, 'smoke')

# --- elbow
elbow = Node('elbow', shoulder, (0, *ELBOW), X, (-12, 0, 0), 0.14)
elbow.add(load('Composant14_2'), 'shell')
for n in ('Corps47', 'Corps48', 'Corps49', 'Corps50', 'Corps51'):
    keep(n)
def reuse(parent, names, eg, ec):
    """Gear set whose meshes are already loaded in SRC."""
    pn = []
    for p in names[:3]:
        pn.append(Node(p + '_n', parent, com(p), X, eg, 0.38).add(SRC[p], 'planet'))
    sn = Node(names[3] + '_n', parent, com(names[3]), X, eg, 0.38).add(SRC[names[3]], 'sun')
    Node(names[4] + '_n', parent, None, None, ec, 0.26).add(SRC[names[4]], 'carrier')
    return pn, sn
# the wrist set is cloned from the elbow set *before* the elbow meshes get re-parented
wrist_parts = {n: clone(SRC[n], n + '_w', M23) for n in ('Corps47', 'Corps48', 'Corps49', 'Corps50', 'Corps51')}
g_el = reuse(elbow, ['Corps48', 'Corps49', 'Corps50', 'Corps51', 'Corps47'], (7.5, 0, 0), (4.5, 0, 0))
Node('cover2', elbow, explode=(-3.5, 0, 0)).add(clone(cover1, 'cover2', M12), 'dark')
Node('cap_wrist', elbow, explode=(-4.5, 0, 0)).add(clone(cap2, 'cap3', M12), 'smoke')

# --- wrist: same module again (link 3 is the same part as link 2)
wrist = Node('wrist', elbow, (0, *WRIST), X, (12, 0, 0), 0.14)
wrist.add(load('Composant14_1'), 'shell')
def wcom(n):
    return (M23 @ Vector(com(n)).to_4d()).to_3d()
pn = [Node(n + '_wn', wrist, wcom(n), X, (-7.5, 0, 0), 0.38).add(wrist_parts[n], 'planet')
      for n in ('Corps48', 'Corps49', 'Corps50')]
sn = Node('Corps51_wn', wrist, wcom('Corps51'), X, (-7.5, 0, 0), 0.38).add(wrist_parts['Corps51'], 'sun')
Node('Corps47_wn', wrist, None, None, (-4.5, 0, 0), 0.26).add(wrist_parts['Corps47'], 'carrier')
g_wr = (pn, sn)
Node('cover3', wrist, explode=(3.5, 0, 0)).add(clone(cover1, 'cover3', M23 @ M12), 'dark')

# ----------------------------------------------------------------------------- stage
def floor():
    me = bpy.data.meshes.new('floor')
    s = 30
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    o = bpy.data.objects.new('floor', me)
    col.objects.link(o)
    m = bpy.data.materials.new('floor')
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.016, 0.017, 0.020, 1)
    b.inputs['Roughness'].default_value = 0.5
    b.inputs['Specular IOR Level'].default_value = 0.06
    out = nt.nodes['Material Output']
    tc = nt.nodes.new('ShaderNodeTexCoord')
    ln = nt.nodes.new('ShaderNodeVectorMath'); ln.operation = 'LENGTH'
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.interpolation_type = 'SMOOTHERSTEP'
    mr.inputs['From Min'].default_value = 0.25
    mr.inputs['From Max'].default_value = 2.4
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (*BG, 1)
    mix = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(tc.outputs['Object'], ln.inputs[0])
    nt.links.new(ln.outputs['Value'], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], mix.inputs['Fac'])
    nt.links.new(b.outputs['BSDF'], mix.inputs[1])
    nt.links.new(em.outputs['Emission'], mix.inputs[2])
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    me.materials.append(m)
floor()

w = bpy.data.worlds.new('world')
w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (*BG, 1)
w.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.0
sc.world = w

TARGET = bpy.data.objects.new('target', None)
col.objects.link(TARGET)

def area(name, loc, size, power, color=(1, 1, 1), size_y=None, spec=1.0):
    l = bpy.data.lights.new(name, 'AREA')
    l.energy = power
    l.color = color
    l.size = size
    if size_y:
        l.shape = 'RECTANGLE'
        l.size_y = size_y
    setp(l, 'specular_factor', spec)
    o = bpy.data.objects.new(name, l)
    col.objects.link(o)
    o.location = loc
    c = o.constraints.new('TRACK_TO')
    c.target = TARGET
    c.track_axis = 'TRACK_NEGATIVE_Z'
    c.up_axis = 'UP_Y'
    return o

# lights ride on a turntable that follows the camera, so the look stays constant in orbit
RIG = bpy.data.objects.new('lightrig', None)
col.objects.link(RIG)
for o in (area('key', (1.3, -1.5, 2.1), 1.6, 75, (1.0, 0.96, 0.92)),
          area('rim', (-1.7, 1.2, 1.5), 0.9, 110, (0.62, 0.78, 1.0), size_y=2.2),
          area('fill', (2.2, 1.4, 0.7), 2.0, 14, (0.85, 0.9, 1.0), spec=0.3),
          area('kick', (-1.4, -1.8, 0.35), 1.2, 12, (1.0, 0.62, 0.35), spec=0.6)):
    o.parent = RIG

cam_data = bpy.data.cameras.new('cam')
cam_data.lens = 58
cam_data.sensor_width = 36
cam_data.clip_start = 0.05
cam_data.clip_end = 100
CAM = bpy.data.objects.new('cam', cam_data)
col.objects.link(CAM)
sc.camera = CAM
c = CAM.constraints.new('TRACK_TO')
c.target = TARGET
c.track_axis = 'TRACK_NEGATIVE_Z'
c.up_axis = 'UP_Y'

# ----------------------------------------------------------------------------- timeline
def track(keys):
    """Piecewise eased interpolation through (time, values) keys."""
    def f(t):
        if t <= keys[0][0]:
            return list(keys[0][1])
        for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
            if t <= t1:
                k = ease((t - t0) / (t1 - t0))
                return [a + (b - a) * k for a, b in zip(v0, v1)]
        return list(keys[-1][1])
    return f

# angles in degrees: yaw, then each link relative to the previous one (0 = aligned)
HOME = (0, -22, 72, -58)
XPOSE = (0, -14, 44, -30)
POSE = track([
    (0.0, HOME),
    (0.3, HOME),
    (1.6, (42, 32, 52, 28)),        # reach out
    (2.9, (-18, -6, 14, -6)),       # stand tall
    (4.3, (26, -25, -40, -20)),     # reach back
    (5.8, HOME),
    (6.1, HOME),
    (8.5, XPOSE),                   # open up while the parts fly apart
    (11.7, XPOSE),
    (14.2, HOME),
])
EXPLODE = track([(6.1, (0,)), (8.5, (1,)), (11.7, (1,)), (14.2, (0,))])
# while exploded the gear trains free-run; 180 deg of joint travel is a whole number
# of teeth on every gear, so the loop closes without a visible jump
IDLE = track([(8.0, (0,)), (12.0, (180,))])
CAMERA = track([                     # azimuth, elevation, distance, target z, x, y
    (0.0, (-38, 9, 2.12, 0.36, 0.0, 0.06)),
    (5.8, (-30, 10, 2.12, 0.36, 0.0, 0.06)),
    (8.5, (-52, 14, 2.25, 0.43, 0.055, 0.10)),
    (11.7, (-66, 14, 2.25, 0.43, 0.055, 0.10)),
    (14.6, (-38, 9, 2.12, 0.36, 0.0, 0.06)),
])
REST = (0, 50, -50)   # relative link angles baked in the meshes

def set_frame(f):
    t = (f / FPS) % DURATION
    psi, p1, p2, p3 = POSE(t)
    E = EXPLODE(t)[0]
    s = IDLE(t)[0]
    q = [psi, REST[0] - p1, REST[1] - p2, REST[2] - p3]
    yaw.angle, shoulder.angle, elbow.angle, wrist.angle = q
    rp, rs = RING_T / PLANET_T, RING_T / SUN_T
    # carrier fixed on the moving link, ring on the previous one
    for (pn, sn), qj in ((g_sh, q[1]), (g_el, q[2]), (g_wr, q[3])):
        for n in pn:
            n.angle = -rp * (qj + s)
        sn.angle = rs * (qj + s)
    # base: carrier fixed on the plate, ring turns with the housing
    for n in g_base[0]:
        n.angle = rp * (q[0] + s)
    g_base[1].angle = -rs * (q[0] + s)
    for n in NODES:
        n.apply(E)
    az, el, dist, tz, tx, ty = CAMERA(t)
    az, el = math.radians(az), math.radians(el)
    TARGET.location = (tx, ty, tz)
    CAM.location = Vector((tx, ty, tz)) + dist * Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    RIG.rotation_euler = (0, 0, az - math.radians(-38))
    sc.frame_set(f)

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for f in FRAMES:
        set_frame(f)
        sc.render.filepath = os.path.join(OUT, '%04d.png' % f)
        bpy.ops.render.render(write_still=True)
        print('FRAME', f, flush=True)
