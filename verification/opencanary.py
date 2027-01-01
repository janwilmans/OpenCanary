#!/usr/bin/env python3
""" OpenCanary entry point.

    opencanary.py init                      write a starter opencanary.toml in the current directory
    opencanary.py run [-c opencanary.toml]  parse, filter, prioritize and report according to the configuration
    opencanary.py <command> [args...]       run one stage, input/output is stdin/stdout like the scripts themselves

    commands: parse-gcc, parse-msvc, parse-safecc, cpp-issues, cppcheck, compile-flags, interest, customize, links,
              prioritize, deduplicate, low-hanging, sort, report, summary, metrics, environment, regression
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

COMMANDS = {
    "parse-gcc": "parse_gcc.py",
    "parse-msvc": "parse_msvc.py",
    "parse-safecc": "parse_safecc.py",
    "cpp-issues": "oc_cpp_issues.py",
    "cppcheck": "cppcheck.py",
    "compile-flags": "compile_flags.py",
    "interest": "tr_interest.py",
    "customize": "tr_customize.py",
    "links": "apply_links.py",
    "prioritize": "apply_team_priorities.py",
    "deduplicate": "deduplicate.py",
    "low-hanging": "apply_low_hanging_fruit.py",
    "sort": "sortby.py",
    "report": "create_report.py",
    "summary": "create_summary.py",
    "metrics": "create_metrics.py",
    "environment": "apply_environment.py",
    "regression": "tr_regression.py",
}

# stages that produce their output without reading stdin
NO_STDIN_COMMANDS = {"cpp-issues", "cppcheck", "compile-flags"}

STARTER_CONFIG = '''# OpenCanary configuration, all relative paths are relative to this file.
# use forward slashes in paths, also on Windows ("c:/project/src"): in TOML a backslash starts an escape sequence
# run with: opencanary.py run

# one [[input]] table for every log or location to analyse
#   format  gcc | msvc          the log file is parsed (gcc also handles clang output)
#           safecc              the log file of a safecc / safec++ build is parsed: its Safe C++ findings (errors with
#                               an SCX rule), the compile errors that keep a file from being checked, and warnings
#           cpp-issues          the directory is scanned for common C++ problems
#           cppcheck            cppcheck analyses the directory, or compile_commands.json (or its build directory)
#                               with its flags (needs cppcheck, or set CPPCHECK to its path)
#           compile-flags       compile_commands.json (or its build directory): targets with another language standard
#                               or other ABI relevant flags than the rest, a cause of ODR violations
#           issues              the issues.txt of an earlier opencanary.py run, such as another CI job: used as they
#                               are (interest and customize were applied there), combined with the other inputs for
#                               the links, the priorities, the low hanging fruit and the sorting
#   source  name shown in the 'source' column (defaults to the format)
[[input]]
format = "gcc"
source = "gcc"
path = "build/gcc.log"

# [[input]]
# format = "cpp-issues"
# path = "."

# [[input]]
# format = "cppcheck"
# path = "."
# options = ["--library=qt"]            extra options for cppcheck

# [[input]]
# format = "compile-flags"
# path = "build/compile_commands.json"
# macros = ["MYLIB_CONFIG_*"]           also compare these macros (globs), project settings that change types
# ignore_settings = ["runtime library"] do not compare these settings, as named in the report
# ignore_targets = ["*_legacy"]         leave out these targets (globs), built differently on purpose

# [[input]]
# format = "issues"
# path = "issues-cppcheck.txt"          the issues.txt of a CI job that ran cppcheck, in the artifacts of that job

[rules]
# all optional, shown with their defaults (the files in the verification/rules directory)
# priorities = "priorities.txt"
# interest = "interest.txt"
# customize = "customize.txt"
# links = "links.txt"
# low_hanging_threshold = 20

[customize]
# options for tr_customize.py, all optional
# msvc = false              show windows style paths in the report
# display_depth = 0         strip n leading path elements from the path in the report
# reference_depth = 0       strip n leading path elements when creating the link to the source

[output]
issues = "issues.txt"       # the prioritized work list
report = "report.html"      # the html report, [[keywords]] are filled using the environment file
# summary = "summary.html"  # issues per category and team, as e-mail body (Outlook friendly)
# report_url = "[[job-url]]/artifacts/file/report.html"  # link from the summary to the full report
# metrics = "metrics.txt"   # number of issues per rule, team, ... in the OpenMetrics format, for monitoring over time
# environment = "env.txt"   # key=value file (CI_JOB_URL, CI_PROJECT_URL, CI_COMMIT_SHA, ...), see apply_environment.py
'''


def script(name):
    return [sys.executable, os.path.join(HERE, COMMANDS.get(name, name))]


def run_stage(command, data=None):
    """run one stage, returns its stdout as bytes; stderr is passed through"""
    result = subprocess.run(command, input=data, stdout=subprocess.PIPE, check=False)
    if result.returncode != 0:
        raise SystemExit(f"opencanary: stage '{os.path.basename(command[1])}' failed with exit code {result.returncode}")
    return result.stdout


def load_config(filename):
    try:
        import tomllib  # python 3.11+
    except ImportError:
        try:
            import tomli as tomllib
        except ImportError:
            raise SystemExit("opencanary: reading the configuration needs python 3.11 or newer, or 'pip install tomli'")
    with open(filename, "rb") as f:
        return tomllib.load(f)


# the keys of a compile-flags [[input]] and the option of compile_flags.py that each one repeats
COMPILE_FLAGS_OPTIONS = {"macros": "--macro", "ignore_settings": "--ignore-setting", "ignore_targets": "--ignore-target"}


def compile_flags_options(item):
    """the options of compile_flags.py from the keys of its [[input]]: a list of strings, or one string"""
    options = []
    for key, option in COMPILE_FLAGS_OPTIONS.items():
        values = item.get(key, [])
        values = [values] if isinstance(values, str) else values
        if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
            raise SystemExit(f"opencanary: {key} of the compile-flags input must be a list of strings")
        options += [f"{option}={value}" for value in values]
    return options


def cppcheck_options(item):
    """the options of cppcheck.py from the options key of its [[input]]: a list of strings, or one string"""
    values = item.get("options", [])
    values = [values] if isinstance(values, str) else values
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise SystemExit("opencanary: options of the cppcheck input must be a list of strings")
    return [f"--option={value}" for value in values]


# the number of fields of an issue line: priority|team|component|file|source|rule|category|description|links
ISSUE_FIELDS = 9


def read_issues(location):
    """the issues of an earlier run (opencanary.py run, [output] issues); stops on a line that is not an issue, such
    as a compiler log given as format = "issues" by mistake"""
    with open(location, "rb") as f:
        data = f.read()
    for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
        if line.strip() and len(line.split("|")) != ISSUE_FIELDS:
            raise SystemExit(f"opencanary: {location}:{number} is not an issue line ({ISSUE_FIELDS} fields separated by '|'), "
                             f"format = \"issues\" takes the issues.txt of an earlier opencanary.py run")
    return data if data.endswith(b"\n") or not data else data + b"\n"


def run_pipeline(config, base):
    def path(value):
        return value if os.path.isabs(value) else os.path.join(base, value)

    rules, customize, output = config.get("rules", {}), config.get("customize", {}), config.get("output", {})
    inputs = config.get("input", [])
    if not inputs:
        raise SystemExit("opencanary: no [[input]] defined in the configuration")

    data = b""
    processed = b""  # issues of earlier runs, already through interest and customize
    for item in inputs:
        fmt, location = item.get("format"), path(item["path"])
        source = item.get("source", fmt)
        if fmt in ("gcc", "msvc", "safecc"):
            with open(location, "rb") as f:
                data += run_stage(script("parse-" + fmt) + [source], f.read())
        elif fmt == "cpp-issues":
            data += run_stage(script("cpp-issues") + [location])
        elif fmt == "cppcheck":
            data += run_stage(script("cppcheck") + [location] + cppcheck_options(item))
        elif fmt == "compile-flags":
            data += run_stage(script("compile-flags") + [location] + compile_flags_options(item))
        elif fmt == "issues":
            processed += read_issues(location)
        else:
            raise SystemExit(f"opencanary: unknown input format {fmt!r}, expected gcc, msvc, safecc, cpp-issues, cppcheck, compile-flags or issues")

    def rules_option(key):
        return ["--rules", path(rules[key])] if key in rules else []

    customize_args = [f"--{key.replace('_', '-')}={customize[key]}" for key in ("display_depth", "reference_depth") if key in customize]
    if customize.get("msvc"):
        customize_args.append("--msvc")
    threshold = ["--threshold", str(rules["low_hanging_threshold"])] if "low_hanging_threshold" in rules else []

    data = run_stage(script("interest") + rules_option("interest") + (["--msvc"] if customize.get("msvc") else []), data)
    data = run_stage(script("customize") + rules_option("customize") + customize_args, data)
    # the issues of earlier runs join here: their paths are already customized, and customizing them again would cut
    # them twice; the priorities and the low hanging fruit are set again for the combined issues
    data += processed
    data = run_stage(script("links") + rules_option("links"), data)
    data = run_stage(script("prioritize") + rules_option("priorities"), data)
    # the same issue from two compilers or two jobs is reported once, before the low hanging fruit counts it
    data = run_stage(script("deduplicate"), data)
    data = run_stage(script("low-hanging") + threshold, data)
    data = run_stage(script("sort"), data)

    issues_file = path(output.get("issues", "issues.txt"))
    with open(issues_file, "wb") as f:
        f.write(data)
    print(f"opencanary: {len(data.splitlines())} issues written to {issues_file}", file=sys.stderr)

    html = run_stage(script("report"), data)
    if "environment" in output:
        html = run_stage(script("environment") + [path(output["environment"])], html)
    report_file = path(output.get("report", "report.html"))
    with open(report_file, "wb") as f:
        f.write(html)
    print(f"opencanary: report written to {report_file}", file=sys.stderr)

    if "summary" in output:
        summary_file = path(output["summary"])
        report_url = ["--report-url", output["report_url"]] if "report_url" in output else []
        summary = run_stage(script("summary") + report_url, data)
        if "environment" in output:
            summary = run_stage(script("environment") + [path(output["environment"])], summary)
        with open(summary_file, "wb") as f:
            f.write(summary)
        print(f"opencanary: summary written to {summary_file}", file=sys.stderr)

    if "metrics" in output:
        metrics_file = path(output["metrics"])
        with open(metrics_file, "wb") as f:
            f.write(run_stage(script("metrics"), data))
        print(f"opencanary: metrics written to {metrics_file}", file=sys.stderr)


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 1

    command = argv[0]
    if command == "init":
        if os.path.exists("opencanary.toml"):
            raise SystemExit("opencanary: opencanary.toml already exists")
        with open("opencanary.toml", "w", encoding="utf-8") as f:
            f.write(STARTER_CONFIG)
        print("opencanary: created opencanary.toml, edit it and run: opencanary.py run", file=sys.stderr)
        return 0

    if command == "run":
        parser = argparse.ArgumentParser(prog="opencanary.py run")
        parser.add_argument("-c", "--config", default="opencanary.toml")
        args = parser.parse_args(argv[1:])
        config_file = os.path.abspath(args.config)
        run_pipeline(load_config(config_file), os.path.dirname(config_file))
        return 0

    if command in COMMANDS:
        if command not in NO_STDIN_COMMANDS and sys.stdin.isatty():
            example = f"{command} < issues.txt > {command}.html" if command in ("report", "summary") else f"{command} < input > output"
            print(f"opencanary: '{command}' reads its input from stdin, pipe or redirect data into it, e.g.\n"
                  f"    opencanary.py {example}\n"
                  f"or use 'opencanary.py run' to run the whole pipeline from opencanary.toml", file=sys.stderr)
            return 1
        return subprocess.run(script(command) + argv[1:], check=False).returncode

    print(f"opencanary: unknown command {command!r}\n\n{__doc__}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        sys.exit(0)
