import json
from uuid import UUID

import psycopg
import pytest

from errata import grouping_cli


V, P, E, R = [str(UUID(int=n)) for n in range(1, 5)]
ARGS = ['--version-id', V, '--page-number', '1']


class Connection:
    def __init__(self, page=True, mismatch=False):
        self.page = page
        self.mismatch = mismatch
        self.queries = []

    def execute(self, sql, params=None):
        self.queries.append((sql, params))
        return self

    def fetchone(self):
        if 'count(*)' in self.queries[-1][0]:
            return dict(region_count=1, text_chars=5, largest_text=5, largest_box=20)
        if not self.page:
            return None
        return dict(version_id=V, page_id=P, extraction_run_id=E, page_number=1,
                    width_pt=100., height_pt=100.)

    def fetchall(self):
        return [dict(region_id=R, extraction_run_id=V if self.mismatch else E,
                     text='−5 µA', bbox=[.1, .1, .4, .2], kind='text')]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def test_cli_success_read_only_canonical(monkeypatch, capsys):
    conn = Connection()
    monkeypatch.setattr(grouping_cli.db, 'connect', lambda settings: conn)
    assert grouping_cli.main(ARGS) == 0
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    assert out['units'][0]['display_text'] == '−5 µA'
    assert out['extraction_run_id'] == E
    assert captured.err == ''
    assert captured.out == json.dumps(out, sort_keys=True, separators=(',', ':'), ensure_ascii=False) + '\n'
    assert 'READ ONLY' in conn.queries[0][0]
    assert 'REPEATABLE READ' in conn.queries[0][0]
    assert conn.queries[1][1] == (V, 1)
    assert all(sql.lstrip().split()[0] in {'SET', 'SELECT'} for sql, _ in conn.queries)


@pytest.mark.parametrize('missing,mismatch', [(True, False), (False, True)])
def test_missing_or_inconsistent_evidence(monkeypatch, capsys, missing, mismatch):
    monkeypatch.setattr(grouping_cli.db, 'connect', lambda settings: Connection(not missing, mismatch))
    assert grouping_cli.main(ARGS) != 0
    assert capsys.readouterr().out == ''


def test_database_failure_safe(monkeypatch, capsys):
    def fail(settings):
        raise psycopg.OperationalError('postgres://secret:password@host source text')
    monkeypatch.setattr(grouping_cli.db, 'connect', fail)
    assert grouping_cli.main(ARGS) != 0
    output = capsys.readouterr()
    assert output.out == ''
    assert 'secret' not in output.err and 'source text' not in output.err


@pytest.mark.parametrize('args', [[], ['--version-id', 'secret'],
    ['--version-id', V, '--page-number', '0'],
    ['--version-id', V, '--page-number', 'secret']])
def test_bad_arguments(args, capsys):
    assert grouping_cli.main(args) != 0
    output = capsys.readouterr()
    assert output.out == ''
    assert 'secret' not in output.err


def test_cli_rejects_large_content_before_fetch(monkeypatch, capsys):
    class LargeConnection(Connection):
        def fetchone(self):
            if 'count(*)' in self.queries[-1][0]:
                return dict(region_count=100, text_chars=1000001, largest_text=1000, largest_box=20)
            return super().fetchone()

        def fetchall(self):
            pytest.fail('oversized evidence materialized')
    monkeypatch.setattr(grouping_cli.db, 'connect', lambda settings: LargeConnection())
    assert grouping_cli.main(ARGS) != 0
    assert capsys.readouterr().out == ''
