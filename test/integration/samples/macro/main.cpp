int failures = 0;
int twice(int x) { return 2 * x; }
int add_case();

#define CHECK_CASE(Name)             \
  struct Name {                      \
    static void body();              \
    static int added;                \
  };                                 \
  int Name::added = add_case();      \
  void Name::body()

CHECK_CASE(DoublesItsArgument) {
  if (twice(2) != 4) ++failures;
}

int add_case() {
  DoublesItsArgument::body();
  return 0;
}

int main() { return failures; }
