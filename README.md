# assert-cpp-definition-is-used

Assert that every C++ definition in a tree is reached from a root of the
program.

## Why

A function whose last caller is deleted does not disappear. Its tests
still pass and the coverage gate over its file stays green, because a
test that calls a function runs its lines. Nothing in a normal toolchain
reports it.

A loose check asks whether the definition's name is written anywhere
else. In C++ that question proves nothing. Overloads and members such as
`size` or `get` are everywhere, and two dead functions that call each
other both pass. C++ names can be tied to definitions, because the
compiler knows which definition each name refers to, so this tool asks
the stricter question: can the definition be reached from where the
program starts?

## Installation

```bash
pip install assert-cpp-definition-is-used
```

The tool parses with libclang and reads what it parsed through clang's
Python bindings, and the package carries neither. Install an LLVM
together with the bindings it ships, and name its libclang with
`--libclang`:

```bash
# Debian and Ubuntu, from apt.llvm.org
sudo apt-get install libclang1-23 libclang-common-23-dev python3-clang-23
assert-cpp-definition-is-used \
  --libclang /usr/lib/llvm-23/lib/libclang-23.so.1 --build-dir build src

# macOS, from Homebrew
brew install llvm
assert-cpp-definition-is-used \
  --libclang "$(brew --prefix llvm)/lib/libclang.dylib" --build-dir build src
```

The bindings must come from the same LLVM release as the library. Each
release of libclang can hand back kinds of node and type that older
bindings do not know, and the copies of the bindings on PyPI trail
LLVM's releases, so the tool takes none of them.

### Finding the bindings

The tool looks for a `clang` package holding `cindex.py` in a
`python3*/*-packages` folder, first in the folder that holds the
library, then in each folder above it, and then the same way from the
file the library links to, if it is a link. That finds
`/usr/lib/python3/dist-packages/clang` for apt.llvm.org's
`/usr/lib/llvm-23/lib/libclang-23.so.1`, and
`lib/python3.13/site-packages/clang` inside Homebrew's `llvm`. The
bindings are plain Python over `ctypes`, so the tool loads them by path
and they work under any Python it runs on, such as one that
`actions/setup-python` installs, not just the one they were installed
for.

When no bindings lie beside the library, the tool takes the `clang`
package on the Python path. Without `--libclang`, it takes that package
and the library those bindings load by default. `--verbose` names the
library and the bindings it used, and a run that finds no bindings exits
2, saying where it looked.

## Usage

```bash
cmake -B build -DCMAKE_EXPORT_COMPILE_COMMANDS=ON

# Definitions in src/ that main and the exported C interface never reach
assert-cpp-definition-is-used --build-dir build \
  --roots-declared-in include/vpi_user.h \
  --roots-declared-in include/svdpi.h \
  src

# Shared test code that no test reaches
assert-cpp-definition-is-used --build-dir build \
  --sources test --sources lib/cpp \
  lib/cpp
```

Each translation unit named in `compile_commands.json` whose source file
lies under a `--sources` tree is parsed with its own command line. Those
units make up the program. The positional trees are the ones whose
definitions are checked; a definition outside them, such as one in the
standard library, is followed but never reported.

### Options

| Option | Effect |
| --- | --- |
| `--build-dir DIR` | The directory holding `compile_commands.json`. Required, except with `--merge`. |
| `--sources TREE` | Parse only units under this tree. Repeatable. Defaults to the trees. |
| `--root NAME` | A fully qualified function the program is entered through. Repeatable. Defaults to `main`. |
| `--roots-declared-in HEADER` | Every function this header declares is a root. Repeatable. |
| `--libclang PATH` | The libclang shared library to parse with. The Python bindings its LLVM ships are loaded from beside it. See [Finding the bindings](#finding-the-bindings). |
| `--jobs N` | How many units are parsed at once. Defaults to the processors. |
| `--exclude PATTERNS` | Comma-separated globs. A matching source is not parsed, and a definition in a matching file is not reported. |
| `--shard INDEX/COUNT` | Parse only one slice of the units: sorted by path, every COUNTth from the INDEXth on. Needs `--save`. See [Splitting a run into shards](#splitting-a-run-into-shards). |
| `--save PATH` | Write what the parsed units hold to PATH for a later `--merge`, and report nothing. |
| `--merge PATH...` | Parse nothing: merge the scans the shards saved and report as one whole run would. |
| `--cache DIR` | Keep each unit's scan in DIR and reuse it on a later run while nothing it depends on has changed. Not with `--merge`. See [Reusing scans between runs](#reusing-scans-between-runs). |
| `--quiet` | Print nothing; report through the exit code. |
| `--count` | Print only how many definitions are dead. |
| `--verbose` | Print each step as it happens, then a summary. See [Verbose output](#verbose-output). |
| `--fail-fast` | Report only the first dead definition. |
| `--warn-only` | Always exit 0. |

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Nothing is dead, or a shard saved its scan |
| 1 | Something is dead |
| 2 | The build directory or its `compile_commands.json` is missing or unreadable, a unit failed to parse or its syntax tree could not be read, libclang or its Python bindings could not be found or loaded, a `--root` or `--roots-declared-in` named nothing, a saved scan could not be written, read or merged with the others, or the cache directory could not be made, written or cleared |

### Output

Each dead definition prints on its own line, sorted by path and then by
line:

```text
src/main.cpp:3:6: function pong is reached from no root
src/shapes.h:12:21: member function Square::size is reached from no root
```

### Verbose output

`--verbose` prints each step of the run as it happens and flushes each
line as soon as it is written, so a CI log shows the run while it goes:

```text
Reading 2 translation unit(s) from build/compile_commands.json.
Checking definitions under: src
Roots: main
Libclang: /usr/lib/llvm-23/lib/libclang-23.so.1
Bindings: /usr/lib/python3/dist-packages/clang
Jobs: 2

Parsing [1/2]: src/main.cpp
Parsing [2/2]: src/shapes.cpp
Parsed [2/2]: src/shapes.cpp in 0.9s (parse 0.7s, walk 0.2s)
Still parsing [1/2]: src/main.cpp after 30.0s
Parsed [1/2]: src/main.cpp in 41.3s (parse 38.9s, walk 2.4s)
Warning: falling back to every entity named start: src/launch.h:3:46

Following references from the roots.

Translation units parsed: 2
Definitions checked: 41
Roots: 1
Warnings: 1
Findings: 2
  Dead: src/main.cpp:3:6: function pong is reached from no root
  Dead: src/shapes.h:12:21: member function Square::size is reached from no root
```

Each unit is named when its parse starts and again when it is parsed
and walked, with the time each took. While no unit finishes, every unit
still being parsed is named again every 30 seconds. A unit that fails is
named as `Failed`, and its errors are printed right away and again in
the list at the end, after the count of errors. Errors and warnings go
to standard error, and everything else goes to standard output.

With `--cache`, the lines before the first unit name the cache
directory, each unit reused from it is named before any parse starts,
and a run that removed what it did not use from the cache counts what
it removed:

```text
Cache: .definition-cache
Jobs: 2

Reused [1/2]: src/main.cpp from the cache
Parsing [2/2]: src/shapes.cpp
Parsed [2/2]: src/shapes.cpp in 0.9s (parse 0.7s, walk 0.2s)
Removed 3 file(s) this run did not use from the cache.
```

## Splitting a run into shards

Parsing takes nearly all of a run's time, and a run over a large tree
can be spread over several machines. The tree cannot be split from
outside the tool: whether a definition is dead depends on every unit,
because its only use, or the root that reaches it, may sit in any of
them. Instead, each shard parses one slice of the units and saves what
it found, and one last run merges the saved scans and reports.

```bash
# On each of 4 machines, with INDEX from 1 to 4
assert-cpp-definition-is-used --build-dir build \
  --libclang /usr/lib/llvm-23/lib/libclang-23.so.1 \
  --roots-declared-in include/vpi_user.h \
  --shard "$INDEX/4" --save "scan-$INDEX.json" \
  src

# Once all 4 have saved their scans, on any one machine
assert-cpp-definition-is-used \
  --roots-declared-in include/vpi_user.h \
  src --merge scan-*.json
```

A shard sorts the units `compile_commands.json` lists under the
`--sources` trees by path and takes every COUNTth one, starting with the
INDEXth, so the same database gives the same slices on any machine and
every unit lands in exactly one of them. A slice is empty when COUNT
exceeds the number of units. A shard parses as a whole run does, with
the same `--verbose` progress, and exits 2 when one of its units fails
to parse. It reports no findings and does not check the roots, so a
slice need not hold `main` or the functions a `--roots-declared-in`
header declares.

The merging run parses nothing, so it needs neither the build directory
nor libclang. It takes the trees and the `--sources`, `--exclude`,
`--root` and `--roots-declared-in` the shards took, and exits 2, saying
why, unless each saved scan was made with them and with the same version
of the tool, every shard was given the same `--libclang` or none, the
scans are shards of one COUNT that split one list of units, and each
INDEX is there exactly once. A `--libclang` given to the merging run is
checked against the one the shards were given, and without one it takes
theirs. It then merges the scans in INDEX order and reports exactly what
one whole run would: the same findings in the same order, the same
`--verbose` summary, the same exit codes, and the same `--count`,
`--quiet`, `--fail-fast` and `--warn-only`.

`--merge` takes every path up to the next option, so name the trees
before it, as above, or after `--`. A saved scan holds absolute paths,
so every shard and the merging run must see the checkout at the same
path, as the jobs of one GitHub Actions workflow do. A scan saved at
another path is refused, since its trees differ.

## Reusing scans between runs

`--cache DIR` keeps what the parse of each unit found in DIR. A later
run with the same DIR reuses it in place of parsing the unit again, as
long as none of what the scan depends on has changed:

- the unit's compile command
- the content of every file the unit read: its source and each header
  it included, system headers too
- the libclang library, its Python bindings and the version of the tool
- the trees, `--root`, `--roots-declared-in` and `--exclude`

A run with a cache reports exactly what it would without one: the same
findings, summary and exit code. A unit whose entry is missing, stale or
unreadable is parsed again and its entry written anew, so a damaged file
in DIR never makes a run skip a unit.

A unit's entry lists the files it read, with a hash of each, and the
parts that hold what it found. Each part holds what was found in one
file, so the units that include one header share its part, and DIR
grows with the code rather than with the number of units. A run in
which no unit failed then removes from DIR every entry and part it did
not use, so DIR holds only what the last run needs. A file in DIR that
the tool did not write is left alone.

Each shard of a split run keeps a DIR of its own: a run removes what its
own units did not use, so shards that shared one would remove each
other's entries. `--merge` parses nothing and takes no cache.

A file the unit looked for and did not find is not recorded. A header
added later that the unit would now find before the one it read, or one
that a `__has_include` would now find, does not make the unit parse
again: empty DIR after such a change.

## Parsing with the build's clang

libclang finds clang's own headers, such as `stddef.h` and `stdarg.h`,
beside itself, and a unit that includes the standard library needs
them: install them with the library, as `libclang-common-23-dev` does on
Debian and Ubuntu. Homebrew's `llvm` carries them already.

Using the same LLVM release as the compiler in `compile_commands.json`
keeps the parse from tripping over flags or language features an older
libclang does not know. A unit that does not parse is an error, not a
skipped file, because whatever it alone uses would be reported as dead.

Bindings older than the library, such as ones taken from the Python path
when none lie beside it, do not list every kind of node and type the
library can hand back. A node of a kind they do not list is searched for
references inside a definition and passed over outside one, as an
unexposed node is, and a type of a kind they do not list is taken to
depend on no template parameter.

Each release is tested with the libclang of LLVM 22 and of LLVM 23, each
through its own bindings, apt.llvm.org's `python3-clang-22` and
`python3-clang-23`, under a Python that `actions/setup-python` installs.

## What a definition is

Every one of these is checked:

- free functions and function templates
- member functions, static ones included, and constructors, destructors
  and conversion functions
- classes, structs, unions, class templates and their partial
  specializations
- enumerations and their enumerators
- type aliases and alias templates, whether written with `using` or
  `typedef`
- variables and constants at namespace scope
- static and non-static data members

Local variables and parameters are left out, since the compiler's own
unused warnings already cover them. An anonymous class, union or
enumeration has no name to report, so it is never reported itself,
though its named members are.

A definition is one entity however many units include it. The tool keys
each entity by its USR, the unified symbol resolution string clang gives
every declaration, so an inline function in a header that 50 files
include is one definition, and two overloads of one name are two. An
entity with internal linkage, such as a `static` function or one in an
anonymous namespace, is also keyed by the file that declares it.

## What counts as a use

A definition is used when it is reachable. Every root is reachable, and
so is every entity that a reachable definition references. A reference is
anything the compiler resolves to the entity: a call, taking its address
to register a callback, naming a type, a base class or a template
argument, reading or writing a member, an enumerator in a `case` label,
an operator such as `a + b` or `x[i]`, the `begin`, `end` and iterator
operators a range `for` calls, and each data member a structured binding
such as `auto [kind, version] = entry;` binds, a base class's included.

A definition referenced only by itself, or only by definitions that are
themselves unreachable, is dead. A unit outside `--sources` is never
parsed, so a call from a test never counts.

A use of a template's instantiation is a use of the template: calling
`Box<int>::get` reaches `Box::get`. Using a member reaches the class that
holds it.

## Calls the compiler makes

Some calls appear in no source text. These rules cover them:

- When a class is reachable, so are its destructor, its constructors and
  every one of its virtual member functions. Code outside the parsed
  program, such as a library, may call a virtual through a base class,
  and a constructor is often called from inside a standard template such
  as `std::make_unique`.
- When a class is reachable, so is each data member whose type runs code
  of the project when it is built or torn down: a class whose default
  constructor or destructor is written out, not implicit or `= default`,
  whether it is defined inside the checked trees or outside them. A scope
  guard such as `LocalNameFrame names_;` does its work by being built, so
  it is used though nothing names it. A member whose type comes from a
  system header outside the trees, such as `std::string`, is used only
  when something references it. clang takes a header for a system one
  when it finds it through `-isystem` or among its own, so include a
  third-party library with `-isystem` to have its unused members
  reported too.
- When a reachable function is a coroutine, so are its promise type and
  the members of it the compiler calls: `get_return_object`,
  `initial_suspend`, `final_suspend`, `return_void`, `return_value`,
  `unhandled_exception`, `await_transform` and `yield_value`, and the
  `await_ready`, `await_suspend` and `await_resume` members of what they
  return. A promise type chosen by a specialization of
  `std::coroutine_traits` is found by name instead.
- A variable at namespace scope, or a static data member, whose
  initializer calls a function that is not `constexpr` or `consteval` is
  a root, because that initializer runs before `main`. A googletest
  `TEST` is one: it defines a static data member whose initializer
  registers the test. A variable whose initializer is constant is used
  only when something references it.

## Dependent names

Inside a template, a name that depends on a template parameter cannot be
resolved until the template is instantiated, and clang's tree of the
template's own text leaves it unresolved. The tool counts such a name as
a use of every entity with that name: `machine.start()` in a template
reaches every `start`, and a dependent `a < b` reaches every `operator<`.
A range `for` over a dependent range does the same for `begin`, `end` and
the iterator operators.

Only this fallback makes the result a lower bound rather than an exact
answer, and `--verbose` warns of each place it happens inside the checked
trees, once, as soon as the unit that holds it is walked:

```text
Warning: falling back to every entity named start: src/launch.h:3:46
```

## GitHub Actions

Install an LLVM with its bindings first, for example from apt.llvm.org,
whose repository its `llvm.sh` script adds:

```yaml
- name: Install LLVM 23 with its Python bindings
  run: |
    wget -qO- https://apt.llvm.org/llvm.sh | sudo bash -s -- 23
    sudo apt-get install --yes \
      libclang1-23 libclang-common-23-dev python3-clang-23
```

```yaml
- name: Assert every definition is reached from a root
  uses: 10U-Labs/assert-cpp-definition-is-used@latest
  with:
    build-dir: build
    libclang: /usr/lib/llvm-23/lib/libclang-23.so.1
    roots-declared-in: include/vpi_user.h include/svdpi.h
    trees: src
    verbose: true
```

Reusing the scans of the last run, with a cache saved under a new key
on each commit, since a key once saved is never updated, and restored
from the newest key that shares its prefix:

```yaml
- name: Restore the scans of the last run
  uses: actions/cache@v6
  with:
    key: definition-scans-${{ github.sha }}
    path: .definition-cache
    restore-keys: definition-scans-
```

```yaml
- name: Assert every definition is reached from a root
  uses: 10U-Labs/assert-cpp-definition-is-used@latest
  with:
    build-dir: build
    cache: .definition-cache
    libclang: /usr/lib/llvm-23/lib/libclang-23.so.1
    trees: src
```

Over shared test code, where the test programs are the program:

```yaml
- name: Assert every test helper is reached from a test
  uses: 10U-Labs/assert-cpp-definition-is-used@latest
  with:
    build-dir: build
    libclang: /usr/lib/llvm-23/lib/libclang-23.so.1
    sources: test lib/cpp
    trees: lib/cpp
```

Split over a matrix of parse jobs, each saving its scan, and one job
that merges them once each scan has been carried over to it, for
example as an artifact:

```yaml
- name: Parse one shard of the units
  uses: 10U-Labs/assert-cpp-definition-is-used@latest
  with:
    build-dir: build
    libclang: /usr/lib/llvm-23/lib/libclang-23.so.1
    save: scan-${{ matrix.shard }}.json
    shard: ${{ matrix.shard }}/20
    trees: src
```

```yaml
- name: Report on the merged shards
  uses: 10U-Labs/assert-cpp-definition-is-used@latest
  with:
    merge: scan-*.json
    trees: src
```

The `merge` input expands globs.

## License

Apache-2.0
