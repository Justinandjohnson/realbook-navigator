# Design

## Whose key is it

The request already carries a visitor identity in the `_WHO` contextvar, set by the door
middleware: empty for this machine, a signed 16-hex id for anyone else. That is the only
question that needs asking.

## Decisions

1. **One resolver, `_key_value(name)`.** Own file first, then the machine's environment.
   Callers do not know about files or visitors.
2. **One file chooser, `_key_file_for_who()`.** The owner gets `_keys_file()`; a visitor
   gets `BASE / "people" / <id> / "keys.json"`. The writer and the report both use it, so
   they cannot disagree.
3. **A visitor's save never touches the process environment.** Writing `os.environ` is what
   made one person's paste everyone's key. Only the owner's save may do that, because the
   owner is the one whose key lives there.
4. **The report is per-asker.** It shows what that person's requests will actually use, and
   masks it exactly as today. No key value, prefix, or length from another person is ever
   in the response.
5. **The audition takes the key as an argument.** A library that reads the environment
   cannot be asked "spend this person's key" and would silently spend the owner's.
6. **A visitor with no key of their own still uses the instance's key.** That is today's
   behaviour and it is the basis the allowance will later cap; this change must not break
   the app for someone who pasted nothing.

## Risks

- A visitor's file being unreadable must not break their session: the resolver falls back
  to the machine key, exactly as if they had not saved one.
- The visitor id is signed, so a forged cookie cannot reach another person's key file.
