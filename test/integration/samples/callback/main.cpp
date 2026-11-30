using Handler = void (*)();
void subscribe(Handler handler) { handler(); }
void on_event() {}
void on_idle() {}
int main() { subscribe(&on_event); return 0; }
