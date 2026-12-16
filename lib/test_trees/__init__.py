from __future__ import annotations

DATABASE = "build/compile_commands.json"
CORO_HEADER = "coroutine/coro.h"
BAD_DATABASE_SOURCE = "databases/main.cpp"

MUTUAL = {"src/main.cpp": "mutual/main.cpp"}
OVERLOADS = {"src/main.cpp": "overloads/main.cpp"}
SAME_MEMBER = {"src/main.cpp": "same_member/main.cpp"}
TESTED_ONLY = {
    "src/lib.cpp": "tested_only/lib.cpp",
    "test/lib_test.cpp": "tested_only/lib_test.cpp",
}
CALLBACK = {"src/main.cpp": "callback/main.cpp"}
VIRTUAL = {"src/main.cpp": "virtual/main.cpp"}
DESTRUCTOR = {"src/main.cpp": "destructor/main.cpp"}
CONSTANT_TABLE = {"src/main.cpp": "constant_table/main.cpp"}
REGISTRAR = {"src/main.cpp": "registrar/main.cpp"}
COROUTINE = {"include/coro.h": CORO_HEADER, "src/main.cpp": "coroutine/main.cpp"}
DEPENDENT = {"src/main.cpp": "dependent/main.cpp"}
DATA_MEMBER = {"src/main.cpp": "data_member/main.cpp"}
BINDING = {"src/main.cpp": "binding/main.cpp"}
GUARD = {
    "include/clock.h": "guard/clock.h",
    "include/text.h": "guard/text.h",
    "src/main.cpp": "guard/main.cpp",
}
MACRO = {"src/main.cpp": "macro/main.cpp"}
KINDS = {"src/main.cpp": "kinds/main.cpp"}
FLAG_ENUM = {"src/main.cpp": "flag_enum/main.cpp"}
SUGAR = {"src/main.cpp": "sugar/main.cpp"}
ROOTS = {
    "include/api.h": "roots/api.h",
    "include/empty.h": "roots/empty.h",
    "src/api.cpp": "roots/api.cpp",
}
BROKEN = {"src/main.cpp": "broken/main.cpp"}
CLEAN = {"src/main.cpp": "clean/main.cpp"}
STANDARD = {"src/main.cpp": "standard/main.cpp"}
REDECLARED = {"src/main.cpp": "redeclared/main.cpp"}
VECTOR_LOOP = {"src/main.cpp": "vector_loop/main.cpp"}
WIDE = {
    "include/coro.h": CORO_HEADER,
    "include/outside.h": "wide/outside.h",
    "src/shared.h": "wide/shared.h",
    "src/counter.cpp": "wide/counter.cpp",
    "src/main.cpp": "wide/main.cpp",
}
COMMANDS = {
    "src/a.cpp": "commands/a.cpp",
    "src/b.cpp": "commands/b.cpp",
    DATABASE: "commands/compile_commands.json",
}
MISSING_UNIT = {"src/main.cpp": BAD_DATABASE_SOURCE, DATABASE: "databases/missing_unit.json"}
MALFORMED = {"src/main.cpp": BAD_DATABASE_SOURCE, DATABASE: "databases/malformed.json"}
UNREADABLE = {"src/main.cpp": BAD_DATABASE_SOURCE, DATABASE: "databases/unreadable.json"}
NOT_A_LIST = {DATABASE: "databases/not_a_list.json"}

RUN = ["--build-dir", "build", "src"]
SHARD_FILE = "shard-1.json"
SHARD_RUN = ["--shard", "1/2", "--save", SHARD_FILE, *RUN]
TWO_SHARDS = {SHARD_FILE: "1/2", "shard-2.json": "2/2"}
WIDE_RUN = ["--build-dir", "build", "--jobs", "1", "src"]
POOL_RUN = ["--build-dir", "build", "--jobs", "2", "src"]
TESTED_RUN = ["--build-dir", "build", "--sources", "src", "--sources", "test", "src"]
DECLARED_RUN = ["--build-dir", "build", "--roots-declared-in", "include/api.h", "src"]
NAMED_RUN = ["--build-dir", "build", "--root", "::app::run", "src"]
CACHE = "cache"
CACHING = ["--cache", CACHE]
STRAY = f"{'0' * 64}.json"
