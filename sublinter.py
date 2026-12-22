""" submodule linter, for improving explainer.py experience!

(c)2026  Henrique Moreira (part of Trisconta)
"""

import sys
import configparser
from pathlib import Path
import git
from .explainer import SubmoduleExplainer


def main():
    do_test(sys.argv[1:])


def do_test(args):
    param = args if args else ["."]
    invalids = 0
    for path in param:
        print("linter for:", path)
        linter = SubmoduleLinter(path)
        valid = linter.lint_all(recursive=True)
        assert isinstance(valid, bool), "test?"
        invalids += int(not valid)
        linter.end_summary()
    if invalids:
        print("Invalid .gitmodule(s):", invalids)
    return invalids > 0


class SubmoduleLinter(SubmoduleExplainer):
    """ Lints '.gitmodules' configuration and submodule repository health recursively.
    Inherits from SubmoduleExplainer and uses its key definitions and repository context.
    """
    OFFICIAL_KEYS = set(SubmoduleExplainer._keying) | {
        "fetchRecurseSubmodules",
        "shallow",
    }
    CUSTOM_KEYS = {"role", "description"}
    ALLOWED_KEYS = OFFICIAL_KEYS | CUSTOM_KEYS
    VALID_VALUES = {
        "update": {"checkout", "rebase", "merge", "none"},
        "ignore": {"all", "dirty", "untracked", "none"},
        "fetchRecurseSubmodules": {"true", "false", "on-demand"},
        "shallow": {"true", "false"},
        "role": {"required", "optional"},
    }

    def __init__(self, repo_path: str = "."):
        super().__init__(repo_path)
        self.errors = []
        self.warnings = []

    def lint_all(self, recursive: bool = False) -> bool:
        """
        Runs full lint checks across the repository tree.
        Returns True if zero errors were found, False otherwise.
        """
        self.errors.clear()
        self.warnings.clear()

        root_name = Path(self.repo.working_dir).name
        print(f"[LINT ROOT] {root_name}")
        print("=" * 75)

        self._lint_repo(self.repo, level=0, recursive=recursive)
        self._print_summary()

        return len(self.errors) == 0

    def _add_error(self, context: str, message: str, indent: str = "") -> None:
        self.errors.append((context, message))
        print(f"{indent}[ERROR] {context}: {message}")

    def _add_warning(self, context: str, message: str, indent: str = "") -> None:
        self.warnings.append((context, message))
        print(f"{indent}[WARN]  {context}: {message}")

    def _lint_repo(self, current_repo: git.Repo, level: int, recursive: bool) -> None:
        indent = "    " * level
        repo_dir = Path(current_repo.working_dir)
        gitmodules_file = repo_dir / ".gitmodules"

        if not gitmodules_file.exists():
            if level == 0:
                print("No '.gitmodules' file found in this repository.")
            return

        # 1. Lint raw '.gitmodules' syntax, sections, and keys
        raw_sections = self._parse_gitmodules_raw(gitmodules_file, indent)

        # 2. Lint registered submodules vs actual state
        submodules = current_repo.submodules
        if getattr(self, "do_sort", False):
            submodules = sorted(submodules, key=lambda s: s.path)
        seen_paths = set()
        for sm in submodules:
            sm_context = f"{repo_dir.name}/{sm.path}"
            sm_path = repo_dir / sm.path

            if sm.path in seen_paths:
                self._add_error(sm_context, "Duplicate submodule path in '.gitmodules'.", indent)
            seen_paths.add(sm.path)

            reader = sm.config_reader()
            update_mode = reader.get_value("update", default="checkout")
            role = reader.get_value("role", default="required")
            description = reader.get_value("description", default="").strip()
            ignore_mode = reader.get_value("ignore", default="none")

            # Consistency rules between official 'update' and custom 'role'
            if role == "optional" and update_mode != "none":
                self._add_warning(
                    sm_context,
                    f"Submodule has 'role = optional' but 'update = {update_mode}' (expected 'update = none').",
                    indent,
                )
            if update_mode == "none" and role == "required":
                self._add_error(
                    sm_context,
                    "Conflicting config: 'update = none' cannot be paired with 'role = required'.",
                    indent,
                )
            if role == "optional" and not description:
                self._add_warning(
                    sm_context,
                    "Missing 'description' metadata key in '.gitmodules'.",
                    indent,
                )            # Only suggest 'description' for optional submodules (never mandatory)
            if role == "optional" and not description:
                self._add_warning(
                    sm_context,
                    "Optional submodule has no 'description' explaining when it is needed.",
                    indent,
                )
            if ignore_mode == "all":
                self._add_warning(
                    sm_context,
                    "'ignore = all' is set; Git will hide all submodule changes from parent.",
                    indent,
                )
            # Check initialization state
            is_initialized = sm.module_exists() and (sm_path / ".git").exists()
            if not is_initialized:
                if role == "required" and update_mode != "none":
                    self._add_error(
                        sm_context,
                        "Required submodule is NOT initialized ('-' status).",
                        indent,
                    )
                continue

            # Inspect inside initialized submodule
            sub_repo = sm.module()

            # Check dirty working tree / untracked files
            if sub_repo.is_dirty(untracked_files=False):
                self._add_error(sm_context, "Submodule has uncommitted modified files.", indent)
            if len(sub_repo.untracked_files) > 0:
                self._add_warning(sm_context, "Submodule has untracked files.", indent)

            # Check pointer mismatch with parent
            if sm.hexsha != sub_repo.head.commit.hexsha:
                self._add_warning(
                    sm_context,
                    f"Pointer mismatch: parent expects {sm.hexsha[:7]}, HEAD is at {sub_repo.head.commit.hexsha[:7]}.",
                    indent,
                )

            # Check detached HEAD or unpushed local commits
            if sub_repo.head.is_detached:
                self._add_warning(
                    sm_context,
                    "Submodule is in detached HEAD state (no active branch).",
                    indent,
                )
            else:
                self._check_unpushed_commits(sub_repo, sm_context, indent)

            # Recurse into nested submodules
            if recursive and sub_repo.submodules:
                print(f"{indent}    [NESTED LINT inside '{sm.path}']")
                self._lint_repo(sub_repo, level + 1, recursive)

        # Check for orphan sections in .gitmodules not registered in Git index
        indexed_names = {sm.name for sm in submodules}
        for sec_name in raw_sections:
            if sec_name not in indexed_names:
                self._add_error(
                    f"{repo_dir.name}/.gitmodules",
                    f"Section '[submodule \"{sec_name}\"]' exists in '.gitmodules' but is missing from Git index.",
                    indent,
                )

    def _parse_gitmodules_raw(self, gitmodules_file: Path, indent: str) -> set:
        """Validates raw INI keys and allowed values inside '.gitmodules'."""
        parser = configparser.RawConfigParser()
        # Preserve case sensitivity for keys like 'fetchRecurseSubmodules'
        parser.optionxform = str
        section_names = set()

        try:
            parser.read(gitmodules_file, encoding="utf-8")
        except configparser.Error as exc:
            self._add_error(str(gitmodules_file), f"INI syntax error: {exc}", indent)
            return section_names

        for section in parser.sections():
            if not section.startswith('submodule "') or not section.endswith('"'):
                self._add_error(
                    str(gitmodules_file),
                    f"Invalid section header '[{section}]'. Expected '[submodule \"<name>\"]'.",
                    indent,
                )
                continue

            sub_name = section[len('submodule "'):-1]
            section_names.add(sub_name)
            items = dict(parser.items(section))

            # Check mandatory keys ('path' and 'url')
            if "path" not in items or not items["path"].strip():
                self._add_error(sub_name, "Missing mandatory 'path' key.", indent)
            if "url" not in items or not items["url"].strip():
                self._add_error(sub_name, "Missing mandatory 'url' key.", indent)

            # Check unknown keys and invalid values
            for key, val in items.items():
                if key not in self.ALLOWED_KEYS:
                    self._add_warning(
                        sub_name,
                        f"Unknown metadata key '{key} = {val}' in '.gitmodules'.",
                        indent,
                    )
                elif key in self.VALID_VALUES and val not in self.VALID_VALUES[key]:
                    allowed = ", ".join(sorted(self.VALID_VALUES[key]))
                    self._add_error(
                        sub_name,
                        f"Invalid value '{val}' for key '{key}'. Allowed: {allowed}.",
                        indent,
                    )

        return section_names

    def _check_unpushed_commits(self, sub_repo: git.Repo, context: str, indent: str):
        """ Checks if the active branch has local commits not yet pushed to its upstream. """
        branch = sub_repo.active_branch
        tracking = branch.tracking_branch()
        if tracking is None:
            self._add_warning(
                context,
                f"Active branch '{branch.name}' has no upstream tracking branch configured.",
                indent,
            )
            return

        try:
            ahead_commits = list(sub_repo.iter_commits(f"{tracking.name}..{branch.name}"))
            if ahead_commits:
                self._add_error(
                    context,
                    f"Branch '{branch.name}' is ahead of '{tracking.name}' by {len(ahead_commits)} unpushed commit(s).",
                    indent,
                )
        except git.GitCommandError:
            pass


if __name__ == "__main__":
    main()
