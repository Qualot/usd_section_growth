"""Adapter for Kit's Animation Curve runtime and commands."""

import omni.anim.curve.core
import omni.kit.commands
from pxr import Usd

from .core import edit_value, read_value


class GrowthCurves:
    def __init__(self):
        self.runtime = omni.anim.curve.core.acquire_interface()

    def keys(self, attr):
        if not attr:
            return []
        curves = self.runtime.get_curves(str(attr.GetPrimPath())) or {}
        curve = curves.get(attr.GetName() + ":x")
        return curve.keys if curve is not None else []

    def keyed(self, attr, frame):
        keys = self.keys(attr)
        if not keys:
            return bool(attr and frame in attr.GetTimeSamples())
        rate = attr.GetStage().GetTimeCodesPerSecond()
        tick = round(frame * self.runtime.get_ticks_per_second() / rate)
        return any(key.time == tick for key in keys)

    def read(self, prim, name, frame):
        attr = prim.GetAttribute(name)
        if self.keys(attr):
            seconds = frame / prim.GetStage().GetTimeCodesPerSecond()
            value = self.runtime.evaluate(f"{attr.GetPath()}:x", seconds)
            if value is not None:
                return max(0.0, min(1.0, float(value)))
        return read_value(prim, name, frame)

    def execute(self, attr, command, **kwargs):
        path = str(attr.GetPath())
        if not self.runtime.is_attr_supported(path):
            raise ValueError(f"Animation Curve does not support {path}")
        ok, result = omni.kit.commands.execute(command, paths=[path], **kwargs)
        if not ok or result is False:
            raise ValueError(f"{command} failed for {path}")

    def copy_samples(self, attr):
        times = attr.GetTimeSamples()
        if not times or self.keys(attr):
            return
        held = attr.GetStage().GetInterpolationType() == Usd.InterpolationTypeHeld
        tangent = "step" if held else "linear"
        self.execute(
            attr, "SetAnimCurveKeys", time=times,
            value=[float(attr.Get(t)) for t in times],
            preserveCurveShape=False, inTangentType=tangent, outTangentType=tangent,
        )

    def edit(self, prim, name, value, frame, action):
        attr = prim.GetAttribute(name)
        keys = self.keys(attr)
        if not keys and (action != "key" or (attr and attr.GetNumTimeSamples())):
            # Keep legacy samples editable until the user explicitly copies them.
            edit_value(prim, name, value, frame, action)
            return
        if not attr:
            edit_value(prim, name, value, frame)
            attr = prim.GetAttribute(name)
        if action == "delete":
            if not self.keyed(attr, frame):
                raise ValueError("No key at this frame")
            self.execute(attr, "RemoveAnimCurveKeys", time=Usd.TimeCode(frame))
        else:
            self.execute(attr, "SetAnimCurveKeys", time=Usd.TimeCode(frame), value=float(value))
