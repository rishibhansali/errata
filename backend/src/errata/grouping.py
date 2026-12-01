"""Bounded, deterministic, unreviewed derivations of immutable page evidence."""
import hashlib
import json
import math
from statistics import median
from uuid import UUID, NAMESPACE_URL, uuid5


ALGORITHM_VERSION = 'geometry-1'
DEFAULT_CONFIG = {
    'max_regions': 100000, 'max_unit_chars': 1000, 'max_total_chars': 1000000,
    'max_active_regions': 128, 'line_center_height': 0.25,
    'space_gap_height': 0.2, 'max_gap_height': 0.75,
    'paragraph_gap_height': 0.5, 'paragraph_align_height': 0.25,
    'min_paragraph_chars': 3,
}


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def _hash(value):
    return hashlib.sha256(canonical_json(value).encode('utf-8')).hexdigest()


def _number(value):
    try:
        valid = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError('invalid finite number')
    return float(value)


def _uuid(value):
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError('invalid UUID')
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError('invalid UUID') from None
    return value


def _config(config):
    if config is not None and not isinstance(config, dict):
        raise ValueError('invalid configuration')
    if config and config.keys() - DEFAULT_CONFIG.keys():
        raise ValueError('unknown configuration key')
    result = DEFAULT_CONFIG | (config or {})
    for key, value in result.items():
        if key == 'min_paragraph_chars':
            if type(value) is not int or not 3 <= value <= 1000:
                raise ValueError('invalid paragraph minimum')
        elif key.startswith('max_') and key != 'max_gap_height':
            if type(value) is not int or not 1 <= value <= DEFAULT_CONFIG[key]:
                raise ValueError('invalid resource limit')
        elif not 0 < _number(value) <= DEFAULT_CONFIG[key]:
            raise ValueError('invalid geometry threshold')
        else:
            result[key] = float(value)
    if result['space_gap_height'] > result['max_gap_height']:
        raise ValueError('inconsistent gap thresholds')
    return result


def _evidence(page, config):
    try:
        result = {key: _uuid(page[key]) for key in ('version_id', 'page_id', 'extraction_run_id')}
        number = page['page_number']
        if type(number) is not int or not 1 <= number <= 2147483647:
            raise ValueError('invalid page number')
        result['page_number'] = number
        for key in ('width_pt', 'height_pt'):
            value = _number(page[key])
            if not 0.000001 <= value <= 1000000:
                raise ValueError('invalid page dimensions')
            result[key] = value
        regions = page['regions']
        if not isinstance(regions, list) or len(regions) > config['max_regions']:
            raise ValueError('invalid region count')
        seen, copied, total = set(), [], 0
        for r in regions:
            rid = _uuid(r['region_id'])
            identity = UUID(rid)
            text = r['text']
            if identity in seen or r['kind'] != 'text':
                raise ValueError('duplicate identity or unsupported kind')
            if not isinstance(text, str) or not 1 <= len(text) <= config['max_unit_chars']:
                raise ValueError('invalid token length')
            total += len(text)
            if total > config['max_total_chars']:
                raise ValueError('text budget exceeded')
            text.encode('utf-8')
            bbox = r['bbox']
            if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                raise ValueError('invalid box')
            box = [_number(v) for v in bbox]
            if not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
                raise ValueError('invalid box')
            seen.add(identity)
            copied.append(dict(region_id=rid, text=text, bbox=box, kind='text'))
        result['regions'] = sorted(copied, key=lambda r: r['region_id'])
        return result
    except (KeyError, TypeError, UnicodeError, OverflowError):
        raise ValueError('invalid page evidence') from None


def _box_union(regions):
    return [min(r['bbox'][0] for r in regions), min(r['bbox'][1] for r in regions),
            max(r['bbox'][2] for r in regions), max(r['bbox'][3] for r in regions)]


def group_page(page: dict, *, config: dict | None = None) -> dict:
    """Copy all source tokens exactly once; infer only explicit separators."""
    cfg = _config(config)
    evidence = _evidence(page, cfg)
    evidence_hash, config_hash = _hash(evidence), _hash(cfg)
    run_id = str(uuid5(NAMESPACE_URL, canonical_json([ALGORITHM_VERSION, evidence_hash, config_hash])))
    result = {key: value for key, value in evidence.items() if key not in ('regions', 'width_pt', 'height_pt')}
    result.update(schema_version=1, algorithm_version=ALGORITHM_VERSION, config=cfg,
                  config_sha256=config_hash, input_evidence_sha256=evidence_hash,
                  grouping_run_id=run_id, review_status='unreviewed',
                  warnings=['inferred_layout', 'orientation_unverified'], units=[])
    regions = evidence['regions']
    if not regions:
        return result
    width, height = evidence['width_pt'], evidence['height_pt']
    scale = median((r['bbox'][3]-r['bbox'][1])*height for r in regions)
    ordered = sorted(regions, key=lambda r: (r['bbox'][1], r['bbox'][0], r['region_id']))
    # Bounded sweep catches overlaps even across nominal line bands.
    active, overlaps = [], set()
    for r in ordered:
        x0, y0, x1, y1 = r['bbox']
        active = [a for a in active if a['bbox'][3] > y0]
        if len(active) >= cfg['max_active_regions']:
            raise ValueError('geometry comparison budget exceeded')
        for a in active:
            if min(x1, a['bbox'][2]) > max(x0, a['bbox'][0]):
                overlaps.update((r['region_id'], a['region_id']))
        active.append(r)
    # Anchor bands do not drift with each subsequent token.
    rows = []
    for r in sorted(regions, key=lambda r: ((r['bbox'][1]+r['bbox'][3])/2, r['bbox'][0], r['region_id'])):
        center = (r['bbox'][1]+r['bbox'][3])*height/2
        if not rows or center - rows[-1][0] > cfg['line_center_height']*scale:
            rows.append((center, []))
        rows[-1][1].append(r)
    lines = []
    for _, row in rows:
        row.sort(key=lambda r: (r['bbox'][0], r['bbox'][1], r['region_id']))
        segments, current = [], []
        for r in row:
            ambiguous = r['region_id'] in overlaps
            gap = (r['bbox'][0]-current[-1]['bbox'][2])*width if current else 0
            if current and (ambiguous or current[-1]['region_id'] in overlaps or gap > cfg['max_gap_height']*scale):
                segments.append(current)
                current = []
            current.append(r)
        if current:
            segments.append(current)
        for segment in segments:
            warning = ['inferred_layout', 'orientation_unverified']
            if len(segments) > 1:
                warning.append('segmented_row')
            if any(r['region_id'] in overlaps for r in segment):
                warning.append('overlapping_geometry')
            short = sum(len(r['text']) for r in segment) < cfg['min_paragraph_chars']
            if short:
                warning.append('short_line_isolated')
            lines.append((segment, warning, not short and len(segments) == 1
                          and not overlaps.intersection(r['region_id'] for r in segment)))
    units = []
    previous = None
    for line, warnings, eligible in lines:
        box = _box_union(line)
        join = False
        if previous and eligible and previous[1]:
            prev = previous[0]
            gap = (box[1]-prev[3])*height
            align = max(abs(box[0]-prev[0]), abs(box[2]-prev[2]))*width
            join = 0 < gap <= cfg['paragraph_gap_height']*scale and align <= cfg['paragraph_align_height']*scale
        if not join:
            units.append(dict(parts=[], regions=[], warnings=set(warnings), length=0))
        for index, r in enumerate(line):
            unit = units[-1]
            separator = '\n' if index == 0 and join else ''
            if index and (r['bbox'][0]-line[index-1]['bbox'][2])*width >= cfg['space_gap_height']*scale:
                if not line[index-1]['text'][-1].isspace() and not r['text'][0].isspace():
                    separator = ' '
            if unit['length'] + len(separator) + len(r['text']) > cfg['max_unit_chars']:
                units.append(dict(parts=[], regions=[], warnings=set(warnings) | {'unit_size_limit'}, length=0))
                unit = units[-1]
                separator = ''
            if separator:
                unit['parts'].append((separator, [], 'inserted_newline' if separator == '\n' else 'inserted_space'))
            unit['parts'].append((r['text'], [r['region_id']], 'copied'))
            unit['regions'].append(r)
            unit['warnings'].update(warnings)
            unit['length'] += len(separator) + len(r['text'])
        previous = (box, eligible)
    for unit in units:
        members, offset = [], 0
        for text, ids, operation in unit['parts']:
            members.append(dict(start=offset, end=offset+len(text), region_ids=ids, operation=operation))
            offset += len(text)
        text = ''.join(part[0] for part in unit['parts'])
        output = dict(display_text=text, retrieval_text=text, bbox=_box_union(unit['regions']),
                      members=members, warnings=sorted(unit['warnings']), review_status='unreviewed')
        output['unit_id'] = str(uuid5(UUID(run_id), canonical_json(output)))
        result['units'].append(output)
    result['warnings'] = sorted(set(result['warnings']).union(*(u['warnings'] for u in result['units'])))
    return result
