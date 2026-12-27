"""A separate Qt window for approximate bake and render timing."""

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime


# One GPU bake of the template took 2:21, at both 256 and 1024.
GPU_BAKE_FIRST_RUN_SECONDS = 141.0
ARNOLD_INITIAL_SECONDS_PER_WORK_UNIT = 67.0
_MAX_ESTIMATE_SAMPLES = 12


def normal_map_work_units(resolution, antialiasing, source_face_count):
    """Estimate relative GPU bake cost.

    Exporting and loading the geometry takes most of the time at any size. The
    traced samples add a small, assumed share that grows with antialiasing.
    """
    if resolution <= 0 or antialiasing < 1 or source_face_count < 0:
        raise ValueError("Normal-map estimate inputs must be non-negative.")

    traced_samples = (float(resolution) / 4096.0 * antialiasing) ** 2
    geometry_scale = max(float(source_face_count), 100000.0) / 100000.0
    return geometry_scale * (1.0 + 0.03 * traced_samples)


def arnold_render_work_units(resolution, camera_aa, source_face_count):
    """Estimate Arnold cost relative to a 4096px, AA 6 render."""
    if resolution <= 0 or camera_aa < 0 or source_face_count < 0:
        raise ValueError("Arnold estimate inputs must be non-negative.")

    pixel_scale = (float(resolution) / 4096.0) ** 2
    sample_scale = ((float(camera_aa) + 1.0) / 7.0) ** 2
    geometry_scale = max(float(source_face_count), 100000.0) / 100000.0
    return pixel_scale * sample_scale * geometry_scale


def estimate_duration_seconds(
    work_units,
    samples,
    initial_seconds_per_work_unit,
):
    if work_units <= 0:
        raise ValueError("Render work units must be greater than zero.")
    if initial_seconds_per_work_unit <= 0:
        raise ValueError("Initial estimate rate must be greater than zero.")

    rates = []
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        try:
            sample_work = float(sample["work_units"])
            sample_seconds = float(sample["seconds"])
        except (KeyError, TypeError, ValueError):
            continue
        if sample_work > 0 and sample_seconds > 0:
            rates.append(sample_seconds / sample_work)

    if rates:
        seconds = statistics.median(rates) * work_units
        confidence = "Based on {} previous timing sample(s)".format(len(rates))
    else:
        seconds = initial_seconds_per_work_unit * work_units
        confidence = "First-run baseline; low confidence"

    return max(1, int(round(seconds))), confidence


def append_estimate_sample(samples, work_units, seconds):
    updated = [
        sample
        for sample in samples
        if isinstance(sample, dict)
        and _valid_estimate_sample(sample)
    ]
    if work_units > 0 and seconds > 0:
        updated.append(
            {"work_units": float(work_units), "seconds": float(seconds)}
        )
    return updated[-_MAX_ESTIMATE_SAMPLES:]


def _valid_estimate_sample(sample):
    try:
        return float(sample["work_units"]) > 0 and float(sample["seconds"]) > 0
    except (KeyError, TypeError, ValueError):
        return False


def _format_duration(seconds):
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return "{:02d}:{:02d}:{:02d}".format(hours, minutes, seconds)
    return "{:02d}:{:02d}".format(minutes, seconds)


def _format_settings(resolution, quality, arnold_resolution, camera_aa):
    if resolution is not None:
        settings = "{} x {} / {}".format(resolution, resolution, quality)
    else:
        settings = quality
    if arnold_resolution is not None and camera_aa is not None:
        settings += " | Arnold {} x {} / AA {}".format(
            arnold_resolution,
            arnold_resolution,
            camera_aa,
        )
    return settings


def _write_json(path, value):
    temporary_path = "{}.{}.tmp".format(path, os.getpid())
    with open(temporary_path, "w", encoding="utf-8") as output_file:
        json.dump(value, output_file)
    os.replace(temporary_path, path)


def _maya_python_executable():
    maya_location = os.environ.get("MAYA_LOCATION", "")
    candidates = []
    if maya_location:
        candidates.append(os.path.join(maya_location, "bin", "mayapy.exe"))
    candidates.append(os.path.join(os.path.dirname(sys.executable), "mayapy.exe"))

    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    raise RuntimeError(
        "Could not locate Maya's mayapy.exe to open the floating render monitor."
    )


def _remove_temporary_files(paths):
    for path in paths:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass


class RenderProgressMonitor(object):
    """Launch and update an independent countdown window outside Maya's UI thread."""

    def __init__(
        self,
        conversion_enabled=True,
        stages=None,
        continue_on_finish=False,
        title="Render Textures Progress",
    ):
        descriptor, self.state_path = tempfile.mkstemp(
            prefix="xgentools-render-", suffix=".json"
        )
        os.close(descriptor)
        self.ready_path = self.state_path + ".ready"
        self.log_path = self.state_path + ".log"
        self.cancel_path = self.state_path + ".cancel"
        self.process = None
        now = time.time()
        self.state = {
            "status": "running",
            "started_at": now,
            "continue_on_finish": bool(continue_on_finish),
            "title": str(title),
            "conversion": {
                "status": "pending" if conversion_enabled else "skipped",
                "started_at": None,
                "finished_at": None,
            },
            "stages": [
                dict(stage, status="pending", started_at=None, finished_at=None)
                for stage in (stages or [])
            ],
            "message": "Preparing render steps.",
            "parent_pid": os.getpid(),
        }

    def start(self):
        try:
            _write_json(self.state_path, self.state)
        except OSError:
            self.cleanup()
            raise
        try:
            executable = _maya_python_executable()
        except RuntimeError:
            self.cleanup()
            raise
        command = [
            executable,
            os.path.abspath(__file__),
            self.state_path,
            self.ready_path,
            self.log_path,
        ]
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            with open(self.log_path, "w", encoding="utf-8") as log_file:
                self.process = subprocess.Popen(
                    command,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    creationflags=creation_flags,
                )
        except OSError:
            self.cleanup()
            raise

        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            if os.path.isfile(self.ready_path):
                return
            return_code = self.process.poll()
            if return_code is not None:
                details = self._read_log()
                self.cleanup()
                raise RuntimeError(
                    "The floating render monitor exited during startup "
                    "(code {}). {}".format(return_code, details)
                )
            time.sleep(0.1)

        self.stop()
        details = self._read_log()
        self.cleanup()
        raise RuntimeError(
            "The floating render monitor did not open within 30 seconds. "
            "{}".format(details)
        )

    def set_phase(self, phase, label):
        self.state["message"] = label
        _write_json(self.state_path, self.state)

    def start_conversion(self):
        conversion = self.state["conversion"]
        conversion["status"] = "running"
        conversion["started_at"] = time.time()
        _write_json(self.state_path, self.state)

    def complete_conversion(self):
        conversion = self.state["conversion"]
        conversion["status"] = "complete"
        conversion["finished_at"] = time.time()
        _write_json(self.state_path, self.state)

    def start_texture(self, key, estimated_seconds, confidence):
        stage = self._stage(key)
        stage.update(
            {
                "status": "running",
                "started_at": time.time(),
                "estimated_seconds": int(estimated_seconds),
                "estimate_confidence": confidence,
            }
        )
        self.state["message"] = "Rendering {}.".format(stage["label"])
        _write_json(self.state_path, self.state)

    def complete_texture(self, key):
        stage = self._stage(key)
        stage["status"] = "complete"
        stage["finished_at"] = time.time()
        _write_json(self.state_path, self.state)

    def set_stage_estimates(self, estimates):
        """Store available estimates for selected stages before they start."""
        for stage in self.state["stages"]:
            estimate = estimates.get(stage["key"])
            if estimate is None:
                continue
            estimated_seconds, confidence = estimate
            stage["estimated_seconds"] = int(estimated_seconds)
            stage["estimate_confidence"] = confidence
        _write_json(self.state_path, self.state)

    def is_cancel_requested(self):
        return os.path.isfile(self.cancel_path)

    def _stage(self, key):
        for stage in self.state["stages"]:
            if stage["key"] == key:
                return stage
        raise KeyError("Unknown render-monitor stage: {}".format(key))

    def start_bake(self, estimated_seconds, confidence):
        self.start_texture("normal", estimated_seconds, confidence)

    def start_arnold_render(self, estimated_seconds, confidence, stage="color"):
        self.start_texture(stage, estimated_seconds, confidence)

    def finish(
        self,
        success,
        message,
        bake_seconds=None,
        render_seconds=None,
        canceled=False,
    ):
        now = time.time()
        if not success:
            conversion = self.state["conversion"]
            if conversion["status"] == "running":
                conversion["status"] = "canceled" if canceled else "failed"
                conversion["finished_at"] = now
            elif canceled and conversion["status"] == "pending":
                conversion["status"] = "canceled"
            for stage in self.state["stages"]:
                if stage["status"] == "running":
                    stage["status"] = "canceled" if canceled else "failed"
                    stage["finished_at"] = now
                elif stage["status"] == "pending":
                    stage["status"] = "canceled" if canceled else "skipped"
        else:
            for stage in self.state["stages"]:
                if stage["status"] == "pending":
                    stage["status"] = "skipped"
        self.state.update(
            {
                "status": (
                    "canceled"
                    if canceled
                    else "complete"
                    if success
                    else "failed"
                ),
                "message": message,
                "finished_at": now,
                "bake_seconds": bake_seconds,
                "render_seconds": render_seconds,
            }
        )
        _write_json(self.state_path, self.state)
        if self.process is None or self.process.poll() is not None:
            self.cleanup()

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

    def _read_log(self):
        try:
            with open(self.log_path, "r", encoding="utf-8") as log_file:
                return log_file.read()[-2000:].strip()
        except OSError:
            return ""

    def cleanup(self):
        _remove_temporary_files(
            (self.state_path, self.ready_path, self.log_path, self.cancel_path)
        )


def _load_qt():
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        from PySide2 import QtCore, QtWidgets
    return QtCore, QtWidgets


def _enum_value(container, name, group_name):
    value = getattr(container, name, None)
    if value is not None:
        return value
    return getattr(getattr(container, group_name), name)


def _parent_process_exists(process_id):
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    open_process = kernel32.OpenProcess
    open_process.argtypes = (
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    )
    open_process.restype = wintypes.HANDLE
    get_exit_code = kernel32.GetExitCodeProcess
    get_exit_code.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),
    )
    get_exit_code.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL

    handle = open_process(0x1000, False, int(process_id))
    if not handle:
        return False
    try:
        exit_code = wintypes.DWORD()
        if not get_exit_code(handle, ctypes.byref(exit_code)):
            return True
        return exit_code.value == 259
    finally:
        close_handle(handle)


def _monitor_main(state_path, ready_path):
    QtCore, QtWidgets = _load_qt()

    class DraggableTitleBar(QtWidgets.QFrame):
        def __init__(self, window):
            super(DraggableTitleBar, self).__init__(window)
            self._window = window
            self.drag_offset = None

        def mousePressEvent(self, event):
            left_button = _enum_value(QtCore.Qt, "LeftButton", "MouseButton")
            if event.button() == left_button:
                global_position = getattr(event, "globalPosition", None)
                cursor_position = (
                    global_position().toPoint()
                    if global_position is not None
                    else event.globalPos()
                )
                self.drag_offset = (
                    cursor_position - self._window.frameGeometry().topLeft()
                )
                event.accept()
                return
            super(DraggableTitleBar, self).mousePressEvent(event)

        def mouseMoveEvent(self, event):
            left_button = _enum_value(QtCore.Qt, "LeftButton", "MouseButton")
            if self.drag_offset is not None and event.buttons() & left_button:
                global_position = getattr(event, "globalPosition", None)
                cursor_position = (
                    global_position().toPoint()
                    if global_position is not None
                    else event.globalPos()
                )
                self._window.move(cursor_position - self.drag_offset)
                event.accept()
                return
            super(DraggableTitleBar, self).mouseMoveEvent(event)

        def mouseReleaseEvent(self, event):
            self.drag_offset = None
            super(DraggableTitleBar, self).mouseReleaseEvent(event)

    class ProgressWindow(QtWidgets.QDialog):
        def __init__(self):
            super(ProgressWindow, self).__init__()
            always_on_top = _enum_value(
                QtCore.Qt, "WindowStaysOnTopHint", "WindowType"
            )
            tool_window = _enum_value(QtCore.Qt, "Tool", "WindowType")
            frameless_hint = _enum_value(
                QtCore.Qt, "FramelessWindowHint", "WindowType"
            )
            flags = self.windowFlags() | always_on_top | tool_window | frameless_hint
            self.setWindowFlags(flags)
            self.setWindowTitle("Render Textures Progress")
            self.setMinimumWidth(700)
            self.setStyleSheet(
                "QDialog { background: #2b2b2b; color: #eeeeee; }"
                "QLabel { color: #eeeeee; }"
                "QProgressBar { border: 1px solid #777; text-align: center; "
                "min-height: 36px; font-size: 15px; }"
                "QProgressBar::chunk { background: #8c55a8; }"
            )

            outer_layout = QtWidgets.QVBoxLayout(self)
            outer_layout.setContentsMargins(0, 0, 0, 0)
            outer_layout.setSpacing(0)

            title_bar = DraggableTitleBar(self)
            title_bar.setFixedHeight(29)
            title_bar.setStyleSheet("QFrame { background-color: #eeeeee; }")
            title_layout = QtWidgets.QHBoxLayout(title_bar)
            title_layout.setContentsMargins(10, 0, 10, 0)
            title_label = QtWidgets.QLabel("Render Textures Progress")
            title_label.setStyleSheet("color: #666666; font-size: 13px;")
            transparent_mouse = _enum_value(
                QtCore.Qt, "WA_TransparentForMouseEvents", "WidgetAttribute"
            )
            title_label.setAttribute(transparent_mouse, True)
            title_layout.addWidget(title_label)
            outer_layout.addWidget(title_bar)

            body = QtWidgets.QWidget(self)
            outer_layout.addWidget(body)
            layout = QtWidgets.QVBoxLayout(body)
            layout.setContentsMargins(18, 14, 18, 16)
            layout.setSpacing(9)
            self.conversion_widgets = None
            self.stage_widgets = {}
            self.overall_time_label = QtWidgets.QLabel()
            self.overall_time_label.setWordWrap(True)
            self.overall_time_label.setAlignment(
                _enum_value(QtCore.Qt, "AlignCenter", "AlignmentFlag")
            )
            self.note_label = QtWidgets.QLabel(
                "Countdowns are approximate.", self
            )
            self.note_label.setStyleSheet("color: #aaaaaa;")

            try:
                with open(state_path, "r", encoding="utf-8") as state_file:
                    initial_state = json.load(state_file)
            except (OSError, ValueError):
                initial_state = {}

            self.continue_on_finish = bool(
                initial_state.get("continue_on_finish", False)
            )
            window_title = initial_state.get("title") or "Render Textures Progress"
            self.setWindowTitle(window_title)
            title_label.setText(window_title)
            self.continue_button = None

            conversion = initial_state.get("conversion", {})
            if conversion.get("status") != "skipped":
                self.conversion_widgets = self._add_section(
                    layout,
                    "CONVERT TO GEOMETRY",
                    "Converts fresh every time.",
                    separator=True,
                )
            stages = initial_state.get("stages", [])
            for index, stage in enumerate(stages):
                self.stage_widgets[stage["key"]] = self._add_section(
                    layout,
                    stage["label"],
                    stage.get("settings", ""),
                    separator=index < len(stages) - 1,
                )

            layout.addWidget(self._separator())
            all_renders_label = QtWidgets.QLabel("ALL RENDERS")
            all_renders_label.setAlignment(
                _enum_value(QtCore.Qt, "AlignCenter", "AlignmentFlag")
            )
            all_renders_label.setStyleSheet("font-size: 16px; color: #cccccc;")
            layout.addWidget(all_renders_label)
            layout.addWidget(self._separator())
            layout.addWidget(self.overall_time_label)
            self.note_label.setVisible(False)
            if self.continue_on_finish:
                button_row = QtWidgets.QHBoxLayout()
                button_row.addStretch(1)
                self.continue_button = QtWidgets.QPushButton("Continue", body)
                self.continue_button.setEnabled(False)
                self.continue_button.setMinimumWidth(120)
                self.continue_button.setMinimumHeight(30)
                self.continue_button.setStyleSheet(
                    "QPushButton { background-color: #555555; color: #999999; "
                    "border: 1px solid #444444; border-radius: 3px; "
                    "font-weight: bold; padding: 4px 14px; }"
                )
                self.continue_button.clicked.connect(self.close)
                button_row.addWidget(self.continue_button)
                button_row.addStretch(1)
                layout.addLayout(button_row)

            self.terminal = None
            self.parent_pid = None
            self.timer = QtCore.QTimer(self)
            self.timer.setInterval(1000)
            self.timer.timeout.connect(self.refresh)
            self.timer.start()
            self.refresh()

        def _add_section(self, layout, title, settings, separator):
            title_label = QtWidgets.QLabel(title)
            title_label.setWordWrap(True)
            title_label.setStyleSheet("font-weight: bold; font-size: 16px;")
            layout.addWidget(title_label)

            detail_label = QtWidgets.QLabel(settings)
            detail_label.setWordWrap(True)
            layout.addWidget(detail_label)

            progress_bar = QtWidgets.QProgressBar()
            progress_bar.setRange(0, 100)
            progress_bar.setValue(0)
            progress_bar.setFormat("Estimated 0%")
            progress_bar.setMinimumHeight(36)
            layout.addWidget(progress_bar)

            time_label = None
            if title != "CONVERT TO GEOMETRY":
                time_label = QtWidgets.QLabel()
                time_label.setWordWrap(True)
                layout.addWidget(time_label)

            if separator:
                layout.addWidget(self._separator())

            return {
                "progress": progress_bar,
                "time": time_label,
            }

        def _separator(self):
            line = QtWidgets.QFrame()
            line.setFrameShape(_enum_value(QtWidgets.QFrame, "HLine", "Shape"))
            line.setFrameShadow(_enum_value(QtWidgets.QFrame, "Sunken", "Shadow"))
            return line

        def _update_section(self, widgets, section, now, overall_status):
            progress_bar = widgets["progress"]
            time_label = widgets["time"]
            status = section.get("status", "pending")
            started_at = section.get("started_at")
            finished_at = section.get("finished_at")
            elapsed = (
                max(0, (finished_at or now) - started_at)
                if started_at
                else 0
            )

            if status == "complete":
                progress_bar.setValue(100)
                progress_bar.setFormat(
                    "Completed in {}".format(_format_duration(elapsed))
                )
            elif status == "failed":
                progress_bar.setValue(0)
                progress_bar.setFormat("Failed")
            elif status == "canceled":
                progress_bar.setValue(0)
                progress_bar.setFormat("Canceled")
            elif status == "skipped":
                progress_bar.setValue(0)
                progress_bar.setFormat("Skipped")
            elif status == "running":
                estimate = section.get("estimated_seconds")
                if estimate:
                    remaining = estimate - elapsed
                    progress_bar.setValue(
                        min(95, int(95 * elapsed / estimate))
                    )
                else:
                    remaining = None
                    progress_bar.setValue(0)
                if time_label is None:
                    progress_bar.setFormat("Estimated %p%" if estimate else "Estimated 0%")
                else:
                    progress_bar.setFormat(
                        "Elapsed Time: {}".format(_format_duration(elapsed))
                    )
            else:
                estimate = section.get("estimated_seconds")
                remaining = estimate
                progress_bar.setValue(0)
                progress_bar.setFormat("Estimated 0%")

            if time_label is None:
                return
            start_time = (
                datetime.fromtimestamp(started_at).strftime("%I:%M %p").lstrip("0")
                if started_at
                else "--"
            )
            if status == "complete":
                remaining_text = "Complete"
            elif status == "canceled" or overall_status == "canceled":
                remaining_text = "Canceled"
            elif status == "failed" or overall_status == "failed":
                remaining_text = "Failed"
            elif status == "skipped":
                remaining_text = "Skipped"
            elif remaining is None:
                remaining_text = "Waiting to start"
            elif remaining > 0:
                remaining_text = _format_duration(remaining)
            else:
                remaining_text = "Estimate exceeded by {}".format(
                    _format_duration(-remaining)
                )

            time_label.setText(
                "Start Time: {}\nApprox. Time Remaining: {}".format(
                    start_time,
                    remaining_text,
                )
            )

        def _update_overall_time(self, state, now):
            started_at = state.get("started_at", now)
            finished_at = state.get("finished_at")
            elapsed = max(0, (finished_at or now) - started_at)
            start_time = datetime.fromtimestamp(started_at).strftime(
                "%I:%M %p"
            ).lstrip("0")
            overall_status = state.get("status")
            if overall_status == "complete":
                estimate_text = "Complete"
            elif overall_status == "canceled":
                estimate_text = "Canceled"
            elif overall_status == "failed":
                estimate_text = "Failed"
            else:
                remaining_total = 0
                estimate_known = True
                conversion = state.get("conversion", {})
                if conversion.get("status") not in ("complete", "skipped"):
                    estimate_known = False
                for stage in state.get("stages", []):
                    stage_status = stage.get("status", "pending")
                    if stage_status in ("complete", "skipped"):
                        continue
                    if stage_status in ("failed", "canceled"):
                        estimate_known = False
                        continue
                    estimate = stage.get("estimated_seconds")
                    if estimate is None:
                        estimate_known = False
                        continue
                    if stage_status == "running" and stage.get("started_at"):
                        remaining_total += max(
                            0,
                            int(estimate - (now - stage["started_at"])),
                        )
                    else:
                        remaining_total += max(0, int(estimate))
                estimate_text = (
                    _format_duration(remaining_total)
                    if estimate_known
                    else "Calculating..."
                )
            self.overall_time_label.setText(
                "Start Time: {}\nElapsed Time: {}\n"
                "Estimated Completion Time: {}".format(
                    start_time,
                    _format_duration(elapsed),
                    estimate_text,
                )
            )

        def _request_cancel(self):
            if self.terminal is not None:
                return
            try:
                with open(state_path + ".cancel", "w", encoding="utf-8") as cancel_file:
                    cancel_file.write("cancel")
            except OSError:
                self.note_label.setText("Could not send the cancel request.")
                return
            self.note_label.setText(
                "Cancel requested. Maya will stop after its active operation."
            )

        def keyPressEvent(self, event):
            escape_key = _enum_value(QtCore.Qt, "Key_Escape", "Key")
            if event.key() == escape_key:
                self._request_cancel()
                event.accept()
                return
            super(ProgressWindow, self).keyPressEvent(event)

        def refresh(self):
            try:
                with open(state_path, "r", encoding="utf-8") as state_file:
                    state = json.load(state_file)
            except (OSError, ValueError):
                return

            now = time.time()
            status = state.get("status")
            self.parent_pid = state.get("parent_pid")
            self._update_overall_time(state, now)
            if self.conversion_widgets is not None:
                self._update_section(
                    self.conversion_widgets,
                    state.get("conversion", {}),
                    now,
                    status,
                )
            for stage in state.get("stages", []):
                widgets = self.stage_widgets.get(stage.get("key"))
                if widgets:
                    self._update_section(widgets, stage, now, status)

            if not os.path.isfile(state_path + ".cancel"):
                self.note_label.setText("Countdowns are approximate.")

            # Close by itself: Maya shows the renders, or why they stopped.
            maya_closed = self.parent_pid and not _parent_process_exists(
                self.parent_pid
            )
            if status in ("complete", "failed", "canceled") or maya_closed:
                self.terminal = status
                if (
                    self.continue_on_finish
                    and status == "complete"
                    and not maya_closed
                ):
                    if self.continue_button is not None:
                        self.continue_button.setEnabled(True)
                        self.continue_button.setStyleSheet(
                            "QPushButton { background-color: #4caf50; color: #ffffff; "
                            "border: 1px solid #388e3c; border-radius: 3px; "
                            "font-weight: bold; padding: 4px 14px; }"
                            "QPushButton:hover { background-color: #5ec262; }"
                            "QPushButton:pressed { background-color: #388e3c; }"
                        )
                else:
                    self.close()

        def closeEvent(self, event):
            if self.terminal is None:
                event.ignore()
            else:
                self.timer.stop()
                event.accept()
                # Qt does not quit on its own when a Tool window closes.
                QtWidgets.QApplication.quit()

    application = QtWidgets.QApplication.instance()
    if application is None:
        application = QtWidgets.QApplication([])
    application.setQuitOnLastWindowClosed(True)
    window = ProgressWindow()
    window.show()
    application.processEvents()
    with open(ready_path, "w", encoding="utf-8") as ready_file:
        ready_file.write("ready")
    execute = getattr(application, "exec", None)
    if execute is None:
        execute = application.exec_
    return execute()


def main(arguments):
    if len(arguments) != 3:
        raise RuntimeError("Expected render monitor state, ready, and log paths.")
    result = _monitor_main(arguments[0], arguments[1])
    # This process's output goes to the log, so let go of it before deleting it.
    null_output = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null_output, 1)
    os.dup2(null_output, 2)
    _remove_temporary_files(arguments + [arguments[0] + ".cancel"])
    return result


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
