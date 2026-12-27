#!/bin/bash
# A pre-receive hook refusing every push with the message its repository's git config
# holds under refusal.message.
git config --get refusal.message >&2
exit 1
