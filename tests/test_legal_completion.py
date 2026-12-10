import sys
import unittest
from pathlib import Path
from shapely.geometry import Point,LineString
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from legal_completion import canonical,aliases,close_pairs,chain_options,anchor_choices,ordered_progress,geographic_stop_labels,metric

class LegalCompletionTests(unittest.TestCase):
    def test_exact_suffix(self):
        self.assertTrue(aliases("Carrera 11 C","carrera 11c"))
        self.assertFalse(aliases("Carrera 11","carrera 11c"))
        self.assertTrue(aliases("Avenida del Jordán","avenida jordan"))
    def test_connector_keeps_both_actual_road_points(self):
        roads={"a":[(1,{1:(0,0),2:(100,0)},LineString([(0,0),(100,0)]))],
               "b":[(2,{3:(120,0),4:(120,100)},LineString([(120,0),(120,100)]))]}
        pairs=close_pairs(roads,"a","b",LineString([(0,0),(150,100)]))
        self.assertEqual(len(pairs),1)
        self.assertEqual(pairs[0][0].distance(pairs[0][1]),20)
    def test_source_anchor_must_be_on_legal_road(self):
        source=LineString([(0,0),(1000,0)])
        self.assertEqual(anchor_choices(source,LineString([(0,200),(1000,200)]),Point(500,200),"start"),[])
        self.assertTrue(anchor_choices(source,LineString([(0,0),(1000,0)]),Point(500,0),"start"))
    def test_ordered_repeated_intersection(self):
        line=LineString([(0,0),(100,0),(100,100),(0,100),(0,0),(0,-100)])
        d=ordered_progress(line,[Point(0,0),Point(100,100),Point(0,0),Point(0,-100)],limit=2)
        self.assertEqual(d,[0,200,400,500])
    def test_ambiguous_street_label_not_guessed(self):
        p=metric((-75.2,4.44))
        roads=[(1,["Calle 1"],{},LineString([(p[0]-100,p[1]),(p[0]+100,p[1])])),
               (2,["Carrera 2"],{},LineString([(p[0],p[1]-100),(p[0],p[1]+100)]))]
        tables={"stops.txt":[{"stop_id":"x","stop_name":"Marcador De Local Sem Titulo","stop_lon":"-75.2","stop_lat":"4.44"}]}
        labels,unresolved=geographic_stop_labels(tables,roads,{"elements":[]})
        self.assertEqual(labels,[])
        self.assertEqual(unresolved,["x"])
        labels,unresolved=geographic_stop_labels(tables,roads[:1],{"elements":[]})
        self.assertEqual(labels[0]["stop_name"],"Paradero en Calle 1")
        self.assertEqual(unresolved,[])
