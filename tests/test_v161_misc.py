"""1.6.1 small fixes: entities in a planner's words never reach the page as "&amp;"."""

from roundtable.harness import plandoc


def test_a_planners_entities_become_letters_once():
    doc = plandoc.doc_from_submission({"title": "Willow &amp; Wick: cozy farm adventure",
                                       "summary": "A farm &lt;small&gt; and cosy",
                                       "decisions": [{"question": "2D &amp; 3D?", "options": ["2D &amp; flat", "3D"]}]},
                                      "a farm game", 0)
    assert doc["title"] == "Willow & Wick: cozy farm adventure"
    assert doc["summary"] == "A farm <small> and cosy"
    assert doc["decisions"][0]["question"] == "2D & 3D?" and doc["decisions"][0]["options"][0]["label"] == "2D & flat"
    assert plandoc.short_title("Salt &amp; Pepper") == "Salt & Pepper"
    assert plandoc.short_title("Tom & Jerry") == "Tom & Jerry"  # a plain "&" stays
