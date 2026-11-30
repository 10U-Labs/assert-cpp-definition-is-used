#include "api.h"
static int clamp(int value) { return value < 0 ? 0 : value; }
int api_open(int flags) { return clamp(flags); }
void api_close(int) {}
namespace app {
int run() { return 0; }
int idle() { return 1; }
}
int run() { return 2; }
