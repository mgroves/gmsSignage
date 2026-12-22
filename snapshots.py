"""Optional visible-viewport capture. No network requests here."""
import csv
import hashlib
import io
import json
import re
import logging
import time
from tempfile import NamedTemporaryFile
from pathlib import Path
from threading import Thread


DAY = 86400


def cleanup(root, data):
    """Only after a valid refresh. Track first observed removal, not PNG age."""
    if root.is_symlink():
        return
    rows = csv.reader(io.StringIO(data.decode('utf-8-sig')), strict=True)
    column = [h.strip().lower() for h in next(rows)].index('url')
    # Include disabled, future, expired and temporarily invalid rows.
    keep = {hashlib.sha256(row[column].strip().encode()).hexdigest()
            for row in rows if len(row) > column}

    state = root / 'removed.json'
    previous = {}
    if state.is_file() and not state.is_symlink():
        try:
            previous = json.loads(state.read_text())
        except ValueError:
            pass
    if not isinstance(previous, dict):
        previous = {}
    now = time.time()
    pending = {}
    removed = 0
    for mode in ('preview', 'tv'):
        base = root / mode
        if base.is_symlink():
            continue
        for rotation in ('normal', 'left', 'right'):
            folder = base / rotation
            if folder.is_symlink() or not folder.is_dir():
                continue
            sizes = [d for d in folder.iterdir() if re.fullmatch(r'\d+x\d+', d.name)
                     and not d.is_symlink() and d.is_dir()]
            for directory in [folder, *sizes]:
                for path in directory.glob('*.png'):
                    key = path.stem
                    if key in keep or not re.fullmatch('[a-f0-9]{64}', key):
                        continue
                    if path.is_symlink() or not path.is_file():
                        continue
                    since = previous.get(key, now)
                    if type(since) not in (int, float) or not 0 < since <= now:
                        since = now
                    if now - since >= 30 * DAY:
                        path.unlink(missing_ok=True)
                        removed += 1
                    else:
                        pending[key] = since
    if pending != previous:
        if pending:
            with NamedTemporaryFile('w', dir=root, delete=False) as out:
                json.dump(pending, out)
            Path(out.name).replace(state)
        else:
            state.unlink(missing_ok=True)
    if removed:
        logging.info('Removed %d unused screenshots', removed)


class Snapshots:
    def __init__(self, folder):
        self.folder = folder
        self.busy = set()

    def path(self, url):
        return self.folder / (hashlib.sha256(url.encode()).hexdigest() + '.png')

    def capture(self, view, url):
        from gi.repository import WebKit2
        path = self.path(url)
        if path in self.busy or (path.exists() and 0 <= time.time() - path.stat().st_mtime < 1800):
            return
        self.busy.add(path)

        def write(surface):
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_suffix('.tmp')
                surface.write_to_png(str(temp))
                temp.replace(path)
                logging.info('Saved %s', path.name[:10])
            except Exception:
                logging.exception('PNG write failed')
            finally:
                self.busy.discard(path)

        def done(widget, result, *_):
            try:
                surface = widget.get_snapshot_finish(result)
                Thread(target=write, args=(surface,), daemon=True).start()
            except Exception:
                self.busy.discard(path)
                logging.exception('Snapshot failed')

        try:
            view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE,
                              None, done, None)
        except Exception:
            self.busy.discard(path)
            logging.exception('Snapshot unavailable')
