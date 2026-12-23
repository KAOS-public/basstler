import json, os, shutil, statistics, subprocess, sys, time, tempfile
from concurrent.futures import ThreadPoolExecutor
venv = sys.argv[1]
G = r"C:\Program Files\Git"
bases = {
 "bash wrapper": [G+r"\bin\bash.exe","-c","true"],
 "bash usr/bin": [G+r"\usr\bin\bash.exe","-c","true"],
 "bash 50 subshells": [G+r"\usr\bin\bash.exe","-c","for i in {1..50}; do x=$(true); done"],
 "bash 50 externals": [G+r"\usr\bin\bash.exe","-c","for i in {1..50}; do /usr/bin/true; done"],
 "bash 20 git": [G+r"\usr\bin\bash.exe","-c","PATH=/mingw64/bin:/usr/bin:$PATH; for i in {1..20}; do git --version >/dev/null; done"],
 "git cmd wrapper": [G+r"\cmd\git.exe","--version"],
 "git mingw64/bin": [G+r"\mingw64\bin\git.exe","--version"],
 "python base": [sys.executable,"-c","pass"],
 "python base -I -S": [sys.executable,"-I","-S","-c","pass"],
 "python venv": [venv,"-c","pass"],
 "import session_start": [venv,"-c","import basstler.playbook.session_start"],
 "import playbook": [venv,"-c","import basstler.playbook.playbook"],
}
def once(c):
    t=time.perf_counter(); subprocess.run(c,capture_output=True); return time.perf_counter()-t
print(os.cpu_count(), "cpus; git:", shutil.which("git"), "bash:", shutil.which("bash"), "temp", tempfile.gettempdir())
for name,c in bases.items():
    first=once(c); s=[once(c) for _ in range(6)]
    with ThreadPoolExecutor(4) as e: p=list(e.map(once,[c]*12))
    print(f"{name:24} first {first*1000:7.0f} serial {statistics.median(s)*1000:7.0f} four at once {statistics.median(p)*1000:7.0f} ms",flush=True)
def repo(where):
    d=tempfile.mkdtemp(dir=where); g=G+r"\mingw64\bin\git.exe"; t=time.perf_counter()
    for a in (["init","-q"],["config","user.name","a"],["config","user.email","b"]): subprocess.run([g,*a],cwd=d,check=True,capture_output=True)
    for i in range(300): open(os.path.join(d,f"{i}.txt"),"w").write(str(i))
    subprocess.run([g,"add","."],cwd=d,check=True,capture_output=True); subprocess.run([g,"commit","-qm","x"],cwd=d,check=True,capture_output=True)
    m=time.perf_counter()-t; t=time.perf_counter(); shutil.copytree(d,d+"copy"); return m,time.perf_counter()-t
for where in (os.environ["RUNNER_TEMP"], os.environ["LOCALAPPDATA"]):
    print(where,[tuple(round(x,2) for x in repo(where)) for _ in range(3)])
