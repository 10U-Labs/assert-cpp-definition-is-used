#include <cstdint>
#include <vector>
#include <format>

bool contains(const std::vector<std::int64_t> &members, std::int64_t value) {
  for (std::int64_t member : members) {
    if (member == value) return true;
  }
  return false;
}

int main() { return contains({1, 2}, 2) ? 0 : 1; }
