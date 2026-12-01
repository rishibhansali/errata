"""Independent synthetic layout expectations exercised against the real engine."""
from copy import deepcopy
import json
from pathlib import Path
import random

import pytest

from errata.grouping import group_page


CASES = sorted((Path(__file__).parent / 'fixtures' / 'grouping').glob('*.json'))


@pytest.mark.parametrize('path', CASES, ids=lambda path: path.stem)
def test_original_layout_source_membership_and_separation(path):
    case = json.loads(path.read_text())
    page = case['page']
    original = deepcopy(page)
    result = group_page(page)
    assert page == original
    assert result['review_status'] == 'unreviewed'
    assert 'inferred_layout' in result['warnings']
    sources = {r['region_id']: r for r in page['regions']}
    seen = []
    for unit in result['units']:
        assert unit['review_status'] == 'unreviewed'
        assert unit['display_text'] == unit['retrieval_text']
        text = unit['retrieval_text']
        assert 0 < len(text) <= 1000
        offset, members = 0, []
        for span in unit['members']:
            assert span['start'] == offset < span['end'] <= len(text)
            actual = text[span['start']:span['end']]
            if span['operation'] == 'copied':
                assert span['region_ids']
                assert actual == ''.join(sources[r]['text'] for r in span['region_ids'])
                members.extend(span['region_ids'])
            else:
                assert span['region_ids'] == []
                assert actual == {'inserted_space': ' ', 'inserted_newline': '\n'}[span['operation']]
            offset = span['end']
        assert offset == len(text)
        assert members
        for left, right in case['expected']['must_not_share_unit']:
            assert not {left, right} <= set(members), (case['name'], text)
        boxes = [sources[r]['bbox'] for r in members]
        assert unit['bbox'] == [min(b[0] for b in boxes), min(b[1] for b in boxes),
                                max(b[2] for b in boxes), max(b[3] for b in boxes)]
        seen.extend(members)
    assert sorted(seen) == sorted(sources)
    shuffled = deepcopy(page)
    random.Random(2941).shuffle(shuffled['regions'])
    assert group_page(shuffled) == result
    shuffled['regions'].reverse()
    assert group_page(shuffled) == result
    if not sources:
        assert result['units'] == []


def test_plain_prose_forms_useful_words_with_explicit_spaces():
    page = json.loads((CASES[0].parent / 'plain_prose.json').read_text())['page']
    result = group_page(page)
    texts = [u['retrieval_text'] for u in result['units']]
    assert any('Read slowly.' in text for text in texts)
    assert any('Keep notes.' in text for text in texts)
    assert any(s['operation'] == 'inserted_space' for u in result['units'] for s in u['members'])
