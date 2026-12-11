"""Local speech playback with a replaceable synthesis backend."""
from collections import deque
from collections.abc import Iterable
import logging
from pathlib import Path
import tempfile
from typing import Protocol
import uuid
import wave

from PyQt6.QtCore import QObject, QThread, QTimer, Qt, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtMultimedia import QSoundEffect

log = logging.getLogger("unit_dashboard")

VOICE_MODEL = "ar_JO-clartts-medium.onnx"
SPEECH_RATE = 1.20
PLAYBACK_TIMEOUT_MS = 30_000
SPEECH_AFTER_CHIME_MS = 700


class SpeechBackend(Protocol):
    def synthesize(self, text: str, output: Path) -> None: ...


class PiperBackend:
    """Generate speech with the locally installed Piper voice model."""

    def __init__(self, model_path: Path):
        self.model_path = model_path
        self._voice = None
        self._synthesis_config = None

    def synthesize(self, text: str, output: Path) -> None:
        if self._voice is None:
            if not self.model_path.is_file():
                raise FileNotFoundError(f"Piper voice model not found: {self.model_path}")
            from piper_tts import PiperVoice
            from piper_tts.config import SynthesisConfig
            self._synthesis_config = SynthesisConfig(length_scale=1 / SPEECH_RATE)
            self._voice = PiperVoice.load(str(self.model_path))

        with wave.open(str(output), "wb") as wav_file:
            self._voice.synthesize_wav(text, wav_file, syn_config=self._synthesis_config)


class _SynthesisWorker(QObject):
    synthesized = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, backend: SpeechBackend):
        super().__init__()
        self.backend = backend

    @pyqtSlot(str, str)
    def synthesize(self, text: str, output_path: str) -> None:
        try:
            self.backend.synthesize(text, Path(output_path))
        except Exception:
            log.exception("Speech synthesis failed")
            self.failed.emit(output_path)
            return
        self.synthesized.emit(output_path)


class SpeechService(QObject):
    """Serialize speech requests and keep synthesis off the GUI thread."""

    _synthesis_requested = pyqtSignal(str, str)

    def __init__(self, root: Path, parent=None, backend: SpeechBackend | None = None):
        super().__init__(parent)
        self._backend = backend or PiperBackend(Path(root) / VOICE_MODEL)
        self._queue: deque[str] = deque()
        self._busy = False
        self._closed = False
        self._playback_started = False
        self._current_file: Path | None = None
        self._temp_dir = tempfile.TemporaryDirectory(prefix="unit-dashboard-speech-")

        self._player = QSoundEffect(self)
        self._player.setLoopCount(1)
        self._player.setVolume(1.0)
        self._player.playingChanged.connect(self._on_playing_changed)
        self._player.statusChanged.connect(self._on_status_changed)
        self._watchdog = QTimer(self, singleShot=True, interval=PLAYBACK_TIMEOUT_MS)
        self._watchdog.timeout.connect(self._on_playback_timeout)

        self._thread = QThread(self)
        self._worker = _SynthesisWorker(self._backend)
        self._worker.moveToThread(self._thread)
        self._synthesis_requested.connect(
            self._worker.synthesize, Qt.ConnectionType.QueuedConnection)
        self._worker.synthesized.connect(self._play)
        self._worker.failed.connect(self._on_synthesis_failed)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.start()

    def announce(self, texts: Iterable[str]) -> None:
        if self._closed:
            return
        self._queue.extend(text.strip() for text in texts if text and text.strip())
        self._start_next()

    def stop(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._queue.clear()
        self._watchdog.stop()
        self._player.stop()
        self._player.setSource(QUrl())
        self._thread.quit()
        self._thread.wait()
        self._temp_dir.cleanup()

    def _start_next(self) -> None:
        if self._closed or self._busy or not self._queue:
            return
        self._busy = True
        self._current_file = Path(self._temp_dir.name) / f"{uuid.uuid4().hex}.wav"
        self._synthesis_requested.emit(self._queue.popleft(), str(self._current_file))

    @pyqtSlot(str)
    def _play(self, output_path: str) -> None:
        if self._closed:
            return
        self._playback_started = False
        self._player.setSource(QUrl.fromLocalFile(output_path))
        self._player.play()
        self._watchdog.start()

    @pyqtSlot(str)
    def _on_synthesis_failed(self, output_path: str) -> None:
        log.error("Could not announce interview name; speech synthesis failed")
        self._finish(output_path)

    @pyqtSlot()
    def _on_playing_changed(self) -> None:
        if self._player.isPlaying():
            self._playback_started = True
        elif self._playback_started:
            self._finish()

    @pyqtSlot()
    def _on_status_changed(self) -> None:
        if self._player.status() == QSoundEffect.Status.Error:
            log.error("Could not play synthesized interview announcement")
            self._finish()

    @pyqtSlot()
    def _on_playback_timeout(self) -> None:
        log.error("Timed out playing synthesized interview announcement")
        self._finish()

    def _finish(self, output_path: str | None = None) -> None:
        if not self._busy:
            return
        self._watchdog.stop()
        self._playback_started = False
        self._busy = False
        self._player.stop()
        self._player.setSource(QUrl())
        path = Path(output_path) if output_path else self._current_file
        self._current_file = None
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                log.exception("Could not remove temporary speech audio")
        QTimer.singleShot(0, self._start_next)
