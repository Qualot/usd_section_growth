"""Triangle clipping and seam splitting adapted from growth_linear and growth_angular."""

import numpy as np
from pxr import Sdf, Usd, UsdGeom, Vt

MODES = ("linear", "radial", "angular")
# Fraction of the build time spent sweeping around the axis.
ANGLE_WEIGHT = 0.68
START_ANGLE = np.arctan2(-0.8, 0.6)  # near side, seen from the camera


def sweep(part, rmin, rmax):
    # Split triangles crossing the starting ray. Each side needs its own
    # copy of the boundary, with angular phase 0 or 1 respectively.
    xy = part.xy
    c, s = np.cos(START_ANGLE), np.sin(START_ANGLE)
    y = xy[:, 1] * c - xy[:, 0] * s
    phase = np.arctan2(y, xy[:, 0] * c + xy[:, 1] * s) % (2 * np.pi) / (2 * np.pi)
    cut = np.ptp(phase[part.idx], axis=1) > 0.5
    ids = part.idx[cut]
    ns = part.n[cut]
    faces = [part.idx[~cut]]
    normals = [part.n[~cut]]
    points = [part.p]
    angles = [phase]
    radii = [part.d]
    offset = len(part.p)
    for side in (0, 1):
        inside = (phase[ids] < 0.5) if side == 0 else (phase[ids] >= 0.5)
        for count in (1, 2):
            use = inside.sum(1) == count
            if not use.any():
                continue
            first = np.argmax(inside[use] == (count == 1), axis=1)
            rows = np.arange(len(first))[:, None]
            cols = (first[:, None] + np.arange(3)) % 3
            ix = ids[use][rows, cols]
            n = ns[use][rows, cols]
            d = y[ix]
            f = (
                np.divide(
                    d[:, :1],
                    d[:, :1] - d[:, 1:],
                    out=np.zeros_like(d[:, 1:]),
                    where=d[:, :1] != d[:, 1:],
                )
            )[:, :, None]

            def cross(v):
                return (v[:, :1] + f * (v[:, 1:] - v[:, :1])).reshape(-1, v.shape[-1])

            points.append(cross(part.p[ix]))
            radii.append(np.linalg.norm(cross(xy[ix]), axis=1))
            angles.append(np.full(2 * len(ix), side))
            nc = cross(n)
            nc /= np.maximum(np.linalg.norm(nc, axis=1, keepdims=True), 1e-8)
            alln = np.concatenate((n, nc.reshape(-1, 2, 3)), axis=1)
            indices = np.column_stack(
                (ix, offset + np.arange(len(ix) * 2).reshape(-1, 2))
            )
            offset += 2 * len(ix)
            for tri in [[0, 3, 4]] if count == 1 else [[3, 1, 2], [3, 2, 4]]:
                faces.append(indices[:, tri])
                normals.append(alln[:, tri])
    part.p = np.concatenate(points).astype(np.float32)
    part.idx = np.concatenate(faces).astype(np.int32)
    part.n = np.concatenate(normals).astype(np.float32)
    radial = np.clip((np.concatenate(radii) - rmin) / (rmax - rmin), 0, 1)
    part.phase = np.concatenate(angles)
    part.radial = radial
    del part.xy


class Section:
    def __init__(self, p):
        self.m = m = UsdGeom.Mesh(p)
        attrs = [
            m.GetPointsAttr(),
            m.GetFaceVertexCountsAttr(),
            m.GetFaceVertexIndicesAttr(),
            m.GetNormalsAttr(),
        ]
        if any(a.GetNumTimeSamples() for a in attrs) or p.IsInstanceProxy():
            raise ValueError(f"{p.GetPath()}: static editable meshes only")
        self.p, counts, ids, n = [np.asarray(a.Get()) for a in attrs]
        if (
            ids.ndim != 1
            or not ids.size
            or counts.ndim != 1
            or counts.min() < 3
            or counts.sum() != len(ids)
            or ids.min() < 0
            or ids.max() >= len(self.p)
        ):
            raise ValueError(f"{p.GetPath()}: invalid or empty topology")
        # Fan triangulation for convex polygons.
        face = np.repeat(np.arange(len(counts)), counts - 2)
        start = (counts.cumsum() - counts)[face]
        second = np.arange(len(face)) + 2 * face + 1
        corners = np.column_stack((start, second, second + 1))
        self.idx = ids[corners]
        interp = m.GetNormalsInterpolation()
        if n.ndim == 2 and len(n):
            index = {
                "faceVarying": corners,
                "vertex": self.idx,
                "varying": self.idx,
                "uniform": face[:, None],
                "constant": np.array([[0]]),
            }[interp]
            self.n = np.broadcast_to(n[index], self.idx.shape + (3,)).copy()
        else:
            v = self.p[self.idx]
            normal = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
            normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
            if m.GetOrientationAttr().Get() == "leftHanded":
                normal *= -1
            self.n = np.repeat(normal[:, None, :], 3, axis=1)
        mat = np.array(m.ComputeLocalToWorldTransform(0))
        self.world = self.p @ mat[:3, :3] + mat[3, :3]
        self.visible = m.GetVisibilityAttr()

    def prepare(self):
        self.m.CreateSubdivisionSchemeAttr().Set("none")
        self.m.SetNormalsInterpolation("faceVarying")
        for key in ("primvars:st", "primvars:st:indices"):
            attr = self.m.GetPrim().GetAttribute(key)
            if attr:
                attr.Block()

    def draw(self, t, time):
        m = self.m
        if t is None or t < self.lo.min():
            self.visible.Set("invisible", time)
            return
        # Fully exposed triangles retain their original indices and corner normals.
        full = self.hi <= t
        faces = [self.idx[full]]
        norms = [self.n[full]]
        pts = [self.p]
        offset = len(self.p)
        mask = (self.lo < t) & ~full
        ids = self.idx[mask]
        inside = self.d[ids] <= t
        for k in (1, 2):
            use = inside.sum(1) == k
            if not use.any():
                continue
            # Rotate the lone inside or outside vertex to the first corner.
            first = np.argmax(inside[use] == (k == 1), axis=1)
            rows = np.arange(len(first))[:, None]
            cols = (first[:, None] + np.arange(3)) % 3
            ix = ids[use][rows, cols]
            n = self.n[mask][use][rows, cols]
            d = self.d[ix]
            f = ((t - d[:, :1]) / (d[:, 1:] - d[:, :1]))[:, :, None]

            def intersect(v):
                return v[:, :1] + f * (v[:, 1:] - v[:, :1])

            pts.append(intersect(self.p[ix]).reshape(-1, 3))
            normals = intersect(n)
            normals /= np.maximum(np.linalg.norm(normals, axis=2, keepdims=True), 1e-8)
            indices = np.column_stack(
                (ix, offset + np.arange(len(ix) * 2).reshape(-1, 2))
            )
            offset += len(ix) * 2
            alln = np.concatenate((n, normals), axis=1)
            for tri in [[0, 3, 4]] if k == 1 else [[3, 1, 2], [3, 2, 4]]:
                faces.append(indices[:, tri])
                norms.append(alln[:, tri])
        ids = np.concatenate(faces).ravel()

        def vec(a):
            return Vt.Vec3fArray.FromNumpy(
                np.ascontiguousarray(np.concatenate(a).reshape(-1, 3), dtype=np.float32)
            )

        m.GetPointsAttr().Set(vec(pts), time)
        m.GetFaceVertexIndicesAttr().Set(
            Vt.IntArray.FromNumpy(ids.astype(np.int32)), time
        )
        m.GetFaceVertexCountsAttr().Set(
            Vt.IntArray.FromNumpy(np.full(len(ids) // 3, 3, np.int32)), time
        )
        m.GetNormalsAttr().Set(vec(norms), time)
        self.visible.Set("inherited", time)


class Group:
    def __init__(self, root, mode):
        if mode not in MODES:
            raise ValueError(mode)
        self.mode = mode
        self.weight = None
        self.parts = [Section(p) for p in Usd.PrimRange(root) if p.IsA(UsdGeom.Mesh)]
        if not self.parts:
            raise ValueError("Select a Mesh or a parent containing meshes")
        for q in self.parts:
            q.xy = q.world[:, :2]
            q.d = q.world[:, 2] if mode == "linear" else np.linalg.norm(q.xy, axis=1)
            q.lo = q.d[q.idx].min(1)
            q.hi = q.d[q.idx].max(1)
        self.lo = min(q.lo.min() for q in self.parts)
        self.hi = max(q.hi.max() for q in self.parts)
        if mode == "angular":
            for q in self.parts:
                sweep(q, self.lo, self.hi if self.hi > self.lo else self.lo + 1)
            self.lo, self.hi = 0.0, 1.0

    def prepare(self):
        for q in self.parts:
            q.prepare()

    def draw(self, value, time=Usd.TimeCode.Default(), weight=ANGLE_WEIGHT):
        if self.mode == "angular":
            weight = float(np.clip(weight, 0, 1))
            if self.weight != weight:
                for q in self.parts:
                    q.d = weight * q.phase + (1 - weight) * q.radial
                    distances = q.d[q.idx]
                    q.lo = distances.min(1)
                    q.hi = distances.max(1)
                self.weight = weight
        x = float(np.clip(value, 0, 1))
        t = (
            None
            if x == 0 or (self.lo == self.hi and x < 1)
            else self.lo + (self.hi - self.lo) * x
        )
        if x == 1:
            t = np.inf
        for q in self.parts:
            q.draw(t, time)


SECTION = "growth:section"
WEIGHT = "growth:angleWeight"
DEFAULTS = {SECTION: 1.0, WEIGHT: ANGLE_WEIGHT}


def read_value(prim, name, time):
    value = prim.GetAttribute(name).Get(time)
    return DEFAULTS[name] if value is None else float(value)


def edit_value(prim, name, value, frame, action="edit"):
    attr = prim.GetAttribute(name)
    if action == "delete":
        if not attr or frame not in attr.GetTimeSamples():
            raise ValueError("No key at this frame")
        if not attr.ClearAtTime(frame) or frame in attr.GetTimeSamples():
            raise ValueError("Check the active edit layer")
        return
    if not attr:
        attr = prim.CreateAttribute(name, Sdf.ValueTypeNames.Float)
    keyed = action == "key" or attr.GetNumTimeSamples() > 0
    if keyed and attr.Get() is None:
        attr.Set(DEFAULTS[name])
    if not attr.Set(
        float(np.clip(value, 0, 1)), frame if keyed else Usd.TimeCode.Default()
    ):
        raise ValueError("Could not write USD attribute")


class Preview:
    def __init__(self, stage):
        self.stage = stage
        self.layer = Sdf.Layer.CreateAnonymous("growth.usda")
        stage.GetSessionLayer().subLayerPaths.insert(0, self.layer.identifier)
        self.groups = {}
        self.last = {}

    def close(self):
        paths = self.stage.GetSessionLayer().subLayerPaths
        if self.layer.identifier in paths:
            paths.remove(self.layer.identifier)

    def refresh(self):
        self.layer.Clear()
        self.groups.clear()
        self.last.clear()
        for p in self.stage.Traverse():
            if not p.HasAttribute("growth:section"):
                continue
            path = p.GetPath()
            if any(path.HasPrefix(k) for k in self.groups):
                continue
            mode = p.GetAttribute("growth:mode").Get() or "linear"
            self.groups[path] = Group(p, mode)

    def update(self, time, read=read_value):
        for path, g in self.groups.items():
            p = self.stage.GetPrimAtPath(path)
            if not p or not p.HasAttribute("growth:section"):
                self.refresh()
                return
            x = read(p, SECTION, time)
            weight = (
                read(p, WEIGHT, time) if g.mode == "angular" else ANGLE_WEIGHT
            )
            if self.last.get(path) == (x, weight):
                continue
            with Usd.EditContext(self.stage, self.layer):
                if path not in self.last:
                    g.prepare()
                g.draw(x, weight=weight)
            self.last[path] = (x, weight)
