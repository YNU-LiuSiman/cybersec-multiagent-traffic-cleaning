"""Publish only the standalone page and browser source to a separate GitHub branch."""
from pathlib import Path
import re
import subprocess
import tempfile
from build import HERE, build

REMOTE = "https://github.com/YNU-LiuSiman/cybersec-multiagent-traffic-cleaning.git"
BRANCH = "flowtrace-demo"
FILES = ("index.html","app.js","topology.js","live.js","process.js","style.css","demo.json")


def publish(folder):
    def git(*args):
        return subprocess.check_output(["git", *args],cwd=folder,text=True).strip()
    git("init","-q","-b",BRANCH)
    git("remote","add","origin",REMOTE)
    if git("ls-remote","--heads","origin","refs/heads/"+BRANCH):
        git("fetch","--depth=1","origin",BRANCH)
        git("reset","--soft","FETCH_HEAD")
        git("read-tree","HEAD")
    page=build().replace("connect-src 'self'", "connect-src 'none'")
    public={"index.html":page, **{"src/"+k:(HERE/k).read_text("utf-8") for k in FILES}}
    for name,body in public.items():
        if re.search(r"nvapi-|sk-[A-Za-z0-9_-]{16,}|ghp_|github_pat_|BEGIN .*PRIVATE KEY|[A-Za-z]:\\Users\\",body):
            raise ValueError("Sensitive content in "+name)
        path=folder/name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(body.encode("utf-8"))
    git("-c","core.autocrlf=false","add","--",*public)
    if git("diff","--cached","--name-only"):
        git("-c","user.name=FlowTrace","-c","user.email=YNU-LiuSiman@users.noreply.github.com",
            "commit","-qm","Publish FlowTrace classroom demo")
        git("push","origin","HEAD:refs/heads/"+BRANCH)
    print(git("rev-parse","HEAD"))


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        publish(Path(d))
