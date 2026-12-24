import os
import time
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.camera import Camera
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.scatter import Scatter
from kivy.uix.slider import Slider
from kivy.utils import platform


class MobileCameraStudio(App):
    def build(self):
        # Simula proporcao mobile no PC e mantem tela limpa
        if platform not in ("android", "ios"):
            Window.size = (412, 915)

        self.is_recording = False
        self.is_paused = False
        self.orientation_mode = "vertical"   # "vertical" ou "horizontal"
        self.camera_index = 0                # 0 = traseira, 1 = frontal (depende do aparelho)
        self.auto_switch = True
        self.switch_interval = 5.0
        self.elapsed_record = 0.0
        self.last_switch = 0.0
        self.segments = []

        root = FloatLayout()

        with root.canvas.before:
            Color(0.06, 0.07, 0.09, 1)
            self.bg_rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(size=self._sync_bg, pos=self._sync_bg)

        # Camada de preview com zoom (Scatter centralizado)
        self.zoom_container = Scatter(
            do_rotation=False,
            do_translation=False,
            do_scale=False,
            auto_bring_to_front=False,
            scale_min=1.0,
            scale_max=3.0,
            size_hint=(1, 1),
        )
        self.camera = Camera(
            index=self.camera_index,
            resolution=(1280, 720),
            play=True,
        )
        self.zoom_container.add_widget(self.camera)
        root.add_widget(self.zoom_container)

        # Barra superior (status REC, timer, orientacao)
        top_bar = BoxLayout(
            orientation="horizontal",
            size_hint=(0.92, None),
            height=54,
            pos_hint={"center_x": 0.5, "top": 0.97},
            padding=[14, 8],
            spacing=8,
        )
        self._style_panel(top_bar, (0.09, 0.10, 0.13, 0.85), radius=16)

        self.badge_lbl = Label(
            text="● PREVIEW",
            color=(0.35, 0.9, 0.6, 1),
            bold=True,
            size_hint_x=None,
            width=120,
        )
        self.timer_lbl = Label(
            text="00:00",
            color=(1, 1, 1, 1),
            bold=True,
        )
        self.orient_btn = Button(
            text="Vertical",
            size_hint_x=None,
            width=96,
            background_normal="",
            background_color=(0.20, 0.24, 0.30, 0.95),
            color=(1, 1, 1, 1),
        )
        self.orient_btn.bind(on_press=self.toggle_orientation)

        top_bar.add_widget(self.badge_lbl)
        top_bar.add_widget(self.timer_lbl)
        top_bar.add_widget(self.orient_btn)
        root.add_widget(top_bar)

        # Painel inferior (zoom + pause + gravar/stop + troca auto)
        bottom_panel = BoxLayout(
            orientation="vertical",
            size_hint=(0.94, None),
            height=176,
            pos_hint={"center_x": 0.5, "y": 0.03},
            padding=[16, 12],
            spacing=10,
        )
        self._style_panel(bottom_panel, (0.09, 0.10, 0.13, 0.90), radius=22)

        zoom_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=34, spacing=8)
        self.zoom_lbl = Label(text="Zoom 1.0x", size_hint_x=None, width=90, color=(0.9, 0.92, 0.96, 1))
        self.zoom_slider = Slider(min=1.0, max=3.0, value=1.0, step=0.1)
        self.zoom_slider.bind(value=self.on_zoom)
        zoom_row.add_widget(self.zoom_lbl)
        zoom_row.add_widget(self.zoom_slider)
        bottom_panel.add_widget(zoom_row)

        actions_row = BoxLayout(orientation="horizontal", spacing=10, size_hint_y=None, height=64)

        self.pause_btn = Button(
            text="Pause",
            background_normal="",
            background_color=(0.22, 0.25, 0.32, 1),
            color=(1, 1, 1, 1),
            bold=True,
        )
        self.pause_btn.bind(on_press=self.toggle_pause)

        self.rec_btn = Button(
            text="GRAVAR",
            background_normal="",
            background_color=(0.88, 0.18, 0.22, 1),
            color=(1, 1, 1, 1),
            bold=True,
        )
        self.rec_btn.bind(on_press=self.toggle_record)

        self.switch_btn = Button(
            text="Auto: ON",
            background_normal="",
            background_color=(0.14, 0.45, 0.82, 1),
            color=(1, 1, 1, 1),
            bold=True,
        )
        self.switch_btn.bind(on_press=self.toggle_auto_switch)

        actions_row.add_widget(self.pause_btn)
        actions_row.add_widget(self.rec_btn)
        actions_row.add_widget(self.switch_btn)
        bottom_panel.add_widget(actions_row)

        self.info_lbl = Label(
            text="Câmera: Traseira (0) • Troca automática a cada 5s",
            font_size="13sp",
            color=(0.75, 0.79, 0.86, 1),
            size_hint_y=None,
            height=24,
        )
        bottom_panel.add_widget(self.info_lbl)

        root.add_widget(bottom_panel)

        if platform == "android":
            from android.permissions import Permission, request_permissions
            request_permissions([
                Permission.CAMERA,
                Permission.RECORD_AUDIO,
                Permission.WRITE_EXTERNAL_STORAGE,
            ])

        Clock.schedule_interval(self.tick, 0.2)
        return root

    def _style_panel(self, widget, rgba, radius=16):
        with widget.canvas.before:
            Color(*rgba)
            rect = RoundedRectangle(pos=widget.pos, size=widget.size, radius=[radius])

        def _upd(instance, _value):
            rect.pos = instance.pos
            rect.size = instance.size

        widget.bind(pos=_upd, size=_upd)

    def _sync_bg(self, instance, _value):
        self.bg_rect.pos = instance.pos
        self.bg_rect.size = instance.size

    def on_zoom(self, _instance, value):
        self.zoom_container.scale = float(value)
        self.zoom_lbl.text = f"Zoom {value:.1f}x"

    def toggle_orientation(self, _btn):
        if self.orientation_mode == "vertical":
            self.orientation_mode = "horizontal"
            self.orient_btn.text = "Horizontal"
            self.zoom_container.size_hint = (1, 0.56)
            self.zoom_container.pos_hint = {"center_x": 0.5, "center_y": 0.52}
        else:
            self.orientation_mode = "vertical"
            self.orient_btn.text = "Vertical"
            self.zoom_container.size_hint = (1, 1)
            self.zoom_container.pos_hint = {"center_x": 0.5, "center_y": 0.5}

    def toggle_pause(self, _btn):
        self.is_paused = not self.is_paused
        self.camera.play = not self.is_paused
        self.pause_btn.text = "Retomar" if self.is_paused else "Pause"
        self.badge_lbl.text = "❚❚ PAUSADO" if self.is_paused else (
            "● REC" if self.is_recording else "● PREVIEW"
        )
        self.badge_lbl.color = (0.98, 0.76, 0.18, 1) if self.is_paused else (
            (1, 0.25, 0.28, 1) if self.is_recording else (0.35, 0.9, 0.6, 1)
        )

    def toggle_auto_switch(self, _btn):
        self.auto_switch = not self.auto_switch
        self.switch_btn.text = "Auto: ON" if self.auto_switch else "Auto: OFF"
        self.switch_btn.background_color = (
            (0.14, 0.45, 0.82, 1) if self.auto_switch else (0.28, 0.30, 0.35, 1)
        )

    def _switch_camera(self):
        self.camera_index = 1 if self.camera_index == 0 else 0
        self.camera.index = self.camera_index
        nome = "Frontal (1)" if self.camera_index == 1 else "Traseira (0)"
        self.info_lbl.text = f"Câmera: {nome} • Troca automática a cada {int(self.switch_interval)}s"

    def _save_preview_frame(self, tag):
        out_dir = os.path.join(os.getcwd(), "capturas_mobile")
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"{tag}_{int(time.time())}.png")
        self.camera.export_to_png(path)
        self.segments.append(path)

    def toggle_record(self, _btn):
        if not self.is_recording:
            self.is_recording = True
            self.is_paused = False
            self.camera.play = True
            self.elapsed_record = 0.0
            self.last_switch = time.time()
            self.segments = []
            self.rec_btn.text = "STOP"
            self.rec_btn.background_color = (0.16, 0.62, 0.36, 1)
            self.badge_lbl.text = "● REC"
            self.badge_lbl.color = (1, 0.25, 0.28, 1)
            self._save_preview_frame("cam_start")
        else:
            self.is_recording = False
            self.is_paused = False
            self.camera.play = True
            self.rec_btn.text = "GRAVAR"
            self.rec_btn.background_color = (0.88, 0.18, 0.22, 1)
            self.badge_lbl.text = "● PREVIEW"
            self.badge_lbl.color = (0.35, 0.9, 0.6, 1)
            self._save_preview_frame("cam_stop")
            self.info_lbl.text = f"Sessão finalizada ({len(self.segments)} frames em capturas_mobile/)"

    def tick(self, dt):
        if self.is_recording and not self.is_paused:
            self.elapsed_record += dt
            mins = int(self.elapsed_record // 60)
            secs = int(self.elapsed_record % 60)
            self.timer_lbl.text = f"{mins:02d}:{secs:02d}"

            if self.auto_switch and (time.time() - self.last_switch) >= self.switch_interval:
                self.last_switch = time.time()
                self._switch_camera()
                self._save_preview_frame(f"cam_{self.camera_index}")


if __name__ == "__main__":
    MobileCameraStudio().run()
