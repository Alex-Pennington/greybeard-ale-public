import json
import re
import sys
from html.parser import HTMLParser

out = sys.argv[1]
d = json.load(open(f"{out}/proofs.json"))
for s in d["sets"]:
    bad = [i for i in s["items"] if i["status"] != "pass"][:2]
    print(s["id"], s["title"], "|", "; ".join(f'{i["name"]}: {i["status"]}: {i.get("detail", "")[:60]}' for i in bad))
t5 = [s for s in d["sets"] if s["id"] == "T5"][0]["items"]
print(t5[0]["decoded"][:110])
print(t5[59]["decoded"][-60:])
print(t5[50]["mode"], "|", t5[50]["detail"])
t10 = [s for s in d["sets"] if s["id"] == "T10"][0]["items"]
print(t10[2]["decoded"])
print([a["src"] for a in t10[0]["audio"]])
page = open(f"{out}/index.html").read()
VOID = {"meta", "link", "input", "br", "img", "hr"}


class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.st, self.err = [], []

    def handle_starttag(self, t, a):
        if t not in VOID:
            self.st.append(t)

    def handle_endtag(self, t):
        if not self.st or self.st[-1] != t:
            self.err.append((t, self.st[-3:]))
        else:
            self.st.pop()


p = P()
p.feed(page)
print("unclosed:", p.st, "errors:", p.err[:3])
print("stages:", re.findall(r'<li class="stage (\w+)"><span class="stage-name">([^<]+)', page))
print("home paths in page:", page.count("/home/"), "| MHz or kHz mentions:", len(re.findall(r"\d ?MHz|\d ?kHz", page)))
print("version:", d.get("version"), "| on page:", re.findall(r"Version (\d+)\.", page)[:1])
# The page goes to readers outside the estate: no host names, no host paths, no Signalogic audio.
# Naming Signalogic as the source of T13 is attribution and stays; its audio never does.
HOSTS = ("gangleri", "munin", "saga", "uror", "voror", ".internal", "/tmp/", "/home/")
leaks = [h for h in HOSTS if h in page.lower()]
t13_audio = [a for s in d["sets"] if s["id"] == "T13" for i in s["items"] for a in i.get("audio", [])]
print("host names or paths on page:", leaks, "| T13 audio entries:", len(t13_audio))
bad = p.st or p.err or leaks or t13_audio or not d.get("version")
print("RESULT:", "FAIL" if bad else "PASS")
sys.exit(1 if bad else 0)
