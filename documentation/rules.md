# OpenCanary rules

The rules that OpenCanary reports itself: `oc_cpp_issues.py` checks every line of the headers and sources (and the
Visual Studio projects and CMake files) for common C++ problems, `compile_flags.py` compares the flags in the compile database. This page explains, per rule, why it is reported and how to solve it.
In the report, the rule links to its section here, and so does the light bulb before it (see `rules/links.txt`);
every section has an anchor: `rules.md#manual-delete` for `manual-delete`.

Rules are named like the clang warnings (lowercase words separated by `-`), but never with the name of a compiler
warning: `rules/priorities.txt` matches on the rule name only, so `c-style-pointer-cast` can get another priority than
clang's `old-style-cast`; for the same reason a name does not contain a part that `priorities.txt` matches for compiler
warnings with `~`, such as `comment`. (`rules/links.txt` gives the solution link to every issue with source
`opencanary`.) The checks are plain text searches, without a C++ parser, so they can report a line that is fine. They
only look at the code, not at comments and the contents of string literals, so code that is commented out is not
reported; `todo`, `non-english-word` and `misspelled-word` are about words and also look at the comments. Exclude files
with `.opencanaryignore`, or drop a rule with `rules/interest.txt`. The default priorities are in `rules/priorities.txt`, the exact patterns in [details.md](details.md#oc_cpp_issuespy).

| Rule | Category | In short |
|------|----------|----------|
| [make-unique-header](#make-unique-header) | modernize | `#include` of a `make_unique` header |
| [unqualified-make-unique](#unqualified-make-unique) | modernize | `make_unique` that is not `std::make_unique` |
| [reinterpret-cast](#reinterpret-cast) | casting | `reinterpret_cast` |
| [volatile-variable](#volatile-variable) | redflag | `volatile` |
| [warnings-not-errors](#warnings-not-errors) | redflag | project does not treat warnings as errors |
| [null-macro](#null-macro) | modernize | `NULL` |
| [warning-level-not-4](#warning-level-not-4) | redflag | project warning level is not 4 |
| [non-english-word](#non-english-word) | readability | Dutch words in code or comments |
| [constant-if-directive](#constant-if-directive) | readability | `#if 0` / `#if 1` |
| [c-style-pointer-cast](#c-style-pointer-cast) | modernize | C-style pointer cast |
| [reserved-macro-name](#reserved-macro-name) | ub | `#define` of a reserved name (starting with `_` or with `__`) |
| [min-max-macro](#min-max-macro) | modernize | `min` or `max` macro |
| [extern](#extern) | redflag | `extern` |
| [manual-delete](#manual-delete) | redflag | `delete` |
| [extern-volatile](#extern-volatile) | redflag | `extern volatile` |
| [string-literal-cast](#string-literal-cast) | ub | casting away the constness of a string literal |
| [const-cast](#const-cast) | readability | `const_cast` |
| [using-namespace-in-header](#using-namespace-in-header) | redflag | `using namespace` in a header |
| [assign-in-condition](#assign-in-condition) | bug | assignment in an `if`, `while` or `switch` condition |
| [misspelled-word](#misspelled-word) | spelling | misspelled word |
| [memset-zero-size](#memset-zero-size) | bug | `memset` with size 0 |
| [string-braced-size](#string-braced-size) | bug | `std::string s{n}` |
| [assign-to-self](#assign-to-self) | bug | `x = x;` |
| [self-include](#self-include) | bug | a header that includes itself |
| [address-null-check](#address-null-check) | ub | `&x == nullptr` |
| [void-pointer-pointer-cast](#void-pointer-pointer-cast) | ub | cast to `void **` |
| [throw-pointer](#throw-pointer) | redflag | `throw new` |
| [dangling-range-for](#dangling-range-for) | bug | range-for over a member of a temporary |
| [include-source-file](#include-source-file) | redflag | `#include` of a `.cpp` file |
| [throw-non-exception](#throw-non-exception) | redflag | `throw "text"` or `throw 1` |
| [catch-by-value](#catch-by-value) | redflag | `catch (std::exception e)` |
| [uninitialized-variable](#uninitialized-variable) | ub | `int x;` in a source file |
| [short-macro-name](#short-macro-name) | redflag | macro with a name of 3 characters or less |
| [deprecated-uncaught-exception](#deprecated-uncaught-exception) | modernize | `std::uncaught_exception()` |
| [register-keyword](#register-keyword) | modernize | `register int i;` |
| [undef-macro](#undef-macro) | redflag | `#undef` |
| [reset-with-new](#reset-with-new) | modernize | `.reset(new ...)` |
| [triple-pointer](#triple-pointer) | readability | `T ***` |
| [empty-special-member](#empty-special-member) | modernize | `Foo::Foo() {}` |
| [duplicate-include](#duplicate-include) | readability | the same `#include` twice |
| [short-include-guard](#short-include-guard) | readability | include guard such as `MOVE_H` |
| [foreach-macro](#foreach-macro) | modernize | `foreach`, `Q_FOREACH`, `BOOST_FOREACH` |
| [endless-for](#endless-for) | readability | `for (;;)` |
| [redundant-semicolon](#redundant-semicolon) | readability | `;;` |
| [nan-compare](#nan-compare) | bug | `x == std::nanf("")` |
| [address-of-first-element](#address-of-first-element) | ub | `&v[0]` |
| [explicit-operator-call](#explicit-operator-call) | readability | `p->operator->()` |
| [implicit-conversion-in-condition](#implicit-conversion-in-condition) | bug | `if (v.size() - 10 > 0)` |
| [source-not-in-cmake](#source-not-in-cmake) | redflag | a `.cpp` file that no CMake file mentions |
| [todo](#todo) | readability | `TODO` |
| [unnamed-lock](#unnamed-lock) | bug | a lock that is not a variable |
| [suppressed-warning](#suppressed-warning) | redflag | `#pragma` that disables a compiler warning |
| [empty-catch](#empty-catch) | redflag | `catch (...) {}` |
| [hardcoded-cxx-standard](#hardcoded-cxx-standard) | redflag | `set(CMAKE_CXX_STANDARD 14)` in a dependency |
| [file-name-case-clash](#file-name-case-clash) | redflag | `liba/util/header.h` and `libb/Util/Header.h` |
| [inconsistent-compile-flags](#inconsistent-compile-flags) | bug | a target with another `-std` (or other ABI flags) than the rest |
| [parse-error](#parse-error) | parse | file could not be read |

### make-unique-header

**`#include` of a `make_unique` header.** Reported for an `#include` of a file whose name starts with
`make_unique`, such as `#include "util/make_unique.h"`.

Since C++14 `std::make_unique` is part of the standard library, so a project specific implementation is no longer
needed. **Solve:** include `<memory>` instead, use `std::make_unique`, and remove the own implementation once nothing
uses it.

### unqualified-make-unique

**`make_unique` that is not `std::make_unique`.** Reported for `make_unique<` without `std::` in front of it.

A project specific or unqualified `make_unique` hides which implementation is used and can be found by argument
dependent lookup. **Solve:** write `std::make_unique<T>(...)` and include `<memory>`.

### reinterpret-cast

**`reinterpret_cast`.** Reported for a line that contains `reinterpret_cast<`.

`reinterpret_cast` tells the compiler to treat memory as another type. Accessing an object through a pointer of an
unrelated type is undefined behavior (strict aliasing), and the result depends on the platform. **Solve:**
- to look at the bytes of an object, copy them: `std::memcpy`, or `std::bit_cast` (C++20);
- for a class hierarchy use `static_cast` (or `dynamic_cast` when the type is not known);
- for an API that needs it (sockets, OS handles), keep the cast in one small, documented function.

### volatile-variable

**`volatile`.** Reported for a line that declares something `volatile`.

`volatile` only stops the compiler from optimizing away reads and writes; it does not make access atomic and does
not order it between threads. It is meant for memory mapped hardware registers. **Solve:** for data shared between
threads use `std::atomic<T>` or a `std::mutex`; keep `volatile` only for hardware access.

### warnings-not-errors

**The project does not treat warnings as errors.** Reported for a Visual Studio project (`*.vcxproj`) configuration
without `<TreatWarningAsError>true</TreatWarningAsError>`.

Without it, new warnings pile up unnoticed. **Solve:** set *C/C++ > General > Treat Warnings As Errors* to *Yes (/WX)*
for every configuration, after solving (or explicitly disabling) the current warnings.

### null-macro

**`NULL`.** Reported for a line with the word `NULL`.

`NULL` is an integer constant: it takes part in overload resolution and template deduction as an `int`, not as a
pointer. **Solve:** use `nullptr`. `clang-tidy` can do this automatically (`modernize-use-nullptr`).

### warning-level-not-4

**The project warning level is not 4.** Reported for a Visual Studio project configuration whose `<WarningLevel>`
does not end with `4`.

Level 4 reports many problems that the default level 3 hides. **Solve:** set *C/C++ > General > Warning Level* to
*Level4 (/W4)* for every configuration.

### non-english-word

**Dutch words in code or comments.** Reported for a line with words such as `deze`, `niet`, `naam`, `als`, `voet` or a
word ending in `ectie`, ignoring case.

Code is read by people who do not all speak Dutch, and mixed languages make names hard to find. **Solve:** translate the
comment or name to English. Exclude generated or translated files (for example translation tables) in
`.opencanaryignore`.

### constant-if-directive

**`#if 0` / `#if 1`.** Reported for a line with `#if` followed by a number, such as `#if 0` or `#if (1)`.

Code that is switched off with the preprocessor is not compiled, so it is not kept up to date and only confuses the
reader. Version control keeps the history. **Solve:** delete the disabled branch (`#if 0`), or remove the condition and
keep the code (`#if 1`). For a real configuration option, use a named macro or a CMake option.

### c-style-pointer-cast

**C-style pointer cast.** Reported for a cast such as `(Foo *)p` or `(const unsigned char *)p`, not for a parameter
list such as `void f(Foo *)` or a Qt `SLOT(f(Foo *))` signature.

A C-style cast silently does whatever is needed to compile: a `static_cast`, a `const_cast`, a `reinterpret_cast` or a
combination, so a mistake is not reported. **Solve:** use the C++ cast that states the intent: `static_cast`,
`dynamic_cast`, or (rarely, see [reinterpret-cast](#reinterpret-cast) and [const-cast](#const-cast)) `reinterpret_cast`
or `const_cast`. Better still, change the types so no cast is needed.

### reserved-macro-name

**`#define` of a reserved name.** Reported for `#define _Name` and for a name with a double underscore
(`#define MY__NAME`).

Names that start with an underscore followed by a capital letter (and all names with a double underscore) are reserved
for the compiler and the standard library; defining one is undefined behavior and can clash with system headers.
**Solve:** rename the macro, for example `_MY_HEADER_H` to `MY_HEADER_H`, or use `#pragma once` for include guards.

### min-max-macro

**`min` or `max` macro.** Reported for a function-like macro named `min` or `max` (also `MIN` and `MAX`).

A macro evaluates its arguments more than once (`min(i++, j)`), has no type checking and breaks `std::min` and
`std::max` in every file that includes it. **Solve:** use `std::min` / `std::max` from `<algorithm>`. For `<windows.h>`,
define `NOMINMAX` before including it.

### extern

**`extern`.** Reported for a line with `extern` (not `extern "C"` or `extern template`).

An `extern` variable is a global that any file can change, which hides dependencies and makes the initialization order
between files undefined. **Solve:** pass the value as a parameter or make it a member; for a constant use `constexpr` or
`inline constexpr` in a header; for a single shared instance use a function that returns a reference to a local static.

### manual-delete

**`delete`.** Reported for `delete p;` and `delete[] p;`, also for a member or an array element (`delete a.b;`,
`delete m[i];`); not for a deleted function (`= delete;`) or an `operator delete`.

Manual `delete` is easy to forget on an early return or an exception (a leak) or to do twice (undefined behavior).
**Solve:** let an owner release the object: `std::unique_ptr` (create it with `std::make_unique`), a container such as
`std::vector`, or the parent object in a framework that owns its children (for example a `QObject` parent).

### extern-volatile

**`extern volatile`.** Reported for a line with `extern volatile`, instead of `extern` and `volatile-variable`.

A global, mutable variable that is also `volatile` combines the problems of [extern](#extern) and
[volatile-variable](#volatile-variable), and is almost always an attempt at sharing data between threads or with an
interrupt. **Solve:** use `std::atomic<T>` owned by one module, with functions to read and change it.

### string-literal-cast

**Casting away the constness of a string literal.** Reported for `(char *)"..."`.

A string literal is constant; writing to it through the cast is undefined behavior (and usually a crash). **Solve:**
use `const char *` or `std::string_view`. When an old API needs a `char *` it does not change, keep the cast in one
place; when it does change the text, copy it into a `std::string` or a `char` array first.

### const-cast

**`const_cast`.** Reported for a line that contains `const_cast<`.

Removing `const` breaks the promise the type makes, and changing an object that really is `const` is undefined behavior.
**Solve:** fix the constness of the function that is called (make it take a `const` reference), or provide a `const`
overload. Use `mutable` for members that are only a cache. Keep a `const_cast` only for an old API that does not change
the object, with a comment.

### using-namespace-in-header

**`using namespace` in a header.** Reported for a header line that starts with `using namespace`, also when it is indented.

Every file that includes the header gets the whole namespace, which can cause name clashes and changes overload
resolution in code that never asked for it. **Solve:** write the qualified names (`std::string`) in headers, or use a
`using` declaration for one name inside a function or class. `using namespace` is fine inside a `.cpp` file.

### assign-in-condition

**Assignment in a condition.** Reported for `if`, `while` or `switch` whose condition is an assignment, such as
`if (x = y)`. Not for a declaration (`if (auto p = find(k))`), an init-statement (`if (auto p = find(k); p)`) or an
assignment in extra parentheses (`if ((x = next()))`), the usual way to say that the assignment is intended.

`if (a = b)` is a classic typo for `if (a == b)`, and when the assignment is intended the reader cannot tell the
difference. **Solve:** compare with `==` if that was meant. Otherwise move the assignment before the condition, or use
the C++17 init-statement: `if (auto it = map.find(key); it != map.end())`.

### misspelled-word

**Misspelled word.** Reported for a common misspelling, such as `recieve`, `seperate` or `wich`, as a whole word in a
header or source, also in a comment or a string literal.

Misspelled names make code hard to search, and a misspelling in an interface spreads to all its users. **Solve:**
correct the spelling; for a name in an interface, rename it everywhere (the IDE's rename refactoring helps). The list of
words is `wrong_word_list` in `oc_cpp_issues.py`.

### memset-zero-size

**`memset` with size 0.** Reported for a `memset` call whose last argument is `0`.

`memset(p, sizeof(p), 0)` sets nothing: the last two arguments (value and size) are easy to swap. **Solve:** write
`memset(p, 0, sizeof(p))`, or better, value-initialize the object (`Foo foo{};`) or use `std::fill`.

### string-braced-size

**`std::string s{n}`.** Reported for a `std::string` or `std::wstring` initialized with a number in braces.

Braces select the initializer list constructor: `std::string buffer{10}` is a string of one character with value 10,
not a buffer of 10 characters. **Solve:** use parentheses, `std::string buffer(10, '\0')`.

### assign-to-self

**Assignment of a variable to itself.** Reported for `x = x;`.

This does nothing, and usually one side was meant to be another name, for example a member and a parameter with the
same name (`int x = x;` even reads an uninitialized value). **Solve:** assign the intended variable, for example
`this->x = x`, or rename the parameter.

### self-include

**A header that includes itself.** Reported for an `#include` that names the header itself: `#include "x.h"` in
`x.h` (a quoted include is first searched next to the file), or a path that the path of the header ends with, such as
`#include <module/x.h>` in `.../module/x.h`. Not for `#include <x.h>`: a wrapper header can include the real one
from the include path.

With an include guard it does nothing, without one it recurses until the compiler gives up; either way it is a
mistake, often a copy-paste of the include list of the source file. **Solve:** remove the include.

### address-null-check

**The address of an object compared to `nullptr`.** Reported for `&ref == nullptr` (or `!=`).

The address of an object or a reference is never `nullptr`; a reference bound to `*nullptr` is already undefined
behavior. The compiler may remove the check entirely. **Solve:** check the pointer before it is dereferenced into a
reference, or pass a pointer when "no object" is a valid value.

### void-pointer-pointer-cast

**Cast to `void **`.** Reported for `(void **)` and `reinterpret_cast<void **>`.

`T**` does not convert to `void**`; the cast compiles, but writing a `void*` through the result accesses a `T*`
object as a `void*` object, which breaks strict aliasing (undefined behavior). This is common with COM style
`QueryInterface(..., (void **)&p)` calls. **Solve:** use a `void *` variable and `static_cast` it to `T*` afterwards,
or an API helper such as `IID_PPV_ARGS`.

### throw-pointer

**`throw new`.** Reported for `throw new ...`.

A thrown pointer must be deleted by whoever catches it, and `catch (const std::exception &)` does not catch it at all.
**Solve:** throw by value and catch by reference: `throw std::runtime_error("...")`.

### dangling-range-for

**Range-based for over a member of a temporary.** Reported for `for (auto &x : list.transform().view())`.

Before C++23 only the result of the last call lives as long as the loop; the temporary returned by `transform()` is
destroyed before the first iteration, so a `view()` into it dangles. **Solve:** store the temporary in a variable
first: `auto transformed = list.transform(); for (auto &x : transformed.view())`. The rule is a text search, it
cannot see whether the first call returns a reference (then the loop is fine).

### include-source-file

**`#include` of a source file.** Reported for `#include "foo.cpp"`.

When the included source is also compiled by itself, its functions are defined twice (an ODR violation, a linker
error or undefined behavior), and it hides the real dependency. **Solve:** include the header and link the source;
for a unity build let the build system (CMake `UNITY_BUILD`) do it.

### throw-non-exception

**Throwing something that is not an exception.** Reported for `throw "this is wrong";` or `throw 1;`.

A `catch (const std::exception &)` does not catch it, so it ends the program or needs a `catch (...)` that cannot
tell what went wrong. **Solve:** throw an exception class, such as `std::runtime_error("this is wrong")` or a class
derived from `std::exception`.

### catch-by-value

**Catching an exception by value.** Reported for `catch (std::exception e)`.

Catching by value copies the exception and slices a derived exception to the caught type, so `what()` and the type
of the derived class are lost, and a `throw e;` rethrows the sliced copy. **Solve:** catch by const reference:
`catch (const std::exception &e)`, and rethrow with `throw;`.

### uninitialized-variable

**Variable without an initial value.** Reported for `int x;` (also `bool`, `double`, `float`) in a source file.

Reading it before it is assigned is undefined behavior, and on every path a later change can introduce that read.
**Solve:** give it a value where it is declared: `int x = 0;`, or declare it where its value is known. Headers are
not checked: there such a line is usually a member that the constructor initializes.

### short-macro-name

**Macro with a very short name.** Reported for `#define` of a name of 3 characters or less, such as `#define N 10`,
unless the same file `#undef`s it after use (a local helper macro).

A macro replaces the name everywhere after it, also in other headers, so a short name such as `N`, `PI` or `MAX`
easily changes unrelated code. **Solve:** use a `constexpr` variable or an `enum`, or give the macro a long name with
a project prefix.

### deprecated-uncaught-exception

**`std::uncaught_exception()`.** Reported for a call of `uncaught_exception()`.

It is deprecated in C++17 and removed in C++20: it cannot tell a destructor that runs during stack unwinding apart
from a destructor of an object created during that unwinding. **Solve:** use `std::uncaught_exceptions()`, which
returns a count; compare it with the count stored in the constructor.

### register-keyword

**`register`.** Reported for the keyword `register`, such as `register int i;`.

Compilers have ignored it as an optimization hint for a long time; it is deprecated in C++11 and removed in C++17, so
code with it does not compile with a newer standard. **Solve:** remove the keyword, `register int i;` becomes `int i;`.

### undef-macro

**`#undef`.** Reported for an `#undef` of a macro that the file did not define itself before it.

Undefining a macro changes the meaning of every header included after it, depending on the include order, and is
usually a workaround for a macro that should not exist (such as `min` and `max` from `<windows.h>`). **Solve:**
remove the macro at its source (for `<windows.h>`: define `NOMINMAX`), or replace it with a function or constant.
An `#undef` of a macro that is defined and undefined locally in the same file is fine and is not reported.

### reset-with-new

**`.reset(new ...)`.** Reported for `ptr.reset(new Foo(...))`.

A bare `new` mixes manual and automatic ownership, and `std::make_shared` allocates the object and its control block
at once. **Solve:** `ptr = std::make_unique<Foo>(...)` or `ptr = std::make_shared<Foo>(...)` (or
`boost::make_shared`).

### triple-pointer

**Pointer to a pointer to a pointer.** Reported for `char ***p`.

Three levels of indirection are very hard to follow and usually mean ownership and arrays are managed by hand.
**Solve:** use containers and references, for example `std::vector<std::vector<std::string>>` or
`std::vector<std::string> &`.

### empty-special-member

**Empty constructor or destructor.** Reported for `Foo::Foo() {}` and `Foo::~Foo() {}`.

A user-provided empty constructor or destructor makes the class non-trivial and, for the destructor, removes the
implicit move operations. **Solve:** remove it, or declare it `= default` (in the header, or in the source file when
the destructor must see a complete type, as with `std::unique_ptr` members).

### duplicate-include

**Duplicate `#include`.** Reported for the second `#include` of the same file in one file, unless the first one is
in another `#if`/`#elif`/`#else` branch.

It does nothing (the include guard skips it) and makes the include list harder to maintain. **Solve:** remove the
second include.

### short-include-guard

**Include guard that is not unique.** Reported for an include guard of 8 characters or less, such as
`#define MOVE_H`.

When two headers in the build use the same guard, the second one is silently skipped, which gives confusing errors.
**Solve:** use `#pragma once`, or a guard with the project and path in it: `MYPROJECT_ALGORITHM_MOVE_H`.

### foreach-macro

**`foreach` macro.** Reported for Qt's `foreach` / `Q_FOREACH` and `BOOST_FOREACH`.

The language has a range-based for since C++11; Qt's `foreach` also copies the container and is deprecated.
**Solve:** `for (const auto &item : list)`; to iterate a Qt container that is not `const`, use `std::as_const(list)`
to avoid a detach.

### endless-for

**`for (;;)`.** Reported for an endless `for` loop.

`while (true)` says the same thing in words. **Solve:** write `while (true)`.

### redundant-semicolon

**Redundant semicolon.** Reported for `;;` outside a `for`.

The empty statement does nothing, but it can hide an editing mistake. **Solve:** remove the extra `;`.

### nan-compare

**A comparison with NaN.** Reported for `==`, `!=`, `<=` or `>=` with `NAN`, `std::nan("")` (also `nanf` and `nanl`) or
`std::numeric_limits<T>::quiet_NaN()`, such as `if (x == std::nanf(""))`.

NaN is not equal to anything, not even to itself: `x == NAN` is always false and `x != NAN` is always true, also when
`x` is NaN. **Solve:** use `std::isnan(x)` from `<cmath>`.

### address-of-first-element

**The address of the first element.** Reported for `&v[0]`, such as `write(&v[0], v.size())`.

`v[0]` does not exist when the container is empty, so `&v[0]` is undefined behavior then, even when the size that is
passed along is 0; a standard library with checks enabled ends the program. **Solve:** use `v.data()`, which is valid
for an empty container. The rule is a text search, it cannot see whether `v` is a C array: there `&v[0]` is fine, and
`v` or `std::data(v)` (C++17) says the same.

### explicit-operator-call

**An operator that is called as a function.** Reported for `p->operator->()`, `a.operator==(b)` or
`this->operator=(other)`. Not for `Base::operator=(other)` in a derived class, or `f.template operator()<T>()`, which
cannot be written in another way.

The function notation hides a well-known operation behind an unusual syntax. **Solve:** use the operator: `a == b`,
`*this = other`, `static_cast<bool>(x)`. To get the pointer out of a smart pointer use `p.get()`, for an iterator or
any other pointer-like type `std::to_address(p)` (C++20).

### implicit-conversion-in-condition

**An operation in an `if` condition that can cause an implicit conversion.** Reported for arithmetic (`+`, `-`, `*`, `/`
and `%`) in the condition of an `if`, such as `if (v.size() - 10 > 0)`, and for an operand that is visibly unsigned
(`.size()`, `.length()`, `sizeof`, `10u`) compared with a negative number, such as `if (v.size() > -1)`. Once per `if`;
an init-statement and the conditions of `while` and `for` are not checked.

When the operands have different types, one is silently converted. With an unsigned operand the other one becomes
unsigned too, so a result below zero wraps around to a huge number: `v.size() - 10 > 0` is true when the size is below
10, `i < v.size() - 1` is true for an empty `v`, and `v.size() > -1` is never true. **Solve:**
- move the arithmetic to the other side: `v.size() > 10`, `i + 1 < v.size()`;
- use a signed size, `std::ssize(v)`, or compare with `std::cmp_less` (both C++20);
- or compute the value before the `if`, in a variable with an explicit type.

The rule is a text search that does not know the types of variables, so it also reports conditions that are fine, such as
`i % 2 == 0` or arithmetic on operands of the same signed type.

### source-not-in-cmake

**A source file that no CMake file mentions.** Reported for a `.cpp` or `.cc` file whose name is not in any
`CMakeLists.txt` or `*.cmake` file, when the directory that is checked has a `CMakeLists.txt`. Not for sources in or
below the directory of a CMake file that does not list them by name: with `file(GLOB ...)`, `aux_source_directory()` or a
variable in the name (`${name}.cpp`).

The file is probably not compiled, so it is dead code: it is not kept up to date, but it is still found, read and changed.
**Solve:** delete it (version control keeps the history), or add it to the target that it belongs to. Exclude sources that
are built in another way in `.opencanaryignore`. Only the name is compared, so a dead `main.cpp` is not found when a CMake
file mentions another `main.cpp`.

### todo

**`TODO`.** Reported for the word `todo` (any case) in a comment.

A todo in the code is work that is not tracked anywhere and is easily forgotten. **Solve:** do it, or move it to the
issue tracker and remove the comment (or refer to the issue in it).

### unnamed-lock

**A lock that is not a variable.** Reported for a statement that only creates a lock, such as
`std::lock_guard<std::mutex>{m_mutex};`, `std::unique_lock<std::mutex>(m);` or `QMutexLocker(&m_mutex);`.

Without a name the lock is a temporary: it locks and unlocks within the statement, and the code after it runs without
the lock. Compilers do not warn. (With round parentheses, `std::unique_lock<std::mutex>(m);` even declares a new,
default constructed lock named `m`.) **Solve:** give the lock a name: `std::lock_guard<std::mutex> lock(m_mutex);` or,
since C++17, `std::scoped_lock lock(m_mutex);`.

### suppressed-warning

**A suppressed compiler warning.** Reported for `#pragma warning(disable: ...)`, `#pragma warning(suppress: ...)`,
`#pragma warning(push, 0)` and `#pragma GCC diagnostic ignored` (or `clang`).

A suppressed warning does not show up in the build log, so OpenCanary cannot report it, and the suppression often
outlives its reason. **Solve:** fix the code that causes the warning. When the warning comes from a third party header,
include that header as a system header (`-isystem`, or `/external:I` with `/external:W0` for MSVC) instead. When the
suppression is needed, keep it as narrow as possible (`push`/`pop` around one include or one line) with a comment that
says why.

### empty-catch

**An empty `catch` block.** Reported for a `catch` whose block is empty, also when it spans lines. Not when the block
has a comment, which says that ignoring the exception is intended.

An empty catch block swallows the exception: the error is not handled, not logged and not passed on, and the program
continues in an unknown state. **Solve:** handle the error, log it, or let it propagate. When ignoring it is correct,
catch the specific exception type and add a comment that says why.

### hardcoded-cxx-standard

**A C++ standard that is fixed in one part of the build.** Reported in a `CMakeLists.txt` or `*.cmake` file, other than
the top level `CMakeLists.txt` and the files that it includes by path, for `set(CMAKE_CXX_STANDARD 14)`, the
`CXX_STANDARD` property of a target and `-std=c++14` or `/std:c++14` in the flags. A `set()` in a file that first
checks `if(NOT DEFINED CMAKE_CXX_STANDARD)` is a default and is not reported.

The line is part of the preamble in many CMake tutorials. In a dependency it overrides the standard that the build of
the whole program sets (in the top level `CMakeLists.txt`, a preset, or the Conan profile) for the targets of that
dependency only, and the build still succeeds. When a library that both use depends on the standard, such as
variant-lite (`std::variant` under C++17, its own implementation under C++14), its types get two definitions in one
program, an ODR violation: random crashes that neither the compiler nor the linker reports, see
[inconsistent-compile-flags](#inconsistent-compile-flags). A `Find<Package>.cmake` that sets the standard changes it
for everything after its `find_package()`. **Solve:** never hardcode the version in the script of a library or a
module. Declare the minimum standard that the target needs:

```cmake
target_compile_features(<target> PUBLIC cxx_std_14)
```

and let whoever builds the whole program set the exact version for all of it, once: the top level `CMakeLists.txt`,
a preset, a toolchain file or the Conan profile (`compiler.cppstd`). In third party code a `set()` overrides what is
passed from outside (`-DCMAKE_CXX_STANDARD=17`), so patch the line out (a Conan recipe or FetchContent's
`PATCH_COMMAND` can) and report it upstream.

### file-name-case-clash

**Headers and sources whose directory and name only differ in case**, also in different parts of the tree. These are
all reported, as one group:

```
src/liba/include/util/header.h
src/libb/include/util/Header.h
src/libb/include/Util/Header.h
src/libb/include/Util/header.h
```

The last directory and the name (`util/header.h`) are compared, ignoring case; a group is reported when it is spelled
in more than one way, and then every file in it. Files spelled the same everywhere (`liba/util/other.h` and
`libb/util/other.h`) and the same name in another directory (`a/cosmetic.cc` and `b/Cosmetic.cc`) are not reported.

A file system that ignores case (Windows, macOS) cannot hold two of them in one directory: git checks out one and
shows the other as modified, so a developer there builds other code than the CI on Linux. And when the include path
has both `src/liba/include` and `src/libb/include`, `#include "util/header.h"` finds whichever comes first, a
different one depending on the file system. **Solve:** pick one spelling for the directory and the file; remove a
stale file that is left over from a rename that only changed the case (use `git mv` for such a rename), and give
headers that really are different a name, or a directory, that also differs when case is ignored.

### inconsistent-compile-flags

**A target that is compiled with other ABI relevant flags than the rest of the program.** Reported by
`compile_flags.py` from `compile_commands.json`, once per target, setting and value, on the first source file of the
target. It compares the language standard (`-std=c++NN`, `/std:c++NN`), the macros that change standard library types
(`_GLIBCXX_USE_CXX11_ABI`, `_GLIBCXX_DEBUG`, `_ITERATOR_DEBUG_LEVEL`, `_FILE_OFFSET_BITS`, ... and the
`*_CONFIG_SELECT_*` macros of the nonstd -lite libraries), the flags that change the layout of types (`-m32`,
`-fpack-struct`, `/Zp`, `-fshort-enums`, ...) and the MSVC runtime library (`/MD`, `/MT`); the value that most
translation units have is the norm. The exact list is in [details.md](details.md#compile_flagspy).

When the same type has a different definition in two parts of one program, the program breaks the One Definition Rule
(ODR), and its behavior is undefined. Neither the compiler nor the linker reports it, as the linker only compares
names: the program crashes at random places, or the debugger steps through the code in strange ways. For example,
variant-lite is `std::variant` under C++17 and its own implementation under C++14. A dependency that sets
`CMAKE_CXX_STANDARD 14` in a C++17 build still compiles and links, but every type that it and the rest of the program
build on `nonstd::variant` now has two different definitions. **Solve:** let the whole program use one value. For
the language standard: remove the hardcoded standard from the target (see
[hardcoded-cxx-standard](#hardcoded-cxx-standard)), let the library state the minimum it needs with
`target_compile_features(<target> PUBLIC cxx_std_14)`, and set the standard once, for everything, where the whole
program is built (the top level `CMakeLists.txt`, a preset, a toolchain file or the Conan profile).

A library that arrives prebuilt is not in the compile database; GCC's `-Wodr` in an LTO build also checks those that
were built with LTO, see [ci.md](ci.md#lto-builds).

### parse-error

**The file could not be read.** Reported when a project, header or source could not be parsed, for example because it
is not UTF-8.

The other checks skipped this file. **Solve:** save the file as UTF-8, or exclude it (generated or third party code) in
`.opencanaryignore`.
