import omni.ext
import omni.kit.app
import omni.timeline
import omni.ui as ui
import omni.usd
from pxr import Sdf
from .core import MODES, Preview, Group, DEFAULTS, SECTION, read_value, edit_value


class Extension(omni.ext.IExt):
    def on_startup(self, ext_id):
        self.preview = None
        self.context = omni.usd.get_context()
        self.timeline = omni.timeline.get_timeline_interface()
        self.syncing = False
        self.path = None
        self.models = {}
        self.labels = {}
        self.sliders = {}
        self.menu = None
        self.window = ui.Window("Growth Section", width=420, height=285)
        with self.window.frame:
            with ui.VStack(spacing=5):
                self.info = ui.Label("Select one Mesh or parent")
                self.mode = ui.ComboBox(0, *MODES)
                for name, default in DEFAULTS.items():
                    self.labels[name] = ui.Label("")
                    with ui.HStack(spacing=4):
                        slider = ui.FloatSlider(min=0.0, max=1.0, step=0.001)
                        self.sliders[name] = slider
                        for widget in (self.labels[name], slider):
                            widget.tooltip = "Right-click for keyframes"
                            widget.set_mouse_pressed_fn(
                                lambda x, y, button, mods, n=name: self.open_menu(
                                    n, button
                                )
                            )
                        model = slider.model
                        self.models[name] = model
                        model.set_value(default)
                        model.add_value_changed_fn(
                            lambda m, n=name: self.edit(n, "edit")
                        )
                        ui.Button(
                            "Set Key",
                            width=78,
                            clicked_fn=lambda n=name: self.edit(n, "key"),
                        )
                        ui.Button(
                            "Delete Key",
                            width=90,
                            clicked_fn=lambda n=name: self.edit(n, "delete"),
                        )
                with ui.HStack():
                    ui.Button("Apply", clicked_fn=self.apply)
                    ui.Button("Refresh", clicked_fn=self.refresh)
                self.status = ui.Label("", word_wrap=True)
        self.sub = (
            omni.kit.app.get_app()
            .get_update_event_stream()
            .create_subscription_to_pop(self.tick)
        )

    def open_menu(self, name, button):
        if button != 1:
            return
        self.menu = ui.Menu()
        with self.menu:
            ui.MenuItem("Set Keyframe", triggered_fn=lambda: self.edit(name, "key"))
            ui.MenuItem(
                "Delete Keyframe", triggered_fn=lambda: self.edit(name, "delete")
            )
        self.menu.show()

    def time(self):
        time = (
            self.timeline.get_current_time()
            * self.context.get_stage().GetTimeCodesPerSecond()
        )
        return round(time) if abs(time - round(time)) < 1e-4 else time

    def selected(self):
        paths = self.context.get_selection().get_selected_prim_paths()
        if len(paths) == 1:
            return self.context.get_stage().GetPrimAtPath(paths[0])
        return None

    def sync(self, time):
        p = self.selected()
        path = str(p.GetPath()) if p else None
        self.info.text = f"{path or 'Select one prim'}   |   Frame {time:.3f}"
        self.syncing = True
        try:
            if path != self.path:
                self.path = path
                mode = p.GetAttribute("growth:mode").Get() if p else None
                self.mode.model.get_item_value_model().set_value(
                    MODES.index(mode) if mode in MODES else 0
                )
                for name, model in self.models.items():
                    model.set_value(DEFAULTS[name])
                self.status.text = ""
            for name, model in self.models.items():
                attr = p.GetAttribute(name) if p else None
                if p and p.HasAttribute(SECTION):
                    value = read_value(p, name, time)
                    if abs(model.get_value_as_float() - value) > 1e-7:
                        model.set_value(value)
                w = model.get_value_as_float()
                title = (
                    "Section"
                    if name == SECTION
                    else f"Angular {w:.1%} / Radial {1 - w:.1%}  (angular mode)"
                )
                keyed = (
                    attr
                    and attr.GetNumTimeSamples()
                    and attr.GetBracketingTimeSamples(time) == (time, time)
                    and time in attr.GetTimeSamples()
                )
                self.labels[name].text = title + ("  [KEY]" if keyed else "")
        finally:
            self.syncing = False

    def edit(self, name, action):
        if self.syncing:
            return
        try:
            p = self.selected()
            if not p or not p.HasAttribute(SECTION):
                self.status.text = "Select a prim and click Apply first"
                return
            frame = self.time()
            value = self.models[name].get_value_as_float()
            edit_value(p, name, value, frame, action)
            attr = p.GetAttribute(name)
            if action == "key" and (
                frame not in attr.GetTimeSamples()
                or abs(attr.Get(frame) - value) > 1e-6
            ):
                raise ValueError("Key not visible. Check the active edit layer.")
            self.sync(frame)
            self.status.text = (
                f"{name}  {action} @ {frame:g}  |  {attr.GetNumTimeSamples()} keys"
            )
        except Exception as e:
            self.status.text = str(e)

    def apply(self):
        try:
            p = self.selected()
            if not p:
                raise ValueError("Select exactly one prim")
            mode = MODES[self.mode.model.get_item_value_model().get_value_as_int()]
            if not p.HasAttribute(SECTION):
                if any(
                    p.GetPath().HasPrefix(k) or k.HasPrefix(p.GetPath())
                    for k in self.preview.groups
                ):
                    raise ValueError("Overlapping growth roots")
                Group(p, mode)
            p.CreateAttribute("growth:mode", Sdf.ValueTypeNames.Token).Set(mode)
            for name, model in self.models.items():
                if not p.HasAttribute(name):
                    edit_value(p, name, model.get_value_as_float(), self.time())
            self.refresh()
        except Exception as e:
            self.status.text = str(e)

    def refresh(self):
        try:
            if self.preview:
                self.preview.refresh()
                self.status.text = f"{len(self.preview.groups)} growth groups"
        except Exception as e:
            self.status.text = str(e)

    def tick(self, event):
        try:
            stage = self.context.get_stage()
            if self.preview and self.preview.stage != stage:
                self.preview.close()
                self.preview = None
            if not stage:
                return
            if not self.preview:
                self.path = None
                self.preview = Preview(stage)
                self.refresh()
            time = self.time()
            self.preview.update(time)
            self.sync(time)
        except Exception as e:
            self.status.text = str(e)

    def on_shutdown(self):
        self.sub = None
        if self.preview:
            self.preview.close()
        self.preview = None
        self.menu = None
        self.window.destroy()
