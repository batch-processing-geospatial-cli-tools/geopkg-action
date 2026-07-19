# geobbox-example

A deliberately tiny geospatial CLI. It exists so that `.github/workflows/self-test.yml`
can point `geopkg-action` at a real project — one with a `pyproject.toml`, a lint
config, type annotations, a test suite and something to build — and prove that the
action works end to end.

It has no runtime dependencies on purpose: the self-test should fail when the
action is broken, not when a wheel is briefly unavailable on PyPI.

```console
$ geobbox '{"type": "Point", "coordinates": [7.4, 46.9]}'
7.400000 46.900000 7.400000 46.900000
```
