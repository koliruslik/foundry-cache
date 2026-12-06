import json
import shutil
import subprocess
import unittest

from foundrycache.generation import render


@unittest.skipUnless(
    shutil.which("node"), "Node is used only to execute PAC tests, not by the CLI."
)
class PacJavascriptTests(unittest.TestCase):
    def test_real_javascript_routing_and_default_port(self):
        _, pac = render(
            {
                "servers": [
                    {"origin": "http://example.com", "paths": ["/assets/"]},
                    {"origin": "http://gm.example:30000", "paths": ["/media/"]},
                ]
            }
        )
        routes = {
            "http://example.com/assets/map.png": True,
            "http://example.com/assets/Ancient%20Ruins.png": True,
            "http://example.com/assets/%D0%9A%D0%B0%D1%80%D1%82%D0%B0.png": True,
            "http://example.com/assets/Map(1).png": True,
            "http://example.com/assets/%5c..%5cprivate": False,
            "http://example.com/assets/map%01.png": False,
            "http://example.com/assets/map%09.png": False,
            "http://example.com/assets/map%7f.png": False,
            "http://EXAMPLE.COM:80/assets/map.png?q=1": True,
            "http://example.com:30000/assets/map.png": False,
            "http://gm.example:30000/media/map.webp": True,
            "http://gm.example:30000/assets/map.webp": False,
            "https://example.com/assets/map.png": False,
            "http://example.com.evil/assets/map.png": False,
            "http://example.com/api/state": False,
            "http://example.com/assets/../api/state": False,
            "http://example.com/assets/%2e%2e/state": False,
            "http://example.com/assets/%252e/state": False,
            "http://example.com/assets/map.png/../../state": False,
        }
        script = "const vm=require('vm'),fs=require('fs');const d=JSON.parse(fs.readFileSync(0,'utf8'));const c={};vm.runInNewContext(d.pac,c,{timeout:1000});console.log(JSON.stringify(d.urls.map(u=>c.FindProxyForURL(u,''))));"
        result = subprocess.run(
            [shutil.which("node"), "-e", script],
            input=json.dumps({"pac": pac, "urls": list(routes)}),
            text=True,
            capture_output=True,
            check=True,
        )
        observed = json.loads(result.stdout)
        for (url, proxied), decision in zip(routes.items(), observed):
            with self.subTest(url=url):
                self.assertEqual(
                    decision, "PROXY 127.0.0.1:3128; DIRECT" if proxied else "DIRECT"
                )
