// Minimalna atrapa Arduino do uruchamiania src/main/main.ino na PC (testy).
#pragma once
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <string>

#define LOW 0
#define HIGH 1
#define INPUT_PULLUP 2
#define FALLING 2
#define RISING 3
#define F(s) (reinterpret_cast<const __FlashStringHelper*>(s))
#define radians(d) ((d) * 0.017453292519943295f)
#define degrees(r) ((r) * 57.29577951308232f)
#define constrain(v, lo, hi) ((v) < (lo) ? (lo) : ((v) > (hi) ? (hi) : (v)))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define digitalPinToInterrupt(p) (p)

class __FlashStringHelper;

struct SerialStub {
  std::deque<char> rx;
  void begin(long) {}
  int available();
  int read() { char c = rx.front(); rx.pop_front(); return c; }
  void print(const char* s) { fputs(s, stdout); }
  void print(const __FlashStringHelper* s) { print(reinterpret_cast<const char*>(s)); }
  void print(int v) { printf("%d", v); }
  void print(double v, int digits) { printf("%.*f", digits, v); }
  template <class T> void println(T v) { print(v); puts(""); }
  void println() { puts(""); }
  void println(double v, int digits) { print(v, digits); puts(""); }
};
extern SerialStub Serial;

using std::isfinite;
inline void delay(unsigned long) {}
unsigned long millis();
int digitalRead(uint8_t pin);
inline void pinMode(uint8_t, int) {}
void attachInterrupt(uint8_t pin, void (*isr)(), int mode);
