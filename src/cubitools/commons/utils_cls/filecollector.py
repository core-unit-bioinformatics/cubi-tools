import fnmatch as fnm
import functools as fnt
import os
import pathlib as pl
import sys
import typing as typ

from cubitools.commons.enums import PathType
from cubitools.commons.utils_cls.file import File
from cubitools.commons.utils_cls.filesize import FileSize, FileSizeStats
from cubitools.commons.utils_cls.logging import CubiToolsLogger

LOGGER_NAME = __name__
LOGGER = CubiToolsLogger(LOGGER_NAME)


class FileCollector:
    """The FileCollector class is responsible for collecting files from
    a directory tree based on specified inclusion and exclusion criteria.
    It provides methods to filter directories and files, collect file information,
    and generate statistics about the collected files.

    It's reason to exist is to collect files, so it is hardcoded that files
    that currently do not exist (case: broken symlinks if symlinks are not per se
    excluded) will be > SILENTLY < ignored / skipped over.
    """

    def __init__(
        self,
        exclude_dir: list[str] | None,
        exclude_file: list[str] | None,
        include_dir: list[str] | None,
        include_file: list[str] | None,
    ) -> None:
        self._follow_symlink_dirs = False
        self.walked_dirs: dict[pl.Path, FileSizeStats] = dict()
        self._last_dir: pl.Path | None = None
        self._exclude_symlinked_file = lambda _: False
        self._exclude_dir = self._init_matcher(exclude_dir, False, False)
        self._exclude_file = self._init_matcher(exclude_file, True, False)
        self._include_dir = self._init_matcher(include_dir, False, True)
        self._include_file = self._init_matcher(include_file, True, True)
        return None

    def _init_matcher(
        self, glob_patterns: list[str] | None, match_filename: bool, include: bool
    ) -> list[typ.Callable[[str], bool]]:
        matching_functions = []
        if glob_patterns is None:
            # default matcher will be added below
            pass
        else:
            for glob_pattern in glob_patterns:
                if glob_pattern == PathType.hidden.name:
                    # check for: is hidden
                    matcher = self._get_match_hidden()
                elif glob_pattern == PathType.symbolic.name:
                    if match_filename:
                        # we cannot check for a symlink relative
                        # to the file name only, i.e. this check
                        # cannot be implemented like a filter
                        # operation on the file names only.
                        self._exclude_symlinked_file = self._get_match_symlink()
                    else:
                        # special setting for os.walk
                        if include:
                            self._follow_symlink_dirs = True
                        else:
                            self._follow_symlink_dirs = False
                    # symlinks are handled by the above settings and
                    # not by a matching function, i.e. there is
                    # nothing to append to the matching functions
                    continue
                else:
                    # check for: fixed string match in fp
                    matcher = self._get_match_generic(glob_pattern)
                matching_functions.append(matcher)
        if not matching_functions:
            matcher = self._get_match_default(include)
            matching_functions.append(matcher)
        return matching_functions

    def _get_match_default(self, include: bool) -> typ.Callable[[str], bool]:
        if include:

            def include_all(path: str) -> bool:
                """Default matcher for include check,
                always True, i.e. include everything

                Args:
                    path (str): file path or component thereof

                Returns:
                    bool: include/keep the path
                """
                return True

            return include_all
        else:

            def exclude_none(path: str) -> bool:
                """Default matcher for exclude check,
                always False, i.e. exclude nothing

                Args:
                    path (str): file path or component thereof

                Returns:
                    bool: exclude/drop the path
                """
                return False

            return exclude_none

    def _get_match_hidden(self) -> typ.Callable[[str], bool]:
        def is_hidden(file_path: str) -> bool:
            return pl.Path(file_path).name.startswith(".")

        return is_hidden

    def _get_match_symlink(self) -> typ.Callable[[pl.Path], bool]:
        def is_symlink(file_path: pl.Path) -> bool:
            return pl.Path(file_path).is_symlink()

        return is_symlink

    def _get_match_generic(self, pattern: str) -> typ.Callable[[str], bool]:
        def glob_match(glob_pat: str, path: str) -> bool:
            return fnm.fnmatch(path, glob_pat)

        partial = fnt.partial(glob_match, *(pattern,))
        return partial

    def keep_dirs(self, dir_paths: list[str]) -> None:
        """This method is specifically written to be compatible
        with `os.walk` in terms of filtering the list of subdirs
        in place. If not modified in place, `os.walk` will recurse
        into subdirectories that should not be visited.

        Args:
            dir_paths (list[str]): _description_

        Returns:
            _type_: _description_
        """
        delete_entries = []
        for idx, dir_path in enumerate(dir_paths):
            if any(check_exclude(dir_path) for check_exclude in self._exclude_dir):
                # any of the exclude checks triggered -> exclude
                delete_entries.append(idx)
                continue
            if not any(check_include(dir_path) for check_include in self._include_dir):
                # none of the include checks triggered -> exclude
                delete_entries.append(idx)
        # NB: crucial to delete entries in the list
        # from right to left, otherwise the index values
        # will be shifted if deleting from left to right
        # (low to high)
        for idx in sorted(delete_entries, reverse=True):
            del dir_paths[idx]
        return None

    def keep_files(self, filenames: list[str]) -> list[str]:
        retain_files = []
        for filename in filenames:
            if any(check_exclude(filename) for check_exclude in self._exclude_file):
                # any of the exclude checks triggered -> exclude
                continue
            if not any(check_include(filename) for check_include in self._include_file):
                # none of the include checks triggered -> exclude
                continue
            retain_files.append(filename)

        return retain_files

    def get_last_stats(self) -> FileSizeStats | None:
        if self._last_dir is None:
            return None
        else:
            return self.walked_dirs[self._last_dir]

    def get_stats(self, root_dir: pl.Path | None = None) -> FileSizeStats:
        if root_dir is not None:
            return self.walked_dirs[root_dir]

        total_files = 0
        total_size = 0
        min_size = sys.maxsize
        max_size = 0
        for _, dir_stats in self.walked_dirs.items():
            total_files += dir_stats.total_files
            total_size = dir_stats.total_size + total_size
            # the below access to the attribute .size is to calm
            # mypy even though FileSize is explicitly designed
            # to handle comparisons with int, but min/max here may
            # return either int or FileSize
            min_size = min(min_size, dir_stats.min_size.size)
            max_size = max(max_size, dir_stats.max_size.size)
        stats = FileSizeStats(
            total_files, FileSize(total_size), FileSize(min_size), FileSize(max_size)
        )
        return stats

    def collect_files(
        self, root_dir: pl.Path
    ) -> tuple[list[File], list[tuple[File, str]]]:
        """
        Collects files from the specified root directory.

        Args:
            root_dir (pl.Path): This is one of the user-supplied --archive-dirs
        Returns:
            list[File]: A list of File objects representing the collected files.
        """

        track_max_file_size = 0
        track_min_file_size = sys.maxsize
        track_total_file_size = 0
        collected_files = []
        skipped_files = []
        for toplevel, subdirs, filenames in os.walk(
            root_dir, topdown=True, followlinks=self._follow_symlink_dirs
        ):
            # NB: subdirs can be modified in-place to prune away parts of the
            # directory tree that we do not want; see
            # https://docs.python.org/3/library/os.html#os.walk
            self.keep_dirs(subdirs)
            filenames = self.keep_files(filenames)
            for filename in filenames:
                abs_path = pl.Path(toplevel, filename).absolute()
                # check for the full path if it is a symnlink
                if self._exclude_symlinked_file(abs_path):
                    continue
                # important: relative to archive/root dir
                rel_path = abs_path.relative_to(root_dir)
                fobj = File(abs_path=abs_path, rel_base=root_dir, rel_path=rel_path)
                if not fobj.exists:
                    skipped_files.append((fobj, "DOES-NOT-EXIST"))
                    continue
                if root_dir != fobj.rel_base:
                    skipped_files.append((fobj, "OUT-OF-PATH"))
                    continue
                if not fobj.is_readable:
                    skipped_files.append((fobj, "NOT-READABLE"))
                    continue
                track_max_file_size = max(track_max_file_size, fobj.size)
                track_min_file_size = min(track_min_file_size, fobj.size)
                track_total_file_size += fobj.size
                collected_files.append(fobj)
        num_files = len(collected_files)
        if num_files == 0:
            min_file_size = FileSize(0)
        else:
            min_file_size = FileSize(track_min_file_size)
        max_file_size = FileSize(track_max_file_size)
        total_file_size = FileSize(track_total_file_size)

        self.walked_dirs[root_dir] = FileSizeStats(
            num_files, total_file_size, min_file_size, max_file_size
        )
        self._last_dir = root_dir
        return collected_files, skipped_files
