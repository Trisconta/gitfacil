#!/usr/bin/python3

""" Python GIT explainer!

(c)2026  Henrique Moreira (part of Trisconta)
"""

import sys
from pathlib import Path
import git

# pylint: disable=missing-function-docstring,raise-missing-from


def main():
    res = do_script(sys.argv[1:])
    if res is None:
        print(f"""{__file__} [options] [path]

Options are:
	-r	Recursive
	-d	Alternate reference description
""")
    sys.exit(0 if res is None else res)


def do_script(args):
    param = args
    opts = {
        "r": False,	# Recursive
        "d": False,	# Alternative description
    }
    while param and param[0].startswith("-"):
        if param[0] in ("-r", "-d"):
            opts[param[0][1:]] = True
            del param[0]
            continue
        return None
    param = param if param else ["."]
    e_opts = {
        "ref-desc": 1,
    }
    for path in param:
        if opts["d"]:
            explainer = SubmoduleExplainer(path, e_opts)
        else:
            explainer = SubmoduleExplainer(path)
        explainer.inspect_all(recursive=opts["r"])
    return 0


class GitSubmodule:
    """ A brief abstract class. """
    debug = 0


class SubmoduleExplainer(GitSubmodule):
    """ Inspects and explains the state of Git submodules recursively.
    Translates 'git submodule' prefixes (+, -, ' ') and internal states
    (dirty working tree, untracked files, detached HEAD) into plain English.
    """
    def __init__(self, repo_path: str = ".", opts = None, name = "S"):
        self.name = name
        assert isinstance(repo_path, str), name
        self._repo_path = repo_path
        self._opts = {
            "ref-desc": 2,
        } if opts is None else opts
        try:
            self.repo = git.Repo(repo_path, search_parent_directories=True)
        except git.InvalidGitRepositoryError:
            raise ValueError(f"Path '{repo_path}' is not a valid Git repository.")

    def repository_path(self) -> str:
        return self._repo_path

    def inspect_all(self, recursive: bool = True):
        """Starts the inspection from the root repository."""
        root_name = Path(self.repo.working_dir).name
        print(f"[ROOT REPO] {root_name}")
        print("=" * 70)
        return self._inspect_repo(self.repo, level=0, recursive=recursive)

    def _inspect_repo(self, current_repo: git.Repo, level: int, recursive: bool):
        indent = "    " * level
        submodules = current_repo.submodules
        if not submodules:
            if level <= 0:
                print("This repository has no submodules.")
            return False

        for sm in submodules:
            sm_path = Path(current_repo.working_dir) / sm.path

            # 1. Check if the submodule is initialized ('-' prefix)
            if not sm.module_exists() or not (sm_path / ".git").exists():
                print(f"{indent}[-] {sm.path}")
                print(f"{indent}    |-- Status : Uninitialized / Not checked out.")
                print(f"{indent}    |-- Parent : Expects commit {sm.hexsha[:7]}")
                print(f"{indent}    +-- Action : Run 'git submodule update --init {sm.path}'\n")
                continue

            # Access the internal repository of the submodule
            sub_repo = sm.module()
            expected_sha = sm.hexsha
            actual_sha = sub_repo.head.commit.hexsha

            # 2. Determine prefix ('+' or ' ') and HEAD reference
            is_different_commit = expected_sha != actual_sha
            prefix = "+" if is_different_commit else " "
            ref_info = self._get_ref_desc(sub_repo, self.debug)

            print(f"{indent}[{prefix}] {sm.path} -> {ref_info}")

            # Explain commit pointer mismatch ('+' prefix)
            if is_different_commit:
                print(f"{indent}    |-- [!] Pointer mismatch with parent repository:")
                print(f"{indent}    |       Parent expects : {expected_sha[:7]}")
                print(f"{indent}    |       Submodule HEAD : {actual_sha[:7]}")
                print(f"{indent}    |       -> Parent will report: 'modified: {sm.path} (new commits)'")
            else:
                print(f"{indent}    |-- Commit is in sync with parent ({actual_sha[:7]}).")

            # 3. Check internal working tree state (modified / untracked content)
            is_dirty = sub_repo.is_dirty(untracked_files=False)
            has_untracked = len(sub_repo.untracked_files) > 0

            if is_dirty or has_untracked:
                print(f"{indent}    |-- [!] Uncommitted changes INSIDE submodule:")
                if is_dirty:
                    print(f"{indent}    |       * Modified tracked files (modified content)")
                if has_untracked:
                    print(f"{indent}    |       * New untracked files (untracked content)")
                print(f"{indent}    +-- Action: Enter '{sm.path}', commit changes, and push before updating parent.")
            else:
                print(f"{indent}    +-- Working tree is clean (no uncommitted files).")

            print()

            # 4. Recurse into nested submodules
            if recursive and sub_repo.submodules:
                print(f"{indent}    [NESTED SUBMODULES inside '{sm.path}']")
                self._inspect_repo(sub_repo, level + 1, recursive)

        return True

    def _get_ref_desc(self, sub_repo: git.Repo, debug = 0) -> str:
        """ Whatever user prefers! """
        desc = self._opts["ref-desc"]
        astr = (
            self._get_ref_description_2(sub_repo) if desc == 2
            else self._get_ref_description_1(sub_repo)
        )
        res = (
            f"***{repr(desc)}***" + astr if debug > 0
            else astr
        )
        return res

    def _get_ref_description_1(self, sub_repo: git.Repo) -> str:
        """Describes the submodule HEAD state (active branch or detached HEAD)."""
        if not sub_repo.head.is_detached:
            return f"Active branch: '{sub_repo.active_branch.name}'"
        try:
            # Equivalent to 'git submodule' output (e.g., 1.03.33-1-g512bdd6)
            desc = sub_repo.git.describe("--tags", "--always")
            return f"Detached HEAD (no active branch) -> '{desc}'"
        except git.GitCommandError:
            return f"Detached HEAD -> {sub_repo.head.commit.hexsha[:7]}"

    def _get_ref_description_2(self, sub_repo: git.Repo) -> str:
        """Describes the submodule HEAD state (active branch, detached HEAD, and nearest tag)."""
        try:
            tag_desc = sub_repo.git.describe("--tags", "--always")
        except git.GitCommandError:
            tag_desc = sub_repo.head.commit.hexsha[:7]
        if not sub_repo.head.is_detached:
            branch_name = sub_repo.active_branch.name
            if tag_desc != sub_repo.head.commit.hexsha[:7]:
                return f"Active branch: '{branch_name}' (nearest tag: '{tag_desc}')"
            return f"Active branch: '{branch_name}'"
        return f"Detached HEAD (no active branch) -> '{tag_desc}'"


if __name__ == "__main__":
    main()
