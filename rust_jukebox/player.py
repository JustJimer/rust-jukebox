"""Preview through the MIDI synth built into Windows."""
import ctypes
import os
import tempfile
from pathlib import Path


class Player:
    def __init__(self):
        self.file = Path(tempfile.gettempdir()) / f"rust_jukebox_{os.getpid()}.mid"
        self.state, self.song = "stopped", None

    @staticmethod
    def _send(command):
        answer = ctypes.create_unicode_buffer(64)
        error = ctypes.windll.winmm.mciSendStringW(command, answer, 64, None)
        return None if error else answer.value

    def play(self, data, song):
        self.stop()
        self.file.write_bytes(data)
        if self._send(f'open "{self.file}" type sequencer alias jukebox') is None or self._send("play jukebox") is None:
            self.stop()
            return False
        self.state, self.song = "playing", song
        return True

    def toggle(self):
        if self.state == "playing" and self._send("pause jukebox") is not None:
            self.state = "paused"
        elif self.state == "paused" and self._send("play jukebox") is not None:
            self.state = "playing"

    def check_finished(self):
        if self.state == "playing" and self._send("status jukebox mode") == "stopped":
            self.stop()
            return True
        return False

    def stop(self):
        self._send("close jukebox")
        self.state, self.song = "stopped", None

    def close(self):
        self.stop()
        try:
            self.file.unlink(missing_ok=True)
        except OSError:
            pass  # still held by Windows; the temp folder gets cleaned up anyway
