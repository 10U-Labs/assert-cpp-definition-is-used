struct Entry { int kind; int min_version; };
struct Bounds { int low; int high; };
struct Span : Bounds { int scale() const { return 2; } };
template <int N> struct Chain : Chain<N - 1> {};
template <> struct Chain<0> { int link; };
int lookup(const Entry &entry) {
  auto [kind, min_version] = entry;
  return min_version > 0 ? kind : 0;
}
int measure(const Span &span) {
  [[maybe_unused]] const auto &[low, high] = span;
  return span.scale() * high;
}
int follow() {
  auto [link] = Chain<2>{};
  return link + Chain<0>{}.link;
}
int main() {
  int both[2] = {1, 2};
  auto [first, second] = both;
  return lookup(Entry{first, second}) + measure(Span{{1, 2}}) + follow();
}
