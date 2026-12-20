# watchmend

Check, explain and fix Debian `debian/watch` files, and verify them with `uscan`.

Version 0.1. Python standard library only, Python 3.9 or newer.

## Safe by default

- `check`, `fix` and `explain` never use the network.
- `fix` only prints a diff. It changes a file only with `--write`.
- `verify` is the only command that uses the network (it runs `uscan
  --no-download`), and it refuses to run without `--allow-network`.
- A fix is applied only when the result is certain. If watchmend would have to
  guess, it leaves the file alone and says why.
- Comments and fields it does not know are kept.

## Install and run

```
git clone https://github.com/VyankateshRohokale/watchmend.git
cd watchmend
pip install -e .          # or: PYTHONPATH=src python3 -m watchmend ...
watchmend --help
```

## Commands

```
watchmend check   [PATH...] [--json]
watchmend fix     [PATH...] [--write] [--json]
watchmend verify  [PATH] --allow-network [--package NAME] [--upstream-version V] [--json]
watchmend explain CODE [--json]
```

`PATH` defaults to `debian/watch`.

Exit codes: `0` nothing to report, `1` warnings found (`check`), something was
not fixed (`fix`) or uscan found nothing (`verify`), `2` usage or file error.

## Rules

| Code  | Severity | What it finds |
|-------|----------|---------------|
| DW001 | warning  | the file is format version 4 or older, not version 5 |
| DW002 | warning  | an old PyPI URL (`pypi.python.org`, `pypi.io`, `pypi.debian.net`) |
| DW003 | info     | a PyPI `Dist` name with a dash or dot: the sdist file may use underscores |
| DW004 | warning  | a GitHub file pattern that does not match tags starting with `v` |
| DW007 | info     | mangle options (`uversionmangle`, `filenamemangle`, ...) that must be kept |

`watchmend explain DW004` prints the long explanation.

## Examples

Check a version 4 file that uses an old PyPI URL:

```
$ watchmend check tests/fixtures/stomper/watch
tests/fixtures/stomper/watch:1: DW001 warning: watch file uses format version 4 [fixable]
tests/fixtures/stomper/watch:2: DW002 warning: old PyPI URL https://pypi.python.org/packages/source/s/stomper/stomper-(.+).tar.gz [fixable]
```

See the fix as a diff. The `uversionmangle` rule is kept (DW007):

```
$ watchmend fix tests/fixtures/braceexpand/watch
--- a/tests/fixtures/braceexpand/watch
+++ b/tests/fixtures/braceexpand/watch
@@ -1,3 +1,5 @@
-version=4
-opts=uversionmangle=s/(rc|a|b|c)/~$1/ \
-https://pypi.debian.net/braceexpand/braceexpand-(.+)\.tar\.gz
+Version: 5
+
+Template: Pypi
+Dist: braceexpand
+Uversion-Mangle: s/(rc|a|b|c)/~$1/
applied DW001: converted to format version 5
applied DW002: old PyPI URL replaced by Template: Pypi
applied DW007: uversionmangle kept as Uversion-Mangle
```

Write the fix into the file:

```
$ watchmend fix --write debian/watch
```

Machine readable output:

```
$ watchmend check --json tests/fixtures/junitparser/watch
{
  "files": [
    {
      "findings": [
        {"code": "DW001", "fixable": true, "line": 1,
         "message": "watch file uses format version 4", "severity": "warning"},
        {"code": "DW004", "fixable": true, "line": 2,
         "message": "pattern .*/([\\d\\.]+)\\.tar\\.gz does not match tags that start with v",
         "severity": "warning"}
      ],
      "format": 4,
      "path": "tests/fixtures/junitparser/watch"
    }
  ]
}
```

(The real output is indented one field per line; it is shortened here.)

`verify` asks for permission first:

```
$ watchmend verify debian/watch
verify runs uscan, which uses the network; run it again with --allow-network
```

With `--allow-network` it runs `uscan --no-download --verbose --watchfile PATH
--package NAME --upstream-version 0` and prints `ok` with the newest version
and the download file name uscan found, or `failed` with uscan's last message. Real output from the fixtures (uscan, run with network):

```
$ watchmend verify --allow-network --package junitparser tests/fixtures/junitparser/watch
tests/fixtures/junitparser/watch: ok: uscan found 5.0.1, download name 5.0.1.tar.gz
$ watchmend verify --allow-network --package junitparser tests/fixtures/junitparser/watch.expected
tests/fixtures/junitparser/watch.expected: ok: uscan found 5.0.3, download name junitparser-5.0.3.tar.gz
$ watchmend verify --allow-network --package pytest-gitconfig tests/fixtures/pytest-gitconfig/watch
tests/fixtures/pytest-gitconfig/watch: failed: In tests/fixtures/pytest-gitconfig/watch no matching files for watch source: https://pypi.debian.net/pytest-gitconfig/
```

The first two lines show DW004 at work: the old pattern stops at 5.0.1, the
fixed one finds 5.0.3. The package name is read from `debian/changelog` next to the watch file, or given with
`--package`.

## What fix converts

`fix` converts a version 4 file to version 5 only when all of these hold:

- there is exactly one entry, with no version policy and no script field;
- every option is a known mangle option (`uversionmangle`, `dversionmangle`,
  `dirversionmangle`, `oversionmangle`, `pagemangle`, `downloadurlmangle`,
  `filenamemangle`, `pgpsigurlmangle`), and each is kept under its version 5
  name, for example `Uversion-Mangle:`. The exception is a GitHub entry with
  `filenamemangle`, `downloadurlmangle` or `pagemangle`: the version 5 GitHub
  template matches the API tag URL, so these rules stop matching and uscan
  names the download `1.4.1` instead of `python-atomicwrites-1.4.1.tar.gz`.
  Such a file is not converted (see `tests/fixtures/python-atomicwrites`);
  drop the option by hand and check the name with `verify`;
- the URL is an old PyPI URL with the usual `name-(version).ext` file pattern
  (`Template: Pypi`), or a `github.com/OWNER/PROJECT/tags` (or `/releases`) URL
  with a plain `(version).tar.gz` pattern (`Template: GitHub`).

Otherwise nothing is converted. If the entry is a GitHub entry whose pattern
only misses the `v`, DW004 is still fixed in place (`v?` is added before the
version group) and the rest of the file stays as it is.

## Limits in 0.1

- Mangle rules are copied as they are. Version 5 can read some rules
  differently, so run `verify` after a conversion.
- DW003 only points at a risk. Offline, watchmend cannot know the real sdist
  file name. `tests/fixtures/pytest-gitconfig` shows the case: `check` gives
  DW003, `verify` fails (`no matching files for watch source`), and with
  `Dist: pytest_gitconfig` `verify` finds 0.9.0.
- Only one entry per file is converted.

## Tests

```
PYTHONPATH=src python3 -m unittest discover -s tests -t .
```

No test uses the network. The CLI and verify tests fail if they open a socket,
and `uscan` is replaced by a stub. The parser, rules and fix tests only work on
text and never touch a socket. The fixtures in `tests/fixtures` are the real
`debian/watch` files of stomper, junitparser, braceexpand,
python-django-contrib-comments, python-atomicwrites and
python-pytest-gitconfig, with the expected fixed file next to each one that can
be converted.

## License

MIT, see `LICENSE`.
