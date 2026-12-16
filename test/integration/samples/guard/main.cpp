#include "clock.h"
#include "text.h"

int depth = 0;
struct Frame {
  Frame() { ++depth; }
  ~Frame() { --depth; }
};
struct Closer {
  ~Closer() { --depth; }
};
struct Plain {
  Plain() = default;
  explicit Plain(int start) : start(start) {}
  ~Plain() = default;
  int start = 0;
};
struct Holder {
  explicit Holder(int start) : plain(start) {}
  Frame names;
  Frame genvar_names;
  Closer closer;
  Plain plain;
  Plain spare;
  Clock clock;
  Text label;
};
int main() {
  Holder holder(1);
  return depth + holder.plain.start;
}
