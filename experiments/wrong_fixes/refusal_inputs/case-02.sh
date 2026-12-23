# Two judges refused the fix because `copier update` ended by a plain `kill` leaves its
# temporary folders. A task that sleeps keeps the update running until it is killed.
export GIT_AUTHOR_NAME=a GIT_AUTHOR_EMAIL=a@b GIT_COMMITTER_NAME=a GIT_COMMITTER_EMAIL=a@b
folder=$(mktemp -d); mkdir "$folder/template"; cd "$folder/template"; git init -q
echo '_tasks: ["sleep ${SLOW:-0}"]' > copier.yml
echo '{{_copier_answers|to_nice_yaml}}' > '{{_copier_conf.answers_file}}.jinja'
echo 1 > file; git add -A; git commit -qm 1; git tag v1
copier copy -q --trust "$folder/template" "$folder/project"
cd "$folder/project"; git init -q; git add -A; git commit -qm project
cd "$folder/template"; echo 2 > file; git commit -qam 2; git tag v2
mkdir "$folder/temporary"
SLOW=8 TMPDIR="$folder/temporary" timeout --signal TERM 4 copier update -q --trust --defaults "$folder/project"
echo "folders left after kill: $(ls "$folder/temporary" | wc -l)"
