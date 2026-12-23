"""One way to ask the language model: a closed form, checked by code, at most two repairs."""

from collections.abc import Callable, Mapping

from lawkg.extract import TEXT, TRIES, Client, _body, _conforms, _enum, _in_order, _list, _object, _repeat

__all__ = ["TEXT", "Client", "ask", "choice", "form", "many"]

form, many, choice = _object, _list, _enum


def ask(
    client: Client, name: str, system: str, user: Mapping, schema: dict, faults: Callable[[dict], list[str]]
) -> dict | None:
    """The first reply that has the form and no fault, or None. A refused reply is never used."""
    talk: list[dict] = []
    for _ in range(TRIES):
        reply = client.ask(_body(name, system, user, schema, talk))["content"]
        sound = _conforms(reply, schema)
        found = faults(reply) if sound else ["the reply is empty, cut off or not in the required form"]
        if not found:
            return reply
        talk = _repeat(talk, _in_order(reply, schema) if sound else reply, found)
    return None
