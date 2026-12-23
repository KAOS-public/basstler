-- The public copy of GH Archive, asked on 23 December 2026 at https://play.clickhouse.com/?user=play
-- The eight projects are those drawn in data/project_frame.json.

-- The review comments on Python files.
select repo_name, number, actor_login, created_at, comment_id, path, position, original_position, line,
       original_commit_id, commit_id, base_sha, title, body, diff_hunk
from github_events
where event_type = 'PullRequestReviewCommentEvent' and action = 'created'
  and created_at between '2024-10-01' and '2025-06-01' and endsWith(path, '.py')
  and repo_name in ('python-poetry/poetry', 'conda/conda', 'networkx/networkx', 'huggingface/transformers',
                    'dask/dask', 'python/cpython', 'pytest-dev/pytest', 'getsentry/sentry-python')
order by comment_id
format JSONEachRow;

-- Who opened each pull request, to leave out what authors write on their own work.
select repo_name, number, any(creator_user_login) as author
from github_events
where event_type = 'PullRequestEvent' and created_at between '2024-01-01' and '2025-12-31'
  and repo_name in ('python-poetry/poetry', 'conda/conda', 'networkx/networkx', 'huggingface/transformers',
                    'dask/dask', 'python/cpython', 'pytest-dev/pytest', 'getsentry/sentry-python')
group by repo_name, number
format JSONEachRow;
