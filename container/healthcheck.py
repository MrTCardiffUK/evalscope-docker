import urllib.request
with urllib.request.urlopen("http://127.0.0.1:9005/", timeout=4) as response:
    assert response.status == 200
    assert b"<html" in response.read().lower(), "compiled frontend is missing"
