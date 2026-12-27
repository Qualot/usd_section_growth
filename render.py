"""Small CPU rasterizer for the baked demo's world-space triangle meshes."""

from PIL import Image
from demo import ROOT, Usd, UsdGeom, np

stage = Usd.Stage.Open(str(ROOT / "samples/growth.usdc"))
camera = UsdGeom.Camera.Get(stage, "/World/Camera").GetCamera(0)
view = np.asarray(camera.transform.GetInverse())
width, height = 800, 540
focal = width * camera.focalLength / camera.horizontalAperture


def render(frame):
    rgb = np.full((height, width, 3), [14, 23, 37], dtype=np.uint8)
    depth = np.full((height, width), np.inf)
    for p in stage.Traverse():
        if not p.IsA(UsdGeom.Mesh):
            continue
        m = UsdGeom.Mesh(p)
        if m.ComputeVisibility(frame) == "invisible":
            continue
        points = np.asarray(m.GetPointsAttr().Get(frame))
        v = points @ view[:3, :3] + view[3, :3]
        v[:, 2] *= -1
        v[:, :2] = v[:, :2] * [focal, -focal] / v[:, 2:] + [width / 2, height / 2]
        color = np.asarray(m.GetDisplayColorAttr().Get()[0])
        ns = np.asarray(m.GetNormalsAttr().Get(frame))[::3]
        shades = 255 * np.clip(
            color[None, :]
            * (0.28 + 0.8 * np.maximum(0, ns @ [-0.3, -0.6, 0.74]))[:, None],
            0,
            1,
        ) ** (1 / 2.2)
        tris = v[np.asarray(m.GetFaceVertexIndicesAttr().Get(frame)).reshape(-1, 3)]
        for tri, shade in zip(tris, shades):
            x, y, z = tri[0]
            a, b, _ = tri[1] - tri[0]
            c, d, _ = tri[2] - tri[0]
            det = a * d - b * c
            if abs(det) < 1e-8:
                continue
            l, t = np.maximum(0, np.ceil(tri[:, :2].min(0)).astype(int))
            r, h = np.minimum(
                [width, height], np.floor(tri[:, :2].max(0)).astype(int) + 1
            )
            if r <= l or h <= t:
                continue
            X = np.arange(l, r) - x
            Y = np.arange(t, h)[:, None] - y
            u = (d * X - c * Y) / det
            w = (a * Y - b * X) / det
            dist = 1 / ((1 - u - w) / z + u / tri[1, 2] + w / tri[2, 2])
            region = depth[t:h, l:r]
            mask = (u >= 0) & (w >= 0) & (u + w <= 1) & (dist < region)
            region[mask] = dist[mask]
            rgb[t:h, l:r][mask] = shade
    return Image.fromarray(rgb).resize((400, 270), Image.Resampling.LANCZOS)


frames = [render(i) for i in range(0, 97, 4)]
frames[0].save(
    ROOT / "samples/preview.gif",
    save_all=True,
    append_images=frames[1:],
    duration=[160] * 24 + [1000],
    loop=0,
)
frames[15].save(ROOT / "samples/frame60.png")
