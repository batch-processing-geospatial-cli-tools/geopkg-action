<h1>geopkg-action</h1>

A composite GitHub Action that lints, type-checks, tests, builds and publishes a Python
geospatial CLI — including the GDAL and PROJ setup that usually breaks geospatial CI.

Documentation and background articles: [batch-processing.com](https://www.batch-processing.com).

## The problem

Setting up CI for an ordinary Python package is five lines of YAML. Setting up CI for a
package that touches GDAL is a weekend, because GDAL is not one thing. It is a C library,
a set of data files, a `gdal-config` script, a PROJ database that has to match, and a
Python binding that may or may not have been compiled against any of them. Get one of
them out of step and the failure is never a clean import error. It is
`ERROR 4: Unable to open EPSG support file gcs.csv` on line 300 of a test, or a
reprojection that is quietly 40 metres off.

The three mistakes that account for most of it:

1. **Setting `GDAL_DATA` and `PROJ_LIB` when you are using wheels.** `rasterio`,
   `pyogrio` and `pyproj` ship manylinux wheels with GDAL and PROJ *vendored inside the
   wheel*, along with their own data files. If the runner image (or a previous step, or a
   helpful blog post) exports `PROJ_LIB=/usr/share/proj`, the vendored PROJ reads a
   different version's database. The right move in wheels mode is to *clear* those
   variables, not to set them.
2. **Setting them with `export` in an `apt` job.** A `run:` step's `export` dies with the
   step. Variables that later steps need have to be appended to `$GITHUB_ENV`.
3. **Installing `libgdal-dev` and then `pip install GDAL` without pinning.** The pip
   version has to be exactly `gdal-config --version`, and the compiler has to be pointed
   at `/usr/include/gdal`.

This action encodes the correct answer for each of the four provisioning modes, then does
the rest of the job — ruff, mypy, pytest with a coverage gate, `python -m build`, artifact
upload and PyPI trusted publishing — behind one `uses:` block.

## Quickstart

```yaml
name: CI
on:
  push:
    branches: [main]
  pull_request:

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: batch-processing-geospatial-cli-tools/geopkg-action@v1
        with:
          extras: dev
```

That checks out nothing on its own — the action deliberately fails with a readable message
if you forget `actions/checkout` — then sets up Python 3.12 and uv, installs your project
with its `dev` extra, and runs ruff, mypy, pytest with coverage, and a build. The versions
of Python, GDAL and PROJ, the test count and the coverage number land in the job summary.

The action expects your project's extras to provide the tools it runs: `ruff` if
`lint` is on, `mypy` if `typecheck` is on, `pytest` and `pytest-cov` if `test` and
`coverage` are on. It does not install tools behind your back, so the versions in CI are
the versions in your lockfile.

## Usage examples

### Minimal — a pure-wheels project

Most geospatial Python projects need no system GDAL at all. This is the default, and the
fastest configuration:

```yaml
      - uses: actions/checkout@v4
      - uses: batch-processing-geospatial-cli-tools/geopkg-action@v1
        with:
          python-version: "3.13"
          gdal: wheels
          extras: dev
          min-coverage: "85"
```

### Matrix across GDAL versions

If your tool shells out to `ogr2ogr` or builds the GDAL bindings from source, you need to
know it works on more than one GDAL. The `apt` mode adds the UbuntuGIS PPA when a version
is pinned; `conda-forge` covers versions Ubuntu never packaged:

```yaml
jobs:
  matrix:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        include:
          - python-version: "3.11"
            gdal: apt
            gdal-version: "3.8"
          - python-version: "3.12"
            gdal: apt
            gdal-version: "3.9"
          - python-version: "3.13"
            gdal: conda-forge
            gdal-version: "3.10"
    steps:
      - uses: actions/checkout@v4
      - uses: batch-processing-geospatial-cli-tools/geopkg-action@v1
        with:
          python-version: ${{ matrix.python-version }}
          gdal: ${{ matrix.gdal }}
          gdal-version: ${{ matrix.gdal-version }}
          extras: dev
```

Every leg gets `GDAL_CONFIG`, `GDAL_VERSION`, `GDAL_DATA` and `PROJ_LIB` exported to
`$GITHUB_ENV`, all four taken from the same installation, so your own steps after the
action see a coherent environment.

### Release and publish

Publishing uses PyPI trusted publishing, so there is no API token to rotate — only the
`id-token: write` permission and a publisher configured on PyPI for this repository and
workflow:

```yaml
jobs:
  release:
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      id-token: write
      contents: read
    steps:
      - uses: actions/checkout@v4
      - id: package
        uses: batch-processing-geospatial-cli-tools/geopkg-action@v1
        with:
          extras: dev
          min-coverage: "90"
          publish: pypi
      - name: Tag the release notes with what shipped
        run: |
          echo "Published ${{ steps.package.outputs.version }}"
          echo "Coverage was ${{ steps.package.outputs.coverage-percent }}%"
```

## Inputs

| Input | Default | Description |
| --- | --- | --- |
| `python-version` | `3.12` | Python version, passed to `actions/setup-python`. |
| `gdal` | `wheels` | GDAL provisioning mode: `none`, `wheels`, `apt` or `conda-forge`. See below. |
| `gdal-version` | *(empty)* | GDAL version to pin. Valid only with `apt` or `conda-forge`; rejected in `wheels` mode. |
| `install` | `uv` | Dependency installer: `uv` or `pip`. |
| `extras` | *(empty)* | Optional-dependency extras to install, comma or space separated (e.g. `dev,test`). |
| `lint` | `true` | Run `ruff check` and `ruff format --check`. |
| `typecheck` | `true` | Run `mypy`. |
| `test` | `true` | Run `pytest`. |
| `test-args` | *(empty)* | Extra arguments appended to the `pytest` invocation. |
| `coverage` | `true` | Collect coverage, expose it as an output, show it in the summary. Ignored when `test` is `false`. |
| `min-coverage` | *(empty)* | Minimum total statement coverage percentage. Empty means measure but do not gate. |
| `build` | `true` | Run `python -m build` and upload the wheel and sdist as an artifact. |
| `publish` | `none` | Publish target: `none`, `testpypi` or `pypi`. Requires `id-token: write`. |
| `working-directory` | `.` | Directory containing the project's `pyproject.toml`. |
| `cache` | `true` | Cache dependency downloads between runs. |

Boolean inputs must be the strings `true` or `false`. Anything else fails the job
immediately with a message naming the input — GitHub treats *every* non-empty string as
truthy in an `if:`, including `"False"`, so silently accepting a typo would mean a `lint:
False` that lints anyway.

## Outputs

| Output | Description |
| --- | --- |
| `wheel-path` | Path to the built wheel, relative to `working-directory`. Empty when `build` is `false`. |
| `sdist-path` | Path to the built sdist, relative to `working-directory`. Empty when `build` is `false`. |
| `coverage-percent` | Total statement coverage as a percentage, e.g. `93.41`. Empty when coverage was not collected. |
| `version` | Version of the built distribution, read from the wheel filename. |

## GDAL modes

| Mode | What it does | When to use it |
| --- | --- | --- |
| `none` | Nothing. | Your package never touches GDAL. |
| `wheels` | Installs nothing; clears any inherited `GDAL_DATA`, `PROJ_LIB`, `PROJ_DATA` and `GDAL_CONFIG`. | The default. `rasterio`, `pyogrio`, `pyproj`, `shapely` from PyPI. |
| `apt` | Installs `gdal-bin`, `libgdal-dev`, `proj-bin` and `proj-data`, adds the UbuntuGIS PPA when `gdal-version` is set, then exports `GDAL_CONFIG`, `GDAL_VERSION`, `GDAL_DATA`, `PROJ_LIB`, `PROJ_DATA` and the two include paths to `$GITHUB_ENV`. | You build the `GDAL` Python bindings from source, or shell out to `gdalwarp`/`ogr2ogr`. |
| `conda-forge` | Sets up a miniforge environment, installs `gdal` and `proj` from conda-forge, and puts its `bin` on `$GITHUB_PATH`. | You need a GDAL version Ubuntu does not package. |

In `apt` mode with a pin, the package specifier becomes `libgdal-dev=3.8.4*`. The trailing
glob is deliberate: Ubuntu package versions carry a build suffix (`3.8.4+dfsg-1build2`)
that nobody wants to write in a workflow file.

The `conda-forge` mode exports the environment through `$GITHUB_PATH` rather than relying
on `conda activate`. That keeps every subsequent step on a plain `shell: bash`, which
composite actions require in the first place — a `run` step without an explicit `shell`
is one of the two or three errors that make a composite action fail before it starts.

## How it works

The action is `action.yml` plus a small, dependency-free Python package (`geopkg_action`)
that it installs into a throwaway virtualenv on the runner. Anything that needs real
parsing lives in the Python:

- `geopkg_action.inputs` turns the fifteen input strings into a validated dataclass and
  rejects bad enum values, bad booleans and out-of-range percentages with messages that
  name the offending input.
- `geopkg_action.gdal` resolves the provisioning plan — apt packages, repositories, conda
  packages, which variables to export and which to clear — for each mode.
- `geopkg_action.coverage` reads the total out of a Cobertura XML or `coverage json`
  report and enforces the threshold, because `--cov-fail-under` can fail a job but cannot
  hand the number back for the `coverage-percent` output.
- `geopkg_action.summary` renders the job summary table.

Two design decisions are worth spelling out. First, the helper package has **no
third-party dependencies** and is installed in its own virtualenv, so it can never
perturb the versions your project resolves. Second, the `if:` guards read *step outputs*
from the validation step rather than raw inputs, which means a disabled stage is skipped
based on a value that has already been parsed and checked.

## Development

```bash
git clone https://github.com/batch-processing-geospatial-cli-tools/geopkg-action.git
cd geopkg-action
uv sync --extra dev

uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov --cov-report=term-missing
```

The suite covers the helper package directly, and `tests/test_action_schema.py` loads
`action.yml` with PyYAML to assert that it is valid composite-action metadata: every
referenced input is declared, every declared input is used, every `run` step sets
`shell: bash`, every output is wired to a real step id, the defaults match
`geopkg_action.inputs.DEFAULTS`, and every input and output appears in the tables above.

`.github/workflows/self-test.yml` is the part that proves the action works. It runs the
action from the checked-out repo (`uses: ./`) against the small project in `example/`, in
both `wheels` and `apt` modes, then asserts from the *calling* job that the outputs are
populated and that the GDAL environment variables the action exported are real and
mutually consistent. A third job turns every optional stage off and checks that nothing
ran.

## Further reading

Longer write-ups of the problems this action packages up:

- [Packaging & CI/CD for a Python Geospatial CLI](https://www.batch-processing.com/cli-architecture-design-patterns/packaging-and-cicd/)
- [Matrix Testing a Geospatial CLI Across GDAL Versions](https://www.batch-processing.com/cli-architecture-design-patterns/packaging-and-cicd/matrix-testing-a-geospatial-cli-across-gdal-versions/) — the reasoning behind the `apt` and `conda-forge` matrix legs.
- [Managing GDAL and PROJ Environment Variables Across Shells](https://www.batch-processing.com/cli-architecture-design-patterns/environment-variable-sync/managing-gdal-and-proj-env-vars-across-shells/) — why `wheels` mode clears the variables that `apt` mode sets.
- [Building a Docker Image with GDAL for a Python CLI](https://www.batch-processing.com/cli-architecture-design-patterns/packaging-and-cicd/building-a-docker-image-with-gdal-for-a-python-cli/) — the same provisioning problem, one layer down.
- [Handling Missing Dependencies Gracefully in Click Apps](https://www.batch-processing.com/cli-architecture-design-patterns/click-vs-typer-for-geospatial-workflows/handling-missing-dependencies-gracefully-in-click-apps/) — what a CLI should do when the GDAL setup is wrong at runtime rather than at build time.

## License

MIT — see [LICENSE](LICENSE).
