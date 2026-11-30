#include <algorithm>
#include <chrono>
#include <filesystem>
#include <format>
#include <iostream>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <thread>
#include <variant>
#include <vector>

int unused() { return 0; }

int main() {
  std::vector<std::string> names{"b", "a"};
  std::ranges::sort(names);
  std::map<std::string, int> counts;
  for (const auto &name : names) {
    ++counts[name];
  }
  auto shared = std::make_shared<std::optional<int>>(7);
  std::variant<int, std::string> either = std::filesystem::path("x").string();
  auto start = std::chrono::steady_clock::now();
  std::this_thread::yield();
  std::cout << std::format("{} {}", counts.size(), shared->value_or(0)) << '\n';
  bool later = std::chrono::steady_clock::now() >= start;
  return std::holds_alternative<std::string>(either) && later ? 0 : 1;
}
