"""Floating tabbed texture inspection window for GPU Baker outputs."""

import os
import subprocess
import types

_VIEWER_INSTANCE = None

# Mouse wheel zoom, where 1.0 is one image pixel per screen pixel.
ZOOM_STEP = 1.25
ZOOM_MIN = 0.1
ZOOM_MAX = 16.0

# Channel views: button label, tooltip, and text color. "RGB" shows the color
# image and the others show one channel in grayscale.
CHANNELS = (
    ("RGB", "Show the RGB channels", "rgb(235, 235, 235)"),
    ("R", "Show the red channel", "rgb(255, 120, 120)"),
    ("G", "Show the green channel", "rgb(120, 230, 120)"),
    ("B", "Show the blue channel", "rgb(130, 170, 255)"),
    ("A", "Show the alpha channel (white if the image has none)", "rgb(235, 235, 235)"),
)
# Where each channel's byte sits in a Qt 32-bit pixel.
CHANNEL_BYTES = {"B": 0, "G": 1, "R": 2, "A": 3}
# The selected channel, kept for every render until Maya closes.
_SELECTED_CHANNEL = "RGB"


def _load_qt():
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
        import shiboken6 as shiboken
    except ImportError:
        from PySide2 import QtCore, QtGui, QtWidgets
        import shiboken2 as shiboken
    return QtCore, QtGui, QtWidgets, shiboken.wrapInstance, shiboken.isValid


def _main_window():
    import maya.OpenMayaUI as omui

    _, _, QtWidgets, wrap_instance, _ = _load_qt()
    pointer = omui.MQtUtil.mainWindow()
    if not pointer:
        return None
    return wrap_instance(int(pointer), QtWidgets.QWidget)


def show_texture_viewer(textures, title="Render Textures"):
    """Display a floating tabbed window for inspecting one or more rendered textures.

    Args:
        textures: Sequence of ``(tab_label, image_path)`` pairs. Add a third
            item to display another file in its place, such as a PNG copy of an
            EXR, which Qt cannot read. It is only needed during this call.
        title: Window title.
    """
    global _VIEWER_INSTANCE
    QtCore, QtGui, QtWidgets, _, is_valid = _load_qt()

    entries = [
        (str(entry[0]), str(entry[1]), str(entry[-1]))
        for entry in (textures or [])
        if entry[1] and os.path.isfile(entry[1])
    ]
    if not entries:
        return None

    class _TextureCanvas(QtWidgets.QWidget):
        def __init__(self, image_path, display_path, view, parent=None):
            super(_TextureCanvas, self).__init__(parent)
            self._image_path = image_path
            image = QtGui.QImage(display_path)
            if not image.isNull():
                image = image.convertToFormat(
                    QtGui.QImage.Format_ARGB32
                    if image.hasAlphaChannel()
                    else QtGui.QImage.Format_RGB32
                )
            self._image = image
            self._pixmap = None
            self._pixmap_channel = None
            self._reduced = None
            self._pan_position = None
            # Zoom, position and channel are shared by every texture's canvas.
            self._view = view
            view.fit_width = max(view.fit_width, image.width())
            view.fit_height = max(view.fit_height, image.height())
            self.setMinimumSize(256, 256)
            self.setToolTip(image_path)

            file_name = os.path.basename(image_path)
            if not self._image.isNull():
                info_text = "{}  ( {} x {} )".format(
                    file_name, self._image.width(), self._image.height()
                )
            else:
                info_text = file_name
            self._info_label = QtWidgets.QLabel(info_text, self)
            self._info_label.setAttribute(
                QtCore.Qt.WA_TransparentForMouseEvents, True
            )
            self._info_label.setStyleSheet(
                "color: white; font-size: 13px; background: transparent; padding: 2px 4px;"
            )
            self._info_label.adjustSize()

            # Mouse events the label does not use are passed on to the canvas.
            self._zoom_label = QtWidgets.QLabel(self)
            self._zoom_label.setCursor(QtCore.Qt.PointingHandCursor)
            self._zoom_label.setToolTip("Double-click to reset to 100%")
            self._zoom_label.setStyleSheet(
                "QLabel {{ {} }}".format(self._info_label.styleSheet())
            )
            self._zoom_label.setVisible(not self._image.isNull())

            self._folder_button = QtWidgets.QToolButton(self)
            self._folder_button.setIcon(
                self.style().standardIcon(QtWidgets.QStyle.SP_DirIcon)
            )
            self._folder_button.setIconSize(QtCore.QSize(22, 22))
            self._folder_button.setFixedSize(32, 32)
            self._folder_button.setToolTip(
                "Open folder in Windows Explorer:\n{}".format(
                    os.path.dirname(image_path)
                )
            )
            self._folder_button.setStyleSheet(
                """
                QToolButton {
                    background-color: rgba(30, 30, 30, 170);
                    border: 1px solid rgba(255, 255, 255, 45);
                    border-radius: 4px;
                }
                QToolButton:hover {
                    background-color: rgba(65, 65, 65, 220);
                }
                """
            )
            self._folder_button.clicked.connect(self._open_folder)

            self._channel_bar = QtWidgets.QWidget(self)
            bar_layout = QtWidgets.QHBoxLayout(self._channel_bar)
            bar_layout.setContentsMargins(0, 0, 0, 0)
            bar_layout.setSpacing(2)
            self._channel_buttons = {}
            for channel, tooltip, color in CHANNELS:
                button = QtWidgets.QToolButton(self._channel_bar)
                button.setText(channel)
                button.setToolTip(tooltip)
                button.setCheckable(True)
                button.setAutoExclusive(True)
                button.setFixedSize(44 if len(channel) > 1 else 32, 32)
                button.setStyleSheet(
                    """
                    QToolButton {
                        background-color: rgba(30, 30, 30, 170);
                        color: %s;
                        border: 1px solid rgba(255, 255, 255, 45);
                        border-radius: 4px;
                        font-size: 13px;
                        font-weight: bold;
                    }
                    QToolButton:hover {
                        background-color: rgba(65, 65, 65, 220);
                    }
                    QToolButton:checked {
                        background-color: rgba(95, 95, 95, 235);
                        border: 1px solid rgb(235, 235, 235);
                    }
                    """
                    % color
                )
                button.clicked.connect(
                    lambda *_, name=channel: self._show_channel(name)
                )
                bar_layout.addWidget(button)
                self._channel_buttons[channel] = button
            self._channel_bar.adjustSize()
            self._channel_bar.setVisible(not self._image.isNull())

        def _show_channel(self, channel):
            global _SELECTED_CHANNEL
            _SELECTED_CHANNEL = channel
            self._view.channel = channel
            self._update_view()

        def _open_folder(self):
            norm_path = os.path.normpath(self._image_path)
            if os.path.isfile(norm_path):
                subprocess.Popen(["explorer", "/select,", norm_path])
            else:
                os.startfile(os.path.dirname(norm_path))

        def _position_overlays(self):
            self._info_label.move(14, 10)
            self._info_label.raise_()
            self._zoom_label.move(
                max(0, self.width() - self._zoom_label.width() - 14), 10
            )
            self._zoom_label.raise_()
            margin = 10
            self._folder_button.move(
                max(0, self.width() - self._folder_button.width() - margin),
                max(0, self.height() - self._folder_button.height() - margin),
            )
            self._folder_button.raise_()
            self._channel_bar.move(
                margin, max(0, self.height() - self._channel_bar.height() - margin)
            )
            self._channel_bar.raise_()

        def showEvent(self, event):
            # The shared view may have changed while another tab was open.
            super(_TextureCanvas, self).showEvent(event)
            self._update_view()

        def resizeEvent(self, event):
            super(_TextureCanvas, self).resizeEvent(event)
            self._update_view()

        def wheelEvent(self, event):
            delta = event.angleDelta().y()
            if self._image.isNull() or not delta:
                super(_TextureCanvas, self).wheelEvent(event)
                return
            self._zoom_at(event.position(), ZOOM_STEP ** (delta / 120.0))
            event.accept()

        def mousePressEvent(self, event):
            if event.button() != QtCore.Qt.MiddleButton or self._image.isNull():
                super(_TextureCanvas, self).mousePressEvent(event)
                return
            self._pan_position = event.pos()
            self.setCursor(QtCore.Qt.ClosedHandCursor)
            event.accept()

        def mouseMoveEvent(self, event):
            if self._pan_position is None:
                super(_TextureCanvas, self).mouseMoveEvent(event)
                return
            moved = QtCore.QPointF(event.pos() - self._pan_position)
            self._pan_position = event.pos()
            self._set_center(
                self._center() - moved * (self.devicePixelRatioF() / self._zoom())
            )
            self._update_view()
            event.accept()

        def mouseReleaseEvent(self, event):
            if event.button() != QtCore.Qt.MiddleButton:
                super(_TextureCanvas, self).mouseReleaseEvent(event)
                return
            self._pan_position = None
            self.unsetCursor()
            event.accept()

        def mouseDoubleClickEvent(self, event):
            on_label = self._zoom_label.geometry().contains(event.pos())
            if (
                event.button() != QtCore.Qt.LeftButton
                or self._image.isNull()
                or not on_label
            ):
                super(_TextureCanvas, self).mouseDoubleClickEvent(event)
                return
            self._view.zoom = 1.0
            self._view.fit = False
            self._update_view()
            event.accept()

        def _zoom_at(self, position, factor):
            """Zoom by factor, keeping the image pixel under position in place."""
            fit_zoom = self._fit_zoom()
            old_zoom = self._zoom()
            center = self._center()
            new_zoom = old_zoom * factor
            # Stop at fit and at 100% on the way past, so both are easy to find.
            for stop in sorted((fit_zoom, 1.0), reverse=factor < 1.0):
                if min(old_zoom, new_zoom) < stop < max(old_zoom, new_zoom):
                    new_zoom = stop
                    break
            new_zoom = max(min(ZOOM_MIN, fit_zoom), new_zoom)
            new_zoom = min(max(ZOOM_MAX, fit_zoom), new_zoom)

            ratio = self.devicePixelRatioF()
            offset = position - QtCore.QPointF(
                self.width() / 2.0, self.height() / 2.0
            )
            self._view.zoom = new_zoom
            self._view.fit = new_zoom == fit_zoom
            self._set_center(center + offset * (ratio / old_zoom - ratio / new_zoom))
            self._update_view()

        def _fit_zoom(self):
            """The zoom that fits the largest texture, so every tab has the same."""
            ratio = self.devicePixelRatioF()
            return min(
                self.width() * ratio / self._view.fit_width,
                self.height() * ratio / self._view.fit_height,
            )

        def _zoom(self):
            return self._fit_zoom() if self._view.fit else self._view.zoom

        def _center(self):
            """The image pixel shown in the middle of the canvas."""
            return self._clamped(
                self._view.center_x * self._image.width(),
                self._view.center_y * self._image.height(),
            )

        def _set_center(self, center):
            """Share the position as a fraction, so it also suits other sizes."""
            center = self._clamped(center.x(), center.y())
            self._view.center_x = center.x() / self._image.width()
            self._view.center_y = center.y() / self._image.height()

        def _clamped(self, x, y):
            scale = self._zoom() / self.devicePixelRatioF()
            return QtCore.QPointF(
                self._clamp_center(x, self._image.width(), self.width() / scale),
                self._clamp_center(y, self._image.height(), self.height() / scale),
            )

        def _update_view(self):
            if not self._image.isNull():
                self._zoom_label.setText("{:.0f}%".format(self._zoom() * 100.0))
                self._zoom_label.adjustSize()
                self._channel_buttons[self._view.channel].setChecked(True)
            self._position_overlays()
            self.update()

        @staticmethod
        def _clamp_center(center, image_size, visible_size):
            """Keep the image filling the canvas, or centered if it is smaller."""
            if image_size <= visible_size:
                return image_size / 2.0
            half = visible_size / 2.0
            return max(half, min(image_size - half, center))

        def paintEvent(self, event):
            painter = QtGui.QPainter(self)
            painter.fillRect(self.rect(), QtGui.QColor(30, 30, 30))
            if self._image.isNull():
                painter.setPen(QtGui.QColor(235, 235, 235))
                painter.drawText(
                    self.rect(),
                    int(QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap),
                    "Could not load image:\n{}".format(self._image_path),
                )
                return

            zoom = self._zoom()
            center = self._center()
            scale = zoom / self.devicePixelRatioF()
            target = QtCore.QRectF(
                self.width() / 2.0 - center.x() * scale,
                self.height() / 2.0 - center.y() * scale,
                self._image.width() * scale,
                self._image.height() * scale,
            )
            self._load_channel()
            pixmap = self._pixmap if zoom >= 1.0 else self._reduced_pixmap(zoom)
            painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
            painter.drawPixmap(target, pixmap, QtCore.QRectF(pixmap.rect()))

        def _load_channel(self):
            """Make the pixmap for the selected channel, if it is not the current one."""
            channel = self._view.channel
            if self._pixmap_channel == channel:
                return
            if channel == "RGB":
                # Ignore alpha, so color under transparent pixels stays visible.
                image = self._image.convertToFormat(QtGui.QImage.Format_RGB32)
            else:
                width, height = self._image.width(), self._image.height()
                values = bytes(self._image.constBits())[CHANNEL_BYTES[channel]::4]
                image = QtGui.QImage(
                    values, width, height, width, QtGui.QImage.Format_Grayscale8
                )
            self._pixmap = QtGui.QPixmap.fromImage(image)
            self._pixmap_channel = channel
            self._reduced = None

        def _reduced_pixmap(self, zoom):
            """Return a cached, smoothly reduced copy for zoom below 100%."""
            size = QtCore.QSize(
                max(1, int(round(self._pixmap.width() * zoom))),
                max(1, int(round(self._pixmap.height() * zoom))),
            )
            if self._reduced is None or self._reduced.size() != size:
                self._reduced = self._pixmap.scaled(
                    size,
                    QtCore.Qt.IgnoreAspectRatio,
                    QtCore.Qt.SmoothTransformation,
                )
            return self._reduced

    class _RenderTextureViewer(QtWidgets.QDialog):
        def __init__(self, parent=None):
            super(_RenderTextureViewer, self).__init__(parent)
            self.setWindowTitle(title)
            self.resize(840, 800)
            self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)

            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)

            self._tabs = QtWidgets.QTabWidget(self)
            self._tabs.setTabPosition(QtWidgets.QTabWidget.West)
            self._tabs.setStyleSheet(
                """
                QTabWidget::pane {
                    border: none;
                    background-color: rgb(30, 30, 30);
                }
                QTabBar {
                    background-color: rgb(34, 34, 34);
                }
                QTabBar::tab {
                    background-color: rgb(62, 62, 62);
                    color: rgb(235, 235, 235);
                    border: 1px solid rgb(26, 26, 26);
                    padding: 14px 8px;
                    min-height: 110px;
                    font-size: 13px;
                }
                QTabBar::tab:selected {
                    background-color: rgb(165, 165, 165);
                    color: rgb(15, 15, 15);
                    font-weight: bold;
                }
                QTabBar::tab:hover:!selected {
                    background-color: rgb(82, 82, 82);
                }
                """
            )
            layout.addWidget(self._tabs)

        def set_textures(self, items):
            while self._tabs.count():
                widget = self._tabs.widget(0)
                self._tabs.removeTab(0)
                if widget is not None:
                    widget.deleteLater()
            view = types.SimpleNamespace(
                zoom=1.0,
                fit=True,
                fit_width=1,
                fit_height=1,
                center_x=0.5,
                center_y=0.5,
                channel=_SELECTED_CHANNEL,
            )
            for label, image_path, display_path in items:
                canvas = _TextureCanvas(image_path, display_path, view, self._tabs)
                self._tabs.addTab(canvas, label)

    if _VIEWER_INSTANCE is not None and is_valid(_VIEWER_INSTANCE):
        viewer = _VIEWER_INSTANCE
        viewer.setWindowTitle(title)
    else:
        viewer = _RenderTextureViewer(_main_window())
        _VIEWER_INSTANCE = viewer

    viewer.set_textures(entries)
    viewer.show()
    viewer.raise_()
    viewer.activateWindow()
    return viewer
