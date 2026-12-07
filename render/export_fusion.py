"""Fusion script: dump every body of the active design as an OBJ (cm, Fusion axes)
plus meta.json (visibility, volume, centre of mass, bounding box, main cylinders).

Read only: nothing is modified in the design. Run it from Fusion
(Utilities > Scripts and Add-Ins) after changing the model, then re-render.
"""
import adsk.core, adsk.fusion, os, json

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'meshes')


def export(body, name, meta):
    calc = body.meshManager.createMeshCalculator()
    calc.setQuality(adsk.fusion.TriangleMeshQualityOptions.HighQualityTriangleMesh)
    m = calc.calculate()
    co, no, idx = m.nodeCoordinatesAsDouble, m.normalVectorsAsDouble, m.nodeIndices
    with open(os.path.join(OUT, name + '.obj'), 'w') as f:
        f.write('o ' + name + '\n')
        for i in range(0, len(co), 3):
            f.write('v %.5f %.5f %.5f\n' % (co[i], co[i + 1], co[i + 2]))
        for i in range(0, len(no), 3):
            f.write('vn %.4f %.4f %.4f\n' % (no[i], no[i + 1], no[i + 2]))
        for i in range(0, len(idx), 3):
            a, b, c = idx[i] + 1, idx[i + 1] + 1, idx[i + 2] + 1
            f.write('f %d//%d %d//%d %d//%d\n' % (a, a, b, b, c, c))
    cyl = {}
    for face in body.faces:
        g = face.geometry
        if g.surfaceType == adsk.core.SurfaceTypes.CylinderSurfaceType and g.radius > 0.25:
            ax, o = g.axis, g.origin
            key = (round(abs(ax.x), 2), round(abs(ax.y), 2), round(abs(ax.z), 2), round(g.radius, 3),
                   round(o.x, 1), round(o.y, 1), round(o.z, 1))
            cyl[key] = {'axis': [round(ax.x, 3), round(ax.y, 3), round(ax.z, 3)],
                        'origin': [round(o.x, 3), round(o.y, 3), round(o.z, 3)],
                        'r': round(g.radius, 4), 'area': round(face.area, 2)}
    bb = body.boundingBox
    c = body.physicalProperties.centerOfMass
    meta[name] = {
        'visible': body.isVisible,
        'volume': round(body.volume, 3),
        'bbox': [[round(bb.minPoint.x, 3), round(bb.minPoint.y, 3), round(bb.minPoint.z, 3)],
                 [round(bb.maxPoint.x, 3), round(bb.maxPoint.y, 3), round(bb.maxPoint.z, 3)]],
        'com': [round(c.x, 3), round(c.y, 3), round(c.z, 3)],
        'tris': len(idx) // 3,
        'appearance': body.appearance.name if body.appearance else None,
        'cylinders': sorted(cyl.values(), key=lambda d: -d['area'])[:40],
    }


def run(_context):
    os.makedirs(OUT, exist_ok=True)
    design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
    root = design.rootComponent
    meta = {}
    for b in root.bRepBodies:
        export(b, b.name, meta)
    for o in root.allOccurrences:
        for b in o.bRepBodies:          # proxies: already in assembly coordinates
            export(b, o.name.replace(':', '_'), meta)
    with open(os.path.join(OUT, 'meta.json'), 'w') as f:
        json.dump(meta, f, indent=1)
