from lib import *
ch,ex,st=load("pallets__flask-5812")
import re
print("head app.py current_app:",len(re.findall(r"\bcurrent_app\b",git("pallets__flask-5812","show",PRS["pallets__flask-5812"].landed_commit+":src/flask/app.py"))))
p=PRS["KAOS-public__basstler-185"]
for f in ["tests/github/pull_request_api.py","tests/plan/test_check_dependency_readiness.py","tests/test_pull_request_source.py","tests/test_pull_request_state.py"]:
    t=git("KAOS-public__basstler-185","show",p.base_commit+":"+f); print(f,len(t),re.findall(r".*HTTPStatus.*",t)[:3])
for pid,i in [("ansible__ansible-84544",0),("sqlfluff__sqlfluff-8138",0),("pallets__flask-5818",9)]:
    import json
    m=json.loads((X/f"data/measurements/{pid}.json").read_text())["actions"][i]; print(pid,i,m["line_count"],m["character_count"],m["sentence"])
    print(type(ex:=load(pid)[1].steps[i].action).__name__, ex.to_json().get("places") and len(ex.to_json()["places"]))
