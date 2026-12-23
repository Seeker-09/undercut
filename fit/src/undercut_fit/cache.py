"""The local cache of pulled data, and the committed manifests that name what it should hold.

The raw rows never enter git (F1's database rights; OpenF1 and Jolpica data are CC BY-NC-SA). What
is committed is a hash and a row count per session and table, so anyone who runs the pull can tell
whether they hold the same data a published result was made from.
"""

import gzip
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from undercut_fit.snapshot import canonical_bytes, snapshot_hash

type Row = dict[str, Any]
type Manifest = dict[str, dict[str, Any]]

REPO = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Store:
    """Where the rows live (`cache`, ignored by git) and where their hashes do (`manifests`)."""

    cache: Path = REPO / "data" / "cache"
    manifests: Path = REPO / "data" / "snapshots"

    def path(self, source: str, year: int, session: str, table: str) -> Path:
        """Name the cache file of one table of one session."""
        return self.cache / source / str(year) / session / f"{table}.json.gz"

    def has(self, source: str, year: int, session: str, table: str) -> bool:
        """Say whether the table is cached."""
        return self.path(source, year, session, table).exists()

    def read(self, source: str, year: int, session: str, table: str) -> list[Row]:
        """Read a table's rows, in their hashed order."""
        rows: list[Row] = json.loads(gzip.decompress(self._bytes(source, year, session, table)))
        return rows

    def write(self, source: str, year: int, session: str, table: str, rows: list[Row]) -> None:
        """Write a table's rows; a crash part way leaves the old file, never half a new one."""
        path = self.path(source, year, session, table)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_bytes(gzip.compress(canonical_bytes(rows), mtime=0))
        part.replace(path)

    def manifest(self, source: str, year: int) -> Manifest:
        """Read a year's committed hashes, by session; empty when none were written yet."""
        path = self._manifest_path(source, year)
        if not path.exists():
            return {}
        manifest: Manifest = json.loads(path.read_text(encoding="utf-8"))
        return manifest

    def write_manifest(self, source: str, year: int, manifest: Manifest) -> None:
        """Write a year's hashes, sessions in number order, one line per table."""
        path = self._manifest_path(source, year)
        path.parent.mkdir(parents=True, exist_ok=True)
        ordered = {key: manifest[key] for key in sorted(manifest, key=int)}
        text = json.dumps(ordered, indent=1, ensure_ascii=False) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")

    def years(self, source: str) -> list[int]:
        """List the years a source has hashes for."""
        return sorted(int(p.stem) for p in (self.manifests / source).glob("*.json"))

    def verify(self) -> list[str]:
        """Check every hashed table against the cache; name each one missing or different."""
        problems = []
        for source in ("openf1", "jolpica"):
            for year in self.years(source):
                for session, entry in self.manifest(source, year).items():
                    for table, wanted in entry["tables"].items():
                        name = f"{source} {year} {session} {table}"
                        if not self.has(source, year, session, table):
                            problems.append(f"{name}: not in the cache (run the pull)")
                        elif (
                            snapshot_hash(self.read(source, year, session, table))
                            != (wanted["sha256"])
                        ):
                            problems.append(f"{name}: the cached data is not what was hashed")
                    problems += self._unhashed(source, year, session, set(entry["tables"]))
        return problems

    def _unhashed(self, source: str, year: int, session: str, hashed: set[str]) -> list[str]:
        """Name the tables a killed pull cached and never hashed: every later step skips them."""
        folder = self.path(source, year, session, "any").parent
        cached = {path.name.split(".")[0] for path in folder.glob("*.json.gz")}
        return [
            f"{source} {year} {session} {table}: cached but never hashed (run the pull)"
            for table in sorted(cached - hashed)
        ]

    def _manifest_path(self, source: str, year: int) -> Path:
        return self.manifests / source / f"{year}.json"

    def _bytes(self, source: str, year: int, session: str, table: str) -> bytes:
        return self.path(source, year, session, table).read_bytes()


def in_order(rows: list[Row]) -> list[Row]:
    """Sort rows by their own bytes, so a source that answers in another order hashes the same."""
    return sorted(rows, key=canonical_bytes)
