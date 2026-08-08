import logging
import threading
from typing import List, Optional

import dearpygui.dearpygui as dpg

from kmtronic_usb_relay.com_utils import SerialComUtils
from kmtronic_usb_relay.four_channel_relay import RelayController

logger = logging.getLogger(__name__)


class RelayControllerGui:
    """Modern Dear PyGui interface for KMTronic USB 4-channel relay module."""

    def __init__(
        self,
        com_port: str = "",
        controller: Optional[RelayController] = None,
        relay_names: Optional[List[str]] = None,
    ):
        self.controller = controller
        self.com_port = com_port
        self.relay_names = relay_names or [f"Relay {i}" for i in range(1, 5)]
        self.relay_buttons: List[str] = []
        self.relay_status_texts: List[str] = []
        self.port_combo_tag = "port_combo"
        self.connect_button_tag = "connect_btn"
        self.status_banner_tag = "status_banner"

        dpg.create_context()
        self._create_theme()
        self._build_ui()
        self.refresh_ports()
        self._update_ui()

    def _create_theme(self) -> None:
        with dpg.theme(tag="relay_theme"):
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_style(dpg.mvStyleVar_WindowRounding, 10)
                dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 8)
                dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 10, 10)
                dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 10, 8)
                dpg.add_theme_color(dpg.mvThemeCol_WindowBg, (18, 24, 38))
                dpg.add_theme_color(dpg.mvThemeCol_ChildBg, (29, 36, 55))
                dpg.add_theme_color(dpg.mvThemeCol_Text, (228, 232, 247))
                dpg.add_theme_color(dpg.mvThemeCol_Button, (58, 80, 122))
                dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered, (76, 104, 156))
                dpg.add_theme_color(dpg.mvThemeCol_ButtonActive, (42, 65, 106))

    def _build_ui(self) -> None:
        dpg.create_viewport(title="KMTronic USB Relay Controller", width=860, height=520)
        with dpg.window(label="KMTronic Relay Studio", width=840, height=500, no_resize=True):
            dpg.add_text("KMTronic USB Relay Controller", color=(94, 234, 212))
            dpg.add_separator()
            dpg.add_text("Disconnected", tag=self.status_banner_tag, color=(248, 113, 113))

            with dpg.child_window(height=130, border=True):
                dpg.add_text("Connection", color=(125, 211, 252))
                dpg.add_combo([], tag=self.port_combo_tag, label="COM Port", width=220)
                with dpg.group(horizontal=True):
                    dpg.add_button(label="Refresh Ports", callback=lambda: self.refresh_ports())
                    dpg.add_button(label="Connect", tag=self.connect_button_tag, callback=lambda: self._toggle_connection())

            with dpg.child_window(height=240, border=True):
                dpg.add_text("Relay Controls", color=(134, 239, 172))
                with dpg.group(horizontal=True):
                    for i in range(1, 5):
                        with dpg.child_window(width=190, height=190, border=True):
                            label = self.relay_names[i - 1] if i - 1 < len(self.relay_names) else f"Relay {i}"
                            dpg.add_text(label, color=(196, 181, 253))
                            status_tag = f"relay_status_{i}"
                            button_tag = f"relay_btn_{i}"
                            dpg.add_text("Status: ?", tag=status_tag, color=(156, 163, 175))
                            dpg.add_button(
                                label="Toggle",
                                tag=button_tag,
                                enabled=False,
                                width=140,
                                height=38,
                                callback=lambda s, a, u=i: self._toggle_relay(u),
                            )
                            self.relay_status_texts.append(status_tag)
                            self.relay_buttons.append(button_tag)

            with dpg.group(horizontal=True):
                dpg.add_button(label="Refresh Status", callback=lambda: self._update_status_labels(), width=180)
                dpg.add_button(label="Disconnect", callback=lambda: self._run_in_thread(self._disconnect_threaded), width=180)

    def _set_status(self, text: str, color: tuple[int, int, int]) -> None:
        dpg.set_value(self.status_banner_tag, text)
        dpg.configure_item(self.status_banner_tag, color=color)

    def refresh_ports(self):
        ports = SerialComUtils.get_port_names()
        dpg.configure_item(self.port_combo_tag, items=ports)
        if ports:
            selected = self.com_port if self.com_port in ports else ports[0]
            dpg.set_value(self.port_combo_tag, selected)
            dpg.configure_item(self.connect_button_tag, enabled=True)
        else:
            dpg.set_value(self.port_combo_tag, "")
            dpg.configure_item(self.connect_button_tag, enabled=False)

    def _toggle_connection(self):
        if self.controller:
            self._run_in_thread(self._disconnect_threaded)
            return
        dpg.configure_item(self.connect_button_tag, enabled=False, label="Connecting...")
        self._run_in_thread(self._connect_threaded)

    def _connect_threaded(self):
        port = dpg.get_value(self.port_combo_tag)
        try:
            if self.controller:
                self.controller.close()
                self.controller = None
            controller = RelayController(port, switch_delay=0.1)
            statuses = controller.get_statuses()
            if not statuses:
                raise RuntimeError("Failed to read relay status after connecting")
            self.controller = controller
            self.com_port = port
            self._set_status(f"Connected to {port}", (74, 222, 128))
        except Exception as e:
            logger.error("Connection failed: %s", e)
            self._set_status(f"Connection failed: {e}", (248, 113, 113))
        finally:
            self._update_ui()
            self._update_status_labels()

    def _disconnect_threaded(self):
        try:
            if self.controller:
                self.controller.close()
                self.controller = None
        except Exception as e:
            logger.error("Disconnection failed: %s", e)
        self._set_status("Disconnected", (248, 113, 113))
        self._update_ui()

    def _toggle_relay(self, relay_number: int):
        if self.controller:
            self._run_in_thread(lambda: self._toggle_relay_worker(relay_number))

    def _toggle_relay_worker(self, relay_number: int):
        try:
            statuses = self.controller.get_statuses()
            if statuses.get(f"R{relay_number}") == "ON":
                self.controller.turn_off(relay_number)
            else:
                self.controller.turn_on(relay_number)
        except Exception as e:
            logger.error("Relay toggle failed: %s", e)
            self._set_status(f"Relay error: {e}", (251, 146, 60))
        self._update_status_labels()

    def _update_status_labels(self):
        if not self.controller:
            for idx, status_tag in enumerate(self.relay_status_texts, start=1):
                dpg.set_value(status_tag, f"Status: ?")
                dpg.configure_item(status_tag, color=(156, 163, 175))
                dpg.configure_item(self.relay_buttons[idx - 1], label="Toggle", enabled=False)
            return
        try:
            statuses = self.controller.get_statuses()
            for idx, status_tag in enumerate(self.relay_status_texts, start=1):
                state = statuses.get(f"R{idx}", "?")
                if state == "ON":
                    dpg.set_value(status_tag, "Status: ON")
                    dpg.configure_item(status_tag, color=(74, 222, 128))
                    dpg.configure_item(self.relay_buttons[idx - 1], label="Turn OFF", enabled=True)
                elif state == "OFF":
                    dpg.set_value(status_tag, "Status: OFF")
                    dpg.configure_item(status_tag, color=(248, 113, 113))
                    dpg.configure_item(self.relay_buttons[idx - 1], label="Turn ON", enabled=True)
                else:
                    dpg.set_value(status_tag, "Status: ?")
                    dpg.configure_item(status_tag, color=(156, 163, 175))
        except Exception as e:
            logger.error("Status update failed: %s", e)
            self._set_status(f"Status error: {e}", (251, 146, 60))

    def _update_ui(self):
        connected = self.controller is not None
        dpg.configure_item(self.connect_button_tag, enabled=True, label="Disconnect" if connected else "Connect")
        for button in self.relay_buttons:
            dpg.configure_item(button, enabled=connected)

    @staticmethod
    def _run_in_thread(func):
        threading.Thread(target=func, daemon=True).start()

    def run(self):
        dpg.bind_theme("relay_theme")
        dpg.setup_dearpygui()
        dpg.show_viewport()
        dpg.start_dearpygui()
        self.close()

    def close(self):
        if self.controller:
            self.controller.close()
            self.controller = None
        dpg.destroy_context()


def main():
    logging.basicConfig(level=logging.INFO)
    gui = RelayControllerGui()
    gui.run()


if __name__ == "__main__":
    main()
