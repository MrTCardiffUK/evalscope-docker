import json
from html.parser import HTMLParser
from urllib.request import urlopen
from urllib.parse import urljoin

base = "http://127.0.0.1:9005/"
class Assets(HTMLParser):
    paths = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src"):
            self.paths.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.paths.append(attrs["href"])
p = Assets()
p.feed(urlopen(base, timeout=5).read().decode())
assert p.paths, "UI references no compiled assets"
for path in p.paths:
    assert not path.startswith(("http:", "https:", "//")), "UI asset is not baked in"
    with urlopen(urljoin(base, path), timeout=10) as response:
        assert response.status == 200
        assert "text/html" not in response.headers.get("Content-Type", ""), path
        assert response.read(1), path
assert json.load(urlopen(base + "health"))["status"] == "ok"
import subprocess
subprocess.run(["evalscope", "perf", "--help"], check=True, stdout=subprocess.DEVNULL)
