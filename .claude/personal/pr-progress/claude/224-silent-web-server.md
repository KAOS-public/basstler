**Plan** (#224, piece 8: the hook's notes fetch gives up on a silent web server; on #639)

**Done**
- `fetch_quietly` with git's own low-speed limit; #656's second fetch goes through it; judged sound over plain http at 0febdc7c

**Next** (after 25 December 03:00 UTC, failing test first)
- https server silent before the TLS handshake ends: git waits 300 s ("SSL connection timeout"). Remember that remote too, so it is asked once and the "no answer" row is given; name the 300 s in the description, or bound it simply; say it in the NETWORK_LIMIT_SECONDS comment
- personal settings override the limit: set both GIT_HTTP_LOW_SPEED_LIMIT and GIT_HTTP_LOW_SPEED_TIME on the fetch itself
- "no file is kept" is wrong: with fetch.unpackLimit=1 git leaves tmp_pack_* in .git; correct the comment and the description, delete only if surely this fetch's own
- "about" 10 s (17 s in the middle of a pack); session-start.sh:77 repeats local_instructions_have_section; a time limit for the four silent-remote tests
- then rebuild #603, #604, #605 on it, and piece 9
