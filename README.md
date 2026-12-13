# منظومة الاستدعاء والمقابلات (PyQt6)

    pip install -r requirements.txt
    python main.py

## First run
The app creates `data/unit_data.xlsx` (with sample officers / vehicles / services) and shows the login window in
**"create administrator"** mode. That first account is the admin. After that, admins get a dedicated
**إدارة المستخدمين** tab in the main menu (also linked at the bottom of the sidebar) to create users, reset any
user's password, and enable/disable accounts or change roles. Passwords are stored only as salted PBKDF2 hashes.

## Profile photos
Each user can have a photo, stored in `assets/photos/users/<username>.png` (name recorded in the `photo` column of
the `users` sheet). Admins can set it when creating a user or with the `🖼 صورة` button in إدارة المستخدمين; every user
can also change their own photo from the `🖼 تغيير الصورة` sidebar link. Without a photo, the header avatar shows
the user's initial.

## Interview voice alerts
On commander PCs, pending interview alerts are spoken using the local Piper Arabic male voice at normal speed, using
the person's rank and first two name parts. Install the project dependencies, then download `ar_JO-kareem-medium`
from the project root:

    python -m piper_tts.download_voices ar_JO-kareem-medium

The downloaded model is kept out of version control. Speech is generated and played locally; names are not sent to
an external service. Windows playback uses the native audio API; other platforms use Qt Multimedia. The speech
service uses a replaceable backend interface in `app/speech.py` for future TTS changes. For deployed builds,
`ar_JO-kareem-medium.onnx` must be included beside `interviews.exe`; application logs are written to
`%LOCALAPPDATA%\InterviewsManagement\app.log`.

Optional recorded officer voices can be placed in `assets/audio files/names/` using the officer's full name as the
WAV or MP3 filename. Exact names are preferred; a shortened workbook name is matched only when it uniquely matches
one recording. Commander announcements prepend the rank clip from `assets/audio files/ranks/`, join names with
`assets/audio files/other/و.wav`, and use the singular, dual, or plural ending clip for each rank group. Missing clips
are skipped without interrupting the announcement. ID-based clips in `assets/voice/officers/<officer id>.wav` or
`.mp3` remain supported as a fallback.
Regular notifications use `assets/NotificationSound.wav`; interview acceptance keeps its distinct chime.

## Excel database
Everything lives in one workbook, one sheet per table (`officers`, `summons`, `interviews`, `vehicles`, `services`,
`orders`, `users`, `meta`). You can edit `officers`, `vehicles` and `services` directly in Excel — running apps pick the
change up within ~4 seconds. Dates are `YYYY-MM-DD`, times `HH:MM`; `present` is TRUE/FALSE; `services.options` is
separated by `|`. Don't edit the `password_hash` column by hand (use the app to reset passwords).

* Every save is: lock → read latest → change → write temp file → atomic replace, so several PCs can work at once.
* A copy of the file is kept once a day in `data/backups/` (last 14 days, see `backup_keep`).
* If someone has the workbook open in Excel, saving from the app may fail; the app retries for ~5 s, then tells the user
  to close Excel. Prefer editing the sheets when nobody else is using the system.

## Running on the local network
1. Put the workbook on a shared folder that every PC can read **and write** (e.g. `\\server\share\unit\`).
2. Copy the app to each PC (or run it from the share) and set `db_path` in `config.json`:

       { "db_path": "//server/share/unit/unit_data.xlsx", "backup_keep": 14 }

   (use `/` or doubled `\\` in JSON). You can also set the env var `UNIT_DB_PATH`.
3. Restrict the share's permissions to the people who should use the system — anyone who can write that file can
   bypass the login by editing it.

Fine for a handful of simultaneous users. For many users or heavy writes, move the storage layer to SQLite (only
`app/store.py` and `app/excel_db.py` would change).

## Code map
- `app/excel_db.py` – Excel storage: locking, atomic saves, daily backups
- `app/auth.py`     – users, password hashing, roles (admin / commander)
- `app/login.py`    – login window (also first-run admin setup, 5 wrong tries → 30 s lock)
- `app/admin.py`    – user management + change password
- `app/store.py`    – app state; every action is a locked transaction; watches the file for other users' changes
- `app/seed.py`     – sample content for a brand-new workbook
- `app/ui.py`       – colours, global stylesheet (QSS), shared widgets (`Combo` = the styled drop-down)
- `app/shell.py`    – sidebar, header, navigation, toast
- `app/pages/`      – one file per page
- Fonts: put Cairo / IBM Plex Sans Arabic `.ttf` files in `assets/fonts/`; portraits in `assets/photos/<officer id>.jpg`
