def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_page_links_versioned_assets(client):
    for path in ("/", "/board/1", "/bag/B7"):
        html = client.get(path).text
        assert 'src="/js/main.js?v=' in html
        assert "__APP_VERSION__" not in html
