"""One-time, owner-requested archive imports shipped with deployments."""
from pathlib import Path
from datetime import datetime, timezone
import shutil


def import_2019(connection, data):
    marker = 'archive_import_2019_v1'
    if connection.execute('SELECT 1 FROM settings WHERE key=?', (marker,)).fetchone():
        return
    connection.execute('BEGIN IMMEDIATE')
    try:
        if not connection.execute('SELECT 1 FROM cards WHERE year=2019').fetchone():
            filename = 'christmas-2019-original.png'
            shutil.copyfile(Path(__file__).with_name('christmas-2019.png'), data / 'uploads' / filename)
            connection.execute('INSERT INTO cards (year,title,caption,front,created) VALUES (?,?,?,?,?)',
                               (2019, 'Have a Femanonamenal Holiday!', '', filename, datetime.now(timezone.utc).isoformat()))
        connection.execute('INSERT OR IGNORE INTO settings VALUES (?,?)', (marker, 'done'))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
