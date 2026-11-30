using Plugin = void (*)();
Plugin registry[4];
int registered = 0;
void add_plugin(Plugin plugin) { registry[registered++] = plugin; }
struct Registrar { explicit Registrar(Plugin plugin) { add_plugin(plugin); } };
void greet() {}
static Registrar greeter(&greet);
int main() { return registered; }
