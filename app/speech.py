"""Local speech playback with a replaceable synthesis backend."""
from collections import deque
from collections.abc import Iterable
import hashlib
import logging
from pathlib import Path
import sys
import tempfile
import unicodedata
import uuid
import wave
from typing import Protocol

from PyQt6.QtCore import QObject, QThread, QTimer, Qt, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer, QSoundEffect

log = logging.getLogger("unit_dashboard")

# VOICE_MODEL = "ar_JO-kareem-medium.onnx"
VOICE_MODEL = "ar_JO-clartts-medium.onnx"
SPEECH_RATE = 1.15
PLAYBACK_TIMEOUT_MS = 30_000
VOICE_CLIPS_DIR = "assets/voice"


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


def clip_for(text: str, root: Path) -> Path:
    """Return the local MP3 clip path for a sentence."""
    key = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    return root / VOICE_CLIPS_DIR / f"{key}.mp3"


def _voice_name_key(name: str) -> str:
    return " ".join(unicodedata.normalize("NFC", name).split()).casefold()


def _voice_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    try:
        return [path for path in folder.iterdir()
                if path.is_file() and path.suffix.casefold() in {".wav", ".mp3"}]
    except OSError:
        log.exception("Could not read officer voice recordings from %s", folder)
        return []


def _exact_voice_recording(category: str, name: str, root: Path) -> Path | None:
    folder = Path(root) / "assets" / "audio files" / category
    key = _voice_name_key(name)
    matches = [path for path in _voice_files(folder) if _voice_name_key(path.stem) == key]
    if matches:
        return next((path for path in matches if path.suffix.casefold() == ".wav"), matches[0])
    return None


def _named_officer_voice(name: str, root: Path) -> Path | None:
    folder = Path(root) / "assets" / "audio files" / "names"
    files = _voice_files(folder)
    key = _voice_name_key(name)
    exact = [path for path in files if _voice_name_key(path.stem) == key]
    if exact:
        return next((path for path in exact if path.suffix.casefold() == ".wav"), exact[0])

    prefixes = [path for path in files if _voice_name_key(path.stem).startswith(f"{key} ")]
    matching_names = {_voice_name_key(path.stem) for path in prefixes}
    if len(matching_names) == 1:
        return next((path for path in prefixes if path.suffix.casefold() == ".wav"), prefixes[0])
    if len(matching_names) > 1:
        log.warning("Officer name %r matches multiple voice recordings; skipping name lookup", name)
    return None


def officer_announcement_paths(
        officers: Iterable[tuple[int, str, str]], root: Path) -> list[Path]:
    """Build recorded announcement sequences, grouped by rank and available name clips."""
    groups: dict[str, tuple[str, list[Path]]] = {}
    for officer_id, name, rank in officers:
        name_path = officer_voice_for(officer_id, root, name)
        if name_path is None:
            continue
        rank_key = _voice_name_key(rank)
        if rank_key not in groups:
            groups[rank_key] = (rank, [])
        groups[rank_key][1].append(name_path)

    endings = {
        1: "يستأذن بالدخول",
        2: "يستأذنان بالدخول",
    }
    sequence: list[Path] = []
    for rank, names in groups.values():
        rank_path = _exact_voice_recording("ranks", rank, root)
        if rank_path:
            sequence.append(rank_path)
        elif rank:
            log.warning("No recorded rank clip found for %r", rank)

        conjunction = _exact_voice_recording("other", "و", root) if len(names) > 1 else None
        if len(names) > 1 and conjunction is None:
            log.warning("No recorded conjunction clip found for multiple interview names")
        for index, name_path in enumerate(names):
            if index and conjunction:
                sequence.append(conjunction)
            sequence.append(name_path)

        ending = endings.get(len(names), "يستأذنون بالدخول")
        ending_path = _exact_voice_recording("other", ending, root)
        if ending_path:
            sequence.append(ending_path)
        else:
            log.warning("No recorded announcement ending found for %d interview names", len(names))
    return sequence


def officer_voice_for(officer_id: int, root: Path, officer_name: str = "") -> Path | None:
    """Find an optional name-based recording, then fall back to the officer-ID convention."""
    if officer_name:
        path = _named_officer_voice(officer_name, root)
        if path:
            return path
    folder = Path(root) / VOICE_CLIPS_DIR / "officers"
    for suffix in (".wav", ".mp3"):
        path = folder / f"{officer_id}{suffix}"
        if path.is_file():
            return path
    return None


class OfficerVoicePlayer(QObject):
    """Play optional officer recordings without synthesizing when a clip is missing."""

    def __init__(self, root: Path, parent=None):
        super().__init__(parent)
        self._root = Path(root)
        self._queue: deque[Path] = deque()
        self._current: Path | None = None
        self._stopped = False
        self._audio = QAudioOutput(self)
        self._audio.setVolume(1.0)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._audio)
        self._player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._player.errorOccurred.connect(self._on_error)

    def play_interview_announcements(self, officers: Iterable[tuple[int, str, str]]) -> None:
        if self._stopped:
            return
        for path in officer_announcement_paths(officers, self._root):
            if path:
                self._queue.append(path)
        self._play_next()

    def stop(self) -> None:
        self._stopped = True
        self._queue.clear()
        self._current = None
        self._player.stop()
        self._player.setSource(QUrl())

    def _play_next(self) -> None:
        if self._stopped or self._current is not None:
            return
        while self._queue:
            path = self._queue.popleft()
            if not path.is_file():
                continue
            self._current = path
            self._player.setSource(QUrl.fromLocalFile(str(path)))
            self._player.play()
            return

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._finish_current()
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            log.warning("Could not play officer voice recording: %s", self._current)
            self._finish_current()

    def _on_error(self, error, _error_string: str) -> None:
        if error == QMediaPlayer.Error.NoError or self._current is None:
            return
        log.warning("Could not play officer voice recording %s: %s", self._current, _error_string)
        self._finish_current()

    def _finish_current(self) -> None:
        if self._current is None:
            return
        self._current = None
        QTimer.singleShot(0, self._play_next)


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
        self._root = root
        self._backend = backend or PiperBackend(Path(root) / VOICE_MODEL)
        self._queue: deque[str] = deque()
        self._busy = False
        self._closed = False
        self._playback_started = False
        self._current_file: Path | None = None
        self._current_is_clip = False
        self._temp_dir = tempfile.TemporaryDirectory(prefix="unit-dashboard-speech-")

        self._player = None
        self._clip_audio = QAudioOutput(self)
        self._clip_player = QMediaPlayer(self)
        self._clip_player.setAudioOutput(self._clip_audio)
        self._clip_audio.setVolume(1.0)
        self._clip_player.mediaStatusChanged.connect(self._on_clip_status_changed)
        self._playback_timer = QTimer(self, singleShot=True)
        self._playback_timer.timeout.connect(self._finish)
        if sys.platform != "win32":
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
        self._playback_timer.stop()
        self._watchdog.stop()
        self._stop_playback()
        self._thread.quit()
        self._thread.wait()
        self._temp_dir.cleanup()

    def _start_next(self) -> None:
        if self._closed or self._busy or not self._queue:
            return
        self._busy = True
        text = self._queue.popleft()
        clip = clip_for(text, self._root)
        if clip.is_file():
            self._current_file = clip
            self._current_is_clip = True
            self._play_clip(str(clip))
            return
        self._current_file = Path(self._temp_dir.name) / f"{uuid.uuid4().hex}.wav"
        self._current_is_clip = False
        self._synthesis_requested.emit(text, str(self._current_file))

    def _play_clip(self, clip_path: str) -> None:
        self._clip_player.stop()
        self._clip_player.setSource(QUrl.fromLocalFile(clip_path))
        self._clip_player.play()
        self._watchdog.start()

    @pyqtSlot(QMediaPlayer.MediaStatus)
    def _on_clip_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._finish()
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            log.error("Could not play recorded speech clip")
            self._finish()

    @pyqtSlot(str)
    def _play(self, output_path: str) -> None:
        if self._closed:
            return
        self._playback_started = False
        if sys.platform == "win32":
            try:
                with wave.open(output_path, "rb") as wav_file:
                    duration_ms = round(wav_file.getnframes() * 1000 / wav_file.getframerate())
                import winsound
                winsound.PlaySound(output_path, winsound.SND_FILENAME | winsound.SND_ASYNC
                                   | winsound.SND_NODEFAULT)
            except Exception:
                log.exception("Could not play synthesized interview announcement")
                self._finish(output_path)
                return
            self._playback_started = True
            self._playback_timer.start(duration_ms + 100)
        else:
            self._player.setSource(QUrl.fromLocalFile(output_path))
            self._player.play()
        self._watchdog.start()

    @pyqtSlot(str)
    def _on_synthesis_failed(self, output_path: str) -> None:
        log.error("Could not announce interview name; speech synthesis failed")
        self._finish(output_path)

    @pyqtSlot()
    def _on_playing_changed(self) -> None:
        if self._player and self._player.isPlaying():
            self._playback_started = True
        elif self._playback_started:
            self._finish()

    @pyqtSlot()
    def _on_status_changed(self) -> None:
        if self._player and self._player.status() == QSoundEffect.Status.Error:
            log.error("Could not play synthesized interview announcement")
            self._finish()

    @pyqtSlot()
    def _on_playback_timeout(self) -> None:
        log.error("Timed out playing synthesized interview announcement")
        self._finish()

    def _finish(self, output_path: str | None = None) -> None:
        if not self._busy:
            return
        self._playback_timer.stop()
        self._watchdog.stop()
        self._playback_started = False
        self._busy = False
        self._stop_playback()
        path = Path(output_path) if output_path else self._current_file
        is_clip = self._current_is_clip
        self._current_is_clip = False
        self._current_file = None
        if path is not None and not is_clip:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                log.exception("Could not remove temporary speech audio")
        QTimer.singleShot(0, self._start_next)

    def _stop_playback(self) -> None:
        self._clip_player.stop()
        self._clip_player.setSource(QUrl())
        if self._player is not None:
            self._player.stop()
            self._player.setSource(QUrl())
        elif sys.platform == "win32":
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                log.exception("Could not stop interview announcement playback")
