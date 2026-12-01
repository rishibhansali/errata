import copy
import random
from uuid import UUID

import pytest

from errata.grouping import group_page


def uid(n):
    return str(UUID(int=n))


def region(n, text, x, y=10, w=5, h=10):
    return dict(region_id=uid(n), text=text, bbox=[x/100, y/100, (x+w)/100, (y+h)/100], kind='text')


def page(regions):
    return dict(version_id=uid(1000), page_id=uid(1001), extraction_run_id=uid(1002),
                page_number=1, width_pt=100, height_pt=100, regions=regions)


def assert_members(result, source):
    texts = {r['region_id']: r['text'] for r in source['regions']}
    seen = []
    for unit in result['units']:
        assert unit['retrieval_text'] == unit['display_text']
        assert unit['review_status'] == 'unreviewed'
        offset = 0
        for member in unit['members']:
            assert member['start'] == offset
            span = unit['display_text'][offset:member['end']]
            if member['operation'] == 'copied':
                assert span == ''.join(texts[i] for i in member['region_ids'])
                seen.extend(member['region_ids'])
            else:
                assert member['region_ids'] == []
                assert span == {'inserted_space': ' ', 'inserted_newline': '\n'}[member['operation']]
            offset = member['end']
        assert offset == len(unit['display_text']) <= 1000
    assert sorted(seen) == sorted(texts)


def test_exact_symbols_spaces_and_determinism():
    p = page([region(1, '−5', 10), region(2, 'µA', 18), region(3, '≤²ﬁ-', 24)])
    original = copy.deepcopy(p)
    a = group_page(p)
    assert a['units'][0]['display_text'] == '−5 µA≤²ﬁ-'
    assert_members(a, p)
    random.Random(42).shuffle(p['regions'])
    assert group_page(p) == a
    assert sorted(p['regions'], key=lambda r: r['region_id']) == original['regions']


def test_newline_preserves_hyphen():
    p = page([region(1, 'hy-', 10, w=15), region(2, 'phen', 10, y=22, w=15)])
    out = group_page(p)
    assert out['units'][0]['display_text'] == 'hy-\nphen'
    assert_members(out, p)


def test_columns_and_overlaps_never_join():
    for rs in ([region(1, 'left', 5), region(2, 'right', 60)],
               [region(1, 'a', 10, w=15), region(2, 'b', 15)]):
        out = group_page(page(rs))
        assert len(out['units']) == 2
        assert out['warnings']
        assert_members(out, page(rs))


def test_physical_dimensions_control_gap():
    p = page([region(1, 'a', 10), region(2, 'b', 18)])
    assert len(group_page(p)['units']) == 1
    p['width_pt'] = 1000
    assert len(group_page(p)['units']) == 2


def test_identity_changes_and_empty():
    p = page([])
    a = group_page(p)
    assert a['units'] == []
    assert group_page(p, config={'max_unit_chars': 999})['grouping_run_id'] != a['grouping_run_id']
    p['width_pt'] = 101
    assert group_page(p)['grouping_run_id'] != a['grouping_run_id']


@pytest.mark.parametrize('change', [
    {'width_pt': float('nan')}, {'height_pt': 0}, {'page_number': True},
    {'page_id': 'bad'}, {'regions': [region(1, '', 10)]},
    {'regions': [region(1, 'a', -1)]}, {'regions': [region(1, 'a', 10, w=0)]},
    {'regions': [region(1, 'a', 10), region(1, 'b', 20)]},
    {'regions': [dict(region(1, 'a', 10), kind='image')]},
    {'regions': [region(1, 'x'*1001, 10)]},
])
def test_invalid_inputs(change):
    with pytest.raises(ValueError):
        group_page(dict(page([]), **change))


@pytest.mark.parametrize('config', [{'unknown': 1}, {'max_unit_chars': 0},
    {'max_regions': 100001}, {'space_gap_height': float('inf')}, {'max_unit_chars': True},
    {'max_gap_height': 10**1000}, {'min_paragraph_chars': 2}])
def test_invalid_config(config):
    with pytest.raises(ValueError):
        group_page(page([]), config=config)


def test_bounds_split_without_loss():
    p = page([region(i+1, 'abc', i*6) for i in range(10)])
    out = group_page(p, config={'max_unit_chars': 5})
    assert all(len(u['display_text']) <= 5 for u in out['units'])
    assert_members(out, p)
    with pytest.raises(ValueError):
        group_page(p, config={'max_regions': 5})


def test_vertical_and_cross_row_overlaps_are_isolated():
    p = page([region(1, 'tall', 10, h=30), region(2, 'a', 11, y=25)])
    out = group_page(p)
    assert len(out['units']) == 2
    assert all('overlapping_geometry' in u['warnings'] for u in out['units'])
    assert_members(out, p)


def test_unicode_whitespace_is_copied_not_replaced():
    p = page([region(1, 'a\t\u00a0', 10, w=10), region(2, 'b', 22)])
    out = group_page(p)
    assert_members(out, p)
    assert out['units'][0]['display_text'].startswith('a\t\u00a0')


def test_total_text_budget_and_dense_geometry_budget():
    p = page([region(1, 'abc', 10), region(2, 'def', 20)])
    with pytest.raises(ValueError):
        group_page(p, config={'max_total_chars': 5})
    p = page([region(i+1, 'a', 10) for i in range(130)])
    with pytest.raises(ValueError):
        group_page(p)


def test_vertical_character_stack_does_not_form_prose():
    p = page([region(1, 'A', 10), region(2, 'B', 10, y=22), region(3, 'C', 10, y=34)])
    out = group_page(p)
    assert len(out['units']) == 3
    assert 'short_line_isolated' in out['warnings']


@pytest.mark.parametrize('change', [{'regions': None}, {'regions': [None]},
    {'regions': [region(1, '\ud800', 10)]}, {'width_pt': 10**1000}])
def test_malformed_data_always_value_error(change):
    with pytest.raises(ValueError):
        group_page(dict(page([]), **change))


def test_config_can_require_longer_lines_for_paragraphs():
    p = page([region(1, 'hy-', 10, w=15), region(2, 'phen', 10, y=22, w=15)])
    assert len(group_page(p, config={'min_paragraph_chars': 5})['units']) == 2
