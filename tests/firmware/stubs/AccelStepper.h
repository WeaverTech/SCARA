// Atrapa AccelStepper: jeden krok na run(), bez rampy. Kazdy krok przesuwa
// "fizyczna" os w modelu maszyny (host_main.cpp).
#pragma once
#include "Arduino.h"

void physicalStep(uint8_t stepPin, int direction);
void physicalEnable(uint8_t stepPin, bool on);

class AccelStepper {
 public:
  enum { DRIVER = 1 };
  AccelStepper(uint8_t, uint8_t stepPin, uint8_t) : pin_(stepPin) {}
  long currentPosition() { return pos_; }
  long distanceToGo() { return target_ - pos_; }
  void setCurrentPosition(long p) { pos_ = target_ = p; }
  void moveTo(long t) { target_ = t; }
  void move(long d) { target_ = pos_ + d; }
  void stop() { target_ = pos_; }
  void setMaxSpeed(float) {}
  void setAcceleration(float) {}
  void setEnablePin(uint8_t) {}
  void setPinsInverted(bool dir, bool, bool) { dirInverted_ = dir; }
  void enableOutputs() { physicalEnable(pin_, true); }
  void disableOutputs() { physicalEnable(pin_, false); }
  bool run() {
    if (pos_ == target_) return false;
    const int d = target_ > pos_ ? 1 : -1;
    pos_ += d;
    physicalStep(pin_, dirInverted_ ? -d : d);
    return pos_ != target_;
  }

 private:
  uint8_t pin_;
  long pos_ = 0, target_ = 0;
  bool dirInverted_ = false;
};
