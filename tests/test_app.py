import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app


def test_health_endpoint():
    app.config['TESTING'] = True
    client = app.test_client()
    response = client.get('/health')
    assert response.status_code == 200
    assert response.get_json()['status'] == 'ok'


def test_home_redirect_not_required():
    # Home requires a running MySQL database for listing data; this test only
    # verifies that the route is registered in the Flask application.
    assert '/' in app.url_map._rules_by_endpoint['index'][0].rule
