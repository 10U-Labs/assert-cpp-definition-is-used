struct Shape { virtual ~Shape() = default; virtual int sides() const = 0; };
struct Triangle : Shape { int sides() const override { return 3; } };
int count(const Shape &shape) { return shape.sides(); }
int main() { Triangle triangle; return count(triangle); }
