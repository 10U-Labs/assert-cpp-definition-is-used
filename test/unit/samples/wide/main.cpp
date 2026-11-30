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
