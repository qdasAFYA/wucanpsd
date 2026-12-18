"""Offline regression checks, without client assets or model calls."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from audit import check,PROFILES
from lettering import edit_region
from precision import role_of
from studio import available
from studio_cli import prepare

ROOT=Path(__file__).resolve().parent

def line(i,content):
    return dict(kind='text',name='line '+str(i),box=[0,3*i,50,3*i+2],text=content)

class LocalTests(unittest.TestCase):
    def test_dense_text(self):
        for key in PROFILES:
            plan=dict(profile=key,layers=[line(i,'文字'*105) for i in range(230)])
            changes,warnings=check(plan,[])
            self.assertEqual(len(plan['layers']),230)
            self.assertEqual(len(plan['layers'][-1]['text']),210)
            self.assertTrue(warnings)
    def test_stop_before_truncation(self):
        with self.assertRaises(ValueError):check(dict(profile='card',layers=[line(i,'X') for i in range(513)]),[])
    def test_repeated_time(self):
        plan=dict(profile='wedding',layers=[line(1,'10:00'),line(1,'10:00'),line(2,'10:00')])
        fixes,issues=check(plan,[dict(text='10:00',confidence=.93,box=[0,200,100,215])])
        self.assertEqual(len(plan['layers']),2)
        self.assertEqual((len(fixes),len(issues)),(1,1))
    def test_photo(self):
        layer=dict(kind='bitmap',name='婚纱照',visible=True)
        self.assertEqual(role_of(layer),'photo')
        self.assertFalse(available(dict(layers=[layer])))
    def test_next_column(self):
        l=dict(text=dict(box=[50,50,150,80],alignment='left'))
        m=dict(width=400,layers=[l,dict(bounds=[250,52,351,88])])
        x,y,r,b=edit_region(m,l)
        self.assertTrue(x==50 and 150<r<250)
        l['role']='cell'
        self.assertEqual(edit_region(m,l),l['text']['box'])
    def test_schema(self):
        get=lambda name:json.loads((ROOT/name).read_text())['properties']
        plan=get('plan-schema.json')
        review=get('review-schema.json')
        self.assertEqual(set(PROFILES),set(plan['profile']['enum']))
        self.assertEqual(plan['layers']['items'],review['fixes']['items']['properties']['layer'])
    def test_exporters(self):
        for name in ('rebuild_poster_layers.py','write_layered_psd.js'):
            self.assertEqual((ROOT/name).read_bytes(),(ROOT.parent/name).read_bytes())
    def test_offline(self):
        with patch('studio_cli.plan_image') as request, patch('studio_cli.Image.open') as opened:
            with self.assertRaises(ValueError):prepare(Path('missing.jpg'),ROOT,dict(offline=True))
            with self.assertRaises(ValueError):prepare(Path('missing.jpg'),ROOT,{})
            request.assert_not_called()
            opened.assert_not_called()

if __name__=='__main__':unittest.main()

