"""Pilot: from the raw text of six clauses to rule candidates in the knowledge graph.

The model reads the clause itself, copies the words that carry a norm and names the log
activities that could record each event. Code does the rest: it checks every quotation,
number and direction, enumerates the readings, tries them on counterexamples and builds
the graph. Nothing runs as a rule before a person approves it.

Separate from v9.0: it imports the data loader and the language client of v90, and
changes nothing there.
"""

VERSION = "0.2"
