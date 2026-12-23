import json, os, subprocess, sys, threading, pathlib, shutil, re
from http.server import BaseHTTPRequestHandler, HTTPServer
S = str(pathlib.Path(__file__).parent.parent / "scripts/panel.py")
T = pathlib.Path("/tmp/npt"); shutil.rmtree(T, ignore_errors=True); T.mkdir()
(T/"bab.md").write_text('# Bab\n\nSari membuka pintu gudang tua itu.\n\n"Siapa di sana?" tanya Sari.\n\nLampu minyak di meja padam.\n')
def run(*a, env=None): return subprocess.run([sys.executable, S, *a], capture_output=True, text=True, env=env)
def panel(n, ev, d, text=[]): return {"p":[n],"evidence":ev,"place":"G","time":"night, oil lamp","characters":["S"],"shot":"medium","ratio":"3:4","direction":d,"text":text}
good = [panel(1,"membuka pintu gudang","Medium shot from inside, Sari pushes the heavy wooden door open with her left shoulder, eyes narrowed, lantern low."),
 panel(2,"tanya Sari",'Close view of Sari in the doorway, chin raised, lips parted mid question, one hand gripping the door frame tightly.',['"Siapa di sana?"']),
 panel(3,"meja padam","Insert shot of the oil lamp on the table, flame just gone out, a thin curl of smoke rising into darkness.")]
W = str(T/"k"); assert run("split", str(T/"bab.md"), "-o", W).returncode == 0
assert len(json.load(open(W+"/paragraphs.json"))) == 3
class H(BaseHTTPRequestHandler):
    calls = 0
    def do_POST(s):
        body = json.loads(s.rfile.read(int(s.headers["Content-Length"])))
        if "bible.json." in body["messages"][0]["content"]:
            out = {"characters":{"S":"Sari, young adult woman, braid"},"places":{"G":"old wooden warehouse"}}
        else:
            H.calls += 1
            out = {"panels": good[:2] if H.calls == 1 else good, "skip": {}}   # pertama sengaja bolong
        s.send_response(200); s.end_headers()
        s.wfile.write(json.dumps({"choices":[{"message":{"content":"```json\n"+json.dumps(out)+"\n```"}}]}).encode())
    def log_message(*a): pass
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
env = {**os.environ, "LLM_BASE_URL": f"http://127.0.0.1:{srv.server_port}", "LLM_MODEL": "x", "no_proxy": "127.0.0.1"}
r = run("auto", W, env=env); assert "bible.approved" in r.stderr, r.stderr
open(W+"/bible.approved","w").close()
r = run("auto", W, env=env); assert r.returncode == 0 and H.calls == 2, r.stdout + r.stderr
assert "P003" in open(W+"/PROMPT.md").read()
def bad(change, expect):
    data = json.loads(json.dumps({"panels": good, "skip": {}})); change(data)
    json.dump(data, open(W+"/panels.json","w")); r = run("check", W)
    assert r.returncode != 0 and expect in r.stdout, (expect, r.stdout, r.stderr)
bad(lambda d: d["panels"].pop(), "belum digambar")
bad(lambda d: d["panels"][0].update(evidence="naga terbang di langit"), "kutipan persis")
bad(lambda d: d["panels"][0].update(characters=["X"]), "tidak ada di bible")
bad(lambda d: d["panels"][1].update(text=["Halo semuanya"]), "teks tidak ada")
bad(lambda d: d["panels"].reverse(), "urutan mundur")
json.dump({"episodes":2,"panels_per_episode":5}, open(W+"/target.json","w"))
bad(lambda d: None, "minimal 8")
json.dump({"episodes":3,"panels_per_episode":1}, open(W+"/target.json","w"))
json.dump({"panels":good,"skip":{}}, open(W+"/panels.json","w"))
assert run("build", W).returncode == 0
md = open(W+"/PROMPT.md").read(); assert all(f"# Episode {n}" in md for n in (1,2,3)), md
print("SEMUA TES LOLOS")
