When `copier update` fails or is interrupted with Ctrl-C (SIGINT), including while the template is still being cloned or checked out, no `copier...` directory is left behind in the temporary directory by default.
A successful update still works and also leaves none. Cleanup on SIGTERM or SIGKILL is not checked.
