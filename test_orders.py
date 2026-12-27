"""Verify both reply modes without using the customer's data or call credits."""
import sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from datetime import date,timedelta
import orders as o

class Tracking(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(o,'DB',Path(tmp.name)/'demo.sqlite3')
        db.start()
        self.addCleanup(db.stop)
        c=sqlite3.connect(o.DB)
        c.executescript("""
        CREATE TABLE orders (code,ref,origin,destination);
        CREATE TABLE events (id,code,status,city,eta,at);
        INSERT INTO orders VALUES ('12345678','private','Seattle, WA','Portland, OR');
        INSERT INTO orders VALUES ('77777777','private','Miami, FL','Dallas, TX');
        INSERT INTO events VALUES (3,'77777777','Delivered','Dallas, TX',NULL,'2026-12-22T12:01:02+00:00');
        """)
        c.execute("INSERT INTO events VALUES (2,'12345678','In transit','Tacoma, WA',?,'2026-12-22T12:01:02+00:00')",((date.today()+timedelta(days=2)).isoformat(),))
        c.commit();c.close()
        def run(port,route,body,timeout):
            self.assertEqual(set(body),{'job'})
            data=dict(body,execution='test')
            o.callback('verify',data)
            channel='voice' if o.callback('lookup',data)['voice'] else 'message'
            result=o.callback(channel,data)
            with self.assertRaises(o.Issue):o.callback(channel,data)
            return result
        for mock in [patch.object(o,'USE_N8N',True),patch.object(o,'classify',return_value=['status']),patch.object(o,'local',side_effect=run)]:
            mock.start();self.addCleanup(mock.stop)
    def test_channels(self):
        msg=o.dialogue(['Where is 1234 5678?'],'message')
        call=o.dialogue(['one two three four','five six seven eight'])
        self.assertIn('What would you like',call['reply'])
        self.assertIn('Tacoma',o.dialogue(['one two three four','five six seven eight','Where is it?'])['reply'])
        self.assertNotIn('Tacoma',call['reply'])
        self.assertNotIn('shipment',call)
        self.assertNotIn('private',str(msg))
        self.assertNotIn('id',msg['shipment']['history'][0])
        self.assertIn('estimated',o.dialogue(['12345678','when will it arrive?'])['reply'])
        self.assertIn('delivered',o.dialogue(['77777777','Has it been delivered?'])['reply'])
    def test_question_first(self):
        waiting=o.dialogue(['When will it arrive?'],'message')
        self.assertIn('tracking code',waiting['reply'])
        self.assertNotIn('shipment',waiting)
        direct=o.dialogue(['When will 12345678 arrive?'],'message')
        later=o.dialogue(['When will it arrive?','1234 5678'],'message')
        self.assertEqual(direct['reply'],later['reply'])
        self.assertEqual(later['topics'],['eta'])
        self.assertNotIn('Tacoma',later['reply'])
        self.assertNotIn('estimated',o.dialogue(['where is 12345678?'])['reply'])
    def test_followups(self):
        for q,topic in [('Is it late?','delay'),('Where is it from?','origin'),('Where is it going?','destination'),
                        ('How much longer?','eta'),('By 5 pm?','time'),('I’ve waited 2 days. Is it moving?','status'),
                        ('What’s the freight quote?','price'),('When was it last scanned?','last_scan')]:
            with self.subTest(question=q):
                reply=o.dialogue(['12345678',q],'message')
                self.assertIn(topic,reply['topics'])
                self.assertEqual(reply['shipment']['code'],'12345678')
        self.assertIn('time window',o.dialogue(['12345678','Will it arrive by 5 pm?'])['reply'])
        self.assertIn('Tacoma',o.dialogue(['Where is 12345678, and when will it arrive?'])['reply'])
        self.assertIn('estimated',o.dialogue(['Where is 12345678, and when will it arrive?'])['reply'])
    def test_notes_and_status(self):
        c=sqlite3.connect(o.DB)
        c.executescript("""
        CREATE TABLE tracking_notes (event_id,note);
        INSERT INTO tracking_notes VALUES (3,'The courier left it at the front desk.');
        INSERT INTO tracking_notes VALUES (2,'Heavy snow delayed the truck.');
        UPDATE events SET status='Delayed' WHERE id=2;
        """)
        c.commit();c.close()
        self.assertIn('Heavy snow',o.dialogue(['Why is 12345678 late?'])['reply'])
        self.assertIn('front desk',o.dialogue(['12345678','77777777','Where was it left?'])['reply'])
        self.assertNotIn('front desk',o.dialogue(['77777777','88888888','Where was it left?'])['reply'])
        self.assertIn('delivered',o.dialogue(['77777777','When was it delivered?'])['reply'])
    def test_invalid(self):
        for entry in ('00000000','234','different order','12345678 77777777'):
            result=o.dialogue(['12345678',entry,'where is it?'],'message')
            self.assertNotIn('shipment',result)
            self.assertNotIn('Tacoma',result['reply'])
        with self.assertRaises(o.Issue):o.callback('lookup',dict(job='bogus',execution='1'))
    def test_readonly(self):
        before=o.DB.read_bytes()
        for entry in ('accept order 12345678','cancel 12345678','change destination 12345678'):
            self.assertIn('only check',o.dialogue([entry])['reply'])
        self.assertEqual(before,o.DB.read_bytes())
        self.assertFalse(o.pending)
if __name__=='__main__':unittest.main()
