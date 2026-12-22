#pragma once
#include <cstdio>
struct Servo {
  void attach(int) {}
  void writeMicroseconds(int us) { printf("#SERVO %d\n", us); }
};
