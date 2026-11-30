#pragma once
struct Counter {
  int value = 0;
  int : 4;
  union {
    int whole;
    float part;
  };
  void bump();
  int read() const { return value; }
  virtual ~Counter() {}
};
inline int shared_helper() { return 1; }
