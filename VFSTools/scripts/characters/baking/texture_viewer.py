"""Floating tabbed texture inspection window for GPU Baker outputs."""

import os
import subprocess

_VIEWER_INSTANCE = None

# Mouse wheel zoom, where 1.0 is one image pixel per screen pixel.
ZOOM_STEP = 1.25
ZOOM_MIN = 0.1
ZOOM_MAX = 16.0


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
        def __init__(self, image_path, display_path, parent=None):
            super(_TextureCanvas, self).__init__(parent)
            self._image_path = image_path
            self._pixmap = QtGui.QPixmap(display_path)
            self._reduced = None
            self._zoom = 1.0
            self._fit = True
            self._pan_position = None
            # Image pixel shown in the middle of the canvas.
            self._center = QtCore.QPointF(
                self._pixmap.width() / 2.0, self._pixmap.height() / 2.0
            )
            self.setMinimumSize(256, 256)
            self.setToolTip(image_path)

            file_name = os.path.basename(image_path)
            if not self._pixmap.isNull():
                info_text = "{}  ( {} x {} )".format(
                    file_name, self._pixmap.width(), self._pixmap.height()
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
            self._zoom_label.setVisible(not self._pixmap.isNull())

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

        def resizeEvent(self, event):
            super(_TextureCanvas, self).resizeEvent(event)
            self._update_view()

        def wheelEvent(self, event):
            delta = event.angleDelta().y()
            if self._pixmap.isNull() or not delta:
                super(_TextureCanvas, self).wheelEvent(event)
                return
            self._zoom_at(event.position(), ZOOM_STEP ** (delta / 120.0))
            event.accept()

        def mousePressEvent(self, event):
            if event.button() != QtCore.Qt.MiddleButton or self._pixmap.isNull():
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
            self._center -= moved * (self.devicePixelRatioF() / self._zoom)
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
                or self._pixmap.isNull()
                or not on_label
            ):
                super(_TextureCanvas, self).mouseDoubleClickEvent(event)
                return
            self._zoom = 1.0
            self._fit = False
            self._update_view()
            event.accept()

        def _zoom_at(self, position, factor):
            """Zoom by factor, keeping the image pixel under position in place."""
            fit_zoom = self._fit_zoom()
            old_zoom = self._zoom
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
            self._center += offset * (ratio / old_zoom - ratio / new_zoom)
            self._zoom = new_zoom
            self._fit = new_zoom == fit_zoom
            self._update_view()

        def _fit_zoom(self):
            ratio = self.devicePixelRatioF()
            return min(
                self.width() * ratio / self._pixmap.width(),
                self.height() * ratio / self._pixmap.height(),
            )

        def _update_view(self):
            if not self._pixmap.isNull():
                if self._fit:
                    self._zoom = self._fit_zoom()
                scale = self._zoom / self.devicePixelRatioF()
                self._center = QtCore.QPointF(
                    self._clamp_center(
                        self._center.x(), self._pixmap.width(), self.width() / scale
                    ),
                    self._clamp_center(
                        self._center.y(), self._pixmap.height(), self.height() / scale
                    ),
                )
                self._zoom_label.setText("{:.0f}%".format(self._zoom * 100.0))
                self._zoom_label.adjustSize()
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
            if self._pixmap.isNull():
                painter.setPen(QtGui.QColor(235, 235, 235))
                painter.drawText(
                    self.rect(),
                    int(QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap),
                    "Could not load image:\n{}".format(self._image_path),
                )
                return

            scale = self._zoom / self.devicePixelRatioF()
            target = QtCore.QRectF(
                self.width() / 2.0 - self._center.x() * scale,
                self.height() / 2.0 - self._center.y() * scale,
                self._pixmap.width() * scale,
                self._pixmap.height() * scale,
            )
            pixmap = self._pixmap if self._zoom >= 1.0 else self._reduced_pixmap()
            painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
            painter.drawPixmap(target, pixmap, QtCore.QRectF(pixmap.rect()))

        def _reduced_pixmap(self):
            """Return a cached, smoothly reduced copy for zoom below 100%."""
            size = QtCore.QSize(
                max(1, int(round(self._pixmap.width() * self._zoom))),
                max(1, int(round(self._pixmap.height() * self._zoom))),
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
            for label, image_path, display_path in items:
                canvas = _TextureCanvas(image_path, display_path, self._tabs)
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
