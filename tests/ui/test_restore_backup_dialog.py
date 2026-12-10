import time
from datetime import datetime, timedelta

from ui.restore_backup_dialog import _format_when


def test_how_long_ago_is_counted_from_when_the_backup_was_taken():
    # A backup file carries the dictionary's own date, which may be months
    # older than the backup.
    taken = datetime.now() - timedelta(hours=2, minutes=5)
    months_ago = time.time() - 90 * 86400

    text = _format_when(taken.strftime("%Y-%m-%d_%H-%M-%S-") + "123", months_ago)

    assert text.endswith("(2h ago)")
