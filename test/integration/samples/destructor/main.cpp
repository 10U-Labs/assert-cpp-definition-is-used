int released = 0;
void release() { ++released; }
struct Guard { ~Guard() { release(); } };
int main() { Guard guard; return released; }
