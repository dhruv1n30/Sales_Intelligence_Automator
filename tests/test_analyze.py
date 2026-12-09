"""Smoke check for POST /api/v1/analyze with Gemini stubbed out. Run: python -m tests.test_analyze"""

from fastapi.testclient import TestClient
from google.genai.errors import APIError

from app.main import app
from app.models.sales_brief import SalesBrief
from app.api.v1.endpoints import leads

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
    r = TestClient(app).post('/api/v1/analyze', json={'leads': ['ok', 'quota', 'bad']})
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


if __name__ == '__main__':
    test_analyze()
    print('ok')
