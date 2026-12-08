# tasks

- [x] proposal, design, spec
- [ ] allowance store (micro-dollars, per visitor, owner exempt)
- [ ] `/api/allowance` (read) and `/api/allowance/report` (price a turn)
- [ ] the gate in `/api/realtime/session` (402, no credential minted)
- [ ] the page reports usage after each turn and shows what is left
- [ ] the stop is visible, with the key field beside it
- [ ] guards: fresh allowance, two visitors, owner exempt, priced turn, no usage, clamp, 402 at zero, own key not metered, no key in the body
- [ ] suite ALL PASS, release.sh, tag, restart, public check
