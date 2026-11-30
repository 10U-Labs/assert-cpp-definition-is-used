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
