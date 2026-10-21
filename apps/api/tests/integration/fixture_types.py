"""Callable shapes of the shared integration fixtures.

These aliases live in their own module rather than in `conftest.py` so that test
modules can import them without importing the conftest, which pytest owns and
loads by its own rules.

Having real types here is what removes the `# type: ignore[no-untyped-def]`
suppression from every test that takes one of these fixtures. That suppression
was not harmless: it silenced type checking for the WHOLE signature, and because
it had to sit on the `def` line as a trailing comment it also blocked the
formatter from wrapping those lines, which is what put `ruff format` and
`ruff check` in conflict.
"""

from collections.abc import Callable

#: Returns a real Keycloak access token for a synthetic role key.
#: Role keys are the keys of `conftest.ROLE_USERS`.
TokenFactory = Callable[[str], str]

#: Builds an `Authorization: Bearer <token>` header for a synthetic role key.
AuthHeaderFactory = Callable[[str], dict[str, str]]
