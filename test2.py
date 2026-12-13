import hashlib
import sys
from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import QApplication, QPushButton

BASE = Path(__file__).resolve().parent
CLIPS = BASE / "assets" / "voice"

TEXT = "سيادة القائد، تم استدعاء النقيب أحمد إلى مكتب سيادتكم لإجراء المقابلة"


def clip_for(text: str) -> Path:
    key = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    return CLIPS / f"{key}.mp3"


class Announcer:
    def __init__(self):
        self._audio = QAudioOutput()
        self._player = QMediaPlayer()
        self._player.setAudioOutput(self._audio)
        self._audio.setVolume(1.0)

    def say(self, text: str) -> bool:
        clip = clip_for(text)
        if not clip.is_file():
            return False
        self._player.stop()
        self._player.setSource(QUrl.fromLocalFile(str(clip)))
        self._player.play()
        return True


app = QApplication(sys.argv)
announcer = Announcer()

def on_click():
    if not announcer.say(TEXT):
        print("No recorded clip for this sentence, use the Piper fallback here")

button = QPushButton("استدعاء")
button.clicked.connect(on_click)
button.show()
sys.exit(app.exec())