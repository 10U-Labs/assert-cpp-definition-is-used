from __future__ import annotations

CORO_HEADER = """\
namespace std {
template <class R, class... Args> struct coroutine_traits {
  using promise_type = typename R::promise_type;
};
template <class P = void> struct coroutine_handle;
template <> struct coroutine_handle<void> {
  static coroutine_handle from_address(void *) noexcept;
  void *address() const noexcept;
  coroutine_handle() = default;
};
template <class P> struct coroutine_handle : coroutine_handle<> {
  static coroutine_handle from_address(void *) noexcept;
  static coroutine_handle from_promise(P &);
};
struct suspend_never {
  bool await_ready() const noexcept { return true; }
  void await_suspend(coroutine_handle<>) const noexcept {}
  void await_resume() const noexcept {}
};
}
"""

MUTUAL = {
    "src/main.cpp": """\
void pong(int n);
void ping(int n) { if (n > 0) pong(n - 1); }
void pong(int n) { if (n > 0) ping(n - 1); }
int main() { return 0; }
""",
}

OVERLOADS = {
    "src/main.cpp": """\
int area(int side) { return side * side; }
int area(int width, int height) { return width * height; }
int main() { return area(2); }
""",
}

SAME_MEMBER = {
    "src/main.cpp": """\
struct Circle { int size() const { return 1; } };
struct Square { int size() const { return 2; } };
int main() { Circle circle; return circle.size(); }
""",
}

TESTED_ONLY = {
    "src/lib.cpp": """\
int tested_only() { return 1; }
int main() { return 0; }
""",
    "test/lib_test.cpp": """\
int tested_only();
static int checked = tested_only();
""",
}

CALLBACK = {
    "src/main.cpp": """\
using Handler = void (*)();
void subscribe(Handler handler) { handler(); }
void on_event() {}
void on_idle() {}
int main() { subscribe(&on_event); return 0; }
""",
}

VIRTUAL = {
    "src/main.cpp": """\
struct Shape { virtual ~Shape() = default; virtual int sides() const = 0; };
struct Triangle : Shape { int sides() const override { return 3; } };
int count(const Shape &shape) { return shape.sides(); }
int main() { Triangle triangle; return count(triangle); }
""",
}

DESTRUCTOR = {
    "src/main.cpp": """\
int released = 0;
void release() { ++released; }
struct Guard { ~Guard() { release(); } };
int main() { Guard guard; return released; }
""",
}

CONSTANT_TABLE = {
    "src/main.cpp": """\
constexpr int kPrimes[] = {2, 3, 5, 7};
constexpr int kSquares[] = {1, 4, 9};
int main() { return kSquares[1]; }
""",
}

REGISTRAR = {
    "src/main.cpp": """\
using Plugin = void (*)();
Plugin registry[4];
int registered = 0;
void add_plugin(Plugin plugin) { registry[registered++] = plugin; }
struct Registrar { explicit Registrar(Plugin plugin) { add_plugin(plugin); } };
void greet() {}
static Registrar greeter(&greet);
int main() { return registered; }
""",
}

COROUTINE = {
    "include/coro.h": CORO_HEADER,
    "src/main.cpp": """\
#include "coro.h"
template <class T> struct Task {
  struct promise_type {
    Task get_return_object() { return {}; }
    std::suspend_never initial_suspend() { return {}; }
    std::suspend_never final_suspend() noexcept { return {}; }
    void return_value(T) {}
    void unhandled_exception() {}
  };
};
template <class T> Task<T> produce(T value) { co_return value; }
int main() { produce(1); return 0; }
""",
}

DEPENDENT = {
    "src/main.cpp": """\
struct Engine { void start() {} };
struct Lamp { void stop() {} };
template <class T> void launch(T &machine) { machine.start(); }
int main() { Engine engine; launch(engine); Lamp lamp; return 0; }
""",
}

DATA_MEMBER = {
    "src/main.cpp": """\
struct Pair { int first; int second; };
int main() { Pair pair{1, 2}; return pair.first; }
""",
}

KINDS = {
    "src/main.cpp": """\
namespace geo {
enum class Color { Red, Green };
enum Mode { Fast };
using Meters = double;
typedef int Count;
union Value { int whole; };
struct Config { static int instances; };
int Config::instances = 0;
template <class T> struct Box { T item; };
template <class T> struct Box<T *> { T *pointer; };
template <class T> using Boxed = Box<T>;
template <class T> T twice(T value) { return value + value; }
int tally = 0;
}
int main() {
  geo::Color color = geo::Color::Red;
  switch (color) {
  case geo::Color::Red:
    return 1;
  default:
    return 0;
  }
}
""",
}

API_HEADER = """\
extern "C" {
int api_open(int flags);
void api_close(int handle);
}
"""

ROOTS = {
    "include/api.h": API_HEADER,
    "include/empty.h": "struct Nothing;\n",
    "src/api.cpp": """\
#include "api.h"
static int clamp(int value) { return value < 0 ? 0 : value; }
int api_open(int flags) { return clamp(flags); }
void api_close(int) {}
namespace app {
int run() { return 0; }
int idle() { return 1; }
}
int run() { return 2; }
""",
}

BROKEN = {
    "src/main.cpp": "int main() { return missing; }\n",
}

CLEAN = {
    "src/main.cpp": """\
int helper() { return 0; }
int main() { return helper(); }
""",
}

OUTSIDE_HEADER = """\
template <class T> int outside_call(T &t) { return t.measure(); }
"""

SHARED_HEADER = """\
#pragma once
struct Counter {
  int value = 0;
  int : 4;
  union {
    int whole;
    float part;
  };
  void bump();
  int read() const { return value; }
  virtual ~Counter() {}
};
inline int shared_helper() { return 1; }
"""

COUNTER_SOURCE = """\
#include "shared.h"
void Counter::bump() { ++value; }
static int file_local() { return 2; }
namespace {
int hidden() { return file_local(); }
}
int counter_entry() { return hidden() + shared_helper(); }
"""

WIDE_SOURCE = """\
#include "coro.h"
#include "outside.h"
#include "shared.h"

int counter_entry();
namespace tools {
int main();
}

struct Iter {
  int *at;
  int &operator*() const { return *at; }
  Iter &operator++() { ++at; return *this; }
  bool operator!=(const Iter &other) const { return at != other.at; }
};
struct Bag {
  int items[2] = {1, 2};
  Iter begin() { return Iter{items}; }
  Iter end() { return Iter{items + 2}; }
};
template <class T> struct Shelf {
  T items[2];
  T *begin() { return items; }
  T *end() { return items + 2; }
};
struct Loose { int items[1] = {3}; };
int *begin(Loose &loose) { return loose.items; }
int *end(Loose &loose) { return loose.items + 1; }

struct Gauge { int measure() { return 4; } };

template <class T> struct Base { static int value; void inherited() {} };
template <class T> struct Derived : Base<T> {
  int poke(T &t) {
    this->inherited();
    t.template convert<int>();
    t += 1;
    return Base<T>::value + T::stat + t[0] + -t + (t < t) + t(1) + t.size();
  }
};

int helper_dep(int) { return 0; }
int helper_dep(double) { return 1; }
template <class T> int call_helper(T t) { return helper_dep(t); }

template <class T> struct Holder { T held; T get() { return held; } };
template <class T> struct Holder<T *> { T *pointer; };
template <> struct Holder<char> { char letter; };
template <class T> using Boxed = Holder<T>;

struct Maker {
  template <class U> explicit Maker(U) {}
  template <class U> U make() { return U(); }
};

struct Flag {
  bool on = true;
  explicit operator bool() const { return on; }
};

struct Point {
  constexpr Point(int x) : x(x) {}
  int x;
};
constexpr Point origin(0);
constexpr Point corner(1);
int computed = counter_entry();
static_assert(sizeof(Point) >= sizeof(int), "Point holds an int");

struct Obj { int get() const { return 1; } };
constexpr Obj obj{};
int (Obj::*pick)() const = &Obj::get;
int via = (obj.*pick)();

struct Pal { friend int operator+(Pal, Pal) { return 0; } };

enum { kAnonOne, kAnonTwo };

struct Plain {};
struct PlainPromise {
  Plain get_return_object() { return {}; }
  std::suspend_never initial_suspend() { return {}; }
  std::suspend_never final_suspend() noexcept { return {}; }
  void return_void() {}
  void unhandled_exception() {}
};
namespace std {
template <> struct coroutine_traits<Plain> { using promise_type = PlainPromise; };
}
Plain traits_coroutine() { co_return; }

struct AliasPromise;
struct Job { using promise_type = AliasPromise; };
struct AliasPromise {
  void unhandled_exception() {}
  void return_void() {}
  std::suspend_never final_suspend() noexcept { return std::suspend_never{}; }
  std::suspend_never initial_suspend() { return std::suspend_never{}; }
  Job get_return_object() { return Job{}; }
};
Job alias_coroutine() { co_return; }

int loop_all() {
  int sum = 0;
  Bag bag;
  for (int v : bag) sum += v;
  Shelf<int> shelf{{1, 2}};
  for (int v : shelf) sum += v;
  int raw[2] = {1, 2};
  for (int v : raw) sum += v;
  Loose loose;
  for (int v : loose) sum += v;
  return sum;
}
template <class T> int loop_dependent(T &range) {
  int n = 0;
  for (auto v : range) n += v;
  return n;
}

int main() {
  Gauge gauge;
  Holder<int> held{5};
  Holder<int *> pointed{nullptr};
  Holder<char> letter{'a'};
  Maker maker(1);
  Counter counter;
  counter.bump();
  traits_coroutine();
  alias_coroutine();
  if (Flag{})
    return outside_call(gauge) + held.held + held.get() + (pointed.pointer == nullptr) +
           letter.letter + maker.make<int>() + counter.read() + loop_all() + origin.x +
           (Pal{} + Pal{}) + kAnonOne;
  return 0;
}
"""

WIDE = {
    "include/coro.h": CORO_HEADER,
    "include/outside.h": OUTSIDE_HEADER,
    "src/shared.h": SHARED_HEADER,
    "src/counter.cpp": COUNTER_SOURCE,
    "src/main.cpp": WIDE_SOURCE,
}

COMMANDS = {
    "src/a.cpp": "int unused_a() { return 0; }\nint main() { return 0; }\n",
    "src/b.cpp": "int unused_b() { return 1; }\n",
    "build/compile_commands.json": """\
[
  {"directory": ".", "file": "src/a.cpp",
   "command": "c++ -std=c++20 -MD -MF a.d -c src/a.cpp -o a.o"},
  {"directory": ".", "file": "src/b.cpp",
   "command": "c++ -std=c++20 -Iinclude -MMD -c src/b.cpp -o b.o"},
  {"directory": ".", "file": "src/a.cpp", "arguments": ["c++", "-c", "src/a.cpp"]}
]
""",
}

MISSING_UNIT = {
    "src/main.cpp": "int main() { return 0; }\n",
    "build/compile_commands.json": """\
[
  {"directory": ".", "file": "src/gone.cpp", "arguments": ["c++", "-c", "src/gone.cpp"]}
]
""",
}

MALFORMED = {
    "src/main.cpp": "int main() { return 0; }\n",
    "build/compile_commands.json": '[{"directory": "."}]\n',
}

UNREADABLE = {
    "src/main.cpp": "int main() { return 0; }\n",
    "build/compile_commands.json": "[{\n",
}

RUN = ["--build-dir", "build", "src"]
WIDE_RUN = ["--build-dir", "build", "--jobs", "1", "src"]
POOL_RUN = ["--build-dir", "build", "--jobs", "2", "src"]
TESTED_RUN = ["--build-dir", "build", "--sources", "src", "--sources", "test", "src"]
DECLARED_RUN = ["--build-dir", "build", "--roots-declared-in", "include/api.h", "src"]
NAMED_RUN = ["--build-dir", "build", "--root", "::app::run", "src"]
