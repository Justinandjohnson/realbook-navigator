# Tasks

- [ ] `_key_file_for_who()` and `_key_value(name)` in `server.py`
- [ ] `_keys_report()` reads through `_key_value`
- [ ] `POST /api/settings/keys` writes to `_key_file_for_who()`; env only for the owner
- [ ] `GET /api/settings` reports the asker's own file
- [ ] realtime session, OpenRouter calls, and `audition` all resolve through `_key_value`
- [ ] settings pane names whose key it is
- [ ] suite guards: visitor key isolated, owner key not overwritten, no value in any report
- [ ] real run against the public instance with a scratch key file
