import sys
import unittest
from pathlib import Path
from shapely.geometry import LineString
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from october_corridors import norm,matches,coverage,intersections,find_old_crossing,clustered_junctions

class CorridorTests(unittest.TestCase):
    def test_exact_street_names(self):
        self.assertTrue(matches("Carrera Quinta","carrera 5"))
        self.assertTrue(matches("Avenida Quinta","carrera 5"))
        self.assertTrue(matches("Avenida Carrera Quinta","carrera 5"))
        self.assertTrue(matches("Cl. 15","calle 15"))
        self.assertFalse(matches("Calle 150","calle 15"))
        self.assertFalse(matches("Calle 15A","calle 15"))
    def test_shared_osm_nodes_not_coordinate_guess(self):
        roads={"a":[(1,{10:(0,0),11:(1,0)},LineString([(0,0),(1,0)]))],
               "b":[(2,{10:(0,0),12:(0,1)},LineString([(0,0),(0,1)]))]}
        self.assertEqual(intersections(roads,"a","b"),[(10,(0,0))])
    def test_near_named_divided_road_and_cluster(self):
        roads={"a":[(1,{10:(0,0),11:(100,0)},LineString([(0,0),(100,0)]))],
               "b":[(2,{12:(50,5),13:(50,100)},LineString([(50,5),(50,100)]))]}
        nodes=intersections(roads,"a","b")
        self.assertEqual(len(nodes),1)
        self.assertEqual(nodes[0][1],(50,2.5))
        self.assertEqual(len(clustered_junctions([(1,(0,0)),(2,(8,8)),(3,(100,0))])),2)
    def test_old_crossing_unique(self):
        def way(i,ns):
            return (i,ns,LineString(list(ns.values())))
        roads={"calle 16":[way(1,{1:(0,0),2:(300,0)})],
               "calle 15":[way(2,{3:(0,80),4:(300,80)})],
               "carrera 1":[way(3,{1:(0,0),3:(0,80)})],
               "carrera 5":[way(4,{2:(300,0),4:(300,80)})]}
        old=LineString([(0,-150),(0,0),(300,0),(300,-150)])
        match=find_old_crossing(old,roads)
        self.assertIsNotNone(match)
        self.assertEqual(match["via"],[(0,80),(300,80)])
        self.assertIsNone(find_old_crossing(LineString([(0,-150),(0,-100),(300,-100)]),roads))
    def test_named_road_coverage(self):
        self.assertEqual(coverage(LineString([(0,0),(100,0)]),LineString([(0,0),(100,0)])),1)
        self.assertEqual(coverage(LineString([(0,100),(100,100)]),LineString([(0,0),(100,0)])),0)
