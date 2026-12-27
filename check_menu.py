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
for module in ("actions", "menu"):
    sys.modules["omni.kit." + module] = getattr(omni.kit, module)
sys.modules["omni.kit.actions.core"] = omni.kit.actions.core
sys.modules["omni.kit.menu.utils"] = omni.kit.menu.utils
from growth_section.extension import Extension

omni.ui.Label.side_effect = lambda *args, **kwargs: MagicMock()
omni.ui.FloatSlider.side_effect = lambda **kwargs: MagicMock()
ext = Extension()
omni.ui.Window.return_value.visible = True
ext.on_startup("test")
menus = omni.kit.menu.utils
actions = omni.kit.actions.core.get_action_registry()
toggle = actions.register_action.call_args.args[2]
checked = menus.MenuItemDescription.call_args.kwargs["ticked_fn"]
changed = ext.window.set_visibility_changed_fn.call_args.args[0]
menus.add_menu_items.assert_called_once_with(ext.window_items, "Window")
assert checked() and ext.sub is not None
preview = ext.preview = MagicMock()
toggle()
changed(ext.window.visible)
assert not checked() and ext.sub is None and ext.preview is None
preview.close.assert_called_once()
toggle()
changed(ext.window.visible)
assert checked() and ext.sub is not None
# The title-bar close button uses the same visibility callback.
ext.window.visible = False
changed(False)
assert not checked() and ext.sub is None
toggle()
changed(True)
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
        add, delete, copy = omni.ui.MenuItem.call_args_list
        add.kwargs["triggered_fn"]()
        assert prim.GetAttribute(name).GetTimeSamples() == [12]
        assert "[KEY]" in ext.labels[name].text
        delete.kwargs["triggered_fn"]()
        assert prim.GetAttribute(name).GetTimeSamples() == []
print("Mock menu callbacks OK")

# Exercise the Kit adapter separately from the USD-only fallback above.
from types import SimpleNamespace

sys.modules["omni.anim"] = omni.anim
sys.modules["omni.anim.curve"] = omni.anim.curve
sys.modules["omni.anim.curve.core"] = omni.anim.curve.core
sys.modules["omni.kit.commands"] = omni.kit.commands
runtime = omni.anim.curve.core.acquire_interface.return_value
runtime.get_ticks_per_second.return_value = 48000
channels = {}
runtime.get_curves.return_value = channels
execute = omni.kit.commands.execute
execute.return_value = (True, None)
ext.on_shutdown()
menus.remove_menu_items.assert_called_once_with(ext.window_items, "Window")
actions.deregister_action.assert_called_once_with("test", "toggle_growth")
ext.on_startup("curve-test")
for model in ext.models.values():
    model.get_value_as_float.return_value = 0.25
for name in (SECTION, WEIGHT):
    ext.models[name].get_value_as_float.return_value = 0.25
    ext.edit(name, "key")
    assert execute.call_args.args == ("SetAnimCurveKeys",)
    assert execute.call_args.kwargs["paths"] == [f"/Root.{name}"]
    channels[name + ":x"] = SimpleNamespace(keys=[SimpleNamespace(time=24000)])
    runtime.evaluate.return_value = 0.75
    ext.sync(12)
    ext.models[name].set_value.assert_called_with(0.75)
    runtime.evaluate.assert_called_with(f"/Root.{name}:x", 0.5)
    assert "[KEY]" in ext.labels[name].text
    ext.edit(name, "delete")
    assert execute.call_args.args == ("RemoveAnimCurveKeys",)
    channels.clear()
    edit_value(prim, name, 0, 0, "key")
    edit_value(prim, name, 1, 24, "key")
    ext.edit(name, "copy")
    assert execute.call_args.kwargs["time"] == [0, 24]
    assert execute.call_args.kwargs["value"] == [0, 1]
    assert prim.GetAttribute(name).GetTimeSamples() == [0, 24]
print("Mock Animation Curve callbacks OK")
