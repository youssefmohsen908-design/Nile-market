import os
import urllib.request
from urllib.parse import urlsplit

host = urlsplit(os.environ["NILE_SITE_URL"]).netloc
request = urllib.request.Request("http://127.0.0.1:8000/healthz/", headers={"Host": host})
with urllib.request.urlopen(request, timeout=3) as response:
    if response.status != 200:
        raise SystemExit(1)
