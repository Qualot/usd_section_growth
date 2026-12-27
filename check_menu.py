"""Exercise Kit callbacks with mock widgets and real USD attributes."""

import sys
from unittest.mock import MagicMock
from demo import Usd, UsdGeom
from growth_section.core import SECTION, WEIGHT, edit_value

omni = MagicMock()
omni.ext.IExt = object
for module in ("ext", "kit", "timeline", "ui", "usd"):
    sys.modules["omni." + module] = getattr(omni, module)
sys.modules["omni"] = omni
sys.modules["omni.kit.app"] = omni.kit.app
from growth_section.extension import Extension

omni.ui.Label.side_effect = lambda *args, **kwargs: MagicMock()
omni.ui.FloatSlider.side_effect = lambda **kwargs: MagicMock()
ext = Extension()
ext.on_startup("test")
stage = Usd.Stage.CreateInMemory()
prim = UsdGeom.Xform.Define(stage, "/Root").GetPrim()
ext.context.get_stage.return_value = stage
ext.context.get_selection.return_value.get_selected_prim_paths.return_value = ["/Root"]
ext.timeline.get_current_time.return_value = 0.5
stage.SetTimeCodesPerSecond(24)
for name in (SECTION, WEIGHT):
    edit_value(prim, name, 0.25, 0)
    ext.models[name].get_value_as_float.return_value = 0.25
ext.sync(12)
for name in (SECTION, WEIGHT):
    for widget in (ext.labels[name], ext.sliders[name]):
        press = widget.set_mouse_pressed_fn.call_args.args[0]
        omni.ui.MenuItem.reset_mock()
        press(0, 0, 0, 0)
        omni.ui.MenuItem.assert_not_called()
        press(0, 0, 1, 0)
        add, delete = omni.ui.MenuItem.call_args_list
        add.kwargs["triggered_fn"]()
        assert prim.GetAttribute(name).GetTimeSamples() == [12]
        assert "[KEY]" in ext.labels[name].text
        delete.kwargs["triggered_fn"]()
        assert prim.GetAttribute(name).GetTimeSamples() == []
print("Mock menu callbacks OK")
