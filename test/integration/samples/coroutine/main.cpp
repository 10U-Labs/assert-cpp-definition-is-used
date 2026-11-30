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
