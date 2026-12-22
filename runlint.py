#!/usr/bin/python3

""" Run submodule lint

(c)2026  Henrique Moreira (part of Trisconta)
"""

import sys
from gitfacil.sublinter import SubmoduleLinter


def main():
    """ Main LINT call. """
    n_invalid, _ = do_lint(sys.argv[1:])
    sys.exit(0 if n_invalid <= 0 else 1)


def do_lint(args):
    param = args if args else ["."]
    invalids = {}
    for path in param:
        print("linter for:", path)
        linter = SubmoduleLinter(path)
        valid = linter.lint_all(recursive=True)
        if not valid:
            invalids[linter.repo_path] = (
                linter.original_path,
                linter.errors,
                linter.warnings,
            )
        linter.end_summary()
    lst = [
        f"{key}: {len(item[1])} error(s)"
        for key, item in invalids.items()
    ]
    if invalids:
        print("Invalid .gitmodule(s):", len(invalids))
        print("\n".join(lst))
    return len(invalids), invalids


if __name__ == "__main__":
    main()
