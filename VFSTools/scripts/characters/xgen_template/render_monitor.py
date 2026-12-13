"""A separate Qt window for approximate render timing while Maya is busy baking."""

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time


_INITIAL_SECONDS_PER_WORK_UNIT = 5.0
_MAX_ESTIMATE_SAMPLES = 12


def normal_map_work_units(resolution, supersampling, source_face_count):
    """Estimate relative bake cost from pixels, supersampling, and source geometry."""
    if resolution <= 0 or supersampling < 0 or source_face_count < 0:
        raise ValueError("Normal-map estimate inputs must be non-negative.")

    pixel_scale = (float(resolution) / 512.0) ** 2
    sample_scale = 4.0 ** supersampling
    geometry_scale = max(float(source_face_count), 100000.0) / 100000.0
    return pixel_scale * sample_scale * geometry_scale


def estimate_duration_seconds(work_units, samples):
    if work_units <= 0:
        raise ValueError("Normal-map work units must be greater than zero.")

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
        confidence = "Based on {} previous bake(s)".format(len(rates))
    else:
        seconds = _INITIAL_SECONDS_PER_WORK_UNIT * work_units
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

    def __init__(self, resolution, quality):
        descriptor, self.state_path = tempfile.mkstemp(
            prefix="xgentools-render-", suffix=".json"
        )
        os.close(descriptor)
        self.ready_path = self.state_path + ".ready"
        self.log_path = self.state_path + ".log"
        self.process = None
        now = time.time()
        self.state = {
            "status": "running",
            "phase": "convert",
            "phase_label": "Step 1/2: Converting XGen descriptions",
            "started_at": now,
            "phase_started_at": now,
            "bake_started_at": None,
            "estimated_seconds": None,
            "estimate_confidence": "",
            "settings": "{} x {} / {}".format(
                resolution, resolution, quality
            ),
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
        self.state.update(
            {
                "status": "running",
                "phase": phase,
                "phase_label": label,
                "phase_started_at": time.time(),
            }
        )
        _write_json(self.state_path, self.state)

    def start_bake(self, estimated_seconds, confidence):
        now = time.time()
        self.state.update(
            {
                "status": "running",
                "phase": "bake",
                "phase_label": "Step 2/2: Baking normal map",
                "phase_started_at": now,
                "bake_started_at": now,
                "estimated_seconds": int(estimated_seconds),
                "estimate_confidence": confidence,
            }
        )
        _write_json(self.state_path, self.state)

    def finish(self, success, message, bake_seconds=None):
        self.state.update(
            {
                "status": "complete" if success else "failed",
                "phase_label": message,
                "finished_at": time.time(),
                "bake_seconds": bake_seconds,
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
            (self.state_path, self.ready_path, self.log_path)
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

    class ProgressWindow(QtWidgets.QDialog):
        def __init__(self):
            super(ProgressWindow, self).__init__()
            always_on_top = _enum_value(
                QtCore.Qt, "WindowStaysOnTopHint", "WindowType"
            )
            tool_window = _enum_value(QtCore.Qt, "Tool", "WindowType")
            self.setWindowFlags(self.windowFlags() | always_on_top | tool_window)
            self.setWindowTitle("Render Textures Progress")
            self.setMinimumWidth(390)
            self.setStyleSheet(
                "QDialog { background: #2b2b2b; color: #eeeeee; }"
                "QLabel { color: #eeeeee; }"
                "QProgressBar { border: 1px solid #555; text-align: center; }"
                "QProgressBar::chunk { background: #8c55a8; }"
            )

            layout = QtWidgets.QVBoxLayout(self)
            self.phase_label = QtWidgets.QLabel()
            self.phase_label.setWordWrap(True)
            self.phase_label.setStyleSheet("font-weight: bold; font-size: 14px;")
            layout.addWidget(self.phase_label)

            self.settings_label = QtWidgets.QLabel()
            layout.addWidget(self.settings_label)

            self.progress_bar = QtWidgets.QProgressBar()
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat("Preparing")
            layout.addWidget(self.progress_bar)

            self.elapsed_label = QtWidgets.QLabel()
            layout.addWidget(self.elapsed_label)

            self.estimate_label = QtWidgets.QLabel()
            layout.addWidget(self.estimate_label)

            self.note_label = QtWidgets.QLabel(
                "Countdown is an estimate, not measured bake progress."
            )
            self.note_label.setStyleSheet("color: #aaaaaa;")
            layout.addWidget(self.note_label)

            self.terminal = False
            self.parent_pid = None
            self.timer = QtCore.QTimer(self)
            self.timer.setInterval(1000)
            self.timer.timeout.connect(self.refresh)
            self.timer.start()
            self.refresh()

        def refresh(self):
            try:
                with open(state_path, "r", encoding="utf-8") as state_file:
                    state = json.load(state_file)
            except (OSError, ValueError):
                return

            now = time.time()
            status = state.get("status")
            self.parent_pid = state.get("parent_pid")
            self.phase_label.setText(state.get("phase_label", "Preparing..."))
            self.settings_label.setText(state.get("settings", ""))
            started_at = state.get("started_at", now)
            elapsed_at = (
                state.get("finished_at", now)
                if status in ("complete", "failed")
                else now
            )
            self.elapsed_label.setText(
                "Elapsed: {}".format(_format_duration(elapsed_at - started_at))
            )

            if status in ("complete", "failed"):
                if not self.terminal:
                    self.terminal = True
                    success = status == "complete"
                    self.progress_bar.setValue(100 if success else 0)
                    self.progress_bar.setFormat(
                        "Complete" if success else "Failed"
                    )
                    if success:
                        bake_seconds = state.get("bake_seconds")
                        if bake_seconds is not None:
                            self.estimate_label.setText(
                                "Actual bake time: {}".format(
                                    _format_duration(bake_seconds)
                                )
                            )
                        self.note_label.setText(
                            "Render complete. Close this window when done."
                        )
                    else:
                        self.note_label.setText(
                            "Render failed. Close this window when done."
                        )
                if self.parent_pid and not _parent_process_exists(
                    self.parent_pid
                ):
                    self.close()
                return

            phase = state.get("phase")
            bake_started_at = state.get("bake_started_at")
            estimate = state.get("estimated_seconds")
            if phase == "bake" and bake_started_at and estimate:
                self.progress_bar.setFormat("Estimated %p%")
                bake_elapsed = max(0, now - bake_started_at)
                remaining = estimate - bake_elapsed
                if remaining > 0:
                    self.estimate_label.setText(
                        "Approx. remaining: {} (initial estimate: {})".format(
                            _format_duration(remaining),
                            _format_duration(estimate),
                        )
                    )
                else:
                    self.estimate_label.setText(
                        "Estimate exceeded by {}; bake is still running.".format(
                            _format_duration(-remaining)
                        )
                    )
                self.progress_bar.setValue(
                    min(95, int(95 * bake_elapsed / estimate))
                )
                confidence = state.get("estimate_confidence")
                if confidence:
                    self.note_label.setText(
                        "{}. Countdown is approximate.".format(confidence)
                    )
            else:
                self.estimate_label.setText(
                    "Bake countdown starts after geometry conversion."
                )
                self.progress_bar.setValue(0)
                self.progress_bar.setFormat("Preparing")

            if self.parent_pid and not _parent_process_exists(self.parent_pid):
                self.close()

        def closeEvent(self, event):
            self.timer.stop()
            event.accept()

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
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            try:
                stream.flush()
                stream.close()
            except (OSError, ValueError):
                pass
    _remove_temporary_files(arguments)
    return result


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
