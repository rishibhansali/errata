"""Validate independently authored inputs, without importing the grouping engine.

These checks catch lost cases, broken references and corrupted geometry. Actual
membership behavior must be checked by the coordinator against the real grouper.
"""

import json
import math
from pathlib import Path
from uuid import UUID

import pytest


FIXTURES = Path(__file__).parent / "fixtures" / "grouping"
CASES = (
    "plain_prose", "two_columns", "table_gaps", "overlaps", "ligatures",
    "numerical_symbols", "wrapped_hyphen", "rotated_cropped", "empty_page",
    "boundary_boxes",
)


def load_case(name):
    path = FIXTURES / f"{name}.json"
    assert path.is_file(), f"Missing original geometry fixture: {name}"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", CASES)
def test_fixture_contract_and_source_references(name):
    case = load_case(name)
    assert case["name"] == name
    assert case["description"].strip()
    assert case["provenance"] == {
        "origin": "original_handcrafted_geometry",
        "review_status": "unreviewed",
        "vendor_content": False,
    }
    page = case["page"]
    for key in ("version_id", "page_id", "extraction_run_id"):
        assert str(UUID(page[key])) == page[key]
    assert type(page["page_number"]) is int and page["page_number"] > 0
    for key in ("width_pt", "height_pt"):
        assert type(page[key]) in (int, float)
        assert math.isfinite(page[key]) and page[key] > 0
    assert page["width_pt"] != page["height_pt"], "Exercise non-square pages"
    regions = page["regions"]
    assert isinstance(regions, list)
    assert bool(regions) == (name != "empty_page")
    ids = [region["region_id"] for region in regions]
    assert len(ids) == len(set(ids))
    for region in regions:
        assert str(UUID(region["region_id"])) == region["region_id"]
        assert region["kind"] == "text"
        assert isinstance(region["text"], str) and region["text"]
        box = region["bbox"]
        assert len(box) == 4
        assert all(type(v) in (int, float) and math.isfinite(v) for v in box)
        x0, y0, x1, y1 = box
        assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
    expected = case["expected"]
    # Pin every original token, including repeats; no lossy Unicode conversion.
    assert expected["must_preserve_tokens"] == [r["text"] for r in regions]
    pairs = expected["must_not_share_unit"]
    assert isinstance(pairs, list)
    seen = set()
    for pair in pairs:
        assert len(pair) == 2 and pair[0] != pair[1]
        assert set(pair) <= set(ids)
        assert frozenset(pair) not in seen
        seen.add(frozenset(pair))
    if name in ("two_columns", "table_gaps", "overlaps", "boundary_boxes"):
        assert pairs, "Adversarial separation case needs explicit witnesses"


def test_fixture_identities_are_unique_across_pages():
    cases = [load_case(name) for name in CASES]
    identities = [
        identity
        for case in cases
        for identity in (
            case["page"]["version_id"], case["page"]["page_id"],
            case["page"]["extraction_run_id"],
            *(r["region_id"] for r in case["page"]["regions"]),
        )
    ]
    assert len(identities) == len(set(identities))


def test_special_source_tokens_and_coordinate_edges_are_present():
    symbols = load_case("numerical_symbols")["expected"]["must_preserve_tokens"]
    assert {"−", "-", "µ", "μ", "≤", "≥", "²", "5", "A"} <= set(symbols)
    ligatures = load_case("ligatures")["expected"]["must_preserve_tokens"]
    assert {"fi", "ﬁ", "e\u0301"} <= set(ligatures)
    assert "-" in load_case("wrapped_hyphen")["expected"]["must_preserve_tokens"]
    boxes = [r["bbox"] for r in load_case("boundary_boxes")["page"]["regions"]]
    assert any(b[0] == 0 and b[1] == 0 for b in boxes)
    assert any(b[2] == 1 and b[3] == 1 for b in boxes)
