#ifndef SCARA_MOTION_H
#define SCARA_MOTION_H
// ============================================================================
//  Generator krokow w przerwaniu Timer1.
//
//  Os z najwieksza liczba krokow prowadzi: przerwanie wypada na kazdy jej krok,
//  a pozostale osie dostaja kroki algorytmem Bresenhama. Wszystkie osie koncza
//  wiec dokladnie razem, a petla glowna (liczby zmiennoprzecinkowe, port
//  szeregowy) nie opoznia krokow.
//
//  Rampa: D. Austin, "Generate stepper-motor speed profiles in real time" - odstep
//  miedzy krokami c(n) = c(n-1) - 2c(n-1) / (4n + 1), tylko arytmetyka calkowita.
//
//  Servo na Mega bierze Timer5; tutaj uzyty jest kanal B Timer1, ktorego wektora
//  biblioteka Servo nie definiuje.
// ============================================================================
#include <Arduino.h>

#ifdef ARDUINO_ARCH_AVR
#include <util/atomic.h>
#define MOTION_ATOMIC ATOMIC_BLOCK(ATOMIC_RESTORESTATE)
#else  // testy na PC (tests/firmware): "przerwanie" wola petla testu
#define MOTION_ATOMIC
void physicalStep(uint8_t stepPin, int direction);
void physicalEnable(uint8_t stepPin, bool on);
#endif

class Axis {
 public:
  Axis(uint8_t stepPin, uint8_t dirPin, uint8_t enablePin)
      : stepPin_(stepPin), dirPin_(dirPin), enablePin_(enablePin) {}

  void begin(bool dirInverted) {
    dirInverted_ = dirInverted;
#ifdef ARDUINO_ARCH_AVR
    pinMode(stepPin_, OUTPUT);
    pinMode(dirPin_, OUTPUT);
    pinMode(enablePin_, OUTPUT);
    port_ = portOutputRegister(digitalPinToPort(stepPin_));
    mask_ = digitalPinToBitMask(stepPin_);
#endif
    enable(false);
  }

  // TB6600: ENA aktywny w stanie niskim.
  void enable(bool on) {
#ifdef ARDUINO_ARCH_AVR
    digitalWrite(enablePin_, on ? LOW : HIGH);
#else
    physicalEnable(stepPin_, on);
#endif
  }

  long position() const {
    long p;
    MOTION_ATOMIC { p = position_; }
    return p;
  }

  // Droga biezacego (ostatniego) ruchu [kroki].
  uint32_t moveSteps() const { return steps_; }

  // Wolac tylko w bezruchu.
  void setPosition(long steps) {
    MOTION_ATOMIC { position_ = steps; }
  }

 private:
  friend class Motion;
  uint8_t stepPin_, dirPin_, enablePin_;
  bool dirInverted_ = false;
  volatile long position_ = 0;
  // Biezacy ruch:
  int8_t direction_ = 1;
  uint32_t steps_ = 0, error_ = 0;
#ifdef ARDUINO_ARCH_AVR
  volatile uint8_t* port_ = nullptr;
  uint8_t mask_ = 0;
#endif
};

class Motion {
 public:
  static const uint8_t AXES = 4;
  static constexpr float TICKS_PER_S = 2000000.0f;  // 16 MHz / 8

  Motion(Axis& a, Axis& b, Axis& c, Axis& d) : axes_{&a, &b, &c, &d} {}

  void begin() {
#ifdef ARDUINO_ARCH_AVR
    TCCR1A = 0;
    TCCR1B = _BV(CS11);  // licznik swobodny, preskaler 8
    TIMSK1 = 0;
#endif
  }

  bool moving() const { return running_; }

  // Rusza wszystkie osie do celow [kroki]. speeds [kroki/s przy 100%] i accels
  // [kroki/s^2] to limity kazdej osi; tempo wyznacza najbardziej ograniczona.
  // Wolac tylko w bezruchu.
  void start(const long targets[AXES], const float speeds[AXES],
             const float accels[AXES], uint8_t percent) {
    uint32_t lead = 0;
    float speed = 1e9f, accel = 1e9f;  // [czesc drogi / s], [czesc drogi / s^2]
    for (uint8_t i = 0; i < AXES; ++i) {
      Axis& axis = *axes_[i];
      const long delta = targets[i] - axis.position();
      axis.steps_ = labs(delta);
      axis.direction_ = delta < 0 ? -1 : 1;
      if (delta == 0) continue;
#ifdef ARDUINO_ARCH_AVR
      digitalWrite(axis.dirPin_, (delta > 0) != axis.dirInverted_ ? HIGH : LOW);
#endif
      lead = max(lead, axis.steps_);
      speed = min(speed, speeds[i] / axis.steps_);
      accel = min(accel, accels[i] / axis.steps_);
    }
    if (lead == 0) return;
    for (uint8_t i = 0; i < AXES; ++i) axes_[i]->error_ = lead / 2;
    lead_ = left_ = lead;
    fullSpeedTicks_ = TICKS_PER_S / (speed * lead);
    ramp_ = 0;
    rest_ = 0;
    // 0.676: poprawka pierwszego kroku z artykulu Austina.
    interval_ = toFixed(0.676f * sqrtf(2.0f / (accel * lead)) * TICKS_PER_S);
    setSpeedPercent(percent);
    running_ = true;
    schedule(interval_ >> FRACTION, true);
    planNext();
  }

  // Zmiana tempa takze w trakcie ruchu; zwalnia i przyspiesza z rampa.
  void setSpeedPercent(uint8_t percent) {
    const uint32_t ticks = toFixed(fullSpeedTicks_ * 100.0f / percent);
    MOTION_ATOMIC { minInterval_ = ticks; }
  }

  // Hamowanie z rampa.
  void stop() {
    MOTION_ATOMIC {
      if (running_ && left_ > ramp_) left_ = ramp_ > 0 ? ramp_ : 1;
    }
  }

  // Natychmiast, bez rampy.
  void halt() {
    MOTION_ATOMIC {
      running_ = false;
#ifdef ARDUINO_ARCH_AVR
      TIMSK1 &= ~_BV(OCIE1B);
#endif
    }
  }

  // Jeden krok osi prowadzacej. Wola przerwanie (na PC: petla testu).
  void step() {
    if (!running_) return;
    uint8_t pulsed = 0;
    for (uint8_t i = 0; i < AXES; ++i) {
      Axis& axis = *axes_[i];
      axis.error_ += axis.steps_;
      if (axis.error_ < lead_) continue;
      axis.error_ -= lead_;
      axis.position_ += axis.direction_;
      pulsed |= _BV(i);
#ifdef ARDUINO_ARCH_AVR
      *axis.port_ |= axis.mask_;
#endif
    }
    if (--left_ == 0) {
      running_ = false;
    } else {
      schedule(interval_ >> FRACTION, false);
    }
    // Impuls trwa kilkanascie us (TB6600 potrzebuje co najmniej 2.5 us).
    for (uint8_t i = 0; i < AXES; ++i) {
      if (!(pulsed & _BV(i))) continue;
      Axis& axis = *axes_[i];
#ifdef ARDUINO_ARCH_AVR
      *axis.port_ &= ~axis.mask_;
#else
      physicalStep(axis.stepPin_, axis.direction_ * (axis.dirInverted_ ? -1 : 1));
#endif
    }
  }

  // Odstep po nastepnym kroku (dzielenie 32-bitowe, dziesiatki us).
  void planNext() {
    if (!running_) return;
    uint32_t left, minimum;
    MOTION_ATOMIC {
      left = left_ - 1;
      minimum = minInterval_;
    }
    const bool braking = left <= ramp_;  // konczy sie droga
    if (braking || interval_ < minimum) {
      if (ramp_ == 0) return;
      interval_ += quotient(4 * ramp_ - 1);
      --ramp_;
      if (!braking && interval_ > minimum) interval_ = minimum;
    } else if (interval_ > minimum) {
      ++ramp_;
      interval_ -= quotient(4 * ramp_ + 1);
      if (interval_ < minimum) interval_ = minimum;
    }
  }

  uint32_t intervalTicks() const { return pendingTicks_; }  // testy na PC

#ifdef ARDUINO_ARCH_AVR
  // Maskowane jest tylko to przerwanie. Pozostale (serwo, port szeregowy,
  // krancowki) nie dotykaja stanu ruchu, wiec dzialaja caly czas; inaczej
  // impuls serwa wydluzalby sie i szczeki by drgaly.
  void onTimer() {
    TIMSK1 &= ~_BV(OCIE1B);
    sei();
    if (pendingTicks_ > 0) {  // odstep dluzszy niz zakres licznika 16-bitowego
      MOTION_ATOMIC { armChunk(); }
    } else {
      step();
      planNext();
    }
    cli();
    if (running_) TIMSK1 |= _BV(OCIE1B);
  }
#endif

 private:
  static const uint8_t FRACTION = 8;

  static uint32_t toFixed(float ticks) {
    return (uint32_t)(min(ticks, 8000000.0f) * (1 << FRACTION));  // najwyzej 4 s
  }

  // 2 * interval / divisor z przeniesieniem reszty: bez niej rampa przestawalaby
  // przyspieszac przy duzej predkosci.
  uint32_t quotient(uint32_t divisor) {
    const uint32_t value = 2 * interval_ + rest_;
    const uint32_t result = value / divisor;
    rest_ = value - result * divisor;
    return result;
  }

  void schedule(uint32_t ticks, bool first) {
    pendingTicks_ = ticks;
#ifdef ARDUINO_ARCH_AVR
    MOTION_ATOMIC {
      if (first) OCR1B = TCNT1;
      armChunk();
      if (first) {
        TIFR1 = _BV(OCF1B);
        TIMSK1 |= _BV(OCIE1B);
      }
    }
#else
    (void)first;
#endif
  }

#ifdef ARDUINO_ARCH_AVR
  void armChunk() {
    // Czesci po 0x8000, zeby ostatnia nigdy nie byla zbyt krotka.
    uint16_t chunk = pendingTicks_ > 0xC000 ? 0x8000 : (uint16_t)pendingTicks_;
    pendingTicks_ -= chunk;
    const uint16_t now = TCNT1;
    uint16_t elapsed = now - OCR1B;
    // Spoznione przerwanie: krok jak najszybciej zamiast czekania na przepelnienie.
    if (elapsed + 16 > chunk) chunk = elapsed + 16;
    OCR1B += chunk;
  }
#endif

  Axis* axes_[AXES];
  volatile bool running_ = false;
  uint32_t lead_ = 0;
  volatile uint32_t left_ = 0;
  float fullSpeedTicks_ = 0;
  // Odstepy w taktach licznika, staloprzecinkowo z FRACTION bitami ulamka.
  uint32_t interval_ = 0, rest_ = 0, ramp_ = 0;
  volatile uint32_t minInterval_ = 0;
  uint32_t pendingTicks_ = 0;
};

#endif  // SCARA_MOTION_H
