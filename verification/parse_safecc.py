#!/usr/bin/env python3
"""Parse the findings of safecc / safec++ (the Safe C++ checker), which reports in the clang format

    Usage: <build log> | parse_safecc.py <sourcename>

    - a Safe C++ finding is an error with a rule code: file:line:column: error: message [SCX0036]
      the notes that follow it at the same location (its advice) are added to the description
    - an error with a rule code but without a location takes the location of the first note that follows it, or
      without one, the location of the error before it in the same compilation unit
    - other errors are compile errors: they keep the file from being checked, rule compile-error, or the warning
      that -Werror turned into an error ([-Werror,-Wnullability-extension] gives nullability-extension)
    - warnings are parsed as parse_gcc.py does
"""

import os
import re
import sys
import parse_gcc
import util
from util import Priority, create_link, eprint, get_rule_url, report

# file:line[:column]: kind: message, the location is optional
DIAGNOSTIC = re.compile(r"^(?:(?P<fileref>(?P<file>.+?):(?P<line>\d+)(?::\d+)?): )?(?P<kind>fatal error|error|warning|note): (?P<message>.*)$")
SAFE_RULE = re.compile(r"\s*\[(SCX\d+)\]$")
BRACKETED = re.compile(r"\s*\[([^\[\]]*)\]$")
# the end of a compilation unit: the summary of clang, or the progress line of ninja or make before the next one
UNIT_END = re.compile(r"^(\d+ errors? generated|\[\d+/\d+\] |\[ *\d+%\] )")


def location(match):
    """(fileref, filename, line) of a diagnostic, None when it has no location"""
    return (match.group("fileref"), match.group("file"), match.group("line")) if match.group("fileref") else None


class Finding:
    def __init__(self, where, rule, category, description):
        self.where, self.rule, self.category, self.description = where, rule, category, description
        self.advice = []
        self.collecting = True  # notes at the location of the finding are its advice, until a note elsewhere

    def add_note(self, match):
        if not self.where:
            self.where = location(match)
            self.collecting = False  # this note tells where, not what to do
        elif self.collecting and location(match) == self.where:
            self.advice.append(match.group("message"))
        else:
            self.collecting = False

    def report(self, source, previous):
        self.where = self.where or (previous.where if previous else None)
        if not self.where:
            eprint("parse_safecc.py: no location found for: " + self.description)
            return
        fileref, filename, line = self.where
        description = "; ".join([self.description] + self.advice)
        links = parse_gcc.create_default_link(filename, line)
        if self.rule != "compile-error":
            links += create_link(5, get_rule_url(source, self.rule))
        report(Priority.UNASSIGNED.value, "", "", fileref, source, self.rule, self.category, description, links)


def compile_error_rule(message):
    """the rule and description of an error without a Safe C++ rule code"""
    match = BRACKETED.search(message)
    if match:
        flags = [flag for flag in match.group(1).split(",") if flag.startswith("-W") and flag != "-Werror"]
        if flags:
            return flags[-1][2:], message[:match.start()]
    return "compile-error", message


def create_finding(match):
    """a Finding for an error, None for an error that does not name a file (such as 'too many errors emitted')"""
    message = match.group("message")
    safe_rule = SAFE_RULE.search(message)
    if safe_rule:
        return Finding(location(match), safe_rule.group(1), "safety", message[:safe_rule.start()])
    if not location(match):
        return None
    rule, description = compile_error_rule(message)
    return Finding(location(match), rule, "error", description)


def parse(lines, source):
    pending = None
    previous = None  # the last finding with a location in this compilation unit
    for line in lines:
        line = line.rstrip("\r\n")
        match = DIAGNOSTIC.match(line)
        unit_end = not match and UNIT_END.match(line)
        if pending and (unit_end or (match and match.group("kind") != "note")):
            pending.report(source, previous)
            previous = pending if pending.where else previous
            pending = None
        if unit_end:
            previous = None
        if not match:
            continue  # source lines, carets, 'In file included from'
        if match.group("kind") == "note":
            if pending:
                pending.add_note(match)
        elif match.group("kind") == "warning":
            parse_gcc.parse(line.strip(), source)
        else:
            pending = create_finding(match)
    if pending:
        pending.report(source, previous)


def show_usage():
    eprint("  I got arguments:", sys.argv)
    eprint(r"Usage: type <filename> | " + os.path.basename(__file__) + " <sourcename>")
    eprint(r"  the standard input (captured data from safecc / safec++) is transformed to opencanary format")
    eprint(r"  <sourcename> a name that identifies where input came from eg. safecc")
    eprint("")


def main():
    if len(sys.argv) < 2:
        eprint(os.path.basename(__file__) + " commandline error: invalid argument(s)\n")
        show_usage()
        sys.exit(1)
    parse(sys.stdin, sys.argv[1])


if __name__ == "__main__":
    util.run_main(main, show_usage)
