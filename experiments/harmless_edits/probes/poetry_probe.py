"""
Calls poetry's git backend on fixed inputs and prints what comes back.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from dulwich import porcelain
from dulwich.repo import Repo

from poetry.vcs.git import backend
from poetry.vcs.git.backend import Git, GitRefSpec

directory = Path(tempfile.mkdtemp())
source = directory / "source"
source.mkdir()
porcelain.init(source)
(source / "a.txt").write_text("a")
WHO = b"P <p@example.org>"


def committed(text):
    """
    :return: The commit adding a file.
    """
    (source / text).write_text(text)
    porcelain.add(source, paths=[source / text])
    return porcelain.commit(
        source,
        message=text,
        author=WHO,
        committer=WHO,
        author_timestamp=1,
        commit_timestamp=1,
        author_timezone=0,
        commit_timezone=0,
    ).decode()


first = committed("one")
porcelain.tag_create(
    source, b"v1", author=WHO, message=b"m", annotated=True, tag_time=1, tag_timezone=0
)
porcelain.tag_create(source, b"light")
porcelain.branch_create(source, b"side")
second = committed("two")
HEAD = b"HEAD"


@dataclass
class Fetched:
    """
    The refs of a remote.
    """

    refs: dict = field(
        default_factory=lambda: {
            HEAD: second.encode(),
            b"refs/heads/master": second.encode(),
            b"refs/heads/side": first.encode(),
            b"refs/tags/v1": b"1" * 40,
            b"refs/tags/v1^{}": first.encode(),
            b"refs/tags/light": first.encode(),
            b"refs/none": None,
        }
    )
    symrefs: dict = field(default_factory=lambda: {HEAD: b"refs/heads/master"})


def shown(label, call):
    """
    Print the result or the error of a call.
    """
    try:
        text = repr(call())
    except Exception as error:
        text = f"{type(error).__name__} {error}"
    print(label, text.replace(str(directory), "D"))


SPECS = [
    {},
    {"branch": "side"},
    {"branch": "master"},
    {"tag": "v1"},
    {"tag": "light"},
    {"branch": "v1"},
    {"revision": "v1"},
    {"revision": "side"},
    {"revision": first},
    {"revision": first[:8]},
    {"revision": second[:7]},
    {"revision": "light"},
    {"branch": "refs/heads/side"},
    {"branch": "nowhere"},
    {"revision": "abcde"},
    {"tag": "nowhere"},
    {"revision": "refs/heads/side"},
    {"branch": "HEAD"},
]


def resolved(named):
    """
    :return: A ref resolved against the remote, with everything it says.
    """
    spec, fetched = GitRefSpec(**named), Fetched()
    spec.resolve(fetched, Repo(str(source)))
    return (
        spec,
        spec.key,
        spec.is_sha,
        spec.is_ref,
        spec.is_sha_short,
        fetched.refs[HEAD],
    )


for named in SPECS:
    shown(named, lambda: (GitRefSpec(**named).key, GitRefSpec(**named).is_ref))
    shown(named, lambda: resolved(named))
for text in ("abcde", "abcd", "xyz12", None, "a" * 40, "a" * 41):
    shown(text, lambda: backend.is_revision_sha(text))
shown("peeled", lambda: (backend.peeled_tag("a"), backend.peeled_tag(b"b")))
for url in ("https://e.org/a/b.git", "https://e.org/a/b/", "git@e.org:x/y.git", "/p/q"):
    shown(url, lambda: Git.get_name_from_source_url(url))
    for relative in ("../c.git", "./c", "https://o.org/z"):
        if hasattr(backend, "urlparse"):
            shown(relative, lambda: backend.urlparse(url).path)
for number, named in enumerate(
    [
        {},
        {"branch": "side"},
        {"tag": "v1"},
        {"revision": first},
        {"revision": first[:9]},
        {"branch": "nowhere"},
        {"revision": "abcdef"},
    ]
):
    target = directory / f"clones{number}"
    shown(
        named,
        lambda: sorted(
            path.name
            for path in Path(
                Git.clone(source.as_uri(), source_root=target, **named).path
            ).iterdir()
        ),
    )
    shown(named, lambda: Git.info(target / "source"))
    shown(
        named,
        lambda: (
            Git.clone(
                source.as_uri(), source_root=target, clean=True, name="n", **named
            ).path
        ),
    )
shown(
    "missing",
    lambda: Git.clone((directory / "no").as_uri(), source_root=directory / "x"),
)
shown("remote", lambda: Git.get_remote_url(Repo(str(source))))
shown("revision", lambda: Git.get_revision(Repo(str(source))))
shown(
    "message",
    lambda: (
        backend.ERROR_MESSAGE_NOTE
        + backend.ERROR_MESSAGE_BAD_REVISION
        + backend.ERROR_MESSAGE_BAD_REMOTE
        + backend.ERROR_MESSAGE_FILE_LOCK
    ),
)
shutil.rmtree(directory)
