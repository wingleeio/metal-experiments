from pathlib import Path
import sys
import unittest
import copy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'lab'))
from score import power, path, displacement, judge

class TestScoring(unittest.TestCase):
    def test_power(self):
        def s(a,b,e): return dict(start=a,end=b,gpu_mj=e,alt_gpu_mj=0,cpu_mj=1,dram_mj=2)
        r=power([s(-.1,.05,9000),s(.05,.55,50),s(.55,.95,40),s(.95,1.1,9000)],0,1)
        self.assertAlmostEqual(r['gpu_mw'],100)
        self.assertNotIn('alt_gpu_mw',r)
        with self.assertRaises(ValueError): power([s(.2,.7,40)],0,1)
        with self.assertRaises(ValueError): power([s(0,.5,1),s(.6,1,2)],0,1)
    def test_path(self):
        self.assertAlmostEqual(path(0,500,True),0)
        self.assertEqual(path(.818,600,True),path(.967,600,True))
        self.assertAlmostEqual(path(.3,120,True),path(1.5,120,True))
        self.assertEqual(path(1.93,600,True),0)
        self.assertEqual(displacement(1,3071),2)
        self.assertEqual(displacement(3071,1),-2)

if __name__=='__main__': unittest.main()
