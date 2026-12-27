from pathlib import Path
import sys
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "exts/growth.section"))
from growth_section.core import Group


def ring(stage, path, r, R, z, Z, color):
    m = UsdGeom.Mesh.Define(stage, path)
    points = []
    faces = []
    N = 64
    for i in range(N):
        a = 2 * np.pi * i / N
        for radius, h in [(r, z), (R, z), (R, Z), (r, Z)]:
            points.append((radius * np.cos(a), radius * np.sin(a), h))
        for j in range(4):
            k = (j + 1) % 4
            faces.extend(
                [4 * i + j, 4 * i + k, 4 * ((i + 1) % N) + k, 4 * ((i + 1) % N) + j]
            )
    m.CreatePointsAttr(points)
    m.CreateFaceVertexIndicesAttr(faces[::-1])
    m.CreateFaceVertexCountsAttr([4] * (4 * N))
    m.CreateSubdivisionSchemeAttr("none")
    m.CreateDoubleSidedAttr(True)
    m.CreateDisplayColorAttr([color])


def build(bake):
    stage = Usd.Stage.CreateInMemory()
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/World").GetPrim())
    UsdGeom.SetStageUpAxis(stage, "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.SetStartTimeCode(0)
    stage.SetEndTimeCode(96)
    stage.SetTimeCodesPerSecond(24)
    camera = UsdGeom.Camera.Define(stage, "/World/Camera")
    camera.AddTransformOp().Set(
        Gf.Matrix4d()
        .SetLookAt(Gf.Vec3d(6, -8, 7), Gf.Vec3d(0, 0, 1), Gf.Vec3d(0, 0, 1))
        .GetInverse()
    )
    camera.CreateFocalLengthAttr(34)
    light = UsdLux.DistantLight.Define(stage, "/World/Key")
    light.CreateIntensityAttr(2600)
    light.AddRotateXYZOp().Set((35, 20, 0))
    UsdLux.DomeLight.Define(stage, "/World/Fill").CreateIntensityAttr(450)
    for mode, t0, t1, specs in [
        ("radial", 0, 36, [(0.25, 2.4, 0, 0.2, (0.11, 0.22, 0.35))]),
        (
            "linear",
            12,
            72,
            [
                (0.54, 0.8, 0.2, 2.35, (0.04, 0.63, 0.61)),
                (0.84, 1.0, 0.2, 1.65, (0.38, 0.8, 0.82)),
            ],
        ),
        (
            "angular",
            26,
            96,
            [
                (1.72, 2.15, 0.2, 1.15, (1.0, 0.36, 0.055)),
                (1.62, 2.25, 1.15, 1.31, (1.0, 0.68, 0.15)),
            ],
        ),
    ]:
        path = "/World/" + mode
        root = UsdGeom.Xform.Define(stage, path).GetPrim()
        for i, spec in enumerate(specs):
            ring(stage, path + "/Ring" + str(i), *spec)
        if mode == "angular":
            weight = root.CreateAttribute(
                "growth:angleWeight", Sdf.ValueTypeNames.Float
            )
            weight.Set(0.68)
            for key, ratio in [(26, 0.35), (60, 0.68), (96, 1.0)]:
                weight.Set(ratio, key)
        if bake:
            g = Group(root, mode)
            g.prepare()
        else:
            root.CreateAttribute("growth:mode", Sdf.ValueTypeNames.Token).Set(mode)
            attr = root.CreateAttribute("growth:section", Sdf.ValueTypeNames.Float)
            attr.Set(1.0)
        for frame in range(t0, t1 + 1):
            x = (frame - t0) / (t1 - t0)
            x = float(np.float32(x * x * (3 - 2 * x)))
            if bake:
                g.draw(x, frame, weight.Get(frame) if mode == "angular" else 0.68)
            else:
                attr.Set(x, frame)
        if bake and mode == "angular":
            root.RemoveProperty("growth:angleWeight")
    stage.GetRootLayer().Export(
        str(ROOT / "samples" / ("growth.usdc" if bake else "editable.usda"))
    )


if __name__ == "__main__":
    build(False)
    build(True)
