import unittest
from score import score_image, validate_panel


def box(x):
    return [[x,0],[x+10,0],[x+10,10],[x,10]]


class AdjudicationTest(unittest.TestCase):
    def test_misses_and_false_text_affect_recognition(self):
        truth = {"regions":[{"id":"one","points":box(0),"text":"₹20","legibility":"readable"},
                            {"id":"two","points":box(20),"text":"04/10","legibility":"readable"},
                            {"id":"three","points":box(40),"text":"","legibility":"illegible"}],
                 "fields":[{"kind":"MRP","region_ids":["one"]}]}
        result = {"detection_polygons":[box(0),box(40),box(60)],
                  "recognitions":[{"polygon":box(0),"text":"720"},{"polygon":box(40),"text":"ignored"},
                                  {"polygon":box(60),"text":"8"}],"elapsed_ms":100}
        scored=score_image(truth,result)
        self.assertEqual((scored["det_tp"],scored["det_fp"],scored["det_fn"]),(2,1,1))
        self.assertEqual((scored["char_edits"],scored["characters"]),(7,8))
        self.assertEqual(scored["numeric_correct"].get("all",0),0)
        self.assertEqual(scored["numeric_total"]["all"],2)
        self.assertEqual(scored["field_total"]["MRP"],1)

    def test_missing_adjudication_fails_closed(self):
        with self.assertRaisesRegex(ValueError,"complete full-image"):
            validate_panel({"image_id":"id"}, {"id":"id","source":{"size":[50,50]},"tasks":[{"id":"a"}]})


if __name__=="__main__":
    unittest.main()
