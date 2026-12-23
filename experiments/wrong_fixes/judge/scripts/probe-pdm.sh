rm -rf /tmp/p1 /tmp/p2; mkdir -p /tmp/p1 /tmp/p2
for p in 1 2; do printf '[project]\nname = "p%s"\nversion = "1"\nrequires-python = ">=3.8"\n[tool.pdm.options]\nlist = ["--fields", "%s"]\n' $p $([ $p = 1 ] && echo name || echo version) > /tmp/p$p/pyproject.toml; done
cd /tmp/p2
export PDM_CHECK_UPDATE=false COLUMNS=100
echo "report command: pdm list -p p1 (from p2); p1 asks for names, p2 for versions"; pdm list -p /tmp/p1 2>&1 | head -5
echo "other order: pdm -p p1 list"; pdm -p /tmp/p1 list 2>&1 | head -6
