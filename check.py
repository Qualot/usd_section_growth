from demo import ROOT, Usd, UsdGeom, np
from growth_section.core import Preview

stage = Usd.Stage.Open(str(ROOT / "samples/editable.usda"))
original = stage.GetRootLayer().ExportToString()
preview = Preview(stage)
preview.refresh()
baked = Usd.Stage.Open(str(ROOT / "samples/growth.usdc"))
assert len(preview.groups) == 3
for frame in [96, 48, 0, *range(97)]:
    preview.update(frame)
    for p in stage.Traverse():
        if not p.IsA(UsdGeom.Mesh):
            continue
        m = UsdGeom.Mesh(p)
        other = UsdGeom.Mesh.Get(baked, p.GetPath())
        visible = m.ComputeVisibility(frame) != "invisible"
        assert visible == (other.ComputeVisibility(frame) != "invisible")
        if frame in (0, 96):
            assert visible == bool(frame)
        if not visible:
            continue
        ids = np.array(other.GetFaceVertexIndicesAttr().Get(frame))
        pts = np.array(other.GetPointsAttr().Get(frame))
        assert len(ids) == 3 * len(other.GetFaceVertexCountsAttr().Get(frame))
        assert ids.min() >= 0 and ids.max() < len(pts) and np.isfinite(pts).all()
        assert len(ids) == len(other.GetNormalsAttr().Get(frame))
        assert np.array_equal(ids, m.GetFaceVertexIndicesAttr().Get())
        np.testing.assert_allclose(pts, m.GetPointsAttr().Get(), atol=2e-5)
preview.close()
assert not stage.GetSessionLayer().subLayerPaths
assert original == stage.GetRootLayer().ExportToString()
print("OK")

from growth_section.core import edit_value, read_value, SECTION, WEIGHT
from demo import ring

s = Usd.Stage.CreateInMemory()
root = UsdGeom.Xform.Define(s, "/Test").GetPrim()
ring(s, "/Test/M", 1, 2, 0, 1, (1, 1, 1))
from pxr import Sdf

root.CreateAttribute("growth:mode", Sdf.ValueTypeNames.Token).Set("angular")
assert read_value(root, WEIGHT, 0) == 0.68
for name in (SECTION, WEIGHT):
    edit_value(root, name, 0.5, 0)
    edit_value(root, name, 0, 0, "key")
    edit_value(root, name, 1, 24, "key")
    assert read_value(root, name, 12) == 0.5
    edit_value(root, name, 0.75, 12)
    assert read_value(root, name, 12) == 0.75
    assert root.GetAttribute(name).GetBracketingTimeSamples(12) == (12, 12)
    edit_value(root, name, 0, 12, "delete")
    assert read_value(root, name, 12) == 0.5
    if name == SECTION:
        for t in (0, 24):
            edit_value(root, name, 0, t, "delete")
        assert read_value(root, name, 0) == 0.5
pr = Preview(s)
pr.refresh()


def geometry(t):
    pr.update(t)
    return np.array(UsdGeom.Mesh.Get(s, "/Test/M").GetPointsAttr().Get())


first = geometry(0)
assert not np.array_equal(first, geometry(24))
assert np.array_equal(first, geometry(0))
pr.close()
print("Key insertion, interpolation, deletion and weight-only animation OK")
