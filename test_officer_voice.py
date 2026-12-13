import tempfile
import unittest
from pathlib import Path

from app.notifications import pending_items
from app.speech import officer_announcement_paths, officer_voice_for
from app.store import PENDING_INTERVIEW


class OfficerVoiceLookupTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.names = self.root / "assets" / "audio files" / "names"
        self.names.mkdir(parents=True)

    def _clip(self, category, name):
        folder = self.root / "assets" / "audio files" / category
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{name}.wav"
        path.touch()
        return path

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_unique_name_prefix_prefers_name_recording_over_id_fallback(self):
        recording = self.names / "أحمد توفيق أحمد جاد.wav"
        recording.touch()
        id_fallback = self.root / "assets" / "voice" / "officers" / "1.mp3"
        id_fallback.parent.mkdir(parents=True)
        id_fallback.touch()

        self.assertEqual(
            officer_voice_for(1, self.root, "أحمد توفيق أحمد"),
            recording,
        )

    def test_ambiguous_prefix_uses_id_fallback(self):
        (self.names / "أحمد توفيق أحمد جاد.wav").touch()
        (self.names / "أحمد توفيق أحمد سعيد.wav").touch()
        id_fallback = self.root / "assets" / "voice" / "officers" / "1.mp3"
        id_fallback.parent.mkdir(parents=True)
        id_fallback.touch()

        self.assertEqual(officer_voice_for(1, self.root, "أحمد توفيق أحمد"), id_fallback)

    def test_missing_name_and_id_recordings_are_optional(self):
        self.assertIsNone(officer_voice_for(42, self.root, "غير موجود"))

    def test_one_interview_uses_rank_name_and_singular_ending(self):
        rank = self._clip("ranks", "نقيب")
        name = self._clip("names", "أحمد")
        ending = self._clip("other", "يستأذن بالدخول")

        self.assertEqual(
            officer_announcement_paths([(1, "أحمد", "نقيب")], self.root),
            [rank, name, ending],
        )

    def test_two_interviews_join_names_and_use_dual_ending(self):
        rank = self._clip("ranks", "نقيب")
        first = self._clip("names", "أحمد")
        second = self._clip("names", "علي")
        conjunction = self._clip("other", "و")
        ending = self._clip("other", "يستأذنان بالدخول")

        self.assertEqual(
            officer_announcement_paths(
                [(1, "أحمد", "نقيب"), (2, "علي", "نقيب")], self.root),
            [rank, first, conjunction, second, ending],
        )

    def test_more_than_two_interviews_use_plural_ending(self):
        rank = self._clip("ranks", "نقيب")
        first = self._clip("names", "أحمد")
        second = self._clip("names", "علي")
        third = self._clip("names", "حسن")
        conjunction = self._clip("other", "و")
        ending = self._clip("other", "يستأذنون بالدخول")

        self.assertEqual(
            officer_announcement_paths(
                [(1, "أحمد", "نقيب"), (2, "علي", "نقيب"), (3, "حسن", "نقيب")],
                self.root,
            ),
            [rank, first, conjunction, second, conjunction, third, ending],
        )

    def test_pending_interview_includes_rank_for_voice_announcement(self):
        name, rank = "أحمد", "نقيب"

        class Store:
            interviews = [{
                "name": name,
                "rank": rank,
                "reason": "—",
                "status": PENDING_INTERVIEW,
                "date_iso": "today",
            }]
            officers = [{"id": 1, "name": name, "rank": rank}]
            orders = []
            pending = {}

        item = pending_items(Store(), "commander")[0]
        self.assertEqual(
            (item["officer_id"], item["officer_name"], item["officer_rank"]),
            (1, name, rank),
        )


if __name__ == "__main__":
    unittest.main()
