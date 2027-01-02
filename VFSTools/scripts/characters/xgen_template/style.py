"""Qt styling for the panel: dropdown placeholder colors, hover and press effects, fast tooltips, fixed panel width."""

import maya.cmds as cmds

from characters.xgen_template.constants import (
    BUTTON_CLEAN_START,
    BUTTON_CREATE_SF6_MOD_FILES,
    BUTTON_GS_CURVETOOLS,
    BUTTON_INSTALL_PLUGINS,
    BUTTON_LOAD_TEMPLATE,
    BUTTON_RENDER_FOLDER,
    BUTTON_RENDER_LOCATION,
    BUTTON_RENDER_TEXTURES,
    BUTTON_SAVE_ALL_TEMPLATES,
    BUTTON_SAVE_TEMPLATE,
    BUTTON_SF6_GEOMETRY,
    CREATE_SCROLL_LAYOUT_NAME,
    DROPDOWN_MENUS,
    EXPORT_SCROLL_LAYOUT_NAME,
    FOOTER_ROW_HEIGHT,
    FIELD_COLOR,
    FOOTER_AUTHOR,
    FOOTER_HELP,
    FOOTER_TOOLTIPS_TOGGLE,
    FOOTER_VERSION,
    MENU_FROM_PREFIX,
    MENU_GENERATION_GROUP,
    MENU_GEO_GROUP,
    MENU_GUIDE_GROUP,
    MENU_MATERIAL,
    MENU_RENDER_SIZE,
    MENU_SAMPLING_QUALITY,
    MENU_TEMPLATE,
    MENU_TO_PREFIX,
    OPTION_VAR_TOOLTIPS_ENABLED,
    SF6_GEOMETRY_STEP_HOVER_BACKGROUND,
    SF6_GEOMETRY_STEP_HOVER_BORDER,
    SF6_HAIR_HUE_50_STEP_HOVER_BACKGROUND,
    SF6_HAIR_HUE_50_STEP_HOVER_BORDER,
    SF6_HAIR_HUE_25_STEP_HOVER_BACKGROUND,
    SF6_HAIR_HUE_25_STEP_HOVER_BORDER,
    STEP_1,
    STEP_2,
    STEP_3,
    STEP_4,
    STEP_5,
    STEP_6,
    STEP_7,
    STEP_8,
    STEP_9,
    STEP_SF6_SBS,
    STEP_SF6_NOESIS_INSTALL,
    STEP_SF6_NOESIS_EXPORT,
    STEP_SF6_MOD_FILES,
    STEP_SF6_GEOMETRY_BLENDER,
    STEP_SF6_GEOMETRY_FBX,
    STEP_SF6_GEOMETRY_MOD,
    STEP_SF6_HAIR_EXPORT_GROUP,
    STEP_SF6_HAIR_RIG_FILE,
    STEP_SF6_HAIR_PART_NAME,
    STEP_SF6_HAIR_RIG_JOINT,
    STEP_SF6_UNIFIED_NORMALS_GROUP,
    STEP_LABELS,
    TAB_LAYOUT_NAME,
    WINDOW_WIDTH,
    WORKSPACE_CONTROL_NAME,
)
from characters.xgen_template.prefs import read_option_var_bool
from characters.xgen_template.qt import find_widget, load_qt

# Qt only keeps weak references to event filters, so the filters are held here.
_DROPDOWN_HOVER_FILTERS = []
_ACTION_BUTTON_FILTERS = []
_STEP_HOVER_FILTERS = []
_FAST_TOOLTIP_FILTERS = []
_PATH_SELECTOR_HOVER_FILTERS = {}
_PATH_SELECTOR_LABEL_FILTERS = {}

_PLACEHOLDER_TEXT_COLOR = (153, 153, 153)


def _install_path_label_geometry_filter(control_name, widget, label, padding):
    qt = load_qt()
    QtCore = qt.QtCore
    existing_filter = _PATH_SELECTOR_LABEL_FILTERS.get(control_name)
    if (
        existing_filter is not None
        and existing_filter.widget is widget
        and existing_filter.label is label
    ):
        existing_filter.padding = padding
        existing_filter.update_geometry()
        return

    class PathLabelGeometryFilter(QtCore.QObject):
        def __init__(self, control_widget, path_label, left_padding):
            super(PathLabelGeometryFilter, self).__init__(control_widget)
            self.widget = control_widget
            self.label = path_label
            self.padding = left_padding

        def update_geometry(self):
            self.label.setGeometry(
                self.widget.rect().adjusted(self.padding, 0, -4, 0)
            )

        def eventFilter(self, watched, event):
            if watched is self.widget and event.type() == QtCore.QEvent.Resize:
                self.update_geometry()
            return False

    geometry_filter = PathLabelGeometryFilter(widget, label, padding)
    widget.installEventFilter(geometry_filter)
    _PATH_SELECTOR_LABEL_FILTERS[control_name] = geometry_filter
    geometry_filter.update_geometry()


def _style_left_aligned_path_label(
    control_name,
    location_button,
    native_label,
    text_color,
    text_left_padding,
    qt,
    overlay_widget=None,
):
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets
    button_widget = location_button.findChild(QtWidgets.QAbstractButton)
    if button_widget is None:
        button_widget = location_button.findChild(QtWidgets.QWidget)
    if button_widget is None:
        button_widget = location_button
    if overlay_widget is None:
        overlay_widget = button_widget

    path_label = location_button.findChild(
        QtWidgets.QLabel,
        "xGenToolsPathDisplayLabel",
    )
    if not native_label and path_label is not None:
        native_label = path_label.text()

    align_left = getattr(QtCore.Qt, "AlignLeft", None)
    align_vcenter = getattr(QtCore.Qt, "AlignVCenter", None)
    if align_left is None:
        align_left = QtCore.Qt.AlignmentFlag.AlignLeft
    if align_vcenter is None:
        align_vcenter = QtCore.Qt.AlignmentFlag.AlignVCenter
    transparent_for_mouse = getattr(
        QtCore.Qt,
        "WA_TransparentForMouseEvents",
        None,
    )
    if transparent_for_mouse is None:
        transparent_for_mouse = QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents

    cmds.iconTextButton(
        control_name,
        edit=True,
        align="left",
        label="",
    )
    if path_label is None:
        path_label = QtWidgets.QLabel(overlay_widget)
        path_label.setObjectName("xGenToolsPathDisplayLabel")
    else:
        path_label.setParent(overlay_widget)
    path_label.setAttribute(transparent_for_mouse, True)
    path_label.setFont(button_widget.font())
    path_label.setText(native_label)
    path_label.setAlignment(align_left | align_vcenter)
    path_label.setStyleSheet(
        "QLabel#xGenToolsPathDisplayLabel {{ "
        "background: transparent; color: {}; border: none; "
        "font-weight: bold; padding: 0px; }}".format(text_color)
    )
    _install_path_label_geometry_filter(
        control_name,
        overlay_widget,
        path_label,
        text_left_padding,
    )
    path_label.show()
    path_label.raise_()


def _install_native_button_hover_filter(control_name, widget, hover_color):
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets

    existing_filter = _PATH_SELECTOR_HOVER_FILTERS.get(control_name)
    if existing_filter is not None and existing_filter.widget is widget:
        existing_filter.hover_color = hover_color
        return

    normal_color = cmds.iconTextButton(
        control_name,
        query=True,
        backgroundColor=True,
    )

    class NativeButtonHoverFilter(QtCore.QObject):
        def __init__(self, control_widget, parent=None):
            super(NativeButtonHoverFilter, self).__init__(parent)
            self.widget = control_widget
            self.normal_color = normal_color
            self.hover_color = hover_color

        def eventFilter(self, watched, event):
            if event.type() == QtCore.QEvent.Enter:
                cmds.iconTextButton(
                    control_name,
                    edit=True,
                    backgroundColor=self.hover_color,
                )
            elif (
                event.type() == QtCore.QEvent.Leave
                and watched is self.widget
                and not self.widget.underMouse()
            ):
                cmds.iconTextButton(
                    control_name,
                    edit=True,
                    backgroundColor=self.normal_color,
                )
            return False

    hover_filter = NativeButtonHoverFilter(widget, widget)
    hover_targets = [widget]
    hover_targets.extend(widget.findChildren(QtWidgets.QWidget))
    for hover_target in hover_targets:
        hover_target.setMouseTracking(True)
        hover_target.installEventFilter(hover_filter)
    _PATH_SELECTOR_HOVER_FILTERS[control_name] = hover_filter


def set_footer_text_color():
    for control_name in (FOOTER_AUTHOR, FOOTER_VERSION):
        label = find_widget(control_name)
        if label is None:
            raise RuntimeError(
                "Maya could not find the X-GenTools footer label '{}'.".format(
                    control_name
                )
            )
        label.setStyleSheet("color: rgb(153, 153, 153);")


def set_dropdown_placeholder_color(menu_name, placeholder_label):
    if not cmds.optionMenu(menu_name, exists=True):
        return

    items = cmds.optionMenu(menu_name, query=True, itemListLong=True) or []
    value = cmds.optionMenu(menu_name, query=True, value=True) if items else ""
    is_prefix_menu = menu_name in (MENU_FROM_PREFIX, MENU_TO_PREFIX)
    placeholder_text_color = (
        (255, 255, 255) if is_prefix_menu else _PLACEHOLDER_TEXT_COLOR
    )
    qt = load_qt()
    QtCore, QtGui, QtWidgets = qt.QtCore, qt.QtGui, qt.QtWidgets

    menu = find_widget(menu_name, QtWidgets.QComboBox)
    if menu is None:
        raise RuntimeError(
            "Maya could not find the X-GenTools dropdown '{}'.".format(menu_name)
        )
    for index in range(menu.count()):
        item_text = menu.itemText(index)
        if item_text == placeholder_label:
            item_color = QtGui.QColor(*placeholder_text_color)
        elif menu_name == MENU_TEMPLATE:
            item_color = QtGui.QColor(255, 255, 255)
        else:
            continue
        menu.setItemData(
            index,
            QtGui.QBrush(item_color),
            QtCore.Qt.ForegroundRole,
        )

    if value == placeholder_label:
        placeholder_color = "rgb({}, {}, {})".format(*placeholder_text_color)
        background_rgb = (
            tuple(int(round(component * 255)) for component in FIELD_COLOR)
            if is_prefix_menu
            else (66, 66, 66)
        )
        background_color = "rgb({}, {}, {})".format(*background_rgb)
        menu.setStyleSheet(
            "QComboBox {{ background-color: {}; color: {}; }} "
            "QComboBox:disabled {{ color: {}; }}".format(
                background_color, placeholder_color, placeholder_color
            )
        )
    else:
        menu.setStyleSheet("")


def style_path_selector_controls(
    icon_control,
    location_control,
    has_path,
    border_color="rgb(48, 99, 102)",
    hover_color="rgb(72, 138, 142)",
    pressed_color="rgb(30, 66, 68)",
    text_align="left",
    native_hover_color=None,
    text_left_padding=4,
):
    icon_button = find_widget(icon_control)
    location_button = find_widget(location_control)
    if icon_button is None or location_button is None:
        return

    text_color = (
        "rgb(255, 255, 255)"
        if has_path
        else "rgb({}, {}, {})".format(*_PLACEHOLDER_TEXT_COLOR)
    )
    field_rgb = tuple(int(round(component * 255)) for component in FIELD_COLOR)
    normal_background = "rgb({}, {}, {})".format(*field_rgb)
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets
    path_label = location_button.findChild(
        QtWidgets.QLabel,
        "xGenToolsPathDisplayLabel",
    )
    native_label = cmds.iconTextButton(
        location_control,
        query=True,
        label=True,
    )
    location_button.setStyleSheet(
        "QToolButton, QPushButton {{ "
        "background-color: {}; color: {}; text-align: {}; "
        "border: 1px solid rgb(88, 88, 88); font-weight: bold; "
        "padding: 1px 4px; }}"
        "QToolButton:hover, QPushButton:hover {{ "
        "background-color: rgb(66, 66, 66); "
        "border: 1px solid rgb(130, 130, 130); }}"
        "QToolButton:pressed, QPushButton:pressed {{ "
        "background-color: rgb(42, 42, 42); }}".format(
            normal_background, text_color, text_align
        )
    )
    if text_align == "center":
        if path_label is not None:
            path_label.hide()
        cmds.iconTextButton(
            location_control,
            edit=True,
            label=native_label,
            align="center",
        )
    else:
        _style_left_aligned_path_label(
            location_control,
            location_button,
            native_label,
            text_color,
            text_left_padding,
            qt,
        )

    icon_button.setStyleSheet(
        "QToolButton, QPushButton {{ "
        "background-color: {}; "
        "border: 1px solid {}; padding: 0px; }}"
        "QToolButton:hover, QPushButton:hover {{ "
        "background-color: {}; }}"
        "QToolButton:pressed, QPushButton:pressed {{ "
        "background-color: {}; }}".format(
            border_color, border_color, hover_color, pressed_color
        )
    )
    if native_hover_color is not None:
        for control_name, widget in (
            (icon_control, icon_button),
            (location_control, location_button),
        ):
            _install_native_button_hover_filter(
                control_name,
                widget,
                native_hover_color,
            )


def style_render_folder_controls(has_folder_path):
    icon_button = find_widget(BUTTON_RENDER_FOLDER)
    location_button = find_widget(BUTTON_RENDER_LOCATION)
    if icon_button is None or location_button is None:
        raise RuntimeError("Maya could not find the X-GenTools render-folder controls.")

    text_color = (
        "rgb(255, 255, 255)"
        if has_folder_path
        else "rgb({}, {}, {})".format(*_PLACEHOLDER_TEXT_COLOR)
    )
    field_rgb = tuple(int(round(component * 255)) for component in FIELD_COLOR)
    normal_background = "rgb({}, {}, {})".format(*field_rgb)
    location_button.setStyleSheet(
        "QToolButton, QPushButton {{ "
        "background-color: {}; color: {}; "
        "border: 1px solid rgb(88, 88, 88); font-weight: bold; "
        "padding: 1px 4px; }}"
        "QToolButton:hover, QPushButton:hover {{ "
        "background-color: rgb(66, 66, 66); "
        "border: 1px solid rgb(130, 130, 130); }}"
        "QToolButton:pressed, QPushButton:pressed {{ "
        "background-color: rgb(51, 49, 77); "
        "border: 1px solid rgb(33, 31, 59); color: white; }}"
        .format(normal_background, text_color)
    )
    _style_left_aligned_path_label(
        BUTTON_RENDER_LOCATION,
        location_button,
        cmds.iconTextButton(
            BUTTON_RENDER_LOCATION,
            query=True,
            label=True,
        ),
        text_color,
        7,
        load_qt(),
        overlay_widget=location_button,
    )
    icon_button.setStyleSheet(
        "QToolButton, QPushButton {{ "
        "background-color: rgb(79, 48, 102); "
        "border: 1px solid transparent; padding: 0px; }}"
        "QToolButton:hover, QPushButton:hover {{ "
        "background-color: rgb(66, 66, 66); "
        "border: 1px solid rgb(130, 130, 130); }}"
        "QToolButton:pressed, QPushButton:pressed {{ "
        "background-color: rgb(51, 49, 77); "
        "border: 1px solid rgb(33, 31, 59); }}"
    )


def install_dropdown_hover_effects():
    """Lighten dropdown backgrounds by about 25% while hovered."""
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets

    class DropdownHoverFilter(QtCore.QObject):
        def __init__(self, widget, parent=None):
            super(DropdownHoverFilter, self).__init__(parent)
            self.widget = widget
            self.normal_style = ""

        def eventFilter(self, watched, event):
            if event.type() == QtCore.QEvent.Enter:
                self.normal_style = self.widget.styleSheet()
                self.widget.setStyleSheet(
                    self.normal_style
                    + " QComboBox { background-color: rgb(66, 66, 66); }"
                )
                self.widget.update()
            elif event.type() == QtCore.QEvent.Leave:
                self.widget.setStyleSheet(self.normal_style)
                self.widget.update()
            return False

    _DROPDOWN_HOVER_FILTERS[:] = []
    for control_name in DROPDOWN_MENUS:
        widget = find_widget(control_name, QtWidgets.QComboBox)
        if widget is None:
            continue
        hover_filter = DropdownHoverFilter(widget, widget)
        widget.setMouseTracking(True)
        widget.installEventFilter(hover_filter)
        _DROPDOWN_HOVER_FILTERS.append(hover_filter)


def _create_action_button_filter(
    widget,
    pressed_color,
    hover_color,
    pressed_text,
    text_color,
    weight,
    normal_style,
    hover_text_color=None,
    text_align="center",
    hover_border_color=None,
    pressed_border_color=None,
):
    """Event filter that applies explicit colors during mouse and keyboard press / release."""
    QtCore = load_qt().QtCore

    def color_style(color, text, border_color=None):
        if border_color is None:
            border_color = tuple(max(0, channel - 18) for channel in color)
        return (
            "QPushButton {{ background-color: rgb({}, {}, {}); "
            "border: 1px solid rgb({}, {}, {}); color: {}; "
            "text-align: {}; padding-left: {}; padding-right: {}; "
            "font-weight: {}; }}".format(
                color[0],
                color[1],
                color[2],
                border_color[0],
                border_color[1],
                border_color[2],
                text,
                text_align,
                10 if text_align == "left" else 0,
                10 if text_align == "left" else 0,
                weight,
            )
        )

    hover_style = color_style(
        hover_color,
        hover_text_color or text_color,
        hover_border_color,
    )
    pressed_style = color_style(
        pressed_color,
        pressed_text,
        pressed_border_color,
    )

    class ActionButtonFilter(QtCore.QObject):
        def eventFilter(self, watched, event):
            event_type = event.type()
            if event_type in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.KeyPress):
                widget.setStyleSheet(pressed_style)
                widget.update()
            elif event_type == QtCore.QEvent.Enter:
                widget.setStyleSheet(hover_style)
                widget.update()
            elif event_type == QtCore.QEvent.Leave:
                widget.setStyleSheet(normal_style)
                widget.update()
            elif event_type in (
                QtCore.QEvent.MouseButtonRelease,
                QtCore.QEvent.KeyRelease,
            ):
                widget.setStyleSheet(
                    hover_style if widget.underMouse() else normal_style
                )
                widget.update()
            return False

    return ActionButtonFilter(widget)


def style_action_button(
    control_name,
    pressed_color,
    hover_color,
    text_color="rgb(0, 0, 0)",
    pressed_text_color="white",
    font_weight="bold",
    hover_text_color=None,
    text_align="center",
    hover_border_color=None,
    pressed_border_color=None,
):
    button = find_widget(control_name)
    if button is None:
        return
    normal_style = "QPushButton { color: %s; font-weight: %s; text-align: %s; padding-left: %spx; padding-right: %spx; }" % (
        text_color,
        font_weight,
        text_align,
        10 if text_align == "left" else 0,
        10 if text_align == "left" else 0,
    )
    button.setStyleSheet(normal_style)
    effect = _create_action_button_filter(
        button,
        pressed_color,
        hover_color,
        pressed_text_color,
        text_color,
        font_weight,
        normal_style,
        hover_text_color=hover_text_color,
        text_align=text_align,
        hover_border_color=hover_border_color,
        pressed_border_color=pressed_border_color,
    )
    button.installEventFilter(effect)
    _ACTION_BUTTON_FILTERS.append(effect)


def install_step_hover_effects():
    """Lighten numbered labels and turn their digit white on hover."""
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets

    class StepHoverFilter(QtCore.QObject):
        def __init__(
            self,
            widget,
            original_text,
            hover_bg="rgb(51, 49, 77)",
            hover_border="rgb(33, 31, 59)",
            parent=None,
        ):
            super(StepHoverFilter, self).__init__(parent)
            self.widget = widget
            self.original_text = original_text
            self.normal_style = "font-weight: bold;"
            self.hover_style = (
                "background-color: %s; "
                "border: 1px solid %s; "
                "color: white; font-weight: bold;" % (hover_bg, hover_border)
            )
            self.widget.setStyleSheet(self.normal_style)

        def eventFilter(self, watched, event):
            if event.type() == QtCore.QEvent.Enter:
                self.widget.setStyleSheet(
                    self.hover_style
                    if are_tooltips_enabled()
                    else self.normal_style
                )
            elif event.type() == QtCore.QEvent.Leave:
                self.widget.setStyleSheet(self.normal_style)
            return False

    _STEP_HOVER_FILTERS[:] = []
    for number, control_name in enumerate(STEP_LABELS, start=1):
        widget = find_widget(control_name, QtWidgets.QLabel)
        if widget is None:
            continue
        if control_name in (
            STEP_6,
            STEP_7,
            STEP_8,
            STEP_9,
        ):
            hover_filter = StepHoverFilter(
                widget,
                str(number),
                hover_bg="rgb(75, 39, 84)",
                hover_border="rgb(57, 21, 66)",
                parent=widget,
            )
        elif control_name in (
            STEP_SF6_GEOMETRY_BLENDER,
            STEP_SF6_GEOMETRY_FBX,
            STEP_SF6_GEOMETRY_MOD,
        ):
            hover_filter = StepHoverFilter(
                widget,
                str(number),
                hover_bg=SF6_HAIR_HUE_50_STEP_HOVER_BACKGROUND,
                hover_border=SF6_HAIR_HUE_50_STEP_HOVER_BORDER,
                parent=widget,
            )
        elif control_name in (
            STEP_SF6_HAIR_EXPORT_GROUP,
            STEP_SF6_HAIR_RIG_FILE,
            STEP_SF6_HAIR_PART_NAME,
        ):
            hover_filter = StepHoverFilter(
                widget,
                str(number),
                hover_bg="rgb(30, 60, 63)",
                hover_border="rgb(21, 56, 66)",
                parent=widget,
            )
        elif control_name == STEP_SF6_HAIR_RIG_JOINT:
            hover_filter = StepHoverFilter(
                widget,
                str(number),
                hover_bg=SF6_GEOMETRY_STEP_HOVER_BACKGROUND,
                hover_border=SF6_GEOMETRY_STEP_HOVER_BORDER,
                parent=widget,
            )
        elif control_name == STEP_SF6_UNIFIED_NORMALS_GROUP:
            hover_filter = StepHoverFilter(
                widget,
                str(number),
                hover_bg=SF6_HAIR_HUE_25_STEP_HOVER_BACKGROUND,
                hover_border=SF6_HAIR_HUE_25_STEP_HOVER_BORDER,
                parent=widget,
            )
        elif control_name in (
            STEP_SF6_SBS,
            STEP_SF6_NOESIS_INSTALL,
            STEP_SF6_NOESIS_EXPORT,
            STEP_SF6_MOD_FILES,
        ):
            hover_filter = StepHoverFilter(
                widget,
                str(number),
                hover_bg="rgb(30, 60, 63)",
                hover_border="rgb(21, 56, 66)",
                parent=widget,
            )
        else:
            hover_filter = StepHoverFilter(widget, str(number), parent=widget)
        widget.setMouseTracking(True)
        widget.installEventFilter(hover_filter)
        _STEP_HOVER_FILTERS.append(hover_filter)


def are_tooltips_enabled():
    return read_option_var_bool(OPTION_VAR_TOOLTIPS_ENABLED, True)


def apply_tooltips_enabled(enabled=None):
    if enabled is None:
        enabled = are_tooltips_enabled()
    qt = load_qt()
    QtWidgets = qt.QtWidgets
    if not enabled:
        QtWidgets.QToolTip.hideText()
        for hover_filter in _STEP_HOVER_FILTERS:
            hover_filter.widget.setStyleSheet(hover_filter.normal_style)
    for tooltip_filter in _FAST_TOOLTIP_FILTERS:
        if tooltip_filter.always_enabled or tooltip_filter.icon_control:
            tooltip_filter.widget.setToolTip("")
            continue
        if not enabled:
            tooltip_filter.timer.stop()
            tooltip_filter.widget.setToolTip("")
        else:
            tooltip_filter.widget.setToolTip(tooltip_filter.tooltip_html)


def install_fast_tooltips():
    """Show selected controls' existing section help with a short delay."""
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets

    class FastTooltipFilter(QtCore.QObject):
        def __init__(
            self,
            widget,
            tooltip_html,
            delay_ms=120,
            icon_control=None,
            always_enabled=False,
            parent=None,
        ):
            super(FastTooltipFilter, self).__init__(parent)
            self.widget = widget
            self.tooltip_html = tooltip_html
            self.icon_control = icon_control
            self.always_enabled = always_enabled
            self.timer = QtCore.QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.setInterval(delay_ms)
            self.timer.timeout.connect(self._show_tooltip)

        def _show_tooltip(self, require_mouse_inside=True):
            if not self.always_enabled and not are_tooltips_enabled():
                return
            if not require_mouse_inside or self.widget.underMouse():
                position = self.widget.mapToGlobal(
                    QtCore.QPoint(0, self.widget.height())
                )
                QtWidgets.QToolTip.showText(
                    position,
                    self.tooltip_html,
                    self.widget,
                    QtCore.QRect(),
                    2147483647,
                )

        def eventFilter(self, watched, event):
            if event.type() == QtCore.QEvent.Enter:
                if self.icon_control:
                    cmds.iconTextButton(
                        self.icon_control, edit=True, image="help_line.png"
                    )
                if self.always_enabled or are_tooltips_enabled():
                    if self.timer.interval() == 0:
                        self._show_tooltip(require_mouse_inside=False)
                    else:
                        self.timer.start()
            elif event.type() in (
                QtCore.QEvent.MouseButtonPress,
                QtCore.QEvent.MouseButtonRelease,
            ):
                if self.always_enabled or are_tooltips_enabled():
                    self.timer.start()
            elif event.type() == QtCore.QEvent.Leave:
                self.timer.stop()
                QtWidgets.QToolTip.hideText()
                if self.icon_control:
                    cmds.iconTextButton(self.icon_control, edit=True, image="help.png")
            elif event.type() == QtCore.QEvent.ToolTip:
                return True
            return False

    _FAST_TOOLTIP_FILTERS[:] = []
    # (numbered label, dropdown whose help text moves onto that label)
    sections = (
        (STEP_1, MENU_TEMPLATE),
        (STEP_2, MENU_GENERATION_GROUP),
        (STEP_3, MENU_GUIDE_GROUP),
        (STEP_4, MENU_FROM_PREFIX),
        (STEP_5, MENU_MATERIAL),
        (STEP_6, MENU_GEO_GROUP),
        (STEP_8, MENU_RENDER_SIZE),
        (STEP_9, MENU_SAMPLING_QUALITY),
    )
    control_help = [
        (
            FOOTER_TOOLTIPS_TOGGLE,
            cmds.iconTextButton(FOOTER_TOOLTIPS_TOGGLE, query=True, annotation=True),
        ),
        (FOOTER_HELP, cmds.iconTextButton(FOOTER_HELP, query=True, annotation=True)),
    ]
    for control_name in (
        BUTTON_SAVE_TEMPLATE,
        BUTTON_SAVE_ALL_TEMPLATES,
        BUTTON_LOAD_TEMPLATE,
        BUTTON_CLEAN_START,
        BUTTON_INSTALL_PLUGINS,
        BUTTON_RENDER_TEXTURES,
        BUTTON_GS_CURVETOOLS,
        BUTTON_CREATE_SF6_MOD_FILES,
        BUTTON_SF6_GEOMETRY,
    ):
        control_help.append(
            (
                control_name,
                cmds.button(control_name, query=True, annotation=True),
            )
        )
    for step_control in (
        STEP_7,
        STEP_SF6_SBS,
        STEP_SF6_NOESIS_INSTALL,
        STEP_SF6_NOESIS_EXPORT,
        STEP_SF6_MOD_FILES,
        STEP_SF6_GEOMETRY_BLENDER,
        STEP_SF6_GEOMETRY_FBX,
        STEP_SF6_GEOMETRY_MOD,
    ):
        control_help.append(
            (step_control, cmds.text(step_control, query=True, annotation=True))
        )
    for label_name, source_name in sections:
        section_tooltip = cmds.optionMenu(source_name, query=True, annotation=True)
        control_help.append((label_name, section_tooltip))
        # Keep the section help on its numbered label, not on the dropdown.
        cmds.optionMenu(source_name, edit=True, annotation="")
    cmds.optionMenu(MENU_TO_PREFIX, edit=True, annotation="")

    enabled = are_tooltips_enabled()
    for control_name, tooltip_html in control_help:
        if not tooltip_html:
            continue
        widget = find_widget(control_name)
        if widget is None:
            continue
        always_enabled = control_name in (FOOTER_HELP, FOOTER_TOOLTIPS_TOGGLE)
        is_footer_icon = control_name in (FOOTER_HELP, FOOTER_TOOLTIPS_TOGGLE)
        if is_footer_icon:
            cmds.iconTextButton(control_name, edit=True, annotation="")
        widget.setToolTip(
            ""
            if is_footer_icon
            else (tooltip_html if (always_enabled or enabled) else "")
        )
        delay_ms = (
            0
            if control_name in STEP_LABELS
            or control_name in (FOOTER_HELP, FOOTER_TOOLTIPS_TOGGLE)
            else 120
        )
        tooltip_filter = FastTooltipFilter(
            widget,
            tooltip_html,
            delay_ms=delay_ms,
            icon_control=(FOOTER_HELP if control_name == FOOTER_HELP else None),
            always_enabled=always_enabled,
            parent=widget,
        )
        widget.installEventFilter(tooltip_filter)
        _FAST_TOOLTIP_FILTERS.append(tooltip_filter)


def set_workspace_control_fixed_width():
    qt = load_qt()
    QtCore, QtWidgets, is_valid = qt.QtCore, qt.QtWidgets, qt.is_valid

    control = find_widget(WORKSPACE_CONTROL_NAME)
    if control is None:
        raise RuntimeError("Maya could not find the X-GenTools workspace control.")

    tab_layout = find_widget(TAB_LAYOUT_NAME, QtWidgets.QTabWidget)
    if tab_layout is None:
        raise RuntimeError("Maya could not find the X-GenTools tab layout.")

    def fit_tab_content():
        QtWidgets.QApplication.processEvents()
        content_heights = []
        for layout_name in (
            CREATE_SCROLL_LAYOUT_NAME,
            EXPORT_SCROLL_LAYOUT_NAME,
        ):
            scroll_widget = find_widget(layout_name)
            if scroll_widget is None:
                raise RuntimeError(
                    "Maya could not find the X-GenTools page '{}'.".format(
                        layout_name
                    )
                )
            for scroll_area in scroll_widget.findChildren(
                QtWidgets.QScrollArea
            ):
                content_widget = scroll_area.widget()
                if content_widget is not None:
                    content_heights.append(
                        content_widget.sizeHint().height()
                    )

        if not content_heights:
            raise RuntimeError("Could not determine the X-GenTools page heights.")

        tab_bar = tab_layout.findChild(QtWidgets.QTabBar)
        if tab_bar is None:
            raise RuntimeError("Maya could not find the X-GenTools tab bar.")

        margins = tab_layout.contentsMargins()
        tab_height = (
            max(content_heights)
            + tab_bar.sizeHint().height()
            + margins.top()
            + margins.bottom()
            + 8
        )
        tab_layout.setMinimumHeight(tab_height)
        tab_layout.resize(tab_layout.width(), tab_height)

        footer_height = FOOTER_ROW_HEIGHT
        required_height = tab_height + footer_height + 8
        control.setMinimumHeight(required_height)
        control.updateGeometry()
        QtWidgets.QApplication.processEvents()

    def fit_floating_window():
        if not is_valid(control):
            return
        if not cmds.workspaceControl(WORKSPACE_CONTROL_NAME, query=True, exists=True):
            return
        if not cmds.workspaceControl(WORKSPACE_CONTROL_NAME, query=True, floating=True):
            return

        control.adjustSize()
        floating_window = control.window()
        target_size = QtCore.QSize(control.width(), control.height())
        # Ignore Maya's wider dock-tab size hint and lock to the content size.
        floating_window.setFixedSize(target_size)

    legacy_filter = control.findChild(QtCore.QObject, "xGenToolsFloatingSizeFilter")
    if legacy_filter is not None:
        legacy_filter.deleteLater()

    legacy_timer = control.findChild(QtCore.QTimer, "xGenToolsFloatingSizeTimer")
    if legacy_timer is not None:
        legacy_timer.stop()
        legacy_timer.deleteLater()

    timer_name = "xGenToolsFloatingSizeTimerV2"
    timer = control.findChild(QtCore.QTimer, timer_name)
    if timer is None:
        # Maya does not reliably signal workspace dock/float transitions.
        floating_state = {
            "value": cmds.workspaceControl(
                WORKSPACE_CONTROL_NAME, query=True, floating=True
            )
        }
        timer = QtCore.QTimer(control)
        timer.setObjectName(timer_name)
        timer.setInterval(200)

        def watch_floating_state():
            if not is_valid(control):
                return
            if not cmds.workspaceControl(
                WORKSPACE_CONTROL_NAME, query=True, exists=True
            ):
                timer.stop()
                return

            is_floating = cmds.workspaceControl(
                WORKSPACE_CONTROL_NAME, query=True, floating=True
            )
            if is_floating and not floating_state["value"]:
                QtCore.QTimer.singleShot(100, fit_floating_window)
            floating_state["value"] = is_floating

        timer.timeout.connect(watch_floating_state)
        timer.start()

    control.setFixedWidth(WINDOW_WIDTH)
    control.updateGeometry()
    QtWidgets.QApplication.processEvents()
    fit_tab_content()
    fit_floating_window()
