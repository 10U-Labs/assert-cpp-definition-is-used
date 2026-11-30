struct Circle { int size() const { return 1; } };
struct Square { int size() const { return 2; } };
int main() { Circle circle; return circle.size(); }
