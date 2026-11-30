template <class T> struct Crate {
  int items[2];
  int label;
  int *begin() { return items; }
  int *end() { return items + 2; }
};
template <class T> struct Crate;

int main() {
  Crate<char> crate{{1, 2}, 3};
  int sum = crate.label;
  for (int item : crate) sum += item;
  return sum;
}
