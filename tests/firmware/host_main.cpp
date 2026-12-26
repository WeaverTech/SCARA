// Uruchamia prawdziwy src/main/main.ino na PC z modelem maszyny:
//   host J1 J2 Z [silnik_J1 silnik_J2 silnik_Z silnik_TOOL] < komendy
// silnik_* = 1 albo -1: czy silnik kreci osia zgodnie z krokami, czy odwrotnie.
// J1/J2/Z = poczatkowa pozycja FIZYCZNA (konwencja firmware: J2 dodatnie = CCW).
// Prefiks "@OS=wartosc " wysyla komende dopiero, gdy os fizycznie minie te
// wartosc w trakcie poprzedniej komendy, np. "@Z=-50 ESTOP".
// "@Z=-50 !J1" to zamiast komendy krotki impuls na krancowce J1 (samo przerwanie).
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
static int motor[4] = {1, 1, 1, 1};
static int lastAxis = -1, lastDir = 0;
static bool collided = false;
static bool enabled[4] = {};
struct Trigger { int axis; double value; bool above; std::string cmd; };
static std::deque<Trigger> triggers;
static void (*isr[64])() = {};
static const char* NAMES[] = {"J1", "J2", "Z", "TOOL"};

// Czas modelu: jedno advance() = 0.25 ms. Bez STUB_TIMED prowadzaca os robi wtedy
// jeden krok niezaleznie od predkosci (szybkie testy logiki), a z STUB_TIMED kroki
// wypadaja w chwilach policzonych przez motion.h, jak w przerwaniu Timer1.
static unsigned long loops = 0;
unsigned long millis() { return loops / 4; }

// Najwieksza roznica postepu miedzy osiami jednego ruchu: 0 = jada wspolnie.
static double desync = 0;
static double phiMin = 1e9, phiMax = -1e9;  // orientacja narzedzia w trakcie ruchu
static void motorStep() {
  static long from[4];
  static bool wasMoving = false;
  static double due = 0;
  Axis* axes[] = {&axisJ1, &axisJ2, &axisZ, &axisTool};
  const double now = loops * 0.00025;
  if (motion.moving() && !wasMoving) {
    for (int i = 0; i < 4; ++i) from[i] = axes[i]->position();
    due = now + motion.intervalTicks() / Motion::TICKS_PER_S;
  }
  while (motion.moving()) {
#ifdef STUB_TIMED
    if (due > now) break;
#endif
    motion.step();
    due += motion.intervalTicks() / Motion::TICKS_PER_S;  // ustalony w step()
    motion.planNext();
    const double phi = j1Degrees() + j2Degrees() + toolDegrees();
    phiMin = std::fmin(phiMin, phi);
    phiMax = std::fmax(phiMax, phi);
    double lo = 1, hi = 0;
    for (int i = 0; i < 4; ++i) {
      if (axes[i]->moveSteps() < 200) continue;  // jeden krok to za duza czesc drogi
      const double p = std::labs(axes[i]->position() - from[i]) / double(axes[i]->moveSteps());
      lo = std::fmin(lo, p);
      hi = std::fmax(hi, p);
    }
    desync = std::fmax(desync, hi - lo);
#ifndef STUB_TIMED
    break;
#endif
  }
  wasMoving = motion.moving();
}

static void advance() {
  ++loops;
  Serial.drain(0.25);
  motorStep();
}

static void tick() {
  loop();
  advance();
}

static int axisOf(uint8_t pin) {
  return pin == PIN_J1_STEP ? 0 : pin == PIN_J2_STEP ? 1 : pin == PIN_Z_STEP ? 2 : 3;
}

void physicalEnable(uint8_t pin, bool on) { enabled[axisOf(pin)] = on; }

int SerialStub::available() {
  if (state == State::HOMING) advance();  // homing blokuje loop() i sam czyta port
  if (!triggers.empty()) {
    const Trigger& t = triggers.front();
    if ((phys[t.axis] > t.value) != t.above) {
      printf("#SENT %s J1=%.2f J2=%.2f Z=%.2f\n", t.cmd.c_str(), phys[0], phys[1], phys[2]);
      if (t.cmd[0] == '!') {
        isr[t.cmd == "!J1" ? LIMIT_PIN_J1 : t.cmd == "!J2" ? LIMIT_PIN_J2 : LIMIT_PIN_Z]();
      } else {
        for (char c : t.cmd) rx.push_back(c);
        rx.push_back('\n');
      }
      triggers.pop_front();
      if (!triggers.empty()) triggers.front().above = phys[triggers.front().axis] > triggers.front().value;
    }
  }
  return (int)rx.size();
}

int digitalRead(uint8_t pin) {
  bool pressed = false;
  if (pin == LIMIT_PIN_J1) pressed = phys[0] <= Y_J1_SWITCH;
  if (pin == LIMIT_PIN_J2) pressed = phys[1] <= Y_J2_SWITCH;
  if (pin == LIMIT_PIN_Z) pressed = phys[2] <= Y_Z_SWITCH;
  return pressed ? LOW : HIGH;
}

void attachInterrupt(uint8_t pin, void (*f)(), int) { isr[pin] = f; }

// Kat |J2|, przy ktorym czlon 2 dotyka ramy albo wozka
// (YAML: kolizje[1].pierwszy_kontakt_J2_deg, mniejsza z dwoch wartosci).
static double contactJ2(double j1) {
  static const double rows[][2] = {Y_CONTACT_ROWS};
  const int n = sizeof(rows) / sizeof(rows[0]);
  j1 = fabs(j1);
  if (j1 < rows[0][0]) return 1e9;
  for (int i = 1; i < n; ++i)
    if (j1 <= rows[i][0])
      return rows[i - 1][1] + (rows[i][1] - rows[i - 1][1]) * (j1 - rows[i - 1][0]) /
                                  (rows[i][0] - rows[i - 1][0]);
  return rows[n - 1][1];
}

void physicalStep(uint8_t pin, int dir) {
  static const double perUnit[] = {Y_STEPS_J1, Y_STEPS_J2, Y_STEPS_Z, Y_STEPS_TOOL};
  const int a = axisOf(pin);
  if (!enabled[a]) {
    static bool reported = false;
    if (!reported) printf("#LOST_STEPS %s\n", NAMES[a]);  // licznik idzie, os stoi
    reported = true;
    return;
  }
  dir *= motor[a];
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
#if GRIPPER_MOUNTED
  // Palce ponizej gornej krawedzi podstawy (YAML: narzedzie.nisko_nad_podstawa).
  static bool baseHit = false;
  const double x = Y_L1 * cos(phys[0] * M_PI / 180) + Y_L2 * cos((phys[0] + phys[1]) * M_PI / 180);
  const double y = Y_L1 * sin(phys[0] * M_PI / 180) + Y_L2 * sin((phys[0] + phys[1]) * M_PI / 180);
  if (!baseHit && phys[2] < Y_LOW_Z - 0.01 && x <= Y_LOW_X && fabs(y) <= Y_LOW_Y) {
    baseHit = true;
    printf("#BASE_HIT J1=%.2f J2=%.2f Z=%.2f\n", phys[0], phys[1], phys[2]);
  }
#endif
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
    C(TOOL_LOW_Z_MM); C(TOOL_LOW_X_MAX_MM); C(TOOL_LOW_Y_MAX_MM); C(TOOL_HOMING_Z_MM);
    C(TOOL_CABLE_MAX_DEG); C(JAW_MAX_SPREAD_MM); C(JAW_MM_PER_DEG);
    C(JAW_SERVO_CLOSED_DEG); C(JAW_SERVO_DIR); C(GRIPPER_MOUNTED);
    C(COLLISION_EPS_DEG); C(HOMING_MAX_ABS_J1_DEG);
    C(TOOL_HOMING_MAX_ABS_J1_DEG); C(TOOL_HOMING_MAX_ABS_J2_DEG);
    for (const CollisionRow& row : COLLISION_TABLE)
      printf("COLLISION_TABLE[%g] %.6f\n", row.j1Abs, row.j2Max);
    C(HOMING_DIR_J1); C(HOMING_DIR_J2); C(HOMING_DIR_Z);
    C(HOMING_BACKOFF_J1 / STEPS_PER_DEG_J1); C(HOMING_BACKOFF_Z / STEPS_PER_MM_Z);
    C(J1_MAX_SPEED); C(J2_MAX_SPEED); C(Z_MAX_SPEED); C(TOOL_MAX_SPEED);
    return 0;
  }
  for (int i = 0; i < 3; ++i) phys[i] = atof(argv[1 + i]);
  for (int i = 0; i < 4 && 4 + i < argc; ++i) motor[i] = atoi(argv[4 + i]);
  setup();
  std::string cmd;
  while (std::getline(std::cin, cmd)) {
    while (std::cin.peek() == '@') {
      std::string t;
      std::getline(std::cin, t);
      const size_t eq = t.find('='), sp = t.find(' ');
      const std::string name = t.substr(1, eq - 1);
      int axis = 0;
      while (name != NAMES[axis]) ++axis;
      triggers.push_back({axis, atof(t.substr(eq + 1, sp - eq - 1).c_str()), false, t.substr(sp + 1)});
    }
    if (!triggers.empty()) triggers.front().above = phys[triggers.front().axis] > triggers.front().value;
    printf("> %s\n", cmd.c_str());
    for (char c : cmd) Serial.rx.push_back(c);
    Serial.rx.push_back('\n');
    const unsigned long t0 = loops;
    Serial.stallMs = desync = 0;
    phiMin = 1e9;
    phiMax = -1e9;
    do tick(); while (anyAxisMoving());
    printf("#TIME ms=%lu desync=%.4f stall=%.2f\n", (loops - t0) / 4, desync, Serial.stallMs);
    printf("#PHI min=%.3f max=%.3f span=%.3f\n", phiMin, phiMax, std::fmax(0.0, phiMax - phiMin));
    for (int i = 0; i < 40 || statusPending(); ++i) tick();  // 10 ms - potwierdzenie krancowki
    triggers.clear();
    printf("#POS J1=%.2f J2=%.2f Z=%.2f STEPS=%ld,%ld,%ld,%ld EN=%d%d%d%d\n", phys[0], phys[1],
           phys[2], steps[0], steps[1], steps[2], steps[3],
           enabled[0], enabled[1], enabled[2], enabled[3]);
  }
}
