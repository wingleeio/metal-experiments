import unittest
from surface.relay import packets, run


class Handoff(unittest.TestCase):
    def test_interrupted_packets_and_endpoint(self):
        trace = packets.selected([("interrupt", list(packets.grid("interrupt")))])
        rows = trace["interrupt"]
        self.assertEqual(sum(r["H"]["keys"] > 1 for r in rows), 8)
        self.assertTrue(all(r["H"]["q"] == r["reference"] for r in rows))
        self.assertTrue(any(r["B"]["keys"] and not r["H"]["keys"] for r in rows))
        self.assertTrue(all(not r["packet"][5] for r in rows))
        for x in rows:
            if not x["packet"][4] & 1:
                self.assertEqual(x["H"]["q"], x["packet"][3])
                self.assertFalse(x["H"]["more"])

    def test_no_new_input_to_inactive_app(self):
        data = packets.selected([("withheld", list(packets.grid("continuous", 50, overlap=True)))])
        blocked = [r for r in data["withheld"] if r["blocked"]]
        self.assertTrue(blocked and any(r["H"]["seen"] != r["idx"] for r in blocked))
        self.assertFalse(any(r[k]["keys"] for r in blocked for k in "BH"))

    def test_equal_composition(self):
        tapes = run.inputs()
        self.assertEqual(packets.simple(tapes["B"]), packets.simple(tapes["H"]))
        self.assertNotEqual(packets.encode(tapes["B"]), packets.encode(tapes["H"]))
        self.assertGreater(
            sum(r[-1] != 0 for r in tapes["B"][1]), sum(r[-1] != 0 for r in tapes["H"][1])
        )
        order = list(run.schedule())
        self.assertEqual(len(order), 16)
        self.assertEqual(sum(k == "B" for _, k, _ in order[::2]), 4)
        self.assertEqual(len(set(phase for _, _, phase in order)), 8)
