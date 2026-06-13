from __future__ import annotations

from typing import Any

from gi.repository import Gio, GLib

from . import APP_ID, APP_NAME, TRAY_ICON_NAME
from .icons import icon_theme_paths
from .timers import TRAY_TIMER_OPTIONS, format_remaining

ITEM_PATH = "/StatusNotifierItem"
MENU_PATH = "/StatusNotifierItem/Menu"
WATCHER_NAME = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"
WATCHER_INTERFACE = "org.kde.StatusNotifierWatcher"
SNI_INTERFACE = "org.kde.StatusNotifierItem"
MENU_INTERFACE = "com.canonical.dbusmenu"

SNI_XML = f"""
<node>
  <interface name="{SNI_INTERFACE}">
    <method name="ContextMenu">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="Activate">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="Scroll">
      <arg type="i" name="delta" direction="in"/>
      <arg type="s" name="orientation" direction="in"/>
    </method>
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="i" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="AttentionMovieName" type="s" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewAttentionIcon"/>
    <signal name="NewOverlayIcon"/>
    <signal name="NewToolTip"/>
    <signal name="NewStatus">
      <arg type="s" name="status"/>
    </signal>
  </interface>
</node>
"""

MENU_XML = f"""
<node>
  <interface name="{MENU_INTERFACE}">
    <method name="GetLayout">
      <arg type="i" name="parentId" direction="in"/>
      <arg type="i" name="recursionDepth" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="u" name="revision" direction="out"/>
      <arg type="(ia{{sv}}av)" name="layout" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="a(ia{{sv}})" name="properties" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="name" direction="in"/>
      <arg type="v" name="value" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="eventId" direction="in"/>
      <arg type="v" name="data" direction="in"/>
      <arg type="u" name="timestamp" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg type="a(isvu)" name="events" direction="in"/>
      <arg type="ai" name="idErrors" direction="out"/>
    </method>
    <method name="AboutToShow">
      <arg type="i" name="id" direction="in"/>
      <arg type="b" name="needUpdate" direction="out"/>
    </method>
    <method name="AboutToShowGroup">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="ai" name="updatesNeeded" direction="out"/>
      <arg type="ai" name="idErrors" direction="out"/>
    </method>
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <signal name="ItemsPropertiesUpdated">
      <arg type="a(ia{{sv}})" name="updatedProps"/>
      <arg type="a(ias)" name="removedProps"/>
    </signal>
    <signal name="LayoutUpdated">
      <arg type="u" name="revision"/>
      <arg type="i" name="parent"/>
    </signal>
    <signal name="ItemActivationRequested">
      <arg type="i" name="id"/>
      <arg type="u" name="timestamp"/>
    </signal>
  </interface>
</node>
"""


class TrayIndicator:
    def __init__(self, app) -> None:
        self.app = app
        self.enabled = False
        self.connection: Gio.DBusConnection | None = None
        self._item_registration_id = 0
        self._menu_registration_id = 0
        self._revision = 1
        self._active = False
        self._allow_lock = True
        self._remaining_seconds: int | None = None
        self._icon_theme_path = self._find_icon_theme_path()

        try:
            self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self._register_objects()
            self._register_with_watcher()
        except GLib.Error:
            self.shutdown()
            return

        self.enabled = True

    def update(self, active: bool, remaining_seconds: int | None, allow_lock: bool) -> None:
        if self._active == active and self._remaining_seconds == remaining_seconds and self._allow_lock == allow_lock:
            return

        status_changed = self._active != active
        self._active = active
        self._remaining_seconds = remaining_seconds
        self._allow_lock = allow_lock
        self._revision += 1

        if not self.enabled or self.connection is None:
            return

        self.connection.emit_signal(
            None,
            ITEM_PATH,
            SNI_INTERFACE,
            "NewStatus",
            GLib.Variant("(s)", (self._status,)),
        )
        self.connection.emit_signal(
            None,
            MENU_PATH,
            MENU_INTERFACE,
            "LayoutUpdated",
            GLib.Variant("(ui)", (self._revision, 0)),
        )

        if status_changed:
            self.connection.emit_signal(None, ITEM_PATH, SNI_INTERFACE, "NewToolTip", None)

    def shutdown(self) -> None:
        if self.connection is not None:
            if self._item_registration_id:
                self.connection.unregister_object(self._item_registration_id)
                self._item_registration_id = 0
            if self._menu_registration_id:
                self.connection.unregister_object(self._menu_registration_id)
                self._menu_registration_id = 0

        self.enabled = False
        self.connection = None

    @property
    def _status(self) -> str:
        return "Active"

    @property
    def _tooltip(self) -> tuple[str, list[Any], str, str]:
        if self._active and self._remaining_seconds is not None:
            body = f"Keeping this PC awake ({format_remaining(self._remaining_seconds)} remaining); {self._lock_status}"
        elif self._active:
            body = f"Keeping this PC awake; {self._lock_status}"
        else:
            body = f"Inactive; {self._lock_status}"

        return (TRAY_ICON_NAME, [], APP_NAME, body)

    def _register_objects(self) -> None:
        assert self.connection is not None

        sni_info = Gio.DBusNodeInfo.new_for_xml(SNI_XML).interfaces[0]
        menu_info = Gio.DBusNodeInfo.new_for_xml(MENU_XML).interfaces[0]
        self._item_registration_id = self.connection.register_object(
            ITEM_PATH,
            sni_info,
            self._on_sni_method_call,
            self._on_sni_get_property,
            None,
        )
        self._menu_registration_id = self.connection.register_object(
            MENU_PATH,
            menu_info,
            self._on_menu_method_call,
            self._on_menu_get_property,
            None,
        )

    def _register_with_watcher(self) -> None:
        assert self.connection is not None
        self.connection.call_sync(
            WATCHER_NAME,
            WATCHER_PATH,
            WATCHER_INTERFACE,
            "RegisterStatusNotifierItem",
            GLib.Variant("(s)", (ITEM_PATH,)),
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
        )

    def _on_sni_method_call(
        self,
        _connection: Gio.DBusConnection,
        _sender: str,
        _object_path: str,
        _interface_name: str,
        method_name: str,
        _parameters: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        if method_name in {"Activate", "SecondaryActivate"}:
            self.app.show_window()
        invocation.return_value(None)

    def _on_sni_get_property(
        self,
        _connection: Gio.DBusConnection,
        _sender: str,
        _object_path: str,
        _interface_name: str,
        property_name: str,
    ) -> GLib.Variant:
        values = {
            "Category": GLib.Variant("s", "ApplicationStatus"),
            "Id": GLib.Variant("s", APP_ID),
            "Title": GLib.Variant("s", APP_NAME),
            "Status": GLib.Variant("s", self._status),
            "WindowId": GLib.Variant("i", 0),
            "IconName": GLib.Variant("s", TRAY_ICON_NAME),
            "IconThemePath": GLib.Variant("s", self._icon_theme_path),
            "OverlayIconName": GLib.Variant("s", ""),
            "AttentionIconName": GLib.Variant("s", ""),
            "AttentionMovieName": GLib.Variant("s", ""),
            "ToolTip": GLib.Variant("(sa(iiay)ss)", self._tooltip),
            "ItemIsMenu": GLib.Variant("b", False),
            "Menu": GLib.Variant("o", MENU_PATH),
        }
        return values[property_name]

    def _on_menu_method_call(
        self,
        _connection: Gio.DBusConnection,
        _sender: str,
        _object_path: str,
        _interface_name: str,
        method_name: str,
        parameters: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        if method_name == "GetLayout":
            parent_id, recursion_depth, property_names = parameters.unpack()
            layout = self._layout(parent_id, recursion_depth, set(property_names))
            invocation.return_value(GLib.Variant("(u(ia{sv}av))", (self._revision, layout)))
            return

        if method_name == "GetGroupProperties":
            ids, property_names = parameters.unpack()
            properties = [
                (item_id, self._menu_properties(item_id, set(property_names)))
                for item_id in self._resolve_ids(ids)
            ]
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (properties,)))
            return

        if method_name == "GetProperty":
            item_id, property_name = parameters.unpack()
            value = self._menu_properties(item_id, {property_name}).get(property_name, GLib.Variant("s", ""))
            invocation.return_value(GLib.Variant("(v)", (value,)))
            return

        if method_name == "Event":
            item_id, event_id, _data, _timestamp = parameters.unpack()
            if event_id == "clicked":
                self._activate_menu_item(item_id)
            invocation.return_value(None)
            return

        if method_name == "EventGroup":
            errors: list[int] = []
            for item_id, event_id, _data, _timestamp in parameters.unpack()[0]:
                if event_id == "clicked":
                    self._activate_menu_item(item_id)
                else:
                    errors.append(item_id)
            invocation.return_value(GLib.Variant("(ai)", (errors,)))
            return

        if method_name == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
            return

        if method_name == "AboutToShowGroup":
            invocation.return_value(GLib.Variant("(aiai)", ([], [])))
            return

        invocation.return_value(None)

    def _on_menu_get_property(
        self,
        _connection: Gio.DBusConnection,
        _sender: str,
        _object_path: str,
        _interface_name: str,
        property_name: str,
    ) -> GLib.Variant:
        values = {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", [self._icon_theme_path] if self._icon_theme_path else []),
        }
        return values[property_name]

    def _layout(self, item_id: int, recursion_depth: int, property_names: set[str]) -> tuple[int, dict[str, GLib.Variant], list[GLib.Variant]]:
        children: list[GLib.Variant] = []
        if recursion_depth != 0:
            child_depth = recursion_depth - 1 if recursion_depth > 0 else recursion_depth
            children = [
                GLib.Variant("(ia{sv}av)", self._layout(child_id, child_depth, property_names))
                for child_id in self._children_for(item_id)
            ]

        return (item_id, self._menu_properties(item_id, property_names), children)

    def _menu_properties(self, item_id: int, property_names: set[str]) -> dict[str, GLib.Variant]:
        properties: dict[str, GLib.Variant]
        if item_id == 0:
            properties = {
                "children-display": GLib.Variant("s", "submenu"),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", True),
            }
        elif item_id == 1:
            properties = {
                "label": GLib.Variant("s", self._status_label),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", False),
            }
        elif item_id in {2, 21, 24}:
            properties = {
                "type": GLib.Variant("s", "separator"),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", False),
            }
        elif item_id in START_ACTIONS:
            label, _minutes = START_ACTIONS[item_id]
            properties = {
                "label": GLib.Variant("s", label),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", True),
            }
        elif item_id == 20:
            properties = {
                "label": GLib.Variant("s", "Stop Keeping Awake"),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", self._active),
            }
        elif item_id == 22:
            properties = {
                "label": GLib.Variant("s", self._lock_menu_label),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", True),
            }
        elif item_id == 23:
            properties = {
                "label": GLib.Variant("s", f"Lock mode: {self._lock_status}"),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", False),
            }
        elif item_id == 30:
            properties = {
                "label": GLib.Variant("s", "Show Espresso"),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", True),
            }
        elif item_id == 31:
            properties = {
                "label": GLib.Variant("s", "Quit Espresso"),
                "visible": GLib.Variant("b", True),
                "enabled": GLib.Variant("b", True),
            }
        else:
            properties = {"visible": GLib.Variant("b", False), "enabled": GLib.Variant("b", False)}

        if property_names:
            return {name: value for name, value in properties.items() if name in property_names}
        return properties

    @property
    def _status_label(self) -> str:
        if self._active and self._remaining_seconds is not None:
            return f"Espresso: Active ({format_remaining(self._remaining_seconds)}), {self._lock_status}"
        if self._active:
            return f"Espresso: Active, {self._lock_status}"
        return f"Espresso: Inactive, {self._lock_status}"

    @property
    def _lock_status(self) -> str:
        if self._allow_lock:
            return "screen can lock"
        return "screen lock blocked"

    @property
    def _lock_menu_label(self) -> str:
        if self._allow_lock:
            return "Block Screen Lock"
        return "Allow Screen Lock"

    def _children_for(self, item_id: int) -> list[int]:
        if item_id == 0:
            return [1, 2, 10, 11, 12, 13, 14, 20, 21, 22, 23, 24, 30, 31]
        return []

    def _resolve_ids(self, ids: list[int]) -> list[int]:
        if ids:
            return ids
        return [0, *self._children_for(0)]

    def _activate_menu_item(self, item_id: int) -> None:
        if item_id in START_ACTIONS:
            _label, minutes = START_ACTIONS[item_id]
            self.app.start_keep_awake(minutes)
        elif item_id == 20:
            self.app.stop_keep_awake()
        elif item_id == 22:
            self.app.set_allow_lock(not self._allow_lock)
        elif item_id == 30:
            self.app.show_window()
        elif item_id == 31:
            self.app.quit_app()

    def _find_icon_theme_path(self) -> str:
        paths = icon_theme_paths()
        if paths:
            return str(paths[0])
        return ""


START_ACTIONS = {
    10 + index: (label, minutes)
    for index, (label, minutes) in enumerate(TRAY_TIMER_OPTIONS)
}
