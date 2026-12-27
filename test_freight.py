"""Run with python3 -B test_freight.py. No network or carrier account required."""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
import orders as o
from conversation import context, detect, answer

class FreightQuestions(unittest.TestCase):
    def test_date_and_mode(self):
        for q in ['startdate end data and mode of transport','What are the start date, end date and transport mode?', 'How was it transported and what were the start and end dates?']:
            self.assertEqual(set(detect(q,[])),{'start','eta','mode'},q)
        self.assertEqual(set(detect('what was the original eta and the revised eta',[])),{'original_eta','eta'})
        self.assertIn('actual',detect('actual delivery date',[]))
    def test_terminal(self):
        self.assertEqual(detect('when will it arrive at the port',[]),['hub_time'])
        self.assertEqual(detect('which ports were used',[]),['gateway'])
        self.assertEqual(detect('when did the vessel leave',[]),['departure_scan'])
        self.assertEqual(detect('when did it ship and when will it be delivered',[]),['start','eta'])
        self.assertEqual(detect('when will it land and what is the delivery date',[]),['hub_time','eta'])
    def test_quantities(self):
        for q in ['Is this heavier than 500 kg?', 'Are there two cartons?', 'Which flight is it on?', 'Was it shipped in 2026?','Is flight RA 482 part of it?']:
            self.assertEqual(context(['56329174',q])[0],'56329174',q)
        self.assertEqual(detect('how much does it weigh',[]),['weight'])
        self.assertEqual(detect('what are the dimensions',[]),['unavailable'])
    def test_classification(self):
        self.assertEqual(detect('which business has my parcel',['carrier']),['carrier'])
        self.assertEqual(detect('what is enclosed',['cargo']),['cargo'])
    def test_shipments(self):
        for code,mode in [('62943817','Road'),('71582463','Road'),('39476152','Road'),('88644785','Road'),('48217635','Road'),('56329174','Air'),('83265041','Sea')]:
            r=o.lookup(code)
            f=r['freight']
            self.assertEqual(f['mode'],mode)
            self.assertLessEqual(f['start'],f['end'])
            self.assertEqual(bool(f['delivered']),r['history'][0]['status']=='Delivered')
            self.assertNotIn('ref',r)
            self.assertNotIn('id',r['history'][0])
            for voice in [False,True]:
                self.assertIn(mode.lower(),answer(r,(['mode'],'mode'),voice))
        self.assertEqual(o.lookup('71582463')['freight']['original_eta'],'2026-12-27')
        self.assertEqual(o.lookup('71582463')['freight']['end'],'2026-12-29')
        self.assertEqual(o.lookup('39476152')['freight']['delivered'],'2026-12-25')
        self.assertEqual(o.lookup('83265041')['freight']['days'],8)
        self.assertNotIn('estimated',answer(o.lookup('39476152'),(['actual'],'actual delivery date'),False))
if __name__=='__main__':unittest.main()
