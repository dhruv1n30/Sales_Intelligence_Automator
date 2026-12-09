"""Smoke check for POST /api/v1/analyze (+ sqlite storage) with Gemini stubbed out.

Run: python -m tests.test_analyze
"""

import tempfile

from pathlib import Path

from fastapi.testclient import TestClient
from google.genai.errors import APIError

from app.main import app
from app.core.config import settings
from app.api.v1.endpoints import leads
from app.models.sales_brief import SalesBrief

BRIEF = SalesBrief(
    is_b2b_lead=True, qualification_reason='Sells to businesses.', sales_questions=['a', 'b', 'c']
)


async def fake_analyze_lead(lead: str) -> SalesBrief:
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
            saved = client.get('/api/v1/results').json()

        # Only the successful lead is stored, once.
        assert [s['lead'] for s in saved] == ['ok']
        assert saved[0]['brief']['is_b2b_lead'] is True and saved[0]['updated_at']


if __name__ == '__main__':
    test_analyze()
    print('ok')
