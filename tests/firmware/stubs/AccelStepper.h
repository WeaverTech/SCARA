// Atrapa AccelStepper: jeden krok na run(), bez rampy, a z -DSTUB_TIMED profil
// trapezowy w czasie (przyblizenie, nie algorytm biblioteki). Kazdy krok przesuwa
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
  void setMaxSpeed(float v) { maxSpeed_ = v; }
  void setAcceleration(float a) { accel_ = a; }
  void setEnablePin(uint8_t) {}
  void setPinsInverted(bool dir, bool, bool) { dirInverted_ = dir; }
  void enableOutputs() { physicalEnable(pin_, true); }
  void disableOutputs() { physicalEnable(pin_, false); }
  float maxSpeed() { return maxSpeed_; }
  bool run() {
    if (pos_ == target_) {
      speed_ = phase_ = 0;
      return false;
    }
#ifdef STUB_TIMED
    // Profil trapezowy; jedno wywolanie = 0.25 ms.
    const double dt = 0.00025, left = std::labs(target_ - pos_);
    const double brake = std::sqrt(2.0 * accel_ * left);
    speed_ = std::fmin(std::fmin(speed_ + accel_ * dt, maxSpeed_), brake);
    phase_ += speed_ * dt;
    if (phase_ < 1.0) return true;
    phase_ -= 1.0;
#endif
    const int d = target_ > pos_ ? 1 : -1;
    pos_ += d;
    physicalStep(pin_, dirInverted_ ? -d : d);
    return pos_ != target_;
  }

 private:
  uint8_t pin_;
  long pos_ = 0, target_ = 0;
  double maxSpeed_ = 1, accel_ = 1, speed_ = 0, phase_ = 0;
  bool dirInverted_ = false;
};
