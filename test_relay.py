import sqlite3
import tempfile
import unittest
from pathlib import Path
from relay import event, git, snapshot


class Switch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve()
        git(self.path, 'init', '-q', '-b', 'main')
        self.file = self.path/'work.txt'
        self.file.write_text('user')
        git(self.path, 'add', 'work.txt')
        self.index = git(self.path, 'ls-files', '-s')
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.act('claim', 'codex', 0)

    def act(self, action, owner, rev):
        event(self.db, 'P01', self.path, action, owner, 'M01 test', rev)

    def test_switch(self):
        self.file.write_text('pending')
        self.act('save','codex',1)
        self.act('release','codex',2)
        self.act('claim','dsh',3)
        self.assertEqual(self.index, git(self.path,'ls-files','-s'))
        self.assertEqual(self.file.read_text(), 'pending')
        self.assertEqual(self.db.execute('SELECT count(*) FROM log').fetchone()[0], 4)

    def test_stale_and_busy(self):
        for action, owner, rev in [('save','codex',0),('claim','dsh',1),('release','dsh',1)]:
            with self.assertRaises(ValueError):
                self.act(action, owner, rev)

    def test_drift(self):
        f = self.path/'new.txt'
        f.write_text('a')
        self.act('release','codex',1)
        f.write_text('b')
        with self.assertRaises(ValueError):
            self.act('claim','dsh',2)
        self.act('reconcile','codex',2)
        self.act('release','codex',3)
        self.act('claim','dsh',4)

    def test_index_drift(self):
        self.act('release','codex',1)
        self.file.write_text('other')
        git(self.path, 'add', 'work.txt')
        with self.assertRaises(ValueError):
            self.act('claim','dsh',2)


if __name__ == '__main__':
    unittest.main()
