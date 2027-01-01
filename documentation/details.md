# OpenCanary in detail

This page describes every script in `verification/`: its arguments and exactly what it does to its input. For a
first setup, read [getting_started.md](getting_started.md) first.

- [The issue format](#the-issue-format)
- [Rule files](#rule-files)
- [opencanary.py, the entry point](#opencanarypy)
- Gather: [parse_gcc.py](#parse_gccpy), [parse_msvc.py](#parse_msvcpy), [parse_safecc.py](#parse_safeccpy),
  [oc_cpp_issues.py](#oc_cpp_issuespy), [cppcheck.py](#cppcheckpy), [compile_flags.py](#compile_flagspy)
- Transform: [tr_interest.py](#tr_interestpy), [tr_customize.py](#tr_customizepy), [apply_links.py](#apply_linkspy),
  [apply_team_priorities.py](#apply_team_prioritiespy), [deduplicate.py](#deduplicatepy),
  [apply_low_hanging_fruit.py](#apply_low_hanging_fruitpy),
  [sortby.py](#sortbypy)
- Output: [create_report.py](#create_reportpy), [create_summary.py](#create_summarypy),
  [create_metrics.py](#create_metricspy),
  [apply_environment.py](#apply_environmentpy), [tr_regression.py](#tr_regressionpy)
- [Other tools](#other-tools)
- [Known limitations](#known-limitations)

## Conventions shared by all scripts

- Stages read from stdin and write to stdout; messages go to stderr. A stage can be run directly
  (`python3 sortby.py < in.txt`) or through `opencanary.py <command>`.
- On an unexpected error a script prints the Python traceback and its usage to stderr and exits with code 1.
  A broken pipe (for example piping into `head`) exits quietly.
- Scripts that use `argparse` (`tr_interest.py`, `tr_customize.py`, `apply_team_priorities.py`, `deduplicate.py`,
  `apply_low_hanging_fruit.py`, `filter.py`) also accept `-h`/`--help`; `create_report.py` and `create_summary.py`
  accept `-h`/`--help` as well.

## The issue format

Every stage between the parsers and the report passes *issues*: one issue per line, nine fields separated by `|`.

```
priority|team|component|fileref|source|rule|category|description|links
99|||src/w.cc:9:11|gcc|sign-compare|warning|comparison of integer expressions of different signedness|[3]{[[permalink-prefix]]/src/w.cc#L9}[5]{https://duckduckgo.com/?q=!ducky+gcc+sign-compare}
```

| # | Field | Meaning | Written by | Changed by |
|---|-------|---------|------------|------------|
| 0 | priority | Integer, lower is more important. | parsers | `apply_team_priorities.py`, `apply_low_hanging_fruit.py` |
| 1 | team | Team responsible for the file. | parsers (empty) | `tr_customize.py` |
| 2 | component | Component the file belongs to. | parsers (empty, `compiler` for command line warnings) | `tr_customize.py` |
| 3 | fileref | `file[:line[:column]]` | parsers | `tr_customize.py` (path clean-up) |
| 4 | source | Tool or build that reported it, free text. | parsers | |
| 5 | rule | The tool's name for the check, e.g. `C4701`, `sign-compare`, `manual-delete`. | parsers | |
| 6 | category | Broad group, e.g. `warning`, `redflag`, `ub`. | parsers | `apply_team_priorities.py` |
| 7 | description | The message, HTML-escaped (`&`, `<`, `>`, `"`, `'`). | parsers | |
| 8 | links | `[n]{url}` repeated; `n` is the field the link belongs to. `[solution]{url}` is a page with a solution suggestion for the rule, the report shows it as a small icon before the rule. | parsers | `tr_customize.py` (`[3]`) |

Details:

- A `|` inside a field is written as `[[pipe]]` by the scripts that write issues with the shared helper
  (the parsers, `apply_team_priorities.py`, `apply_low_hanging_fruit.py`).
- When a stage reads a line it strips surrounding whitespace, splits on `|` and strips a leading `b` plus surrounding
  quotes from each field. A line that does not have nine fields is reported on stderr
  (`assertion failed: broken structured CSV`) but is still processed.
- In the report the `[3]` link makes the file clickable and `[5]` makes the rule clickable; any field can carry a link.
- Special priorities: `7` low hanging fruit (`apply_low_hanging_fruit.py`, the report shows it as a blue `FIX`), `99`
  unassigned (no priority rule matched yet, also what the parsers, `cppcheck.py` and `oc_cpp_issues.py` write).
- Placeholders in double brackets are filled in later by `apply_environment.py`, see
  [apply_environment.py](#apply_environmentpy) for the list.

## Rule files

`tr_interest.py`, `tr_customize.py`, `apply_links.py` and `apply_team_priorities.py` take their team specific behavior
from rule files.
The defaults are in `verification/rules/`, larger examples in `verification/examples/`.

```text
# comment
<value> <matcher> [<matcher>...]   # comment
```

- Everything after ` #` (a space followed by `#`) is a comment, as is a line that starts with `#`. Empty lines are
  ignored.
- The line is split like a shell command line (Python `shlex`): use quotes for a matcher that contains spaces.
  A backslash outside quotes is an escape character, so write Windows paths in single quotes (`'~src\net\'`), or match
  on `/` and let `--msvc` normalize the paths first.
- The first word is the *value*, the rest are *matchers*; each matcher starts with:

  | Matcher | Matches when the text |
  |---------|-----------------------|
  | `=text` | equals `text` exactly |
  | `~text` | contains `text` |
  | `?regex` | contains a match of the Python regular expression `regex` (case-sensitive, prefix `(?i)` to ignore case) |
  | `@text` | is from source `text` (`gcc`, `clang`, `msvc`, `opencanary`, ...); only in `rules/links.txt`, elsewhere a rule with it never matches |
  | `!nolint` | is an issue whose source line has a `NOLINT` comment that covers its rule; only in `rules/interest.txt`, see [tr_interest.py](#tr_interestpy) |

- A rule matches when **all** its matchers match. Rules are tried from top to bottom and the **first** matching rule
  wins.
- A value of the form `key:name` (for example `component:network`) belongs to that key; one file can hold rules for
  several keys. Rules without a `:` in their value are the file's main rules.
- A line that is not `<value>` followed by at least one valid matcher stops the script with
  `rule line N is invalid: ...`.

| File | Used by | Text matched | Values |
|------|---------|--------------|--------|
| `rules/interest.txt` | `tr_interest.py` | the whole issue line, including its line ending | `drop` removes the line; any other value (for example `keep`) keeps it, so a `keep` rule above a `drop` rule is an exception |
| `rules/customize.txt` | `tr_customize.py` | the fileref with `/` separators | `component:<name>`, `team:<name>` |
| `rules/links.txt` | `apply_links.py` | the rule field | `link:<url>`, `solution:<url>` |
| `rules/priorities.txt` | `apply_team_priorities.py` | the rule field | `<priority>` (an integer), `category:<name>` |

Because the interest text includes the line ending, use `~` or `?` there; `=` never matches a whole line.

## opencanary.py

```
opencanary.py init                       write a starter opencanary.toml in the current directory
opencanary.py run [-c opencanary.toml]   run the whole pipeline from the configuration
opencanary.py <command> [args...]        run one stage, stdin/stdout like the script itself
opencanary.py -h | --help                show the usage
```

| Command | Script | | Command | Script |
|---------|--------|-|---------|--------|
| `parse-gcc` | `parse_gcc.py` | | `low-hanging` | `apply_low_hanging_fruit.py` |
| `parse-msvc` | `parse_msvc.py` | | `sort` | `sortby.py` |
| `cpp-issues` | `oc_cpp_issues.py` | | `report` | `create_report.py` |
| `cppcheck` | `cppcheck.py` | | `summary` | `create_summary.py` |
| `interest` | `tr_interest.py` | | `environment` | `apply_environment.py` |
| `customize` | `tr_customize.py` | | `regression` | `tr_regression.py` |
| `prioritize` | `apply_team_priorities.py` | | `metrics` | `create_metrics.py` |
| `compile-flags` | `compile_flags.py` | | `deduplicate` | `deduplicate.py` |
| `parse-safecc` | `parse_safecc.py` | | | |

`opencanary.py <command>` passes the remaining arguments to the script and returns its exit code. When a command that
reads stdin is started from a terminal without redirected input it does not wait, it prints how to redirect and exits
with code 1. `cpp-issues`, `cppcheck` and `compile-flags` do not read stdin.

`init` refuses to overwrite an existing `opencanary.toml`.

### Configuration

All relative paths are relative to the directory of the configuration file.

| Table | Key | Default | Meaning |
|-------|-----|---------|---------|
| `[[input]]` (one or more) | `format` | required | `gcc`, `msvc`, `safecc`, `cpp-issues`, `cppcheck`, `compile-flags` or `issues`; anything else stops the run |
| | `path` | required | the log file (`gcc`, `msvc`, `safecc`), the directory to scan (`cpp-issues`, `cppcheck`) or `compile_commands.json` or its build directory (`compile-flags`, `cppcheck`), or the issues file of an earlier run (`issues`) |
| | `source` | the format | value for the source field (passed to the parser) |
| | `macros` | none | `compile-flags` only: macros (globs) to compare as well, `--macro` of `compile_flags.py` |
| | `ignore_settings` | none | `compile-flags` only: settings not to compare, `--ignore-setting` |
| | `ignore_targets` | none | `compile-flags` only: targets (globs) to leave out, `--ignore-target` |
| | `options` | none | `cppcheck` only: extra options for cppcheck, such as `["--library=qt"]`, `--option` of `cppcheck.py` |
| `[rules]` | `interest` | `verification/rules/interest.txt` | rules for `tr_interest.py` |
| | `customize` | `verification/rules/customize.txt` | rules for `tr_customize.py` |
| | `links` | `verification/rules/links.txt` | rules for `apply_links.py` |
| | `priorities` | `verification/rules/priorities.txt` | rules for `apply_team_priorities.py` |
| | `low_hanging_threshold` | `20` | `--threshold` of `apply_low_hanging_fruit.py` |
| `[customize]` | `msvc` | `false` | `--msvc` for both `tr_interest.py` and `tr_customize.py` |
| | `display_depth` | `0` | `--display-depth` of `tr_customize.py` |
| | `reference_depth` | `0` | `--reference-depth` of `tr_customize.py` |
| `[output]` | `issues` | `issues.txt` | the work list |
| | `report` | `report.html` | the HTML report |
| | `environment` | none | environment file; when set the report is passed through `apply_environment.py` |
| | `summary` | none | when set, the e-mail summary is written to this file |
| | `report_url` | none | `--report-url` of `create_summary.py`, a link from the summary to the full report |
| | `metrics` | none | when set, the number of issues in the OpenMetrics format is written to this file |

A configuration without `[[input]]` stops with `no [[input]] defined in the configuration`. Reading the configuration
needs Python 3.11+ or the `tomli` package.

### What `run` does

1. For every `[[input]]`, in order, collect the issues:
   `parse_gcc.py <source> < path`, `parse_msvc.py <source> < path`, `parse_safecc.py <source> < path`, `oc_cpp_issues.py <path>`, `cppcheck.py <path> [--option=...]` or `compile_flags.py <path>`.
   The results are concatenated. An `issues` input is read as it is and kept apart until step 4.
2. `tr_interest.py [--rules <interest>] [--msvc]`
3. `tr_customize.py [--rules <customize>] [--display-depth=N] [--reference-depth=N] [--msvc]`
4. The issues of the `issues` inputs are added: the run that wrote them already applied interest and customize, and
   customizing them again would cut their paths twice. Every line must have the 9 fields of an issue, otherwise
   `run` stops with `<path>:<line> is not an issue line` (a compiler log given as `issues` by mistake).
   `apply_links.py [--rules <links>]`
5. `apply_team_priorities.py [--rules <priorities>]`
6. `deduplicate.py`, then `apply_low_hanging_fruit.py [--threshold N]`, so an issue found by both gcc and clang counts
   once.
7. `sortby.py`, the result is written to the `issues` file.
8. `create_report.py`, then `apply_environment.py <environment>` when configured; written to the `report` file.
9. When `summary` is configured: `create_summary.py [--report-url <report_url>]` on the issues, then `apply_environment.py <environment>` when
   configured; written to the `summary` file.
10. When `metrics` is configured: `create_metrics.py` on the issues, written to the `metrics` file.

Steps 4 to 7 work on the combined issues, so with `issues` inputs the priorities come from the `priorities` rules of
this configuration, not from the earlier runs, an issue that several jobs found is kept once, and the low hanging
fruit is counted over all of them. That lets a
collector job combine the issues of other CI jobs into one report, see [ci.md](ci.md#one-report-for-all-jobs); to
keep the priorities of the earlier runs, see [the priorities in the collector](ci.md#the-priorities-in-the-collector).

Each step prints its stderr messages. If a step exits with a non-zero code, `run` stops with
`opencanary: stage '<script>' failed with exit code N`. `run` does not run `tr_regression.py`; run it as a separate
CI step.

---

## Gather

### parse_gcc.py

```
parse_gcc.py <sourcename> < build.log
```

| Argument | Description |
|----------|-------------|
| `<sourcename>` | Required. Written to the source field, for example `gcc`, `clang` or a build type. Further arguments are ignored. |

Reads a gcc or clang build log (clang and clang-tidy use the same format) and writes one issue per warning.

- Only lines that contain `: warning` are used; errors and notes are ignored. Lines containing
  `this will be reported only once per input file` are skipped.
- The line is split at `: warning:`: the part before it is the fileref (`file:line:column`), the part after it the
  message.
- **rule**: the text inside the last `[...]` of the message, without a leading `-W`: `[-Wsign-compare]` gives
  `sign-compare`, `[misc-const-correctness]` gives `misc-const-correctness`, `[-Wformat=]` gives `format=`.
  Without brackets the rule is `cmdline` when the message starts with `command line`, `unused` when the line contains
  `not used`, `uninitialized` when it contains `uninitialized`, and `rule-missing` otherwise.
- **description**: the message up to the last `[`, HTML-escaped.
- **priority** `99`, **team** empty, **component** `compiler` for `cmdline` warnings and empty otherwise,
  **category** `warning`.
- **links**: `[3]{[[permalink-prefix]]/<file>#L<line>}` and, unless the rule is `rule-missing`, `unused`,
  `uninitialized` or `cmdline`, `[5]{https://duckduckgo.com/?q=!ducky+<source>+<rule>}`.

```
in:   w.cc:9:11: warning: comparison of integer expressions of different signedness: 'int' and 'unsigned int' [-Wsign-compare]
out:  99|||w.cc:9:11|gcc|sign-compare|warning|comparison of integer expressions of different signedness: &#x27;int&#x27; and &#x27;unsigned int&#x27; |[3]{[[permalink-prefix]]/w.cc#L9}[5]{https://duckduckgo.com/?q=!ducky+gcc+sign-compare}
```

### parse_msvc.py

```
parse_msvc.py <sourcename> < build.log
```

| Argument | Description |
|----------|-------------|
| `<sourcename>` | Required. Written to the source field. Further arguments are ignored. |

Reads an MSVC (cl.exe, MASM, link) build log and writes one issue per warning.

- Lines containing `: message`, and the known false message `class template optional is only available with C++17 or
  later.`, are skipped. Lines containing `: error` are printed to stderr as `-- error found:` and not reported.
- **Warnings** (`<file>(<line>[,<column>]): warning <rule>: <description>`): the line is split at the first
  `: warning `. The rule is the text up to the next `:`, the description the rest. The fileref becomes
  `file:line[:column]` (or just `file` without a location, as in `MASM : warning A4018: ...`).
  On a CI server (the `CI_SERVER` environment variable is set) an existing file name is replaced by its real path, with
  its real capitalization and `/` separators; a file that does not exist is reported on stderr as
  `--- Could not resolve:` (except `.obj` and `.lib` files).
  **category** `warning`, **component** empty.
- **Command line warnings** (`cl : Command line warning D9002 : ignoring unknown option '/foo'`): fileref is the text
  up to and including `Command line warning`, the rule (`D9002`) and description follow, **component** `compiler`,
  **category** `cmdline`.
- **priority** `99`, **team** empty, description HTML-escaped.
- **links**: only `[5]{https://duckduckgo.com/?q=!ducky+<source>+<rule>}`; the file link is added by `tr_customize.py`.

```
in:   C:\project\lib\toolkit\slot.h(75): warning C4251: 'Slot::m_name': class 'std::string' needs to have dll-interface
out:  99|||C:\project\lib\toolkit\slot.h:75|msvc|C4251|warning|&#x27;Slot::m_name&#x27;: class &#x27;std::string&#x27; needs to have dll-interface|[5]{https://duckduckgo.com/?q=!ducky+msvc+C4251}
```

### parse_safecc.py

```
parse_safecc.py <sourcename> < build.log
```

| Argument | Description |
|----------|-------------|
| `<sourcename>` | Required. Written to the source field, for example `safecc`. Further arguments are ignored. |

Reads the build log of safecc / safec++, the Safe C++ checker, and writes one issue per finding. safecc reports in the
clang format, but its findings are errors with a rule code such as `[SCX0036]`, which `parse_gcc.py` does not read.

- **Safe C++ findings** (`file:line:column: error: <message> [SCXnnnn]`): **rule** the `SCXnnnn` code, **category**
  `safety`. The notes that directly follow the finding at the same location are its advice, they are added to the
  **description**, separated by `; `. Source lines and carets between them do not matter; a note at another location
  (such as `expanded from macro`) ends the advice.
- A finding **without a location** (`error: <message> [SCXnnnn]`) takes the location of the first note that follows
  it (`note: param returned here`). Without such a note it takes the location of the finding before it in the same
  compilation unit, which is where safecc reports the related finding; at the start of a compilation unit (after
  `N errors generated` or a `[n/m]` or `[ n%]` progress line) there is none, and the finding is reported on stderr as
  `no location found for: <message>` and left out.
- **Other errors with a location** are compile errors: safecc could not check (all of) the file. **rule** the warning
  that `-Werror` turned into an error (`[-Werror,-Wnullability-extension]` gives `nullability-extension`), or
  `compile-error`; **category** `error`. Errors without a location and without a rule code, such as
  `fatal error: too many errors emitted`, are left out.
- **Warnings** are parsed by `parse_gcc.py`, with the same fields.
- **priority** `99`, **team** and **component** empty, description HTML-escaped.
- **links**: `[3]{[[permalink-prefix]]/<file>#L<line>}` and, unless the rule is `compile-error`,
  `[5]{https://duckduckgo.com/?q=!ducky+<source>+<rule>}`.

```
in:   src/compare.cc:21:47: error: an iterator range that is not X.begin(), X.end() is not allowed; nothing checks that the two iterators are a range of one container [SCX0132]
         21 |     return std::equal(a.begin(), a.end(), b.begin(), b.end());
            |                                               ^
      src/compare.cc:21:47: note: pass the whole container
out:  99|||src/compare.cc:21:47|safecc|SCX0132|safety|an iterator range that is not X.begin(), X.end() is not allowed; nothing checks that the two iterators are a range of one container; pass the whole container|[3]{[[permalink-prefix]]/src/compare.cc#L21}[5]{https://duckduckgo.com/?q=!ducky+safecc+SCX0132}
```

A header is checked again in every compilation unit that includes it, so the log repeats its findings;
`deduplicate.py` keeps one of each.

### oc_cpp_issues.py

```
oc_cpp_issues.py <path>
```

| Argument | Description |
|----------|-------------|
| `<path>` | Required. Directory that is searched recursively. |

Searches C++ sources, Visual Studio projects and CMake files for common problems with plain text checks (no compiler involved).
Files and directories listed in a `.opencanaryignore` file (`.gitignore` syntax) are skipped.

Every line of every header (`.h`, `.hpp`) and source file (`.cpp`, `.cc`) is checked. Why each rule is reported and
how to solve it is in [rules.md](rules.md); the default `rules/links.txt` links the solution icon of each rule there.
The rules look only at the code: comments and the contents of string and character literals are blanked (the file name
of an `#include` excepted), so `// delete p;` is not a `manual-delete` and `log("pointer is NULL")` and
`// returns NULL` are not a `null-macro`; an `#include` or `#define` in a comment does not count either. Some rules are
about words and look elsewhere: `todo` only at the comments, `non-english-word` at the code and the comments, and
`misspelled-word` at everything, including literals. `empty-catch` looks at the code, but a comment inside the block
counts: it says that ignoring the exception is intended.

The descriptions below are shortened; the reported text starts with `Anti-pattern: ` or `prevent UB: `.

| Rule | Reported when the line | Category | Description, in short |
|------|------------------------|----------|-----------------------|
| `make-unique-header` | includes a file named `make_unique...` | modernize | For C++14 and later use #include &lt;memory&gt; (no prefix) |
| `unqualified-make-unique` | matches `make_unique<` that is not `std::make_unique<` | modernize | For C++14 and later use std::make_unique (no prefix) |
| `reinterpret-cast` | contains `reinterpret_cast<` | casting | do not reinterpret_cast |
| `volatile-variable` | contains the word `volatile` and a `;` after it | redflag | do not use volatile |
| `null-macro` | contains the word `NULL` | modernize | do not use NULL, use 0 or nullptr instead |
| `non-english-word` | matches the Dutch words `deze`, `niet`, `naam`, `als`, `...ectie`, `voet` (ignoring case) | readability | do not use non-english words |
| `constant-if-directive` | matches `#if <digit>` (also `# if 0` and `#if (0)`) | readability | do not keep historical code in ifdefs |
| `c-style-pointer-cast` | matches `(<type> *)` followed by an expression, a C-style pointer cast; the type may be qualified (`Foo::Bar`, `const char`, `unsigned char`); not `sizeof(T *)`, a parameter list such as `f(Foo *)` or `(void **)` (see `void-pointer-pointer-cast`) | modernize | dont use c-style casts |
| `reserved-macro-name` | matches `#define _<name>` or `#define <name with __>` | ub | names starting with an underscore or containing a double underscore are reserved |
| `min-max-macro` | defines a function-like macro named `min` or `max` (ignoring case) | modernize | do not define a min macro, use std::min and std::max |
| `extern` | contains the word `extern`, but not `extern "C"` or `extern template` | redflag | do not use extern |
| `manual-delete` | matches `delete <expression>;` or `delete[] <expression>;`, but not `= delete;` or `operator delete` | redflag | do not use delete |
| `extern-volatile` | contains `extern volatile` (reported instead of `extern` and `volatile-variable`) | redflag | extern volatile ?! |
| `string-literal-cast` | matches `(char *)"`, casting away the constness of a string literal | ub | do not cast away constness of string literals |
| `const-cast` | contains `const_cast<` | readability | do not cast away constness |
| `using-namespace-in-header` | starts with `using namespace`, after optional whitespace (headers only) | redflag | Using namespace found in header file (no prefix) |
| `assign-in-condition` | matches `if (<lvalue> = ...)` (also `while` and `switch`); not a declaration (`if (auto x = f())`), an init-statement (`if (auto x = f(); x)`) or extra parentheses (`if ((x = f()))`) | bug | do not assign inside conditions |
| `misspelled-word` | contains one of the misspelled words in `wrong_word_list` (such as `recieve`, `seperate`, `wich`) as a whole word (case sensitive), also in comments and string literals | spelling | Misspelled word '<word>' found |
| `memset-zero-size` | matches `memset(..., 0);` | bug | see [rules.md](rules.md#memset-zero-size) |
| `string-braced-size` | matches `std::string <name>{<number>}` (or `std::wstring`) | bug | see [rules.md](rules.md#string-braced-size) |
| `assign-to-self` | matches `<name> = <same name>;` (not `this->x = x` or `a.x = x`) | bug | see [rules.md](rules.md#assign-to-self) |
| `self-include` | a header (`.h`, `.hpp`) includes itself: `"x.h"` next to it, or a path with a directory that its path ends with (not `<x.h>`) | bug | see [rules.md](rules.md#self-include) |
| `address-null-check` | matches `&<name> == nullptr` or `nullptr == &<name>` (also `!=`) | ub | see [rules.md](rules.md#address-null-check) |
| `void-pointer-pointer-cast` | matches `(void **)` or `reinterpret_cast<void **>` | ub | see [rules.md](rules.md#void-pointer-pointer-cast) |
| `throw-pointer` | matches `throw new` | redflag | see [rules.md](rules.md#throw-pointer) |
| `dangling-range-for` | matches `for (... : <call>().<call>())` | bug | see [rules.md](rules.md#dangling-range-for) |
| `include-source-file` | matches `#include` of a `.cpp`, `.cc` or `.cxx` file | redflag | see [rules.md](rules.md#include-source-file) |
| `throw-non-exception` | matches `throw` followed by a string, a character or a number | redflag | see [rules.md](rules.md#throw-non-exception) |
| `catch-by-value` | matches `catch (...)` with a type that is not a reference, pointer or `...` | redflag | see [rules.md](rules.md#catch-by-value) |
| `uninitialized-variable` | starts with `int`, `bool`, `double` or `float` and a name without a value (sources only) | ub | see [rules.md](rules.md#uninitialized-variable) |
| `short-macro-name` | matches `#define` of a name of 1 to 3 characters that the file does not `#undef` after it | redflag | see [rules.md](rules.md#short-macro-name) |
| `deprecated-uncaught-exception` | matches `uncaught_exception(` | modernize | see [rules.md](rules.md#deprecated-uncaught-exception) |
| `register-keyword` | contains the word `register` | modernize | see [rules.md](rules.md#register-keyword) |
| `undef-macro` | `#undef` of a macro that the file did not `#define` before it | redflag | see [rules.md](rules.md#undef-macro) |
| `reset-with-new` | matches `.reset(new` | modernize | see [rules.md](rules.md#reset-with-new) |
| `triple-pointer` | matches a name followed by `***` | readability | see [rules.md](rules.md#triple-pointer) |
| `empty-special-member` | matches `<class>::<class>() {}` or `<class>::~<class>() {}` | modernize | see [rules.md](rules.md#empty-special-member) |
| `duplicate-include` | includes a file that the same file already included, in the same or an enclosing `#if`/`#elif`/`#else` branch | readability | see [rules.md](rules.md#duplicate-include) |
| `short-include-guard` | defines an include guard (`..._H`, `..._HPP`, `..._INCLUDED`) of 8 characters or less | readability | see [rules.md](rules.md#short-include-guard) |
| `foreach-macro` | matches `foreach(`, `Q_FOREACH(` or `BOOST_FOREACH(` | modernize | see [rules.md](rules.md#foreach-macro) |
| `endless-for` | matches `for (;;)` | readability | see [rules.md](rules.md#endless-for) |
| `redundant-semicolon` | matches `;` followed by another `;` (not on a line with `for (`) | readability | see [rules.md](rules.md#redundant-semicolon) |
| `nan-compare` | compares (`==`, `!=`, `<=`, `>=`) with `NAN`, `nan(...)`, `nanf(...)`, `nanl(...)` or `numeric_limits<T>::quiet_NaN()` (or `signaling_NaN()`), on either side | bug | see [rules.md](rules.md#nan-compare) |
| `address-of-first-element` | matches `&<name>[0]`, also with a member (`&a.b[0]`); not a binary `a & v[0]`, `&v[0].x` or `&v[0][1]` | ub | see [rules.md](rules.md#address-of-first-element) |
| `explicit-operator-call` | matches `.operator` or `->operator`; not `Base::operator=(...)` or `f.template operator()<T>()` | readability | see [rules.md](rules.md#explicit-operator-call) |
| `implicit-conversion-in-condition` | the condition of an `if`, also over several lines, has a binary `+`, `-`, `*`, `/` or `%`, or compares `.size()`, `.length()`, `sizeof(...)` or a number such as `10u` with a negative number; once per `if`, not in an init-statement | bug | see [rules.md](rules.md#implicit-conversion-in-condition) |
| `todo` | has the word `todo` in a comment (ignoring case) | readability | see [rules.md](rules.md#todo) |
| `unnamed-lock` | starts with `lock_guard`, `unique_lock`, `scoped_lock`, `shared_lock`, `QMutexLocker`, `QReadLocker` or `QWriteLocker` (optionally `std::` and template arguments) followed by `(...)` or `{...}` and `;`, so without a variable name | bug | see [rules.md](rules.md#unnamed-lock) |
| `suppressed-warning` | matches `#pragma warning(disable`, `#pragma warning(suppress`, `#pragma warning(push, 0` or `#pragma GCC diagnostic ignored` (or `clang`) | redflag | see [rules.md](rules.md#suppressed-warning) |
| `empty-catch` | a `catch (...)` followed by an empty block `{ }`, also over several lines; not when the block has a comment | redflag | see [rules.md](rules.md#empty-catch) |

Every Visual Studio project (a file whose name ends with `proj`) is checked per `ItemDefinitionGroup`:

| Rule | Reported when | Category |
|------|---------------|----------|
| `warnings-not-errors` | `ClCompile/TreatWarningAsError` is missing or not `true` | redflag |
| `warning-level-not-4` | `ClCompile/WarningLevel` is missing or does not end with `4` | redflag |
| `parse-error` | the project, header or source could not be read (for example not UTF-8) | parse |

Every CMake file (`CMakeLists.txt`, `*.cmake`) is checked, except the top level `<path>/CMakeLists.txt` and the files
that it `include()`s by path (relative to `<path>`, or starting with `${CMAKE_SOURCE_DIR}`, `${CMAKE_CURRENT_SOURCE_DIR}`,
`${PROJECT_SOURCE_DIR}` or `${CMAKE_CURRENT_LIST_DIR}`): that is where the standard of the whole program belongs. A
`#` comment is left out (not a `#` in a quoted string).

| Rule | Reported when | Category |
|------|---------------|----------|
| `hardcoded-cxx-standard` | `set(CMAKE_CXX_STANDARD <n>)` (not when the file has `if(NOT CMAKE_CXX_STANDARD)` or `if(NOT DEFINED CMAKE_CXX_STANDARD)`, then it is a default), `CXX_STANDARD <n>` (the property of a target) or `-std=c++<n>`, `-std=gnu++<n>`, `/std:c++<n>`; see [rules.md](rules.md#hardcoded-cxx-standard) | redflag |

The directories and names of all headers and sources below `<path>` are compared too:

| Rule | Reported when | Category |
|------|---------------|----------|
| `file-name-case-clash` | headers or sources whose last directory and name are equal when case is ignored, but spelled in more than one way (`liba/include/util/header.h` and `libb/include/Util/Header.h`), on line 1 of every file of the group; the description names the files spelled differently; see [rules.md](rules.md#file-name-case-clash) | redflag |
| `source-not-in-cmake` | a source (`.cpp`, `.cc`) whose name (ignoring case) is not in any CMake file, `#` comments left out, on line 1; only when `<path>/CMakeLists.txt` exists, and not in or below the directory of a CMake file with `file(GLOB`, `aux_source_directory(` or a source name with a variable (`${name}.cpp`); see [rules.md](rules.md#source-not-in-cmake) | redflag |

Fields: **priority** `99` (to be set by `apply_team_priorities.py`, the default `rules/priorities.txt` lists all these
rules), **team** and **component** empty, **fileref** `<absolute path>:<line>` (`:0` for project checks),
**source** `opencanary`, **links** `[3]{[[permalink-prefix]]/<absolute path with />#L<line>}` and
`[5]{https://github.com/janwilmans/OpenCanary/blob/main/documentation/rules.md#<anchor>}`, the section of the rule in
[rules.md](rules.md). Because the path is
absolute, use `reference_depth` (`tr_customize.py --reference-depth`) to make the links match the repository.

The spelling check (`misspelled-word`) reads the same headers and sources as the other checks, so `.opencanaryignore`
applies to it too (and `.gitignore` does not). The default `rules/priorities.txt` gives it priority 90.

### cppcheck.py

```
cppcheck.py <path> [--basepath DIR] [--option=OPTION ...]
cppcheck.py cdb [--basepath DIR] [--option=OPTION ...]
cppcheck.py <env.txt> <path> <basepath>     the older form, the environment file is not used
```

| Argument | Description |
|----------|-------------|
| `<path>` | Directory that cppcheck analyses recursively, or a `compile_commands.json` (or the build directory that contains it): cppcheck then analyses its translation units with their include paths and macros. |
| `cdb` | Instead of a directory: use the compile database `build_cppcheck/compile_commands.json` in the current directory, and `./suppressions.xml` when it exists. |
| `--basepath DIR` | Optional. Removed from the start of every file name, so paths are relative to it. Without it the file names are as cppcheck prints them (absolute for `<path>`), like the compiler logs, so `tr_customize.py --reference-depth` treats them the same. |
| `--option=OPTION` | Optional, repeatable. An extra option for cppcheck, such as `--option=--library=qt` for Qt's macros. |

Runs cppcheck (the `CPPCHECK` environment variable, else `cppcheck` on the `PATH`, else
`C:\Program Files\Cppcheck\cppcheck.exe`; when it is not found the script stops with exit code 1) with
`-q --enable=all` and a tab separated template (`{file}`, `{line}`, `{severity}`, `{id}`,
`{message}`; a file name such as `C:\...` and a message can contain `:`), and converts every reported line. A
directory is analysed with `-DTEST -DTEST_F` as well: without include paths cppcheck does not know googletest's macros.
A compile database is not, it has the include paths, and those defines would turn `TEST(Suite, Name)` into
`1(Suite, Name)`, a syntax error that stops the analysis of the file.

On Linux cppcheck runs on every core (`-j<cores>`). With `-j` it only runs the checks that look at the whole program,
such as `unusedFunction`, when it has a build directory, so every run gets a new, empty one (`--cppcheck-build-dir`) in
the temp directory, which is removed afterwards; no cache is kept between runs, it saved little and could go stale. On
Windows and macOS cppcheck runs on one core without a build directory: it names the files in that directory after the
source files, and on a file system that ignores case two sources such as `cosmetic.cc` and `Cosmetic.cc` share one,
so the parallel checks fail (`internalError`, failed to load `cosmetic.a1`). On a 726k line code base: 4 s on Linux
(8 cores), 110 s on Windows.

cppcheck stops without checking anything when a file in a compile database does not exist ("failed to load project"),
such as the `mocs_compilation.cpp` that Qt's AUTOMOC generates for a target that was not built. Those entries are left
out of a copy of the database that cppcheck gets, and a warning on stderr says how many, with the first one.

- cppcheck's stdout is passed to stderr. Lines of its stderr that are not in the template format are printed to stderr
  as `err:`. Messages with severity `information` are about cppcheck itself (an include file that it did not find, the
  check level) and are skipped, as are the ids `constStatement` and `useStlAlgorithm`.
- **priority** `99` (assigned by `apply_team_priorities.py`); **team** and **component** empty; **fileref** `file:line`;
  **source** `cppcheck`; **rule** the cppcheck id (such as `nullPointer` or `variableScope`); **category** the cppcheck
  severity (`error`, `warning`, `style`, `performance`, `portability`); **description** the message.
- **links** `[3]` to `[[permalink-prefix]]` plus the file name (`tr_customize.py` replaces it in the pipeline), and
  `[5]` to a search for the rule.
- When cppcheck exits with a non-zero code an extra issue is reported: rule `exec`, category `ci`, description
  `cppcheck exited with exitcode N`.

Without the include directories and the macros of the project cppcheck cannot parse every file; it reports that as
`syntaxError` or `unknownMacro`. With `cdb` it gets them from the compile database.

### compile_flags.py

```
compile_flags.py <compile_commands.json | build directory> [--macro NAME]... [--ignore-setting NAME]... [--ignore-target NAME]...
```

| Argument | Description |
|----------|-------------|
| `<path>` | Required. `compile_commands.json`, or the build directory that contains it. |
| `--macro NAME` | Also compare this macro: a setting of the project or of a library that changes types, such as `MYLIB_CONFIG_*` (a glob, `fnmatch` syntax, case sensitive). Can be repeated. |
| `--ignore-setting NAME` | Do not compare this setting, as it is named in the report: `language standard`, `runtime library`, `struct packing`, `_FILE_OFFSET_BITS`, ... Can be repeated. |
| `--ignore-target NAME` | Leave out the targets that match this glob, such as a tool that is built differently on purpose and not linked into the program. They do not count for the norm either. Can be repeated. |

In `opencanary.toml` these are the keys `macros`, `ignore_settings` and `ignore_targets` of the `compile-flags`
`[[input]]`, each a list of strings (or one string):

```toml
[[input]]
format = "compile-flags"
path = "build/release"
macros = ["MYLIB_CONFIG_*"]
ignore_settings = ["runtime library"]
ignore_targets = ["pylon_tool", "*_legacy"]
```

Finds a cause of violations of the One Definition Rule (ODR) that neither the compiler nor the linker reports: a
target that is compiled with another language standard, or with other flags that change the layout or the identity of
types, than the rest of the program. A library such as variant-lite is `std::variant` under C++17 and its own type
under C++14, so a dependency built with C++14 in a C++17 program gives every type built on it two definitions. See
[rules.md](rules.md#inconsistent-compile-flags).

It reads the compile database (CMake writes it with `-DCMAKE_EXPORT_COMPILE_COMMANDS=ON`, for the Makefile and Ninja
generators) and compares these settings of all C++ translation units (`.c` files, `-x c` and `/TC` are left out):

| Setting | Arguments |
|---------|-----------|
| language standard | `-std=c++NN`, `-std=gnu++NN`, `/std:c++NN`; `gnu++17` and `c++17` are the same standard, without one it is `(default)` |
| library ABI macros | `-D`/`-U` of `_GLIBCXX_USE_CXX11_ABI`, `_GLIBCXX_DEBUG`, `_GLIBCXX_DEBUG_PEDANTIC`, `_LIBCPP_ABI_VERSION`, `_LIBCPP_ABI_UNSTABLE`, `_LIBCPP_DEBUG`, `_ITERATOR_DEBUG_LEVEL`, `_HAS_ITERATOR_DEBUGGING`, `_SECURE_SCL`, `_FILE_OFFSET_BITS`, `_TIME_BITS`, `_USE_32BIT_TIME_T`, and every `*_CONFIG_SELECT_*` (the nonstd -lite libraries) |
| layout flags | `-m32`/`-m64`/`-mx32`, `-fpack-struct`, `/Zp`, `-fshort-enums`, `-fshort-wchar`, `-malign-double`, `-fabi-version=N`, `/vd` |
| runtime library | `/MD`, `/MDd`, `/MT`, `/MTd` |

The arguments come from `arguments`, or from `command` split like a shell does (backslashes are taken as path
separators). The last argument for a setting wins, as in the compiler; `-fno-...` and `-mno-...` are the default.
Arguments in a response file (`@file`) are not read.

Per setting, the value that most translation units have is the norm. Every target with another value gets one issue
per setting and value, on its first source file (without a line number): **source** `opencanary`, **rule**
`inconsistent-compile-flags`, **category** `bug`, priority 99 (`rules/priorities.txt` assigns it). The target is the
name in CMake's `CMakeFiles/<target>.dir/` in the `output` of the entry (or its `-o`, `/Fo`), else the directory of the
source file. The description says the value, the norm, and how many files have each, for example
`language standard is C++14 for 12 files of dep, but C++17 for 340 other translation units: ...`.

A library that arrives prebuilt is not in the compile database, so this does not find it; see
[ci.md](ci.md#lto-builds) for a check that does.

---

## Transform

### tr_interest.py

```
tr_interest.py [--rules FILE] [--msvc] < issues
```

| Option | Default | Description |
|--------|---------|-------------|
| `--rules FILE` | `rules/interest.txt` | interest rule file |
| `--msvc` (also `/msvc`, `-msvc`) | off | replace every `\` with `/` in the line before matching; the output keeps the `/` |
| `-h`, `--help` | | show the usage |

For every input line: with `--msvc` replace `\` by `/`; find the first rule (without a `key:` value) whose matchers all
match the whole line; when its value is `drop` the line is removed, otherwise it is written unchanged. Lines are not
parsed, so this also works on raw log lines.

The matcher `!nolint` (in the default `rules/interest.txt`: `drop !nolint`) does look at the issue: it reads the line
of the fileref (`file:line[:column]`) from the source file and matches when that line has a clang-tidy style
`NOLINT` comment that covers the rule:

| Source line | Covers |
|-------------|--------|
| `int value = 42; // NOLINT` | every rule |
| `int value = 42; // NOLINT(cppcoreguidelines-avoid-magic-numbers)` | only that rule |
| `x = (int *)p; // NOLINT(c-style-pointer-cast, cppcoreguidelines-*)` | the listed rules, `*` and `?` are globs |
| `if (a < b) // NOLINT(clang-diagnostic-sign-compare)` | `sign-compare`: clang-tidy's name for a compiler warning also covers it |

`NOLINTNEXTLINE`, `NOLINTBEGIN` and `NOLINTEND` are not supported. The file is read as it is when `tr_interest.py`
runs, so run it on the same checkout the issues were reported on. A relative path is relative to the current
directory; an issue whose file or line cannot be read is not matched (and so not dropped). Every file is read at
most once. An unknown `!name` in the rules file stops the script with `unknown condition`.

The default rules drop lines containing `_autogen`, `|use of old-style|` and `external/`.

### tr_customize.py

```
tr_customize.py [--rules FILE] [--msvc] [--depth N] [--display-depth N] [--reference-depth N] < issues
```

| Option | Default | Description |
|--------|---------|-------------|
| `--rules FILE` | `rules/customize.txt` | `component:` and `team:` rules |
| `--msvc` | off | show the paths with `\` in the output |
| `--display-depth N` | `0` | remove the first N path elements from the path that is shown |
| `--reference-depth N` | `0` | remove the first N path elements from the path used in the file link |
| `--depth N` | | set both depths to N |
| `-h`, `--help` | | show the usage |

The old spellings `/msvc`, `-display_depth=2`, `-reference_depth=2` and `-depth=2` are accepted too.

For every issue, in this order:

1. **component**: the first `component:<name>` rule that matches the fileref (with `/` separators) sets it to
   `<name>`; when none matches the component is left as it was (for example `compiler`).
2. **team**: the first `team:<name>` rule that matches sets it; when none matches the team is left as it was.
3. **fileref clean-up**: `\` becomes `/`. A path into a Visual Studio installation (matching
   `.*Program Files/Microsoft.*/<digits>/<word>/`) is cut after that part and gets no file link. Otherwise a drive
   letter (`C:/`) is removed. A leading `/` is removed.
4. **file link** (not for Visual Studio paths): the path without `:line:column`, minus the first `reference_depth`
   elements, becomes `[3]{[[permalink-prefix]]/<path>#L<line>}` (without `#L` when there is no line number). It
   replaces an existing `[3]` link; other links are kept.
5. **display**: the first `display_depth` path elements are removed from the fileref, and with `--msvc` `/` becomes
   `\`.

```
in:   99|||C:\project\lib\toolkit\slot.h:75|msvc|C4251|warning|...|[5]{...}
      tr_customize.py --msvc --display-depth 1
out:  99|||lib\toolkit\slot.h:75|msvc|C4251|warning|...|[5]{...}[3]{[[permalink-prefix]]/project/lib/toolkit/slot.h#L75}
```

`verification/examples/tr_customize_copperspice.py` is an example of a project specific customizer.

### apply_links.py

```
apply_links.py [--rules FILE] < issues
```

| Option | Default | Description |
|--------|---------|-------------|
| `--rules FILE` | `rules/links.txt` | `link:` and `solution:` rules |
| `-h`, `--help` | | show the usage |

For every issue with a rule, matched against the **rule** field:

- **rule link** (`[5]`): the first matching `link:<url>` rule sets it. Without a match the link of the parser is kept,
  and an issue without one gets `https://duckduckgo.com/?q=!ducky+<source>+<rule>`.
- **solution link** (`[solution]`): the first matching `solution:<url>` rule sets it; the report shows it as a small
  light bulb before the rule, a link to a page with a solution suggestion. Without a match there is none.

In the url `<source>` and `<rule>` are replaced by the url encoded source and rule, `<anchor>` by the anchor GitHub and
GitLab give a markdown heading with the rule: lowercase, only letters, digits, `-` and `_` (`### C4100` gets `#c4100`,
`### sign-compare` gets `#sign-compare`).
`[[keywords]]` such as `[[permalink-prefix]]` are left for `apply_environment.py`. For example:

```text
link:https://clang.llvm.org/docs/DiagnosticsReference.html#w<rule>  ?^[a-z][a-z0-9-]*$
solution:https://wiki.example.com/OpenCanary_Issue_<rule>  ?^C4[0-9]+$
```

Issues without a rule are passed unchanged.

### apply_team_priorities.py

```
apply_team_priorities.py [--rules FILE] < issues
```

| Option | Default | Description |
|--------|---------|-------------|
| `--rules FILE` | `rules/priorities.txt` | priority and `category:` rules |
| `-h`, `--help` | | show the usage |

For every issue, matched against the **rule** field:

- **priority**: the value of the first matching rule without a `key:`; `99` when no rule matches. The priority set by a
  parser is always replaced.
- **category**: the first matching `category:<name>` rule sets it to `<name>`; otherwise it is left as it was.

Guideline used in the default file: below 10 solve immediately, 11–50 likely a bug, 51–75 the wrong approach, 76–99
style. The report's priority bands follow these numbers.

### deduplicate.py

```
deduplicate.py < issues
```

| Option | Default | Description |
|--------|---------|-------------|
| `-h`, `--help` | | show the usage |

Removes issues that more than one source reported: the same warning from gcc and clang, or from the issues files of
several CI jobs. Two issues are the same when all fields are equal except the **source** and the **links** (which
`apply_links.py` makes from the source). The first one is kept, with its source and links; the order is kept.
An issue that differs in any other field, such as the line number, the team or the description, is kept.

`sortby.py` only removes lines that are completely identical, so without this stage the warning of both compilers
is in the report twice, and counts twice for the low hanging fruit.

### apply_low_hanging_fruit.py

```
apply_low_hanging_fruit.py [--threshold N] < issues
```

| Option | Default | Description |
|--------|---------|-------------|
| `--threshold N` | `20` | rules with at most N issues are low hanging fruit |
| `-h`, `--help` | | show the usage |

Reads all issues and counts them per rule (over the whole input). For every issue of a rule with at most N issues the
priority becomes `7`, unless it already is more important (lower): a rule with priority `5` keeps `5`. Nothing else
changes. Order is kept.

### sortby.py

```
sortby.py < issues
```

No arguments; any argument prints the usage and exits with code 1.

1. Removes duplicates: lines that are identical after removing surrounding whitespace are kept once (the same warning
   from several builds or from a header included in many files).
2. Sorts by priority (as an integer), then file name, then line number, then column number (both as integers,
   `0` when missing). A Windows drive letter in the file name is handled.

The priority must be an integer, otherwise the script stops with a traceback.

---

## Output

### create_report.py

```
create_report.py [/limit=N] < issues.txt > report.html
```

| Option | Description |
|--------|-------------|
| `/limit=N` | Include only the first N issues (the most important ones, as the input is sorted); the report notes that it is limited. |
| `-h`, `--help` | Show the usage. |

Any other argument prints the usage and exits with code 1.

Writes one self-contained HTML file: no external scripts, stylesheets, fonts or images, so it works offline and as an
e-mail attachment. It is well-formed XML.

- Every issue becomes a record `[band, priority, source, rule, description, file, team, component, category,
  {column: link}]`, in the order of the table columns (`COLUMNS`); a link is keyed by the index of its column. HTML
  escapes in the fields are decoded; the page shows them as plain text. A malformed links field stops the script with
  `REPORT ERROR`.
- **Priority bands**: *Fix now* (priority ≤ 10), *Likely bug* (11–50), *Wrong approach* (51–75), *Style* (76 and
  higher, and non-numeric priorities). The summary cards show the count per band.
- The table shows priority `7`, the low hanging fruit of `apply_low_hanging_fruit.py`, as a blue `FIX`; only the text
  changes, sorting and filtering use the number.
- The records are stored as gzip compressed, base64 encoded JSON blocks of 4000 issues; the browser unpacks them with
  `DecompressionStream` and renders only the rows in view, so reports with tens of thousands of issues stay fast.
  This needs a current Chrome, Edge, Firefox or Safari.
- `[[keywords]]` in the page (header and links) are left for `apply_environment.py`. Because that script cannot see
  inside the compressed data, the page carries the keyword values in a hidden element and fills them into the issues
  while unpacking: `[[permalink-prefix]]`, `[[wiki-url]]`, `[[job-url]]`, `[[branch-id]]`,
  `[[user-name]]`, `[[commit-message]]`.
- Header items (branch, author, last commit, CI job and wiki buttons) without a value, or still containing `[[`, are
  hidden.
- A link becomes clickable on the field it belongs to; `javascript:` links are not.

In the browser:

| Feature | How |
|---------|-----|
| Filter by priority band | click one or more summary cards |
| Filter on text in any column | the search box (all words must occur), `/` focuses it, `Esc` clears it |
| Filter by column value | the funnel button in a column header: a checklist of the values with their counts (given the other filters), searchable, *Select all* / *Select none*; at most 500 values are listed at a time |
| Clear all filters | **Reset**, or the *Issues* card |
| Sort | click a column name, again to reverse; natural order (`C4100` before `C4244`, `2` before `10`), ties keep the input order |
| Full text | click a row, or `Enter`/`Space` on a focused row |

### create_summary.py

```
create_summary.py < issues.txt > summary.html
```

| Option | Description |
|--------|-------------|
| `-h`, `--help` | Show the usage. |

Any other argument prints the usage and exits with code 1.

Writes a short HTML page meant as the body of an e-mail. It only uses tables and HTML attributes, no styles, because
Outlook renders HTML with Word and ignores most CSS; the font is the one of the reader's mail client. The tables get
their borders and padding from `border="1" cellpadding="4"`. Alignment is set once per row (`<tr valign="top">`); a
cell only has its own `align="right"` for a number (Prio, Total, Issues), the other cells are left aligned by default.

- `Branch: [[branch-id]]` and `Committer: [[user-name]]`, filled in by `apply_environment.py` (see its table below:
  the branch or tag name, and `GITLAB_USER_NAME`, the user who started the pipeline). A line whose value is missing
  is left out.
- One line of text: `<n> issues for <n> rules in <n> categories for <n> teams`.
- **Top 10 issues**: the 10 most important issues, lowest priority number first; issues with the same priority keep
  their input order (by file, as `sortby.py` writes them). Columns: priority, source, rule, description / file and team; that
  column has the description (cut like below) on the first line and the file below it (a link to the `[3]` file link
  of the issue when it has one). The leading directories that all ten files
  share are left out, but never the two deepest directories of a file, so `src/infra/net/src/a.cc` and
  `src/infra/dip/src/b.cc` become `net/src/a.cc` and `dip/src/b.cc`; the full path is the tooltip of the link. The
  links still contain `[[permalink-prefix]]`; pipe the summary through `apply_environment.py` to fill it in, as
  `opencanary.py run` does.
- **Issues per rule**: a table with a row per combination of rule, team, component and category, with the number of
  issues. Columns: priority, source, rule, total, description (example), team, component, category and issues; the
  description is that of the first issue of the rule, hence "(example)", and links to the file of that issue (the file
  is its tooltip). There are no column tooltips: classic Outlook renders the e-mail with Word, which ignores the
  `title` attribute. A paragraph above the table explains the Total, Issues and Description columns instead, including that the example is one issue of the rule: a total of 2 for
  "identifier '_example_' is reserved ..." can be two different identifiers.
- The rows of one rule are grouped. The rule's **priority** (all distinct priorities, comma separated, if there are
  several), its **sources** (all of them, comma separated: gcc and clang both have `sign-compare`), its **name**, its **total** number of issues and the **description** of its first issue (the most
  important one, as the input is sorted), linked to the file of that issue, are shown once, in cells that span the
  group. The description is
  cut at the last space before 100 characters and ends with `…`.
- Rules are ordered by their total number of issues (fewest first, the Total column), then by name (ignoring case). Rows within a rule by number of
  issues (fewest first), then team, component and category.
- An empty team, component or category is shown as `(none)`.
- The last row is the total number of issues. The header rows of both tables and the total row have the same light
  blue background. With no input only the text line is written.

### create_metrics.py

```
create_metrics.py < issues.txt > metrics.txt
```

| Option | Description |
|--------|-------------|
| `-h`, `--help` | Show the usage. |

Writes the number of issues in the [OpenMetrics](https://openmetrics.io) text format, so a CI or monitoring system can
follow it over time: one gauge, `opencanary_issues`, with a sample per combination of source, rule, category, team,
component and priority. The description is not a label, because that would give a time series per message.

```text
# TYPE opencanary_issues gauge
# HELP opencanary_issues Number of issues reported by OpenCanary.
opencanary_issues{source="gcc",rule="sign-compare",category="warning",team="core",component="net",priority="50"} 3
# EOF
```

The samples are sorted by their labels. HTML escapes in the fields are decoded; `\`, `"` and newlines in a label value
are escaped as OpenMetrics requires. Lines with fewer than seven fields are skipped. Without issues the output has
only the `# TYPE`, `# HELP` and `# EOF` lines. In GitLab the file can also be a *metrics report*
(`artifacts: reports: metrics: metrics.txt`).

### apply_environment.py

```
apply_environment.py <env.txt> < input > output
```

| Argument | Description |
|----------|-------------|
| `<env.txt>` | Required, the only argument. A text file with `KEY=value` lines; the line is split at the first `=`, lines without `=` are ignored. |

Replaces the placeholders in every input line (any text, normally the report):

| Placeholder | Replaced by |
|-------------|-------------|
| `[[permalink-prefix]]` | `PERMALINK_PREFIX` (with `\` as `/`, without trailing `/`) when present, else `CI_PROJECT_URL/blob/CI_COMMIT_SHA` |
| `[[job-url]]` | `CI_JOB_URL` (with `/`, without trailing `/`) |
| `[[branch-id]]` | `CI_COMMIT_REF_NAME` (the branch or tag), else `CI_BUILD_REF_NAME` (its name before GitLab 9.0), else `CI_COMMIT_SHA (commit_id)` |
| `[[user-name]]` | `GITLAB_USER_NAME`; `Scheduled build` when the `CI_PIPELINE_SOURCE` environment variable of the process contains `schedule` |
| `[[commit-message]]` | `CI_COMMIT_TITLE` |
| `[[wiki-url]]` | `WIKI_URL`, else `WIKI_URL_PREFIX` + `_Issues` (the older setting), else empty, which hides the wiki button |

A link per rule, such as a wiki page per warning, is set in `rules/links.txt` instead (see
[apply_links.py](#apply_linkspy)). A missing key for job URL,
user name, commit message or permalink is written as `[[<KEY> not found by get_from_envfile()]]`, which makes the
report hide that header item. A line that contains `data-optional=""` is removed entirely when one of its
placeholders gets an empty or missing value, so pages without scripts (the summary) do not show such an item either;
the report and the summary write each optional item on its own line. `[[pipe]]` is not replaced.

### tr_regression.py

```
tr_regression.py < issues.txt
```

No arguments. An example of a regression gate, meant to be copied and edited: it removes every line that contains one
of the accepted texts listed in `filter_stdin()` (rules that still have issues today, such as `sign-compare` or
`rule-missing`). When lines remain they are new issues: they are written to stdout, `N new issue(s) where introduced!`
is written to stderr and the exit code is `1`, which fails the CI job. Otherwise the exit code is `0`.

---

## Other tools

### summarize.py

```
summarize.py [-v | -s] < issues.txt
```

| Option | Description |
|--------|-------------|
| (none) | Per rule: `<rule>: <count>`, padded to 50 characters, then `[<component>]: <description of its first issue, cut at 100 characters>`. Ordered by count (fewest first), then rule. Ends with `In total N issues.` |
| `-v` | As above, plus `@ <fileref>` of the first issue of each rule. |
| `-s` | Print only the description of every issue, one per line. |

Issues with rule `rule-missing` are counted but not listed (a warning goes to stderr).

### list_warnings.py

```
list_warnings.py < issues.txt
```

Prints the compiler options that would silence every rule in the input: `-Wno-<rule>` for gcc/clang and
`/wd<number>` for MSVC rules (rules of five characters starting with `C`, such as `C4100`). `rule-missing` is skipped.

### filter.py

```
filter.py -i FILE [-i FILE ...] [options]
```

| Option | Description |
|--------|-------------|
| `-i`, `--input FILE` | Required, repeatable: the files to read. |
| `-s`, `--separator C` | Field separator, default `\|`. |
| `-c`, `--column N` | Match only against field N, counting from 0. `-c 0` is treated as not set and matches the whole line, so the first field cannot be selected. |
| `-ic`, `--ignorecase` | Match case-insensitively. |
| `-if`, `--includefilter TEXT` | Repeatable: keep only lines containing one of these texts. |
| `-xf`, `--excludefilter TEXT` | Repeatable: remove lines containing one of these texts; wins over `--includefilter`. |
| `-fm`, `--fullmatch` | Accepted, but has no effect. |
| `-o`, `--outputfile FILE` | Write the lines to FILE instead of the console. |

Ends with `N  lines.` on stdout.

### find_dead_code.py

```
find_dead_code.py <arrays|functions|defines|variables|sources> [path]
```

Searches `path` (default `.`, respecting `.opencanaryignore`) for dead code candidates: words that occur only once in
all `.h`, `.c` and `.cc` files, in the context of the mode.

| Mode | Prints |
|------|--------|
| `arrays` | lines declaring an array `name[` whose name occurs once |
| `functions` | lines with `name(` whose name occurs once |
| `defines` | `#define NAME` where NAME occurs once |
| `variables` | `name;` or `name =` where name occurs once |
| `sources` | source files whose name does not occur in any `CMakeLists.txt` line that mentions `.c`, `.cc` or `.h` |

### cmake_completeness.py

```
cmake_completeness.py <compile_commands.json>
```

Run from the source root. Collects the files in the compile database plus everything they include, recursively
(`#include "..."` and `#include <...>` lines whose file exists relative to the including file), and prints the `.cpp`/`.cc` files under the current directory that are
not part of that set (`_autogen` files excluded), after listing both sets.

### cmake_to_dot.py

```
cat */CMakeLists.txt | cmake_to_dot.py > deps.dot
```

No arguments. Reads CMake text and writes a Graphviz digraph with an edge for every `target_link_libraries`
dependency (`PRIVATE`/`PUBLIC` skipped, `${PROJECT_NAME}` and `add_library(... ALIAS ...)` names resolved).

### run_clang_format.py

```
run_clang_format.py [/f] [file ...]
```

| Argument | Description |
|----------|-------------|
| `file ...` | Files to check; without files all `.h`, `.hpp`, `.cpp` and `.cc` files under the current directory, respecting `.gitignore` and `.clang-format-ignore`. |
| `/f` | Format the files in place instead of checking. |

Generated files are skipped (path contains `CompilerIdCXX`, or one of the first 50 lines is a comment saying
`generated include file` or `file is autogenerated`). Checks with `clang-format --dry-run -Werror`; exit code `1` when
a file is not formatted. The binary is the `CLANG_FORMAT` environment variable, default `clang-format-11`.

### send_email.py

```
send_email.py <bodyfile> [attachment ...] [-s <subject>]
```

| Argument | Description |
|----------|-------------|
| `<bodyfile>` | Mail body; a file ending in `.html` is sent as HTML, otherwise as text. |
| `attachment ...` | Files to attach. |
| `-s <subject>` | Subject, default `Software Quality Report`. |

A template: the SMTP server, sender and login are variables at the top of the script, and the recipients are chosen in
`send_report()`: recent git authors (2 weeks) that are in a fixed list, another address for scheduled builds or a
specific project, and an admin address when not running on CI.

### pype.py

```
pype.py <logfile> [filter-msvc-warnings] [add-msvc-summary] [filter-gcc-warnings] [add-gcc-summary] [build_summary] [test_summary] -- <command ...>
```

Runs the command through the shell, writes its combined stdout and stderr to `<logfile>`, and streams it to stderr at
the same time (unbuffered, for live CI logs). `filter-*-warnings` hides warning and note lines from the stream,
`add-*-summary` repeats all `: error ` lines at the end. Exits with the command's exit code and prints the elapsed time.

`build_summary` and `test_summary` append to `summary.log` in the current directory, so a CI job can show the
failures at the end (for example `cat summary.log` in `after_script`), also when several commands are run with pype:

| Option          | Appends to `summary.log` |
|-----------------|--------------------------|
| `build_summary` | lines with `FAILED:`, `Failed`, `error:` or `Killed` |
| `test_summary`  | gtest/ctest failures (`[  FAILED  ]`, `***Failed`, `: Failure`), and at the end all unique AddressSanitizer, UndefinedBehaviorSanitizer and ThreadSanitizer lines, their counts, and the sanitizer lines that refer to a source file |

### returncode.py

```
returncode.py [N]
```

Exits with code N (default 0), for example to ignore the exit code of a tool in a CI script.

### prettydiff.py

```
prettydiff.py <file1> <file2> [--num=COLUMN,DELTA ...] [--sep=SEP]
```

Prints lines of `file2` that are not in `file1` with `+ `, and lines of `file1` not in `file2` with `- `. Lines are
compared per field (separator `--sep`, default `|`; the last field is not compared). `--num=COLUMN,DELTA` makes a
field numeric: values that differ by at most DELTA (default 1) are equal. Needs `pip install docopt`.

---

## Known limitations

- `parse_gcc.py` takes the file name for the link up to the first `:`, so a Windows path with a drive letter gets a
  wrong `[3]` link; `tr_customize.py` replaces that link with a correct one.
