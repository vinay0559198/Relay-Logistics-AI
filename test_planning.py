"""Checks for date comparisons and differences between scans. No call credits used."""
import unittest
from datetime import date
from unittest.mock import patch
from conversation import context, detect, answer
import planning
import orders

class DeliveryPlanning(unittest.TestCase):
    def setUp(self):
        self.today=date(2026,12,27)
    def compare(self,q,done=False,end='2026-12-29'):
        return planning.compare_deadline(q,end,done,self.today)
    def test_date_forms(self):
        for text in ['by december 28','by december twenty eighth','by dec. 28th, 2026',
                     'by december twenty-eight','by 12/28','by 12/28/2026','by 2026-12-28']:
            self.assertIn('one day after December 28',self.compare(text),text)
            self.assertEqual(context(['71582463',text])[0],'71582463',text)
        self.assertEqual(context(['by december 28 7158 2463'])[0],'71582463')
        self.assertEqual(context(['71582463','by december 28, 2026 for 12345678'])[0],'12345678')
        self.assertIn('January 1, 2027',self.compare('by january 1'))
    def test_inclusive(self):
        for text in ['on december 29','by december 29','before december 30','after december 28']:
            self.assertTrue(self.compare(text).startswith('It looks likely'),text)
        for text in ['before december 29','on december 30','after december 29']:
            self.assertIn('unlikely',self.compare(text),text)
    def test_actual(self):
        self.assertIn('Yes. It was delivered',self.compare('by december 25',True,'2026-12-25'))
        self.assertIn('No. It was delivered',self.compare('before december 25',True,'2026-12-25'))
        self.assertIn('passed',self.compare('by december 26',False,'2026-12-25'))
    def test_no_guess(self):
        self.assertIn('no delivery date',self.compare('by december 26',False,None))
        self.assertIn('isn’t valid',self.compare('by february 31'))
        self.assertIn('single delivery date',self.compare('before december 31 or december 29'))
        self.assertEqual(detect('will it land at the airport by december 27?',[]),['hub_time'])
        self.assertEqual(detect('will it reach the port by december twenty ninth?',[]),['hub_time'])
        self.assertNotIn('deadline',detect('did it ship on december 25?',[]))
        self.assertNotIn('deadline',detect('can it get here by 5 pm?',[]))
        self.assertEqual(context(['71582463','00000000','will it arrive by december 28?'])[0],'00000000')
    def test_status_only(self):
        for message in ['move my delivery to december 30','postpone it until december 30','shift the delivery to friday']:
            self.assertIn('only check',orders.dialogue(['71582463',message])['reply'])
    def test_followup(self):
        q=planning.followup('what about the 29th','will it arrive by december 28, 2026')
        self.assertIn('same day',self.compare(q))
        self.assertEqual(planning.followup('what about the 29th','status'),'what about the 29th')
    def test_scan_comparison(self):
        for q in ['what changed','what has changed since the previous scan','what’s new','compare the last two scans']:
            self.assertEqual(detect(q,['history']),['scan_change'],q)
        for q in ['how many days late is it','how much is it delayed','did the eta change','how long is the delay']:
            self.assertEqual(detect(q,['delay']),['schedule_change'],q)
        for voice in [True,False]:
            r=answer(orders.lookup('71582463'),(['scan_change'],''),voice)
            for fact in ['Cleveland','Pittsburgh','2 days later','snow']:self.assertIn(fact,r)
            self.assertIn('unchanged',answer(orders.lookup('83265041'),(['scan_change'],''),voice))
            self.assertIn('front desk',answer(orders.lookup('39476152'),(['scan_change'],''),voice))
        order=orders.lookup('71582463')
        order['history']=order['history'][:1]
        self.assertIn('only one scan',answer(order,(['scan_change'],''),False))
if __name__=='__main__':unittest.main()
