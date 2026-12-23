-- The public copy of GH Archive, asked on 23 December 2026 at https://play.clickhouse.com/?user=play

-- 1. Which projects have enough: at least 8 pull requests with 2 or more line comments by people on Python files, and at
-- least 6 reviewers, from 1 September 2026 on. Of these, the ones whose tests need no graphics card and no large service.
with c as (
    select repo_name, number, count() n, groupUniqArray(actor_login) a from github_events
    where event_type = 'PullRequestReviewCommentEvent' and action = 'created' and created_at >= '2026-09-01'
      and endsWith(path, '.py') and not endsWith(actor_login, '[bot]')
      and lower(actor_login) not like '%copilot%' and lower(actor_login) not like '%bot'
    group by repo_name, number)
select repo_name, countIf(n >= 2) k, length(arrayDistinct(arrayFlatten(groupArray(a)))) people
from c group by repo_name having k >= 8 and people >= 6 order by k desc format TSV;

-- 2. comments.jsonl: every line comment of the projects in data/frame.json.
select repo_name, number, actor_login, created_at, comment_id, path, position, original_position, line,
       original_commit_id, commit_id, base_sha, base_ref, body, diff_hunk
from github_events
where event_type = 'PullRequestReviewCommentEvent' and action = 'created' and created_at >= '2026-09-01'
  and repo_name in ({frame})
order by comment_id format JSONEachRow;

-- 3. opened.jsonl: who opened each pull request, to leave out what authors write on their own work.
select repo_name, number, actor_login, action, created_at from github_events
where event_type = 'PullRequestEvent' and action = 'opened' and created_at >= '2026-07-01' and repo_name in ({frame})
format JSONEachRow;
