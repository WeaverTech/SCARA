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
  // Bufor nadawczy Mega: 63 znaki, 115200 baud = 11.52 znaku/ms. Pelny bufor
  // zatrzymuje program, a z nim kroki - stallMs liczy ten czas.
  double tx = 0, stallMs = 0;
  std::string line;
  int availableForWrite() { return (int)(63 - tx); }
  void drain(double ms) { tx = std::fmax(0.0, tx - ms * 11.52); }
  void print(const char* s) {
    // Cala linia naraz: zdarzenia modelu ("#...") nie wchodza w jej srodek.
    line += s;
    if (line.back() == '\n') {
      fputs(line.c_str(), stdout);
      line.clear();
    }
    const double over = tx + strlen(s) - 63;
    if (over > 0) stallMs += over / 11.52;
    tx = std::fmin(63.0, tx + strlen(s));
  }
  void print(const __FlashStringHelper* s) { print(reinterpret_cast<const char*>(s)); }
  void print(int v) { print(std::to_string(v).c_str()); }
  void print(double v, int digits) {
    char b[32];
    snprintf(b, sizeof b, "%.*f", digits, v);
    print(b);
  }
  template <class T> void println(T v) { print(v); print("\n"); }
  void println() { print("\n"); }
  void println(double v, int digits) { print(v, digits); print("\n"); }
};
extern SerialStub Serial;

#define _BV(b) (1u << (b))
using std::isfinite;
inline void delay(unsigned long) {}
unsigned long millis();
int digitalRead(uint8_t pin);
inline void pinMode(uint8_t, int) {}
void attachInterrupt(uint8_t pin, void (*isr)(), int mode);
