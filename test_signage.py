import os
import sys
import unittest
from unittest.mock import patch
from datetime import datetime
from tempfile import TemporaryDirectory
from pathlib import Path
from playlist import parse, sheet_url
from player import options, preview_size, configure_tv, Player
from snapshots import Snapshots, cleanup, DAY


class Schedule(unittest.TestCase):
    def active(self, when, start='', end='', days=''):
        data = f'URL,Start,End,Days\nhttps://example.org,{start},{end},"{days}"'
        return parse(data.encode())[0].active(datetime.fromisoformat(when))

    def test_sunday_overnight(self):
        self.assertTrue(self.active('2027-01-04 01:59', '22:00','02:00','Sun'))
        self.assertFalse(self.active('2027-01-04 02:00', '22:00','02:00','Sun'))
        self.assertFalse(self.active('2027-01-03 01:59', '22:00','02:00','Sun'))

    def test_combination(self):
        bounds = ('2027-01-01', '2027-01-04', 'Monday,Fri')
        self.assertTrue(self.active('2027-01-04 23:59', *bounds))
        self.assertFalse(self.active('2027-01-03 12:00', *bounds))
        self.assertFalse(self.active('2027-01-08 10:00', *bounds))

    def test_mixed(self):
        self.assertTrue(self.active('2027-01-03 12:00', '2027-01-02', '13:00'))
        self.assertFalse(self.active('2027-01-03 14:00', '2027-01-02', '13:00'))
        self.assertTrue(self.active('2027-01-03 12:00', '11:00', '2027-01-03'))
        self.assertFalse(self.active('2027-01-03 12:00', '12:30'))

    def test_exact(self):
        self.assertTrue(self.active('2027-01-01 12:00', '1/1/2027 12:00 PM'))
        self.assertFalse(self.active('2027-01-01 12:00', '', '2027-01-01T12:00'))
        self.assertFalse(self.active('2027-01-01 12:00', '', '12:00'))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            parse(b'<html>sign in</html>')
        with self.assertLogs(level='WARNING'):
            self.assertEqual(parse(b'URL,Days\nhttps://example.com,Blursday'), [])

    def test_order_defaults(self):
        s = parse(b'URL,Seconds,Enabled\nhttps://a,,\nhttps://b,1,FALSE\nhttps://c,3,TRUE')
        self.assertEqual([(r.url,r.seconds) for r in s], [('https://a',15),('https://c',3)])

    def test_sheet(self):
        url = sheet_url('https://docs.google.com/spreadsheets/d/my-id/edit#gid=1', 'TV 2 & 3')
        self.assertIn('my-id/gviz/tq?sheet=TV+2+%26+3', url)

    def test_flags(self):
        with TemporaryDirectory() as d:
            cfg = Path(d)/'config'
            cfg.write_text('GMS_ROTATION=right\nGMS_SCREENSHOTS=true\nGMS_TAB="TV 2"')
            with patch.dict(os.environ, {'GMS_ROTATION':'left'},clear=True), \
                 patch.object(sys,'argv',['player.py','--config',str(cfg),'--sheet','id','--no-screenshots']):
                a = options()
                self.assertEqual((a.rotation,a.tab,a.screenshots), ('left','TV 2',False))

    def test_cache_collision(self):
        cache = Snapshots(Path('.'))
        self.assertNotEqual(cache.path('https://a/x'), cache.path('https://b/x'))


class Display(unittest.TestCase):
    def config(self, *flags):
        with TemporaryDirectory() as d:
            cfg = Path(d)/'settings'
            cfg.write_text('GMS_RESOLUTION=1920x1080')
            with patch.dict(os.environ, {}, clear=True), patch.object(
                    sys, 'argv', ['player.py','--config',str(cfg),'--csv','demo.csv',*flags]):
                return options()

    def test_config(self):
        self.assertEqual(preview_size(self.config()), (1920,1080))
        for side in ('left','right'):
            self.assertEqual(preview_size(self.config('--rotation',side)), (1080,1920))
        self.assertEqual(preview_size(self.config('--resolution','3840X2160')), (3840,2160))

    def test_auto(self):
        self.assertEqual(preview_size(self.config('--resolution','auto')), (960,540))
        self.assertEqual(preview_size(self.config('--resolution','auto','--rotation','left')), (450,800))

    def test_invalid(self):
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            self.config('--resolution','1920x0')

    def test_tv(self):
        with patch('player.subprocess.run') as run:
            run.return_value.returncode = 0
            configure_tv(self.config('--rotation','left'))
            self.assertEqual(run.call_args_list[0].args[0], ['swaymsg','output','*','mode','1920x1080'])
            self.assertIn('90',run.call_args.args[0])
            run.reset_mock()
            configure_tv(self.config('--resolution','auto'))
            self.assertEqual(run.call_count,1)
            self.assertNotIn('mode',run.call_args.args[0])

    def test_previous_size_offline(self):
        with TemporaryDirectory() as d:
            obj = Player.__new__(Player)
            obj.original_folder = Path(d)
            obj.shots = Snapshots(Path(d)/'1920x1080')
            url = 'https://example.com'
            old = Snapshots(Path(d)).path(url)
            old.touch()
            self.assertEqual(obj.cached_path(url), old)
            obj.shots.folder.mkdir()
            obj.shots.path(url).touch()
            self.assertEqual(obj.cached_path(url), obj.shots.path(url))


class Cleanup(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'one'
        self.folder = self.root/'tv'/'normal'
        self.folder.mkdir(parents=True)
        self.url = 'https://example.org/soup'
        self.file = Snapshots(self.folder).path(self.url)
        self.file.touch()
        self.empty = b'URL,Enabled,Start\n'
        self.listed = self.empty + (self.url + ',FALSE,2040-12-01\n').encode()

    def sweep(self, day, data=None):
        with patch('snapshots.time.time',return_value=(day+1)*DAY):
            cleanup(self.root, self.empty if data is None else data)

    def test_grace_and_scope(self):
        size = self.root/'preview'/'left'/'1080x1920'
        size.mkdir(parents=True)
        copy = size/self.file.name
        copy.touch()
        protected = [self.root/'playlist.csv',self.folder/'logo.png',
                     self.root.parent/'two'/'tv'/'normal'/self.file.name]
        for path in protected:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()
        self.sweep(0)
        self.sweep(29)
        self.assertTrue(self.file.exists() and copy.exists())
        self.sweep(30)
        self.assertFalse(self.file.exists() or copy.exists())
        self.assertTrue(all(p.exists() for p in protected))
        self.assertFalse((self.root/'removed.json').exists())

    def test_return_resets_countdown(self):
        self.sweep(0)
        self.sweep(10, self.listed)
        self.sweep(31)
        self.sweep(60)
        self.assertTrue(self.file.exists())
        self.sweep(61)
        self.assertFalse(self.file.exists())

    def test_listed_even_if_disabled(self):
        self.sweep(0, self.listed)
        self.sweep(100, self.listed)
        self.assertTrue(self.file.exists())
        self.assertFalse((self.root/'removed.json').exists())

    def test_symlink_ignored(self):
        external = self.root.parent/'external'
        external.mkdir()
        outside = external/self.file.name
        outside.touch()
        (self.folder/'1920x1080').symlink_to(external)
        self.sweep(0)
        self.sweep(31)
        self.assertTrue(outside.exists())


if __name__ == '__main__':
    unittest.main()
