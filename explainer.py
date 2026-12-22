#!/usr/bin/python3

""" Python GIT explainer!

With 'update/ role/ description' reader!

(c)2026  Henrique Moreira (part of Trisconta)
"""

import sys
from pathlib import Path
import git

# pylint: disable=missing-function-docstring,raise-missing-from

DEFAULT_RECURSE = False


def main():
    do_script(sys.argv[1:])


def do_script(args):
    param = (
        args if args
        else ["r" if DEFAULT_RECURSE else "n", "."]
    )
    return submodule_info(param[0], param[1:])


def submodule_info(whot: str, param=None):
    """ Returns pairs of 'path', 'explorer' (object). """
    assert whot in ("n", "r"), f"Letter invalid: {repr(whot)}"
    if param:
        rest = param
    else:
        rest = [""]
    exps = []
    for path in rest:
        explainer = SubmoduleExplainer(path)
        do_rec = whot == "r"
        exps.append(
            (path, explainer.inspect_all(recursive=do_rec))
        )
    return exps


class Explains:
    """ Abstract simple class. """
    do_sort = False

    def end_summary(self):
        self._print_summary("+")

    def _print_summary(self, achr="-"):
        print(achr * 75)


class GitSubmodule(Explains):
    """ Official '.gitmodules' configuration keys recognized by Git:
  - path (required): Relative path to the submodule directory.
  - url (required): Remote repository URL or relative path.
  - update (official): Accepts 'checkout', 'rebase', 'merge', or 'none'
    (tells Git to skip this submodule during 'git submodule update --init').
  - branch (official): Remote branch name to track when using '--remote'.
  - fetchRecurseSubmodules (official): Controls recursive fetching (true/false/on-demand).
  - ignore (official): Ignores changes in 'git status' ('all', 'dirty', 'untracked', 'none').
  - shallow (official): Recommends shallow clones when initializing ('true' or 'false').

Custom metadata keys supported by this script (ignored safely by Git):
  - role: Defines priority ('required' or 'optional').
  - description: Human-readable summary of the submodule's purpose.
    """
    _keying = (
        "path", "url",
        "update",	# usually checkout
        "branch",	# usually master
        "ignore",	# usually none (GIT will not ignore that submodule!)
    )

    def key_sequence(self) -> tuple:
        """ Returns the official git keys supported, preferred sequence. """
        return self._keying


class SubmoduleExplainer(GitSubmodule):
    """ Inspects and explains the state of Git submodules recursively.
    Reads native '.gitmodules' flags (update = none) and custom metadata
    (role, description) to distinguish required vs. optional submodules.
    """
    preferred_ref_desc = 2

    def __init__(self, repo_path: str = "."):
        assert isinstance(repo_path, str), "Invalid repo_path"
        self.original_path = repo_path
        self._opts = {
            "ref-desc": self.preferred_ref_desc,
        }
        if not repo_path:
            repo_path = str(Path.cwd())
        self.repo_path = repo_path
        try:
            self.repo = git.Repo(repo_path, search_parent_directories=True)
        except git.InvalidGitRepositoryError:
            raise ValueError(f"Path '{Path(repo_path).resolve()}' is not a valid Git repository.")

    def short_desc(self) -> str:
        """ Short module/ submodule description. """
        astr = (
            str(Path(self.repo_path).resolve())
            if self.repo_path == "." else self.repo_path
        )
        return astr

    def inspect_all(self, recursive: bool = True):
        """Starts the inspection from the root repository."""
        root_name = Path(self.repo.working_dir).name
        hint = (
            "" if self.repo_path == "."
            else f" at: {self.repo_path}"
        )
        print(f"[ROOT REPO] {root_name}{hint}")
        self._print_summary()
        return self._inspect_repo(self.repo, level=0, recursive=recursive)

    def _inspect_repo(self, current_repo: git.Repo, level: int, recursive: bool):
        indent = "    " * level
        if self.do_sort:
            submodules = sorted(current_repo.submodules, key=lambda s: s.path)
        else:
            submodules = current_repo.submodules
        if not submodules:
            if level <= 0:
                print("This repository has no submodules.")
            return False

        for sm in submodules:
            sm_path = Path(current_repo.working_dir) / sm.path
            # Read metadata from .gitmodules
            reader = sm.config_reader()
            update_mode = reader.get_value("update", default="checkout")
            role = reader.get_value("role", default="required")
            description = reader.get_value("description", default="")

            is_optional = (update_mode == "none") or (role in ("optional", "opt-in"))
            role_tag = f"role: {role}"

            # 1. Check if the submodule is initialized ('-' prefix)
            if not sm.module_exists() or not (sm_path / ".git").exists():
                if is_optional:
                    print(f"{indent}[-] {sm.path} ({role_tag}) -> [OPTIONAL - OK]")
                    print(f"{indent}    |-- Status : Uninitialized (expected via 'update = {update_mode}').")
                    if description:
                        print(f"{indent}    |-- Desc.  : {description}")
                    print(f"{indent}    |-- Parent : Expects commit {sm.hexsha[:7]}")
                    print(f"{indent}    +-- Hint   : To enable, run 'git submodule update --init --checkout {sm.path}'\n")
                else:
                    print(f"{indent}[-] {sm.path} ({role_tag}) -> [ERROR - REQUIRED MISSING]")
                    print(f"{indent}    |-- Status : Uninitialized / Not checked out.")
                    if description:
                        print(f"{indent}    |-- Desc.  : {description}")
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
            ref_info = self._get_ref_desc(sub_repo)
            print(f"{indent}[{prefix}] {sm.path} ({role_tag}) -> {ref_info}")
            if description:
                print(f"{indent}    |-- Desc.  : {description}")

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
