# Verification scope

Run `python -m unittest discover -s tests -q` and `python tests/probe.py --out <new result.json>` with the installed dependency profile. The latter starts the real STDIO entry from a foreign cwd and Chinese/space workspace, discovers seven tools, executes both catalogue workflows, validates actual data changes/report bytes and true negative findings, checks guards/UNKNOWN/unknown former native tool and EOF. Source export hashes remain unchanged.

The second catalogue workflow deliberately compares a changed INT against a BOOL contract and returns a FAIL finding with a saved report. That is a successful negative audit case, not a failed server launch or a claim that the project compiled. No native engineering or HMI/device runtime is tested or provided.

Distribution inventory, clean installation and remote-source checks are reported separately with exact SHA. Full EngiAxis host configuration, second-machine/platform tests and marketplace publication remain NOT RUN until maintainers integrate and verify them.

Local candidate: 11 contract/distribution tests PASS; fresh ZIP + Windows Python3.12 environment hash installation/pip check and all7 real MCP tools PASS. Both catalogue workflows run, including the deliberate INT/BOOL binding FAIL finding with report files. Inventory/hash, extra executable/cache file and unexpected runtime-import negative tests PASS. Exact remote distribution SHA and archive revalidation are recorded in the separate intake lock after upload. This does not certify full EngiAxis host/market installation.

Packaging follow-up: the first remote candidate had a provenance JSON CRLF/Git-LF hash mismatch, correctly rejected before admission. Provenance is now generated inside the byte-canonical build payload, and an actual Git archive/core.autocrlf=true regression checks every locked file. Twelve local tests pass; the superseding immutable remote SHA is revalidated separately. No integrity check was relaxed.
