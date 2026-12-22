// Uruchamia prawdziwy src/main/main.ino na PC z modelem maszyny:
//   host J1 J2 Z [silnik_J2 = 1|-1] < komendy
// J1/J2/Z = poczatkowa pozycja FIZYCZNA (konwencja firmware: J2 dodatnie = CCW).
// Linie "#..." to zdarzenia modelu, reszta to odpowiedzi firmware.
// Geometria modelu maszyny przychodzi z YAML przez argumenty -D (test_firmware.py),
// a nie z config.h - inaczej test sprawdzalby stale nimi samymi.
#include <cstdarg>
#include <iostream>

#include "Arduino.h"
SerialStub Serial;
#include "../../src/main/main.ino"

static double phys[4];            // J1, J2, Z, TOOL [deg / mm]
static long steps[4];             // kroki fizyczne od startu
static int motorJ2 = 1;
static int lastAxis = -1, lastDir = 0;
static bool collided = false;
static void (*isr[64])() = {};
static const char* NAMES[] = {"J1", "J2", "Z", "TOOL"};

int digitalRead(uint8_t pin) {
  bool pressed = false;
  if (pin == LIMIT_PIN_J1) pressed = phys[0] <= Y_J1_SWITCH;
  if (pin == LIMIT_PIN_J2) pressed = phys[1] <= Y_J2_SWITCH;
  if (pin == LIMIT_PIN_Z) pressed = phys[2] <= Y_Z_SWITCH;
  return pressed ? LOW : HIGH;
}

void attachInterrupt(uint8_t pin, void (*f)(), int) { isr[pin] = f; }

// Kat |J2|, przy ktorym czlon 2 dotyka wozka (YAML: kolizje[0].tabela).
static double contactJ2(double j1) {
  j1 = fabs(j1);
  if (j1 <= 60) return 1e9;
  if (j1 <= 90) return Y_CONTACT_90;  // brak danych 60-90: najgorszy przypadek
  return Y_CONTACT_90 + (Y_CONTACT_108 - Y_CONTACT_90) * (j1 - 90) / 18.0;
}

void physicalStep(uint8_t pin, int dir) {
  static const double perUnit[] = {Y_STEPS_J1, Y_STEPS_J2, Y_STEPS_Z, Y_STEPS_TOOL};
  const int a = pin == PIN_J1_STEP ? 0 : pin == PIN_J2_STEP ? 1 : pin == PIN_Z_STEP ? 2 : 3;
  if (a == 1) dir *= motorJ2;
  const uint8_t limitPins[] = {LIMIT_PIN_J1, LIMIT_PIN_J2, LIMIT_PIN_Z, 0};
  const int before = a < 3 ? digitalRead(limitPins[a]) : HIGH;
  steps[a] += dir;
  phys[a] += dir / perUnit[a];
  if (a < 3 && before == HIGH && digitalRead(limitPins[a]) == LOW) {
    printf("#SWITCH %s\n", NAMES[a]);
    if (isr[limitPins[a]]) isr[limitPins[a]]();
  }
  if (state == State::HOMING && (a != lastAxis || dir != lastDir))
    printf("#MOVE %s %c\n", NAMES[a], dir > 0 ? '+' : '-');
  lastAxis = a;
  lastDir = dir;
  if (!collided && phys[0] * phys[1] > 0 && fabs(phys[1]) >= contactJ2(phys[0])) {
    collided = true;
    printf("#COLLISION J1=%.2f J2=%.2f\n", phys[0], phys[1]);
  }
}

int main(int argc, char** argv) {
  if (argc > 1 && !strcmp(argv[1], "--constants")) {
#define C(n) printf("%s %.6f\n", #n, (double)(n))
    C(ARM_L1_MM); C(ARM_L2_MM); C(MAX_REACH_MM); C(MIN_REACH_MM);
    C(Z_AXIS_OFFSET_MM); C(Z_COL_EXCLUSION_R);
    C(STEPS_PER_DEG_J1); C(STEPS_PER_DEG_J2); C(STEPS_PER_DEG_TOOL); C(STEPS_PER_MM_Z);
    C(J1_MIN_DEG); C(J1_MAX_DEG); C(J2_MIN_DEG); C(J2_MAX_DEG);
    C(Z_MIN_MM); C(Z_MAX_MM); C(TOOL_MIN_DEG); C(TOOL_MAX_DEG);
    C(J1_HOME_POS_DEG); C(J2_HOME_POS_DEG); C(Z_HOME_POS_MM);
    C(J2_AFTER_HOMING_DEG); C(J2_SETHOME_ALL_DEG);
    C(COLLISION_J1_DEG); C(COLLISION_J2_MAX_DEG);
    C(COLLISION_J1_NEAR_DEG); C(COLLISION_J2_NEAR_MAX_DEG); C(COLLISION_EPS_DEG);
    C(HOMING_DIR_J1); C(HOMING_DIR_J2); C(HOMING_DIR_Z);
    C(HOMING_BACKOFF_J1 / STEPS_PER_DEG_J1); C(HOMING_BACKOFF_Z / STEPS_PER_MM_Z);
    C(J1_MAX_SPEED); C(J2_MAX_SPEED); C(Z_MAX_SPEED); C(TOOL_MAX_SPEED);
    return 0;
  }
  for (int i = 0; i < 3; ++i) phys[i] = atof(argv[1 + i]);
  if (argc > 4) motorJ2 = atoi(argv[4]);
  setup();
  std::string cmd;
  while (std::getline(std::cin, cmd)) {
    printf("> %s\n", cmd.c_str());
    for (char c : cmd) Serial.rx.push_back(c);
    Serial.rx.push_back('\n');
    do loop(); while (anyAxisMoving());
    loop();
    printf("#POS J1=%.2f J2=%.2f Z=%.2f STEPS=%ld,%ld,%ld,%ld\n", phys[0], phys[1],
           phys[2], steps[0], steps[1], steps[2], steps[3]);
  }
}
