"""Read one explicit immutable page; emit unreviewed canonical JSON."""
import argparse
import sys
from uuid import UUID

import psycopg

from errata import db
from errata.grouping import DEFAULT_CONFIG, canonical_json, group_page
from errata.settings import Settings


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError('invalid arguments')


def load_page(settings, version_id, page_number):
    with db.connect(settings) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        page = conn.execute('''
            SELECT p.id AS page_id, p.version_id, p.page_number, p.width_pt,
                   p.height_pt, e.id AS extraction_run_id
            FROM pages p JOIN extraction_runs e ON e.version_id = p.version_id
            WHERE p.version_id = %s AND p.page_number = %s
            ''', (version_id, page_number)).fetchone()
        if page is None:
            raise ValueError('page unavailable')
        budget = conn.execute('''
            SELECT count(*) AS region_count,
                   coalesce(sum(length(text)), 0) AS text_chars,
                   coalesce(max(length(text)), 0) AS largest_text,
                   coalesce(max(octet_length(bbox::text)), 0) AS largest_box
            FROM regions WHERE page_id = %s AND kind = 'text'
            ''', (page['page_id'],)).fetchone()
        if (budget['region_count'] > DEFAULT_CONFIG['max_regions']
                or budget['text_chars'] > DEFAULT_CONFIG['max_total_chars']
                or budget['largest_text'] > DEFAULT_CONFIG['max_unit_chars']
                or budget['largest_box'] > 256):
            raise ValueError('page evidence budget exceeded')
        regions = conn.execute('''
            SELECT id AS region_id, extraction_run_id, kind, bbox,
                   CASE WHEN octet_length(text) <= 4000 THEN text ELSE NULL END AS text
            FROM regions WHERE page_id = %s AND kind = 'text'
            ORDER BY id LIMIT %s
            ''', (page['page_id'], DEFAULT_CONFIG['max_regions']+1)).fetchall()
        if len(regions) > DEFAULT_CONFIG['max_regions']:
            raise ValueError('region budget exceeded')
        for r in regions:
            if r['extraction_run_id'] != page['extraction_run_id']:
                raise ValueError('inconsistent extraction membership')
            r['region_id'] = str(r['region_id'])
            del r['extraction_run_id']
        for key in ('version_id', 'page_id', 'extraction_run_id'):
            page[key] = str(page[key])
        page['regions'] = regions
    return page


def main(argv=None):
    parser = SafeParser(description=__doc__)
    parser.add_argument('--version-id', required=True)
    parser.add_argument('--page-number', required=True, type=int)
    try:
        args = parser.parse_args(argv)
        version_id = str(UUID(args.version_id))
        if not 1 <= args.page_number <= 2147483647:
            raise ValueError('invalid page number')
        result = group_page(load_page(Settings(), version_id, args.page_number))
        print(canonical_json(result))
        return 0
    except (ValueError, TypeError, psycopg.Error):
        print('Grouping failed: invalid arguments, evidence, configuration, or unavailable database.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
