#include "shared.h"
void Counter::bump() { ++value; }
static int file_local() { return 2; }
namespace {
int hidden() { return file_local(); }
}
int counter_entry() { return hidden() + shared_helper(); }
