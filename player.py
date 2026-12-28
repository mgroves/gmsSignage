#!/usr/bin/python3
import argparse
import hashlib
import logging
import os
import re
from datetime import datetime
from pathlib import Path
import subprocess
from threading import Thread
from time import monotonic
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from playlist import parse, sheet_url


def resolution(value):
    value = value.strip().lower()
    if value == 'auto':
        return None
    if not re.fullmatch(r'[1-9][0-9]{0,4}x[1-9][0-9]{0,4}', value):
        raise argparse.ArgumentTypeError('Use auto or WIDTHxHEIGHT, for example 1920x1080')
    width, height = map(int, value.split('x'))
    if max(width, height) > 16384:
        raise argparse.ArgumentTypeError('Resolution exceeds 16384 pixels per side')
    return width, height


def preview_size(cfg):
    if cfg.resolution is None:
        return (960, 540) if cfg.rotation == 'normal' else (450, 800)
    return cfg.resolution if cfg.rotation == 'normal' else cfg.resolution[::-1]


def configure_tv(cfg):
    transform = {'normal': 'normal', 'left': '90', 'right': '270'}[cfg.rotation]
    def output(*args):
        return subprocess.run(['swaymsg', 'output', '*', *args]).returncode == 0

    if cfg.resolution:
        mode = '%dx%d' % cfg.resolution
        if not output('mode', mode):
            logging.warning('TV rejected %s. Keeping current HDMI mode.', mode)
    if not output('transform', transform, 'scale', '1'):
        logging.warning('Could not apply TV orientation')


def options():
    cfg = argparse.ArgumentParser(add_help=False)
    cfg.add_argument('--config', default=os.getenv('GMS_CONFIG', '.env'))
    file = Path(cfg.parse_known_args()[0].config)
    env = {}
    if file.is_file():
        for line in file.read_text().splitlines():
            if line.strip() and not line.lstrip().startswith('#'):
                key, val = line.split('=', 1)
                env[key.strip()] = val.strip().strip('"').strip("'")
    def get(key, default=''):
        return os.getenv('GMS_' + key, env.get('GMS_' + key, default))

    p = argparse.ArgumentParser(parents=[cfg])
    source = p.add_mutually_exclusive_group()
    source.add_argument('--sheet')
    source.add_argument('--csv')
    p.add_argument('--tab', default=get('TAB'))
    p.add_argument('--rotation', choices=('normal', 'left', 'right'), default=get('ROTATION','normal'))
    p.add_argument('--resolution', type=resolution, default=get('RESOLUTION', 'auto'),
                   help='auto or unrotated WIDTHxHEIGHT, e.g. 1920x1080')
    p.add_argument('--timezone', default=get('TIMEZONE', 'America/New_York'))
    p.add_argument('--cache', type=Path, default=get('CACHE', str(Path.home()/'.cache/gms-signage')))
    p.add_argument('--refresh', type=int, default=get('REFRESH','60'))
    for name, default in [('screenshots','true'), ('windowed','false')]:
        flag = get(name.upper(), default).lower()
        if flag not in ('true','false','yes','no','1','0','on','off'):
            p.error('Invalid boolean for ' + name)
        p.add_argument('--' + name, action=argparse.BooleanOptionalAction,
                       default=flag in ('true','yes','1','on'))
    p.add_argument('--check', action='store_true', help='Print active rows without opening a display')
    args = p.parse_args()
    if args.refresh < 1 or args.rotation not in ('normal','left','right'):
        p.error('Check refresh interval and rotation')
    if args.sheet is None and args.csv is None:
        args.sheet = get('SHEET')
        args.csv = get('CSV') if 'GMS_SHEET' not in os.environ else ''
    if args.csv:
        args.source = Path(args.csv).resolve().as_uri()
    else:
        try:
            args.source = sheet_url(args.sheet, args.tab)
        except ValueError as e:
            p.error(str(e))
    args.zone = ZoneInfo(args.timezone)
    return args


def fetch(source):
    with urlopen(source, timeout=10) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError('Playlist too large')
    return data, parse(data)


# WebKit opens image URLs in a standalone document. Discard its zoom styling.
PREPARE = """
 const css=document.createElement('style');
 css.textContent='* {cursor:none!important} ::-webkit-scrollbar {display:none}';
 document.documentElement.append(css);
 if (document.contentType === 'image/svg+xml') {
   const root = document.documentElement;
   root.setAttribute('width','100%'); root.setAttribute('height','100%');
   root.setAttribute('preserveAspectRatio','xMidYMid meet');
   root.style.background='black';
 } else if (document.contentType.startsWith('image/')) {
   const img=document.images[0];
   if (!img || !img.naturalWidth) return false;
   document.body.style.cssText='margin:0;background:black;overflow:hidden';
   img.removeAttribute('width'); img.removeAttribute('height');
   img.style.cssText='position:fixed;inset:0;width:100vw;height:100vh;object-fit:contain';
 }
 // A navigation can finish before a JS-rendered menu has any content.
 const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
 const body = document.body;
 if (body && document.contentType === 'text/html') {
   const hasContent = () => body.innerText.trim() ||
     body.querySelector('img,svg,canvas,video,iframe,object,embed') ||
     [body, document.documentElement, ...body.children].some(el => {
       const style = getComputedStyle(el);
       return style.backgroundImage !== 'none' ||
         !['rgba(0, 0, 0, 0)', 'rgb(255, 255, 255)'].includes(style.backgroundColor);
     });
   while (!hasContent()) await new Promise(resolve => setTimeout(resolve, 100));
 }
 if (document.fonts) await document.fonts.ready;
 await Promise.all(Array.from(document.images || [])
   .filter(img => img.complete && img.naturalWidth)
   .map(img => img.decode().catch(() => {})));
 // Cross a browser paint boundary after final layout.
 await frame();
 await frame();
 return true;
"""


class Player:
    def __init__(self, cfg):
        self.cfg = cfg
        key = hashlib.sha256(cfg.source.encode()).hexdigest()[:20]
        folder = cfg.cache.expanduser() / key / ('preview' if cfg.windowed else 'tv') / cfg.rotation
        self.csv = folder.parents[1] / 'playlist.csv'
        self.original_folder = folder
        if cfg.resolution:
            folder = folder / ('%dx%d' % cfg.resolution)
        folder.mkdir(parents=True, exist_ok=True)
        self.next_cleanup = 0
        self.shots = None
        if cfg.screenshots:
            try:
                gi.require_foreign('cairo')
                from snapshots import Snapshots
                self.shots = Snapshots(folder)
            except ImportError:
                logging.warning('Screenshots unavailable. Install python3-gi-cairo and snapshots.py')
        self.rows = []
        if self.csv.exists():
            try:
                self.rows = parse(self.csv.read_bytes())
            except Exception:
                logging.exception('Ignoring invalid local playlist')
        self.pos = -1
        self.current = self.pending = None
        self.staged = False
        self.failed = {}
        self.offline = False
        self.until = self.retry = 0
        self.window = Gtk.Window(title="GMS Signage")
        self.window.connect('destroy', lambda *_: Gtk.main_quit())
        self.window.connect('key-press-event', lambda _, e: Gtk.main_quit() if
                            cfg.windowed and e.keyval == Gdk.KEY_Escape else False)
        # A hidden Gtk.Stack child cannot reliably paint. Keep both views
        # mapped, with the pending page underneath the current page.
        self.layers = Gtk.Overlay()
        self.window.add(self.layers)
        self.layers.add(Gtk.DrawingArea())
        self.message = Gtk.Label()
        self.message.set_justify(Gtk.Justification.CENTER)
        self.message.connect('size-allocate', self.resize_message)
        self.front = self.message
        self.layers.add_overlay(self.message)
        css = Gtk.CssProvider()
        css.load_from_data(b'window, overlay, label, image {background:black;color:white;}')
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 600)
        if cfg.windowed:
            self.window.set_default_size(*preview_size(cfg))
        else:
            self.window.fullscreen()
        self.window.show_all()
        self.window.get_window().set_cursor(Gdk.Cursor.new_for_display(
            self.window.get_display(), Gdk.CursorType.BLANK_CURSOR))
        # Keep the two browser widgets for the lifetime of the window.
        self.views = (WebKit2.WebView(), WebKit2.WebView())
        self.generation = 0
        self.started = False
        self.draw_handler = None
        self.capture_timer = None
        for view in self.views:
            view.set_is_muted(True)
            # Signage never navigates back to a previous document.
            view.get_settings().set_enable_page_cache(False)
            view.connect('load-failed', self.load_failed)
            view.connect('web-process-terminated', self.terminated)
            view.connect('load-changed', self.changed)
            self.layers.add_overlay(view)
            self.layers.reorder_overlay(view, 0)
        self.refresh()
        GLib.timeout_add(150, self.tick)

    def resize_message(self, widget, box):
        portrait = box.height > box.width
        msg = 'No Slides\nConfigured\nYet' if portrait else 'No Slides\nConfigured Yet'
        size = int(min(box.width / (6.6 if portrait else 9), box.height / 4))
        markup = f'<span font_family="Sans" weight="bold" size="{max(1,size)*768}">{msg}</span>'
        if widget.get_label() != markup:
            widget.set_markup(markup)

    def refresh(self):
        def worker():
            try:
                data, rows = fetch(self.cfg.source)
                self.csv.parent.mkdir(parents=True, exist_ok=True)
                changed = not self.csv.exists() or self.csv.read_bytes() != data
                if changed:
                    temp = self.csv.with_suffix('.tmp')
                    temp.write_bytes(data)
                    temp.replace(self.csv)
                if self.shots and (changed or monotonic() >= self.next_cleanup):
                    self.next_cleanup = monotonic() + 86400
                    try:
                        from snapshots import cleanup
                        cleanup(self.csv.parent, data)
                    except Exception:
                        logging.exception('Skipping screenshot cleanup')
                GLib.idle_add(self.update, rows, False)
            except Exception as e:
                logging.warning('Playlist unavailable, keeping last list: %s', e)
                GLib.idle_add(self.update, None, isinstance(e, OSError))
        Thread(target=worker, daemon=True).start()

    def update(self, rows, offline):
        if rows is not None and rows != self.rows:
            self.rows = rows
            self.pos = -1
            self.failed.clear()
            self.retry = 0
            self.cancel()
            self.until = 0
        if self.offline and not offline:
            self.failed.clear()
            self.retry = 0
        self.offline = offline
        GLib.timeout_add_seconds(self.cfg.refresh, self.refresh)

    def reset_stage(self):
        self.generation += 1
        self.staged = False
        if self.draw_handler is not None:
            self.pending.disconnect(self.draw_handler)
            self.draw_handler = None

    def cancel(self):
        if self.pending is not None:
            self.reset_stage()
            view, self.pending = self.pending, None
            self.started = False
            view.hide()
            if view.is_loading():
                view.stop_loading()

    def show(self, widget, slide=None):
        if self.capture_timer is not None:
            GLib.source_remove(self.capture_timer)
            self.capture_timer = None
        old = self.front
        if widget.get_parent() is None:
            self.layers.add_overlay(widget)
        widget.show()
        self.layers.reorder_overlay(widget, -1)
        self.front = widget
        if old is not widget:
            if old is self.message or old in self.views:
                old.hide()
            else:
                old.destroy()
        self.current = slide
        self.until = monotonic() + (slide.seconds if slide else 0)
        if slide:
            logging.info('Showing slide for %ds', slide.seconds)

    def now(self):
        return datetime.now(self.cfg.zone).replace(tzinfo=None)

    def tick(self):
        now, t = self.now(), monotonic()
        if self.current and (self.current not in self.rows or not self.current.active(now)):
            self.show(self.message)
        if self.pending:
            if not self.next_slide.active(now):
                self.cancel()
            elif self.staged:
                if t >= self.until:
                    self.reveal()
            elif t >= self.deadline:
                self.fail(self.pending)
            return True
        # Start fetching up to two seconds before the next cut.
        if t < self.until - 2 or t < self.retry:
            return True
        for _ in self.rows:
            self.pos = (self.pos + 1) % len(self.rows)
            s = self.rows[self.pos]
            if not s.active(now):
                continue
            if self.failed.get(s.url, 0) > t or (self.offline and self.shots and self.cached_path(s.url).exists()):
                if t < self.until:
                    self.pos -= 1
                    return True
                if self.fallback(s):
                    return True
                continue
            self.load(s)
            return True
        # All eligible URLs are backing off. The current page can stay
        # until its schedule ends or a replacement is ready.
        self.retry = t + 0.8
        return True

    def load(self, s):
        self.reset_stage()
        self.next_slide = s
        self.deadline = monotonic() + 12
        view = self.pending = next(v for v in self.views if v is not self.front)
        self.started = False
        self.layers.reorder_overlay(view, 0)
        view.show()
        view.load_uri(s.url)

    def load_failed(self, view, event, uri, error):
        # Stop/cancel can emit failure and FINISHED for an obsolete load.
        if view is self.pending and self.started:
            logging.warning('WebKit load failed (code %s)', error.code)
            self.fail(view)
        return True

    def terminated(self, view, reason):
        logging.warning('WebKit process terminated: %s', reason)
        self.fail(view)

    def changed(self, view, event):
        if self.pending is not view:
            return
        if event == WebKit2.LoadEvent.STARTED:
            self.reset_stage()
            self.started = True
            return
        if event != WebKit2.LoadEvent.FINISHED or not self.started:
            return
        self.started = False
        resource = view.get_main_resource()
        response = resource.get_response() if resource else None
        if not response or not 200 <= response.get_status_code() < 400:
            self.fail(view)
            return
        view.call_async_javascript_function(
            PREPARE, -1, None, None, None, None, self.ready, self.generation)

    def ready(self, view, result, generation):
        if self.pending is not view or generation != self.generation:
            return
        try:
            if not view.call_async_javascript_function_finish(result).to_boolean():
                return self.fail(view)
        except GLib.Error:
            return self.fail(view)
        # Let GTK finish drawing this mapped widget before changing layers.
        # The existing load deadline also bounds the wait for a first frame.
        def drawn(widget, _context):
            widget.disconnect(handler)
            self.draw_handler = None
            GLib.idle_add(self.painted, widget, generation)
            return False

        self.draw_handler = handler = view.connect('draw', drawn)
        view.queue_draw()

    def painted(self, view, generation):
        if self.pending is not view or generation != self.generation:
            return
        self.staged = True
        if monotonic() >= self.until:
            self.reveal()

    def reveal(self):
        view = self.pending
        s = self.next_slide
        if not s.active(self.now()) or s not in self.rows:
            self.cancel()
            return
        self.pending = None
        self.show(view, s)
        if self.shots:
            def capture():
                self.capture_timer = None
                if self.front is view and self.current is s:
                    self.shots.capture(view, s.url)
                    if s.seconds > 1800:
                        self.capture_timer = GLib.timeout_add_seconds(1801, capture)
                return False
            self.capture_timer = GLib.timeout_add(min(2000, s.seconds*600), capture)

    def fail(self, view):
        if self.pending is view:
            s = self.next_slide
            self.cancel()
            if monotonic() < self.until:
                self.failed[s.url] = monotonic() + 60
                self.pos -= 1
                return True
        elif self.front is view and self.current:
            s = self.current
            self.show(self.message)
        else:
            return True
        logging.warning('Slide unavailable, trying cache')
        self.failed[s.url] = monotonic() + 60
        if not self.fallback(s):
            self.until = 0
        return True

    def cached_path(self, url):
        path = self.shots.path(url)
        if path.exists():
            return path
        # A changed mode can still use the last good image during an outage.
        candidates = [self.original_folder / path.name, *self.original_folder.glob('*/' + path.name)]
        return max((p for p in candidates if p.exists()), key=lambda p: p.stat().st_mtime, default=path)

    def fallback(self, s):
        if self.current and self.current.url == s.url and self.current.active(self.now()):
            # A failed refresh should not replace a working menu with a PNG.
            return False
        if not self.shots or not s.active(self.now()):
            return False
        path = self.cached_path(s.url)
        if not path.exists():
            return False
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path),
                self.window.get_allocated_width(), self.window.get_allocated_height(), True)
        except GLib.Error:
            return False
        logging.info('Using cached PNG')
        self.show(Gtk.Image.new_from_pixbuf(pix), s)
        return True


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    cfg = options()
    if cfg.check:
        for slide in fetch(cfg.source)[1]:
            if slide.active(datetime.now(cfg.zone).replace(tzinfo=None)):
                print(slide.seconds, slide.url)
        raise SystemExit
    if not cfg.windowed and os.getenv('SWAYSOCK'):
        configure_tv(cfg)
    import gi
    gi.require_version('Gtk','3.0')
    gi.require_version('WebKit2','4.1')
    from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, WebKit2
    player = Player(cfg)
    Gtk.main()
