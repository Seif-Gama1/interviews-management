import tempfile
import unittest
import wave
from pathlib import Path

from app.notifications import NotificationSound


class NotificationSoundDelayTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_wave(self, name, duration_ms):
        path = self.root / name
        with wave.open(str(path), "wb") as sound_file:
            sound_file.setnchannels(1)
            sound_file.setsampwidth(2)
            sound_file.setframerate(1000)
            sound_file.writeframes(b"\0\0" * duration_ms)
        return path

    def test_voice_starts_when_sound_finishes(self):
        sound = NotificationSound.__new__(NotificationSound)
        sound.path = self._write_wave("notification.wav", 1250)
        sound.interview_accepted_path = self._write_wave("accepted.wav", 750)

        self.assertEqual(sound.delay_before_voice_ms(), 1250)
        self.assertEqual(sound.delay_before_voice_ms(interview_accepted=True), 750)

    def test_missing_sound_does_not_add_delay(self):
        sound = NotificationSound.__new__(NotificationSound)
        sound.path = None
        sound.interview_accepted_path = None

        self.assertEqual(sound.delay_before_voice_ms(), 0)


if __name__ == "__main__":
    unittest.main()
