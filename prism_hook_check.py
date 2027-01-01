#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2027
Martin Guthrie

Checks that the git hook that writes public/VERSION is installed in a clone.
Used by prism_dev.py and the Prism Assistant.

"""
import os
import subprocess

HOOK_FILE = "hooks/pre-commit"
VERSION_FILE = "public/VERSION"
GIT_TIMEOUT_S = 10


def hook_problem(root):
    """ Why commits made in this clone don't get a new version
    - git gives the folder of the hooks, it can be set with core.hooksPath

    :return: text, None if the hook is good, or if root is not in a git repo
    """
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "--git-path", HOOK_FILE],
                           capture_output=True, encoding="utf-8", errors="replace",
                           timeout=GIT_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None

    path = os.path.join(root, r.stdout.strip())
    if not os.path.isfile(path):
        problem = "is not installed in this clone"
    elif not os.access(path, os.X_OK):
        problem = "is not executable, so git does not run it"
    else:
        with open(path, encoding="utf-8", errors="replace") as f:
            if VERSION_FILE in f.read():
                return None
        problem = f"is another one, that does not write {VERSION_FILE}"
    return (f"the pre-commit hook {problem}.  Commits made here keep the old version: stations "
            "don't get the new scripts, and results can't be traced to them.  Each clone that is "
            f"used to commit needs {HOOK_FILE}, see docs/source/_development.rst "
            "'Install Git Hooks'")
