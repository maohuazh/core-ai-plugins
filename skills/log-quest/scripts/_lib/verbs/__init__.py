"""
Verb registry.

Each verb is a module exposing::

    add_parser(subparsers)      -> register its arguments
    run(args)                   -> return an envelope dict

The entry point only routes; all behaviour lives in the verb modules, so adding
a verb means adding a file and one line here.
"""

from __future__ import annotations

from . import (
    init,
    status,
    locate,
    flow,
    chain,
    keys,
    trace,
)

#: Registration order is the order shown in --help.
VERB_MODULES = (
    init,
    status,
    locate,
    flow,
    chain,
    keys,
    trace,
)
