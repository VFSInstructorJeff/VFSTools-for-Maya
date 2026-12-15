"""Floating tabbed texture inspection window for GPU Baker outputs."""

import os
import subprocess

_VIEWER_INSTANCE = None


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
        textures: Sequence of ``(tab_label, image_path)`` pairs.
        title: Window title.
    """
    global _VIEWER_INSTANCE
    QtCore, QtGui, QtWidgets, _, is_valid = _load_qt()

    entries = [
        (str(label), str(path))
        for label, path in (textures or [])
        if path and os.path.isfile(path)
    ]
    if not entries:
        return None

    class _TextureCanvas(QtWidgets.QWidget):
        def __init__(self, image_path, parent=None):
            super(_TextureCanvas, self).__init__(parent)
            self._image_path = image_path
            self._pixmap = QtGui.QPixmap(image_path)

            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)

            self._label = QtWidgets.QLabel(self)
            self._label.setAlignment(QtCore.Qt.AlignCenter)
            self._label.setMinimumSize(256, 256)
            self._label.setToolTip(image_path)
            self._label.setStyleSheet("background-color: rgb(30, 30, 30);")
            layout.addWidget(self._label)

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

            self._update_pixmap()
            self._position_overlays()

        def _open_folder(self):
            norm_path = os.path.normpath(self._image_path)
            if os.path.isfile(norm_path):
                subprocess.Popen(["explorer", "/select,", norm_path])
            else:
                os.startfile(os.path.dirname(norm_path))

        def _position_overlays(self):
            self._info_label.move(14, 10)
            self._info_label.raise_()
            margin = 10
            self._folder_button.move(
                max(0, self.width() - self._folder_button.width() - margin),
                max(0, self.height() - self._folder_button.height() - margin),
            )
            self._folder_button.raise_()

        def resizeEvent(self, event):
            super(_TextureCanvas, self).resizeEvent(event)
            self._update_pixmap()
            self._position_overlays()

        def _update_pixmap(self):
            if self._pixmap.isNull():
                self._label.setText(
                    "Could not load image:\n{}".format(self._image_path)
                )
                return
            target_size = self._label.size()
            if target_size.width() <= 1 or target_size.height() <= 1:
                return
            scaled = self._pixmap.scaled(
                target_size,
                QtCore.Qt.KeepAspectRatio,
                QtCore.Qt.SmoothTransformation,
            )
            self._label.setPixmap(scaled)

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
            for label, image_path in items:
                self._tabs.addTab(_TextureCanvas(image_path, self._tabs), label)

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
