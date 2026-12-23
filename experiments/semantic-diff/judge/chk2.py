from lib import *
import re,difflib
pid="cram2__cognitive_robot_abstract_machine-154"; ch,ex,st=load(pid); p=PRS[pid]
for code,name in ((ch.base,"base"),(ch.head,"head")):
    for path,f in code.files.items():
        if "ormatic" in str(path):
            m=re.search(r"class PointSpatialRelationDAO\(.*?(?=\nclass )",f.text,re.S)
            if m: print(name,path,f.text[:m.start()].count("\n"),len(m[0])); globals()[name]=m[0]

pid="KAOS-public__basstler-185"; ch,ex,st=load(pid)
for path in ["tests/github/pull_request_api.py","tests/plan/test_check_dependency_readiness.py","tests/test_pull_request_source.py","tests/test_pull_request_state.py"]:
    for name,code in (("base",ch.base),("before action",st[37])):
        t={str(k):v.text for k,v in code.files.items()}.get(path)
        print(path,name,None if t is None else len(re.findall("HTTPStatus",t)))
for s in ex.steps[:37]:
    r=s.action.sentence
    if "HTTPStatus" in r or "pull_request_api" in r or "Move" in r: print(type(s.action).__name__, r)
