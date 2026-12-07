# OrbitArm

A 4-axis desktop robot arm where every joint is its own planetary gearbox. The ring gear is cut straight into the end of each link, so the next link bolts on with a sun, three planets and a carrier, and nothing else.

![Robot arm moving, then exploding into its parts](media/orbitarm.gif)

Full quality video: [media/orbitarm.mp4](media/orbitarm.mp4)

## How a joint works

![Exploded view](media/exploded.png)

Each link is the same part: a motor pocket at one end, an internal ring gear at the other. Links alternate sides along the arm, so the pocket of link N+1 faces the ring of link N.

- The motor sits in the pocket and drives the **sun gear** (12 teeth).
- Three **planets** (24 teeth) run on a **carrier** that is bolted to the pocket, so the carrier does not turn.
- The planets push on the **ring gear** (60 teeth) of the previous link, which is what makes the joint rotate.

With the carrier fixed, the reduction is ring / sun = 60 / 12 = **5:1**. The base uses the same gear set on a vertical axis: the carrier is bolted to the mounting plate and the housing, which carries the ring, turns with the arm.

## Specs

| | |
|---|---|
| Axes | 4: base yaw, shoulder, elbow, wrist |
| Link length (axis to axis) | 200 mm |
| Reach from the shoulder axis | 600 mm |
| Gear train | sun 12T, 3 planets 24T, ring 60T, module 1 |
| Reduction per joint | 5:1 |
| Shoulder travel | ±50° |
| Mounting plate | 117 x 90 mm |

## CAD

| File | |
|---|---|
| [cad/orbitarm.f3d](cad/orbitarm.f3d) | Fusion 360 archive, the source of truth |
| [cad/orbitarm.step](cad/orbitarm.step) | STEP export for any other CAD tool |

The STEP file only holds the bodies that are visible in the Fusion design. The gear caps, the motor cover and the elbow planets are hidden there, so open the F3D to get them.

## Status

Work in progress.

- [x] Base, shoulder and elbow gear sets
- [x] Link, gear caps and motor cover
- [ ] Wrist gear set, caps and covers for links 2 and 3 (the renders reuse the elbow and shoulder parts there)
- [ ] Motors and fasteners
- [ ] Tool flange on the last ring
- [ ] Electronics and firmware

## Renders

The pictures are made with Blender from meshes exported out of Fusion. The Blender script rebuilds the kinematic chain, spins every gear at its real ratio and drives the exploded view, so the animation stays correct when the model changes.

```sh
# 1. In Fusion: run render/export_fusion.py (Utilities > Scripts and Add-Ins)
#    It writes render/meshes/*.obj and meta.json, and does not modify the design.

# 2. Render the 450 frames (about 15 minutes on an Apple M5, EEVEE)
blender -b -P render/scene.py -- --range 0 449 --out render/frames

# 3. Encode
./render/encode.sh
```

Quick checks while tuning poses or lights:

```sh
blender -b -P render/scene.py -- --frames 0,300 --scale 50 --out /tmp/arm
```

Poses, timing, camera moves and explode distances are plain tables near the bottom of `render/scene.py`.
