# Intent: fix the verified findings of the 2026-12-30 code audit

An audit of `services/` and `extensions/` reported lost alerts, records that never
expire, wrong experiment results and unsafe extension manifests. Each finding was
checked against the code before it was accepted. The aim is that what Fawkes runs,
and what it offers as an add-on, behaves as it says it does.

Out of scope: security findings that belong in a private advisory.
