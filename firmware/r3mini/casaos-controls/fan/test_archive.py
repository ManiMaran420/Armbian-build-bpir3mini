import json,tempfile,unittest,sqlite3
from pathlib import Path
from unittest.mock import patch
import agent as a

class Archive(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.now=500000*3600+60
        self.policy=dict(enabled=False,record=True,points=a.POINTS,days=365)
        self.enterContext(patch.multiple(a,limit_file=self.root/'threshold',policy=self.policy,
                          samples=a.deque(maxlen=5761),disk_error=''))

    def test_rollover(self):
        t=self.now-26*3600
        a.log_sample([t,39,42,None,255])
        a.log_sample([t+15,79,44,None,0])
        a.log_sample([self.now,43,None,55,96])
        self.assertEqual(len(a.logs()),1)
        self.assertEqual(a.archive_rows(self.now)[0][1:],[79,59,39,44,43,42,None,None,None,255,127.5,0])
        a.limit_file.write_text(json.dumps(self.policy))
        with patch('time.time',return_value=self.now):
            a.restore()
        self.assertEqual(len(a.archive_rows(self.now)),2)
        self.assertEqual(len(a.samples),1)
        a.rotate(self.now+a.YEAR+3600)
        self.assertEqual(a.archive_rows(self.now+a.YEAR+3600),[])

    def test_failure_retains_source(self):
        t=self.now-27*3600
        a.log_sample([t,91,None,None,None])
        with patch('sqlite3.connect',side_effect=sqlite3.OperationalError):
            a.log_sample([self.now,46,41,None,None])
        self.assertTrue(a.disk_error)
        self.assertEqual(len(a.logs()),2)
        a.rotate(self.now)
        self.assertEqual(len(a.logs()),1)
        self.assertEqual(a.archive_rows(self.now)[0][1],91)

    def test_short_retention(self):
        a.log_sample([self.now-26*3600,66,33,None,10])
        a.rotate(self.now)
        self.assertTrue(a.archive_path().exists())
        self.policy['days']=1
        a.rotate(self.now)
        self.assertFalse(a.archive_path().exists())
        self.assertEqual(a.archive_rows(self.now),[])
        for days in [0,True,366,'365']:
            with self.assertRaises(ValueError):
                a.validate(dict(self.policy,days=days))

    def test_full_year(self):
        a.rotate(self.now)
        db=sqlite3.connect(a.archive_path())
        try:
            with db:
                db.executemany('INSERT INTO hours VALUES (?,?)',((self.now-60-3600*i,json.dumps([50]*12)) for i in range(8800)))
        finally:
            db.close()
        a.rotate(self.now)
        rows=a.archive_rows(self.now)
        self.assertEqual(len(rows),8760)
        self.assertGreater(rows[0][0],self.now-a.YEAR)
