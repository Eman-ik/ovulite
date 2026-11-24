"""The release this code is (demo critical path step 17, DEC-107).

One place: the API's own description and `/health` read it, and `frontend/package.json` says the same, which
`tests/regression/test_version.py` checks. The git tag of a release is `v` + this value. Before 18 November the API
said 0.1.0 in one place and 0.5.0 in another.
"""
VERSION = "0.11.0"
