# Intent: each application metric reaches Prometheus by one path

**Who:** whoever relies on the DORA rules, including the release gate. **Why now:** Prometheus is
`OOMKilled` at its limit, the DORA rules time out and golden path verification stays red (#3813).

**Goal:** stop the collector sending a second copy of metrics Prometheus already scrapes (#3899).

**Non-goals:** bounding path labels (#3890), image push credentials, memory limits, other namespaces.
