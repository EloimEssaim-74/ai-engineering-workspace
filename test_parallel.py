import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
import io
import parallel


class Parallel(unittest.TestCase):
    def test_generated_and_conflict(self):
        with tempfile.TemporaryDirectory(dir=parallel.ROOT / ".relay") as d, patch.object(parallel,'WORK',Path(d).resolve()), \
                patch('sys.argv',['parallel.py','init']), redirect_stdout(io.StringIO()):
            parallel.main()
            self.assertEqual(len(list(Path(d).glob('*.code-workspace'))),6)
            target = Path(d)/'P04.code-workspace'
            print(target, file=__import__('sys').__stdout__)
            self.assertIn('04_fullstack-db',target.read_text(encoding='utf8'))
            target.write_text('{}',encoding='utf8')
            with self.assertRaises(ValueError):
                parallel.main()
            self.assertEqual(target.read_text(encoding='utf8'),'{}')

    def test_distinct_roots(self):
        paths = parallel.repos()
        for k,p in paths.items():
            layout = parallel.layout(k,p,paths)
            self.assertEqual(len(layout['folders']),1)
            self.assertEqual((parallel.WORK / layout['folders'][0]['path']).resolve(),p)
            if k == 'CTRL':
                for sub in paths.values():
                    if sub.parent == parallel.ROOT:
                        self.assertTrue(layout['settings']['files.exclude'][sub.name])
