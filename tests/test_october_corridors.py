import sys
import unittest
from pathlib import Path
from shapely.geometry import LineString
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from october_corridors import norm,matches,coverage,intersections,find_old_crossing,clustered_junctions,closest_junction_pairs,landmark_points,roundabout_junctions,metric,source_junction_evidence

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

    def test_junction_pair_order(self):
        line=LineString([(0,0),(1000,0)])
        pairs=closest_junction_pairs(line,[(1,(800,0))],[(2,(200,0))])
        self.assertEqual(len(pairs),1)
        self.assertTrue(pairs[0]["reverse"])
        self.assertEqual(pairs[0]["start"],(200,0))
    def test_named_landmark_requires_geographic_tag(self):
        data={"elements":[{"type":"node","lat":4.44,"lon":-75.2,"tags":{"name":"Jordán etapa 9","place":"neighbourhood"}},
                          {"type":"node","lat":4.45,"lon":-75.21,"tags":{"name":"Jordán etapa 9"}}]}
        self.assertEqual(len(landmark_points(data,r"jordan.*9")),1)

    def test_roundabout_requires_both_named_roads(self):
        coords=[(-75.2,4.44),(-75.2001,4.44),(-75.2001,4.4401),(-75.2,4.44)]
        p=[metric(x) for x in coords]
        w={"id":123,"tags":{"junction":"roundabout"},"geometry":[{"lon":x,"lat":y} for x,y in coords]}
        roads={"avenida ambala":[(1,{},LineString([p[0],p[1]]))],"calle 69":[(2,{},LineString([p[1],p[2]]))]}
        self.assertEqual(len(roundabout_junctions({"elements":[w]},roads)),1)
        roads["calle 69"]=[(2,{},LineString([(p[0][0]+500,p[0][1]),(p[1][0]+500,p[1][1])]))]
        self.assertEqual(roundabout_junctions({"elements":[w]},roads),[])

    def test_airport_road_aliases(self):
        self.assertTrue(matches("Vía al Aeropuerto","via aeropuerto"))
        self.assertTrue(matches("Calle 145 Variante","calle 145"))
        self.assertFalse(matches("Calle 145A","calle 145"))

    def test_legal_street_aliases(self):
        self.assertTrue(matches("Carrera 2 A Versalles","carrera 2a"))
        self.assertTrue(matches("Av. Santa Elena","avenida santa helena"))
        self.assertFalse(matches("Carrera 2","carrera 2a"))
