struct Engine { void start() {} };
struct Lamp { void stop() {} };
template <class T> void launch(T &machine) { machine.start(); }
int main() { Engine engine; launch(engine); Lamp lamp; return 0; }
