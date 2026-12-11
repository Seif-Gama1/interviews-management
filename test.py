import sys, wave
from PyQt6.QtCore import QUrl
from PyQt6.QtMultimedia import QSoundEffect
from PyQt6.QtWidgets import QApplication, QPushButton
from piper_tts import PiperVoice
from piper_tts.config import SynthesisConfig

app = QApplication(sys.argv)
voice = PiperVoice.load("ar_JO-clartts-medium.onnx")  # load once
speech_config = SynthesisConfig(length_scale=1 / 1.25)
player = QSoundEffect()

def announce(text):
    with wave.open("call.wav", "wb") as f:
        voice.synthesize_wav(text, f, syn_config=speech_config)
    player.setSource(QUrl.fromLocalFile("call.wav"))
    player.play()

btn = QPushButton("استدعاء")
btn.clicked.connect(lambda: announce("العميد ماجد وائل، تفضل إلى المكتب"))
btn.show()
sys.exit(app.exec())