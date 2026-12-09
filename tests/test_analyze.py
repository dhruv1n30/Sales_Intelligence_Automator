"""Smoke check for POST /api/v1/analyze (+ sqlite storage) with Gemini stubbed out.

Run: python -m tests.test_analyze
"""

import tempfile

from pathlib import Path

from fastapi.testclient import TestClient
from google.genai.errors import APIError

from app.main import app
from app.services import storage
from app.core.config import settings
from app.api.v1.endpoints import leads
from app.models.sales_brief import SalesBrief

BRIEF = SalesBrief(
    company_overview='Sells to businesses.',
    is_b2b_lead=True,
    qualification_reason='Sells to businesses.',
    sales_questions=['a', 'b', 'c'],
)
# What the model returns when it finds nothing about the company: every descriptive field empty.
EMPTY = SalesBrief(
    is_b2b_lead=False, qualification_reason='Company not found.', sales_questions=['N/A'] * 3
)
_calls: dict[str, int] = {}


async def fake_analyze_lead(lead: str) -> SalesBrief:
    if lead == 'empty':
        return EMPTY
    if lead == 'flip':  # found on the first run, nothing found on the second
        _calls[lead] = _calls.get(lead, 0) + 1
        return BRIEF if _calls[lead] == 1 else EMPTY
    if lead == 'quota':
        raise APIError(
            429, {'error': {'code': 429, 'status': 'RESOURCE_EXHAUSTED', 'message': 'quota hit'}}
        )
    if lead == 'bad':
        raise ValueError('boom')
    return BRIEF


def test_analyze():
    leads.analyze_lead = fake_analyze_lead
    with tempfile.TemporaryDirectory() as tmp:
        # A directory that does not exist yet: startup must create it and the db file.
        settings.DB_PATH = str(Path(tmp) / 'data' / 'sqlite.db')
        with TestClient(app) as client:  # entering the context runs the app lifespan
            assert Path(settings.DB_PATH).is_file(), 'sqlite.db was not auto-created'

            r = client.post('/api/v1/analyze', json={'leads': ['ok', 'quota', 'bad']})
            assert r.status_code == 200, r.text
            ok, quota, bad = r.json()
            assert ok['status'] == 'success' and ok['brief']['is_b2b_lead'] is True
            assert quota == {
                'lead': 'quota',
                'status': 'error',
                'brief': None,
                'error': '429 RESOURCE_EXHAUSTED: quota hit',
            }
            assert bad['status'] == 'error' and bad['error'] == 'ValueError: boom'

            client.post('/api/v1/analyze', json={'leads': ['ok']})  # re-run: overwrite, no dupe
            saved = client.get('/api/v1/results').json()['items']

        # Only the successful lead is stored, once.
        assert [s['lead'] for s in saved] == ['ok']
        assert saved[0]['brief']['is_b2b_lead'] is True and saved[0]['updated_at']


def test_unresearched_not_saved():
    leads.analyze_lead = fake_analyze_lead
    with tempfile.TemporaryDirectory() as tmp:
        settings.DB_PATH = str(Path(tmp) / 'sqlite.db')
        with TestClient(app) as client:

            def post(*names):
                return client.post('/api/v1/analyze', json={'leads': list(names)}).json()

            def saved():
                return client.get('/api/v1/results').json()['items']

            # Nothing found: reported with the model's reason, no brief, nothing stored.
            assert post('empty') == [
                {'lead': 'empty', 'status': 'unresearched', 'brief': None, 'error': 'Company not found.'}
            ]
            assert saved() == []

            # A later "nothing found" must not overwrite the good brief saved earlier.
            assert post('flip')[0]['status'] == 'success'
            assert post('flip')[0]['status'] == 'unresearched'
            assert [s['lead'] for s in saved()] == ['flip']
            assert saved()[0]['brief']['company_overview'] == 'Sells to businesses.'


def test_results_pagination():
    with tempfile.TemporaryDirectory() as tmp:
        settings.DB_PATH = str(Path(tmp) / 'sqlite.db')
        with TestClient(app) as client:
            for i in range(1, 6):  # lead1..lead5; odd ones are B2B; saved newest-first = lead5 first
                storage.save(
                    f'lead{i}',
                    SalesBrief(
                        company_overview='Turf installer' if i == 2 else None,
                        is_b2b_lead=i % 2 == 1,
                        qualification_reason='r',
                        sales_questions=['a', 'b', 'c'],
                    ),
                )

            def get(**params):
                return client.get('/api/v1/results', params=params).json()

            def names(page):
                return [s['lead'] for s in page['items']]

            p = get(limit=2)
            assert names(p) == ['lead5', 'lead4']
            assert (p['total'], p['saved'], p['b2b']) == (5, 5, 3)
            assert names(get(limit=2, skip=2)) == ['lead3', 'lead2']
            assert names(get(limit=2, skip=4)) == ['lead1']
            assert get(skip=9)['items'] == []  # past the end: an empty page, not an error

            b = get(b2b='true', limit=2)  # filter applies before paging; counts ignore the filter
            assert names(b) == ['lead5', 'lead3'] and b['total'] == 3 and b['saved'] == 5
            assert get(b2b='false')['total'] == 2

            assert names(get(q='TURF')) == ['lead2']  # case-insensitive, searches brief fields
            assert get(q='lead')['total'] == 5  # and the lead text itself
            assert get(q='%')['total'] == 0  # a literal character, not a wildcard

            assert client.get('/api/v1/results', params={'limit': 0}).status_code == 422


if __name__ == '__main__':
    test_analyze()
    test_unresearched_not_saved()
    test_results_pagination()
    print('ok')
