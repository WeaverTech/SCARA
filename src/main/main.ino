#include <Servo.h>
#include <math.h>

#include "config.h"
#include "motion.h"

// ============================================================================
//  SCARA robot firmware - Arduino Mega 2560 + 4x TB6600. Kroki: motion.h.
// ----------------------------------------------------------------------------
//  Osie:
//    J1   - bark   (cykloidalna 20:1), krancowka na pinie 2 (INT)
//    J2   - lokiec (pasek GT2 60/16),  krancowka na pinie 3 (INT)
//    Z    - sruba napedowa,            krancowka na pinie 18 (INT)
//    TOOL - efektor (pasek GT2 60/16), bez krancowki (zero programowe)
//
//  Protokol szeregowy (115200, linie zakonczone '\n') dla hosta Python:
//    Kazda komenda otrzymuje dokladnie jedna linie odpowiedzi:
//      "OK[ dane]"  albo  "ERR <KOD> <opis>"
//    Po zakonczeniu kazdego ruchu kontroler wysyla asynchronicznie "DONE".
//
//  Komendy:
//    PING                        -> OK PONG
//    VERSION                     -> OK <FW_VERSION>   GRIPPER=<0|1> (config.h, obecnie SCARA-FW 2.6;
//                                GRIPPER=1: limity i bazowanie dla chwytaka)
//    STATUS                      -> OK STATE=<IDLE|MOVING|HOMING> HOMED=<0|1>
//                                      X=.. Y=.. Z=.. J1=.. J2=.. TOOL=..
//                                      SPEED=.. GRIP=.. JAW=<rozstaw mm>
//                                      [TWIST=<skret przewodu J3, gdy inny niz TOOL>]
//    HOME                        homing wszystkich osi (Z -> J2 -> J2 na 0 -> J1);
//                                z chwytakiem po Z najpierw podniesienie Z na 0,
//                                a start tylko przy |J1| i |J2| <= 45 st.
//    HOME J1|J2|Z                homing jednej osi (po HOME J2 lokiec wraca na 0;
//                                HOME J1 wymaga wczesniejszego HOME J2)
//    SETHOME                     homing reczny: biezaca pozycja wszystkich osi
//                                = krancowki J1 i Z, J2 wyprostowane (0) i 0
//                                dla TOOL; osie oznaczane jako "homed"
//    SETHOME J1|J2|Z|TOOL [wart] homing reczny jednej osi; opcjonalna wartosc
//                                nadpisuje domyslna pozycje krancowa
//    JOGR J1|J2|Z|TOOL <delta>   jog WZGLEDNY; dziala takze przed homingiem
//                                (wtedy bez limitow programowych - ostroznie!)
//    MOVE X<f> Y<f> [Z<f>] [T<f>] [E0|E1]   ruch IK do punktu (mm/stopnie);
//                                E0 = lokiec "down", E1 = "up" (domyslnie E1);
//                                wszystkie osie ruszaja i koncza razem
//    MOVE ... P<deg> zamiast T   orientacja narzedzia phi = J1 + J2 + TOOL wzgledem
//                                podstawy; TOOL obraca sie najkrotsza droga i
//                                kompensuje ramie przez caly ruch. Gdy brakuje na to
//                                zakresu TOOL (+-180 st.) - ERR JOINT_LIMIT
//    JOG J1|J2|TOOL <deg>        ruch osi do zadanego kata (bez IK)
//    JOG Z <mm>                  ruch osi Z do zadanej wysokosci
//    IK X<f> Y<f> [E0|E1]        tylko obliczenie IK (bez ruchu) -> OK J1=.. J2=..
//    SPEED <10-100>              globalny procent predkosci wszystkich osi
//    GRIP 0|1                    chwytak: 0 = calkiem otwarty, 1 = zamkniety
//    JAW <0-40>                  rozstaw szczek w mm
//    STOP                        zatrzymanie z rampa hamowania
//    ESTOP                       natychmiastowe zatrzymanie, odlaczenie J1, J2
//                                i TOOL; os Z zostaje pod pradem (sruba nie jest
//                                samohamowna, ramie by opadlo)
//                                STOP i ESTOP dzialaja takze w trakcie HOME:
//                                HOME konczy sie wtedy ERR HOMING_FAIL, a po nim
//                                przychodzi OK na STOP/ESTOP. Inne komendy w
//                                trakcie HOME dostaja (po nim) ERR BUSY.
//    ENABLE / DISABLE            zalaczenie / odlaczenie sterownikow (DISABLE takze
//                                Z - podeprzyj ramie!). HOME sam je
//                                zalacza; JOGR i SETHOME przy odlaczonych
//                                sterownikach zwracaja ERR AXIS_DISABLED
//
//  Kody bledow: BAD_CMD, NOT_HOMED, OUT_OF_REACH, EXCLUSION_ZONE,
//               JOINT_LIMIT, BUSY, LIMIT_HIT, HOMING_FAIL, AXIS_DISABLED
//  EXCLUSION_ZONE obejmuje tez strefe kolizji J1-J2 (czlon 2 / slupek ramy).
//  Ruch, ktory by w nia wszedl, jest odrzucany w calosci, nigdy przycinany.
// ============================================================================

Axis axisJ1(PIN_J1_STEP, PIN_J1_DIR, PIN_J1_ENABLE);
Axis axisJ2(PIN_J2_STEP, PIN_J2_DIR, PIN_J2_ENABLE);
Axis axisZ(PIN_Z_STEP, PIN_Z_DIR, PIN_Z_ENABLE);
Axis axisTool(PIN_TOOL_STEP, PIN_TOOL_DIR, PIN_TOOL_ENABLE);
Motion motion(axisJ1, axisJ2, axisZ, axisTool);

#ifdef ARDUINO_ARCH_AVR
ISR(TIMER1_COMPB_vect) { motion.onTimer(); }
#endif

Servo gripperServo;
float jawSpreadMm = JAW_MAX_SPREAD_MM;
// Skret przewodu J3 = pozycja osi + toolCableOffset [kroki]. Zero to polozenie J3
// przy starcie (TODO geometria P9); SETHOME TOOL zmienia tylko wspolrzedna osi, nie przewod.
long toolCableOffset = 0;
uint8_t speedPercent = SPEED_PERCENT_DEFAULT;

enum class State : uint8_t { IDLE, MOVING, HOMING };

State state = State::IDLE;
bool homedJ1 = false;
bool homedJ2 = false;
bool homedZ = false;
// J1 mialo juz odniesienie od wlaczenia zasilania, wiec licznik krokow jest dobrym
// oszacowaniem pozycji nawet po ESTOP / LIMIT_HIT (gdy homedJ1 = false).
bool j1Referenced = false;
// To samo dla J2. Po przerwanym pierwszym HOME licznik J2 jest liczony od polozenia
// startowego (patrz homeJ2).
bool j2Referenced = false;
bool motionDoneReported = true;

// Flagi ustawiane w ISR krancowek. Poza homingiem trafienie krancowki
// oznacza utrate pozycji -> natychmiastowy stop i wymagany ponowny homing.
volatile bool limitHitJ1 = false;
volatile bool limitHitJ2 = false;
volatile bool limitHitZ = false;
volatile bool limitMonitoringEnabled = false;

bool driversEnabled = false;

// Przerwanie homingu z portu szeregowego.
enum class Abort : uint8_t { NONE, STOP, ESTOP };
Abort homingAbort = Abort::NONE;
// Odpowiedzi na komendy odebrane w trakcie HOME, wysylane po odpowiedzi na HOME
// (kolejnosc odpowiedzi = kolejnosc komend): 'K' = OK, 'B' = ERR BUSY.
char deferredReplies[16];
uint8_t deferredCount = 0;

char lineBuffer[96];
uint8_t lineLength = 0;
bool lineOverflow = false;

// ---------------------------------------------------------------- ISR
void isrLimitJ1() {
  if (limitMonitoringEnabled) limitHitJ1 = true;
}
void isrLimitJ2() {
  if (limitMonitoringEnabled) limitHitJ2 = true;
}
void isrLimitZ() {
  if (limitMonitoringEnabled) limitHitZ = true;
}

// ------------------------------------------------------------- helpers
bool allHomed() { return homedJ1 && homedZ && (homedJ2 || !ELBOW_PRESENT); }

// Ruch wszystkich osi do celow [kroki]: ruszaja i koncza razem, a trasa w katach
// jest odcinkiem prostej.
void startCoordinatedMove(long j1, long j2, long z, long tool) {
  const long targets[] = {j1, j2, z, tool};
  const float speeds[] = {J1_MAX_SPEED, J2_MAX_SPEED, Z_MAX_SPEED, TOOL_MAX_SPEED};
  const float accels[] = {J1_ACCEL, J2_ACCEL, Z_ACCEL, TOOL_ACCEL};
  motion.start(targets, speeds, accels, speedPercent);
}

void moveAxisTo(Axis& axis, long target) {
  startCoordinatedMove(&axis == &axisJ1 ? target : axisJ1.position(),
                       &axis == &axisJ2 ? target : axisJ2.position(),
                       &axis == &axisZ ? target : axisZ.position(),
                       &axis == &axisTool ? target : axisTool.position());
}

// Ruch na polecenie: po zakonczeniu loop() wysle DONE.
void beginMotion() {
  state = State::MOVING;
  motionDoneReported = false;
}

void startAxisMove(Axis& axis, long target) {
  moveAxisTo(axis, target);
  beginMotion();
}

// Homing: jedna os o delta krokow z podana predkoscia, niezaleznie od SPEED.
void moveAxisBy(Axis& axis, long delta, float speed) {
  long targets[] = {axisJ1.position(), axisJ2.position(), axisZ.position(),
                    axisTool.position()};
  const float speeds[] = {speed, speed, speed, speed};
  const float accels[] = {J1_ACCEL, J2_ACCEL, Z_ACCEL, TOOL_ACCEL};
  const Axis* axes[] = {&axisJ1, &axisJ2, &axisZ, &axisTool};
  for (uint8_t i = 0; i < 4; ++i) {
    if (axes[i] == &axis) targets[i] += delta;
  }
  motion.start(targets, speeds, accels, 100);
}

bool limitPressed(uint8_t pin) { return digitalRead(pin) == LIMIT_ACTIVE_STATE; }

float j1Degrees() { return axisJ1.position() / STEPS_PER_DEG_J1; }
float j2Degrees() { return axisJ2.position() / STEPS_PER_DEG_J2; }
float zMillimeters() { return axisZ.position() / STEPS_PER_MM_Z; }
float toolDegrees() { return axisTool.position() / STEPS_PER_DEG_TOOL; }

bool anyAxisMoving() { return motion.moving(); }

void sendOk() { Serial.println(F("OK")); }

void sendErr(const __FlashStringHelper* code, const __FlashStringHelper* msg) {
  Serial.print(F("ERR "));
  Serial.print(code);
  Serial.print(F(" "));
  Serial.println(msg);
}

// --------------------------------------------------------- kinematyka
// Kinematyka prosta: katy stawow [deg] -> pozycja TCP [mm] w ukladzie barku.
void forwardKinematics(float j1Deg, float j2Deg, float& x, float& y) {
  const float t1 = radians(j1Deg);
  const float t12 = radians(j1Deg + j2Deg);
  x = ARM_L1_MM * cosf(t1) + ARM_L2_MM * cosf(t12);
  y = ARM_L1_MM * sinf(t1) + ARM_L2_MM * sinf(t12);
}

// Kinematyka odwrotna: (x, y) [mm] -> katy stawow [deg].
// elbowUp: true -> t2 >= 0 ("up"), false -> t2 <= 0 ("down").
// Zwraca false, gdy punkt jest poza pierscieniem zasiegu.
bool inverseKinematics(float x, float y, bool elbowUp, float& j1Deg, float& j2Deg) {
  const float r2 = x * x + y * y;
  const float r = sqrtf(r2);
  if (r > MAX_REACH_MM + 0.001f || r < MIN_REACH_MM - 0.001f) {
    return false;
  }

  float cosT2 = (r2 - ARM_L1_MM * ARM_L1_MM - ARM_L2_MM * ARM_L2_MM) /
                (2.0f * ARM_L1_MM * ARM_L2_MM);
  cosT2 = constrain(cosT2, -1.0f, 1.0f);
  float t2 = acosf(cosT2);
  if (!elbowUp) t2 = -t2;

  const float t1 = atan2f(y, x) -
                   atan2f(ARM_L2_MM * sinf(t2), ARM_L1_MM + ARM_L2_MM * cosf(t2));

  j1Deg = degrees(t1);
  j2Deg = degrees(t2);
  return true;
}

// Kolumna Z stoi w punkcie (-Z_AXIS_OFFSET_MM, 0) ukladu barku.
// Punkt docelowy nie moze wejsc w strefe wykluczenia wokol kolumny.
bool insideColumnExclusion(float x, float y) {
  const float dx = x + Z_AXIS_OFFSET_MM;
  const float dy = y;
  return (dx * dx + dy * dy) < (Z_COL_EXCLUSION_R * Z_COL_EXCLUSION_R);
}

bool jointsWithinLimits(float j1Deg, float j2Deg) {
  if (j1Deg < J1_MIN_DEG || j1Deg > J1_MAX_DEG) return false;
  if (ELBOW_PRESENT && (j2Deg < J2_MIN_DEG || j2Deg > J2_MAX_DEG)) return false;
  return true;
}

// Najwieksze |J2| po stronie ramy przy danym |J1| (COLLISION_TABLE, liniowo).
float collisionJ2Limit(float j1Abs) {
  if (j1Abs < COLLISION_TABLE[0].j1Abs) return J2_MAX_DEG + 360.0f;  // bez ograniczenia
  for (uint8_t i = 1; i < COLLISION_ROWS; ++i) {
    const CollisionRow& a = COLLISION_TABLE[i - 1];
    const CollisionRow& b = COLLISION_TABLE[i];
    if (j1Abs <= b.j1Abs)
      return a.j2Max + (b.j2Max - a.j2Max) * (j1Abs - a.j1Abs) / (b.j1Abs - a.j1Abs);
  }
  return COLLISION_TABLE[COLLISION_ROWS - 1].j2Max;
}

// Strefa kolizji J1-J2: czlon 2 zlozony w strone slupka ramy.
bool inCollisionZone(float j1Deg, float j2Deg) {
  if (!ELBOW_PRESENT) return false;
  if ((j1Deg > 0.0f) != (j2Deg > 0.0f)) return false;  // J2 skierowane od ramy
  return fabsf(j2Deg) > collisionJ2Limit(fabsf(j1Deg)) + COLLISION_EPS_DEG;
}

// Czy ruch z biezacej pozycji do (j1, j2) moze przejsc przez strefe kolizji.
// Osie nie sa zsynchronizowane, wiec sprawdzamy najgorsza kombinacje katow
// z calego prostokata start-cel, a nie tylko punkt koncowy. Limit J2 maleje z |J1|,
// wiec najgorszy punkt to naroznik z najwiekszym |J1| i |J2| o tym samym znaku.
bool pathHitsCollisionZone(float j1Deg, float j2Deg) {
  const float s1 = j1Degrees(), s2 = j2Degrees();
  if (inCollisionZone(j1Deg, j2Deg)) return true;
  const float hi1 = max(s1, j1Deg), hi2 = max(s2, j2Deg);
  const float lo1 = min(s1, j1Deg), lo2 = min(s2, j2Deg);
  // Naroznik rowny pozycji startowej = ruch wylacznie na zewnatrz strefy.
  const bool hiIsStart = (hi1 == s1 && hi2 == s2);
  const bool loIsStart = (lo1 == s1 && lo2 == s2);
  return (!hiIsStart && inCollisionZone(hi1, hi2)) ||
         (!loIsStart && inCollisionZone(lo1, lo2));
}

// Odleglosc TCP od prostokata zakazanego przy niskim Z (0 = w srodku).
float tcpDistanceToBase(float j1Deg, float j2Deg) {
  float x, y;
  forwardKinematics(j1Deg, j2Deg, x, y);
  const float dx = max(0.0f, x - TOOL_LOW_X_MAX_MM);
  const float dy = max(0.0f, fabsf(y) - TOOL_LOW_Y_MAX_MM);
  return sqrtf(dx * dx + dy * dy);
}

// Czy TCP moze wejsc w ten prostokat dla ktorejkolwiek kombinacji katow z zakresu
// [a1, b1] x [a2, b2]. Srodek zakresu + najwieksze mozliwe odchylenie TCP; gdy to
// nie rozstrzyga, podzial na pol. Niepewnosc ponizej 1 mm liczy sie jako kolizja.
bool tcpRangeHitsBase(float a1, float b1, float a2, float b2) {
  const float m1 = (a1 + b1) / 2.0f, m2 = (a2 + b2) / 2.0f;
  const float distance = tcpDistanceToBase(m1, m2);
  if (distance <= 0.0f) return true;
  const float dev1 = MAX_REACH_MM * radians((b1 - a1) / 2.0f);
  const float dev2 = ARM_L2_MM * radians((b2 - a2) / 2.0f);
  if (distance > dev1 + dev2 || dev1 + dev2 == 0.0f) return false;
  if (dev1 + dev2 < 1.0f) return true;
  if (dev1 > dev2) return tcpRangeHitsBase(a1, m1, a2, b2) || tcpRangeHitsBase(m1, b1, a2, b2);
  return tcpRangeHitsBase(a1, b1, a2, m2) || tcpRangeHitsBase(a1, b1, m2, b2);
}

// Czy ruch z biezacej pozycji uderzylby palcami chwytaka w podstawe. Osie nie sa
// zsynchronizowane, wiec liczy sie najnizsze Z calego ruchu i wszystkie katy po
// drodze. Samo podnoszenie Z jest zawsze dozwolone.
bool pathHitsBase(float j1Deg, float j2Deg, float zMm) {
  if (!GRIPPER_MOUNTED) return false;
  const float s1 = j1Degrees(), s2 = j2Degrees(), sz = zMillimeters();
  if (min(sz, zMm) >= TOOL_LOW_Z_MM - 0.005f) return false;
  if (j1Deg == s1 && j2Deg == s2 && zMm >= sz) return false;
  return tcpRangeHitsBase(min(s1, j1Deg), max(s1, j1Deg), min(s2, j2Deg), max(s2, j2Deg));
}

// true = wyslano blad.
bool rejectBaseHit(float j1Deg, float j2Deg, float zMm) {
  if (!pathHitsBase(j1Deg, j2Deg, zMm)) return false;
  sendErr(F("EXCLUSION_ZONE"),
          F("chwytak uderzylby w podstawe - najpierw podnies Z powyzej -88"));
  return true;
}

// Skret przewodu J3 po ruchu do targetSteps. true = wyslano blad.
bool rejectCableTwist(long targetSteps) {
  if (labs(targetSteps + toolCableOffset) <=
      lroundf(TOOL_CABLE_MAX_DEG * STEPS_PER_DEG_TOOL)) return false;
  sendErr(F("JOINT_LIMIT"), F("TOOL: przewod skrecony o ponad 180 st. od zera"));
  return true;
}

// Zmienia wspolrzedna J3, ale pamieta skret przewodu.
void setToolPosition(float deg) {
  const long steps = lroundf(deg * STEPS_PER_DEG_TOOL);
  toolCableOffset += axisTool.position() - steps;
  axisTool.setPosition(steps);
}

// Czy TOOL moze stanac w tym polozeniu: limit osi i skret przewodu.
bool toolReachable(float deg) {
  const long steps = lroundf(deg * STEPS_PER_DEG_TOOL);
  return steps >= lroundf(TOOL_MIN_DEG * STEPS_PER_DEG_TOOL) &&
         steps <= lroundf(TOOL_MAX_DEG * STEPS_PER_DEG_TOOL) &&
         labs(steps + toolCableOffset) <= lroundf(TOOL_CABLE_MAX_DEG * STEPS_PER_DEG_TOOL);
}

// Kat TOOL dajacy orientacje phi przy ramieniu (j1, j2): J3 = phi - J1 - J2.
// Osie jada wspolnie, wiec phi zmienia sie po drodze rownomiernie, a gdy cel ma te
// sama orientacje co start - wcale. TOOL ma tylko jeden obrot, dlatego liczy sie
// najkrotszy obrot narzedzia; dluzszy (przeskok o 360 st.) obrocilby detalem.
bool toolForOrientation(float phi, float j1, float j2, float& tool) {
  const float now = j1Degrees() + j2Degrees() + toolDegrees();
  float turn = fmodf(phi - now, 360.0f);
  if (turn > 180.0f) turn -= 360.0f;
  if (turn < -180.0f) turn += 360.0f;
  tool = now + turn - j1 - j2;
  if (toolReachable(tool)) return true;
  // Pol obrotu: obie strony sa tak samo dlugie.
  if (fabsf(turn) < 179.95f) return false;
  tool -= turn > 0.0f ? 360.0f : -360.0f;
  return toolReachable(tool);
}

void sendCollisionErr() {
  sendErr(F("EXCLUSION_ZONE"),
          F("kolizja J1-J2 z rama na trasie - najpierw wyprostuj J2 albo zmniejsz |J1|"));
}

// --------------------------------------------------------------- ruch
void enableAll() {
  axisJ1.enable(true);
  axisZ.enable(true);
  axisTool.enable(true);
  if (ELBOW_PRESENT) axisJ2.enable(true);
  driversEnabled = true;
}

void disableArm() {
  axisJ1.enable(false);
  axisJ2.enable(false);
  axisTool.enable(false);
  driversEnabled = false;
}

void disableAll() {
  disableArm();
  axisZ.enable(false);
}

void stopAllRamped() { motion.stop(); }

void emergencyStop() {
  // Zerujemy zadane cele w miejscu - bez rampy.
  motion.halt();
  // Z zostaje zalaczone: sruba T8x8 nie jest samohamowna i ramie by opadlo.
  disableArm();
  homedJ1 = homedJ2 = homedZ = false;
  state = State::IDLE;
  motionDoneReported = true;
}


// ------------------------------------------------------------- homing
// Odbiera znaki z portu az do konca linii. true = kompletna linia w lineBuffer.
bool readCommandLine() {
  while (Serial.available() > 0) {
    const char incoming = (char)Serial.read();
    if (incoming == '\n' || incoming == '\r') {
      if (lineLength == 0) continue;
      lineBuffer[lineLength] = '\0';
      lineLength = 0;
      // Za dluga linia nie moze zostac wykonana po obcieciu (np. ucieta liczba).
      if (lineOverflow) strcpy(lineBuffer, "?");
      lineOverflow = false;
      for (char* p = lineBuffer; *p != '\0'; ++p) *p = toupper(*p);
      return true;
    }
    if (lineLength < sizeof(lineBuffer) - 1) {
      lineBuffer[lineLength++] = incoming;
    } else {
      lineOverflow = true;
    }
  }
  return false;
}

// Homing jest blokujacy, wiec sam musi czytac port - inaczej STOP i ESTOP
// czekalyby na jego koniec.
void pollHomingSerial() {
  while (readCommandLine()) {
    char reply = 'B';
    if (strcmp(lineBuffer, "ESTOP") == 0) {
      emergencyStop();
      homingAbort = Abort::ESTOP;
      reply = 'K';
    } else if (strcmp(lineBuffer, "STOP") == 0) {
      if (homingAbort == Abort::NONE) homingAbort = Abort::STOP;
      reply = 'K';
    }
    if (deferredCount < sizeof(deferredReplies)) deferredReplies[deferredCount++] = reply;
  }
}

// Wolane stale w trakcie homingu. true = przerwano i os juz stoi.
bool homingAborted() {
  pollHomingSerial();
  if (homingAbort == Abort::NONE) return false;
  motion.stop();
  while (motion.moving()) pollHomingSerial();  // ESTOP zatrzymuje od razu
  return true;
}

bool waitForStop() {
  while (motion.moving()) {
    if (homingAborted()) return false;
  }
  return true;
}

// Jedzie, az krancowka osiagnie zadany stan. false = koniec drogi albo przerwanie.
bool runUntilLimit(uint8_t limitPin, bool pressed) {
  while (limitPressed(limitPin) != pressed) {
    if (!motion.moving() || homingAborted()) return false;
  }
  return true;
}

// Sekwencja: szybki najazd -> odjazd -> wolny najazd (latch) -> zero osi.
bool homeAxisSequence(Axis& axis, uint8_t limitPin, int8_t dir, long homeSteps,
                      long travelSteps, long backoffSteps, float seekSpeed,
                      float latchSpeed) {
  // Faza 1: szybki najazd na krancowke.
  moveAxisBy(axis, (long)dir * travelSteps, seekSpeed);
  if (!runUntilLimit(limitPin, true)) return false;
  motion.stop();
  if (!waitForStop()) return false;

  // Faza 2: odjazd, az krancowka pusci, i jeszcze o backoffSteps. Os mogla stac
  // gleboko za punktem zadzialania; sam staly odjazd zostawialby ja wcisnieta
  // i faza 3 zlapalaby zla pozycje.
  moveAxisBy(axis, (long)(-dir) * (backoffSteps * 4L), seekSpeed);
  if (!runUntilLimit(limitPin, false)) return false;
  motion.stop();
  if (!waitForStop()) return false;
  moveAxisBy(axis, (long)(-dir) * backoffSteps, seekSpeed);
  if (!waitForStop()) return false;

  // Faza 3: wolny najazd - dokladny latch pozycji.
  moveAxisBy(axis, (long)dir * (backoffSteps * 4L), latchSpeed);
  if (!runUntilLimit(limitPin, true)) return false;
  motion.halt();
  axis.setPosition(homeSteps);

  // Odjazd na pozycje spoczynkowa tuz za krancowka.
  moveAxisTo(axis, homeSteps - (long)dir * backoffSteps);
  return waitForStop();
}

bool homeAxisBlocking(Axis& axis, uint8_t limitPin, int8_t dir, long homeSteps,
                      long travelSteps, long backoffSteps, float seekSpeed,
                      float latchSpeed) {
  limitMonitoringEnabled = false;  // ISR nie moze przerywac homingu
  const bool ok = homeAxisSequence(axis, limitPin, dir, homeSteps, travelSteps,
                                   backoffSteps, seekSpeed, latchSpeed);
  limitMonitoringEnabled = true;
  return ok;
}

// Z chwytakiem J1 i J2 moga jechac dopiero po podniesieniu Z: na dole palce sa
// nizej niz gorna krawedz podstawy.
bool raiseForTool() {
  if (!GRIPPER_MOUNTED || zMillimeters() >= TOOL_HOMING_Z_MM) return true;
  moveAxisTo(axisZ, lroundf(TOOL_HOMING_Z_MM * STEPS_PER_MM_Z));
  return waitForStop();
}

bool homeZ() {
  homedZ = homeAxisBlocking(
      axisZ, LIMIT_PIN_Z, HOMING_DIR_Z, lroundf(Z_HOME_POS_MM * STEPS_PER_MM_Z),
      HOMING_TRAVEL_Z, HOMING_BACKOFF_Z, HOMING_SEEK_SPEED, HOMING_LATCH_SPEED);
  return homedZ && raiseForTool();
}

// Lokiec na 0 (ramie wyprostowane) - z dala od wozka przy kazdym kacie J1.
bool moveJ2ToZero() {
  if (!ELBOW_PRESENT) return true;
  moveAxisTo(axisJ2, lroundf(J2_AFTER_HOMING_DEG * STEPS_PER_DEG_J2));
  return waitForStop();
}

bool homeJ1() {
  homedJ1 = homeAxisBlocking(
      axisJ1, LIMIT_PIN_J1, HOMING_DIR_J1,
      lroundf(J1_HOME_POS_DEG * STEPS_PER_DEG_J1), HOMING_TRAVEL_J1,
      HOMING_BACKOFF_J1, HOMING_SEEK_SPEED, HOMING_LATCH_SPEED);
  // Po nieudanym najezdzie bark moze stac przy krancowce, czyli tam, gdzie
  // kolejny najazd J2 uderzylby w wozek. Bez wiarygodnego licznika zakladamy
  // najgorszy przypadek: HOME odmowi, dopoki operator nie odjedzie JOGR J1.
  if (!homedJ1 && !(j1Referenced && homingAbort != Abort::NONE)) {
    axisJ1.setPosition(lroundf(J1_HOME_POS_DEG * STEPS_PER_DEG_J1));
  }
  j1Referenced = true;
  return homedJ1;
}

bool homeJ2() {
  if (!ELBOW_PRESENT) {
    homedJ2 = j2Referenced = true;
    axisJ2.setPosition(0);
    return true;
  }
  const long start = axisJ2.position();
  homedJ2 = homeAxisBlocking(
      axisJ2, LIMIT_PIN_J2, HOMING_DIR_J2,
      lroundf(J2_HOME_POS_DEG * STEPS_PER_DEG_J2), HOMING_TRAVEL_J2,
      HOMING_BACKOFF_J2, HOMING_SEEK_SPEED_J2, HOMING_LATCH_SPEED_J2);
  // Pierwszy najazd nieudany: J2 stoi w nieznanym miejscu, ale droga od startu jest
  // znana, a start miescil sie w +-45 st. Licznik od startu w +-45 st. oznacza wiec
  // J2 w +-90 st., a chwytak siega nad podstawe dopiero od 91 st.
  if (!homedJ2 && !j2Referenced) axisJ2.setPosition(axisJ2.position() - start);
  j2Referenced = true;
  return homedJ2 && moveJ2ToZero();
}

// J2 jedzie do krancowki przez kat, przy ktorym skrecony bark oznacza uderzenie
// w slupek ramy. Tak konczy sie kazdy homing (J1 zostaje przy swojej krancowce), wiec
// przed kolejnym najazdem J2 trzeba najpierw odjechac J1.
// TODO geometria P7: po wlaczeniu zasilania kat J1 jest nieznany i firmware nie
// moze tego sprawdzic - operator musi ustawic |J1| <= 45 st. przed HOME.
bool shoulderClearForJ2Homing() {
  if (!ELBOW_PRESENT || !j1Referenced) return true;
  return fabsf(j1Degrees()) <= HOMING_MAX_ABS_J1_DEG + COLLISION_EPS_DEG;
}

bool prepareShoulderForJ2Homing() {
  if (shoulderClearForJ2Homing()) return true;
  if (!homedJ1 || !homedJ2) return false;  // pozycja niepewna - nie ruszamy sami
  moveAxisTo(axisJ1, 0);
  return waitForStop();
}

// Z chwytakiem: czy Z moze zjechac do krancowki. Nieznany kat (brak odniesienia od
// wlaczenia zasilania) sprawdza operator - TODO geometria P10: niesprawdzone na robocie.
bool armClearForToolHoming() {
  return (!j1Referenced ||
          fabsf(j1Degrees()) <= TOOL_HOMING_MAX_ABS_J1_DEG + COLLISION_EPS_DEG) &&
         (!j2Referenced ||
          fabsf(j2Degrees()) <= TOOL_HOMING_MAX_ABS_J2_DEG + COLLISION_EPS_DEG);
}

// Zbazowany robot sam ustawia ramie na wprost: Z w gore, J2 na 0, J1 na 0.
bool prepareArmForToolHoming() {
  if (!GRIPPER_MOUNTED || armClearForToolHoming()) return true;
  if (!raiseForTool() || !moveJ2ToZero()) return false;
  moveAxisTo(axisJ1, 0);
  return waitForStop();
}

// ---------------------------------------------------------- komendy
// Cala liczba do konca pola. Odrzuca smieci ("5abc") i NAN/INF, ktore przeszlyby
// przez porownania z limitami.
bool parseNumber(const char* text, float& out) {
  char* end = nullptr;
  const float value = strtod(text, &end);
  if (end == text || (*end != ' ' && *end != '\0') || !isfinite(value)) return false;
  out = value;
  return true;
}

// Parser argumentow "OS [wartosc]" (np. "J1 -12.5"). Zwraca liczbe pol (0-2)
// albo -1, gdy wartosc nie jest poprawna liczba.
// Uwaga: avr-libc nie obsluguje "%f" w sscanf (wymaga libscanf_flt), wiec
// sscanf("%7s %f") zawsze zwracal 1 i JOG/JOGR/SETHOME odrzucaly argumenty.
int parseAxisArgs(const char* args, char* axisName, uint8_t nameSize,
                  float& value) {
  while (*args == ' ') ++args;
  uint8_t n = 0;
  while (*args != '\0' && *args != ' ') {
    if (n < nameSize - 1) axisName[n++] = *args;
    ++args;
  }
  axisName[n] = '\0';
  if (n == 0) return 0;
  while (*args == ' ') ++args;
  if (*args == '\0') return 1;
  return parseNumber(args, value) ? 2 : -1;
}

// Wyszukuje w komendzie parametr postaci "<litera><liczba>", np. X120.5.
// Zwraca false, gdy go nie ma; niepoprawna liczba ustawia dodatkowo invalid.
bool parseParam(const char* cmd, char key, float& out, bool& invalid) {
  for (const char* p = cmd; *p != '\0'; ++p) {
    if (*p == key && (p == cmd || *(p - 1) == ' ')) {
      if (parseNumber(p + 1, out)) return true;
      invalid = true;
      return false;
    }
  }
  return false;
}

// STATUS ma ponad 100 znakow, a bufor nadawczy 64: wyslany naraz zatrzymywalby
// kroki na kilka ms przy kazdym odpytaniu. loop() wysyla wiec po jednym polu, gdy
// jest na nie miejsce; do konca linii nie zaczyna sie zadna inna odpowiedz.
#define STATUS_FIELD_MAX_CHARS 24
#define STATUS_IDLE 255
uint8_t statusField = STATUS_IDLE;
bool statusPending() { return statusField != STATUS_IDLE; }

void printField(const __FlashStringHelper* name, float value) {
  Serial.print(name);
  Serial.print(value, 3);
}

// Wartosci z jednej chwili, zeby X/Y zgadzaly sie z katami.
struct StatusSnapshot { float x, y, z, j1, j2, tool; } statusSnapshot;

void startStatus() {
  statusSnapshot.j1 = j1Degrees();
  statusSnapshot.j2 = j2Degrees();
  statusSnapshot.z = zMillimeters();
  statusSnapshot.tool = toolDegrees();
  statusField = 0;
}

void pumpStatus() {
  if (!statusPending() || Serial.availableForWrite() < STATUS_FIELD_MAX_CHARS) return;
  const StatusSnapshot& v = statusSnapshot;
  switch (statusField++) {
    case 0:
      forwardKinematics(v.j1, v.j2, statusSnapshot.x, statusSnapshot.y);
      break;
    case 1:
      Serial.print(F("OK STATE="));
      switch (state) {
        case State::IDLE: Serial.print(F("IDLE")); break;
        case State::MOVING: Serial.print(F("MOVING")); break;
        case State::HOMING: Serial.print(F("HOMING")); break;
      }
      Serial.print(F(" HOMED="));
      Serial.print(allHomed() ? 1 : 0);
      break;
    case 2: printField(F(" X="), v.x); break;
    case 3: printField(F(" Y="), v.y); break;
    case 4: printField(F(" Z="), v.z); break;
    case 5: printField(F(" J1="), v.j1); break;
    case 6: printField(F(" J2="), v.j2); break;
    case 7: printField(F(" TOOL="), v.tool); break;
    case 8:
      Serial.print(F(" SPEED="));
      Serial.print(speedPercent);
      Serial.print(F(" GRIP="));
      Serial.print(jawSpreadMm < JAW_MAX_SPREAD_MM ? 1 : 0);
      break;
    case 9:
      Serial.print(F(" JAW="));
      Serial.print(jawSpreadMm, 1);
      break;
    default:
      if (toolCableOffset != 0) {
        Serial.print(F(" TWIST="));
        Serial.print(v.tool + toolCableOffset / STEPS_PER_DEG_TOOL, 1);
      }
      Serial.println();
      statusField = STATUS_IDLE;
  }
}

// Przy odlaczonych sterownikach kroki nie ruszaja osi, a licznik by je zliczal.
bool rejectWhenDisabled() {
  if (driversEnabled) return false;
  sendErr(F("AXIS_DISABLED"), F("sterowniki odlaczone - ENABLE albo HOME"));
  return true;
}

void commandSpeed(const char* args) {
  const int pct = atoi(args);
  if (pct < SPEED_PERCENT_MIN || pct > SPEED_PERCENT_MAX) {
    sendErr(F("BAD_CMD"), F("uzycie: SPEED <10-100>"));
    return;
  }
  speedPercent = (uint8_t)pct;
  motion.setSpeedPercent(speedPercent);  // dziala takze w trakcie ruchu
  sendOk();
}

// Rozstaw szczek [mm] -> kat serwa. Kazda szczeka przesuwa sie o polowe rozstawu.
void setJawSpread(float spreadMm) {
  jawSpreadMm = spreadMm;
  const float deg = JAW_SERVO_CLOSED_DEG +
                    JAW_SERVO_DIR * (spreadMm / 2.0f) / JAW_MM_PER_DEG;
  gripperServo.writeMicroseconds((int)lroundf(
      SERVO_US_AT_0 + deg * (SERVO_US_AT_180 - SERVO_US_AT_0) / 180.0f));
}

void commandGrip(const char* args) {
  if (args[0] == '0' && args[1] == '\0') {
    setJawSpread(JAW_MAX_SPREAD_MM);
  } else if (args[0] == '1' && args[1] == '\0') {
    setJawSpread(0.0f);
  } else {
    sendErr(F("BAD_CMD"), F("uzycie: GRIP 0|1"));
    return;
  }
  sendOk();
}

void commandJaw(const char* args) {
  float spread = 0.0f;
  while (*args == ' ') ++args;
  if (!parseNumber(args, spread)) {
    sendErr(F("BAD_CMD"), F("uzycie: JAW <rozstaw mm>"));
    return;
  }
  if (spread < 0.0f || spread > JAW_MAX_SPREAD_MM) {
    sendErr(F("JOINT_LIMIT"), F("rozstaw szczek poza zakresem"));
    return;
  }
  setJawSpread(spread);
  sendOk();
}

void commandHome(const char* args) {
  // args wskazuje na lineBuffer, ktory homing nadpisuje - tu ostatni odczyt.
  const bool all = args[0] == '\0';
  const bool onlyZ = strcmp(args, "Z") == 0;
  const bool onlyJ1 = strcmp(args, "J1") == 0;
  const bool onlyJ2 = strcmp(args, "J2") == 0;
  if (!all && !onlyZ && !onlyJ1 && !onlyJ2) {
    sendErr(F("BAD_CMD"), F("uzycie: HOME [J1|J2|Z]"));
    return;
  }
  if ((all || onlyJ2) && !shoulderClearForJ2Homing() &&
      !(homedJ1 && homedJ2)) {
    sendErr(F("HOMING_FAIL"),
            F("J1 zbyt skrecone, J2 uderzyloby w rame - ENABLE i odjedz JOGR J1 do |J1| <= 45"));
    return;
  }
  if (onlyJ1 && ELBOW_PRESENT && !homedJ2) {
    sendErr(F("NOT_HOMED"), F("najpierw HOME J2 (lokiec musi byc na 0)"));
    return;
  }
  if (GRIPPER_MOUNTED) {
    if (!all && !onlyZ && !homedZ) {
      sendErr(F("NOT_HOMED"), F("najpierw HOME Z (chwytak musi byc nad podstawa)"));
      return;
    }
    if ((all || onlyZ) && !armClearForToolHoming() && !(all && allHomed())) {
      sendErr(F("HOMING_FAIL"),
              F("chwytak: ENABLE i ustaw JOGR J1 i J2 w +-45 st., zanim Z zjedzie"));
      return;
    }
  }
  // Po ESTOP / DISABLE / LIMIT_HIT sterowniki sa odlaczone: bez tego silniki by
  // staly, a licznik krokow szedl.
  if (!driversEnabled) {
    enableAll();
    delay(DRIVER_ENABLE_DELAY_MS);
  }
  homingAbort = Abort::NONE;
  deferredCount = 0;
  state = State::HOMING;
  bool ok = true;
  if (all) {
    // YAML: bazowanie.kolejnosc = Z, [z chwytakiem Z na 0,] J2, J2 na 0, J1.
    ok = prepareArmForToolHoming() && homeZ() && prepareShoulderForJ2Homing() && homeJ2() && homeJ1();
  } else if (onlyZ) {
    ok = homeZ();
  } else if (onlyJ1) {
    ok = raiseForTool() && moveJ2ToZero() && homeJ1();
  } else {
    ok = raiseForTool() && prepareShoulderForJ2Homing() && homeJ2();
  }
  state = State::IDLE;
  limitMonitoringEnabled = true;
  if (ok) {
    sendOk();
  } else if (homingAbort != Abort::NONE) {
    sendErr(F("HOMING_FAIL"), F("przerwane przez STOP/ESTOP"));
  } else {
    sendErr(F("HOMING_FAIL"), F("krancowka nieosiagnieta albo stale wcisnieta"));
  }
  for (uint8_t i = 0; i < deferredCount; ++i) {
    if (deferredReplies[i] == 'K') {
      sendOk();
    } else {
      sendErr(F("BUSY"), F("homing w toku - dziala tylko STOP i ESTOP"));
    }
  }
}

void commandMove(const char* args) {
  if (!allHomed()) {
    sendErr(F("NOT_HOMED"), F("wykonaj HOME przed ruchem"));
    return;
  }
  float x = NAN, y = NAN, z = NAN, tool = NAN, phi = NAN, elbowFlag = 1.0f;
  bool invalid = false;
  const bool hasX = parseParam(args, 'X', x, invalid);
  const bool hasY = parseParam(args, 'Y', y, invalid);
  const bool hasZ = parseParam(args, 'Z', z, invalid);
  bool hasTool = parseParam(args, 'T', tool, invalid);
  const bool hasPhi = parseParam(args, 'P', phi, invalid);
  parseParam(args, 'E', elbowFlag, invalid);

  if (!hasX || !hasY || invalid || (hasTool && hasPhi)) {
    sendErr(F("BAD_CMD"), F("uzycie: MOVE X<mm> Y<mm> [Z<mm>] [T<deg>|P<deg>] [E0|E1]"));
    return;
  }
  if (insideColumnExclusion(x, y)) {
    sendErr(F("EXCLUSION_ZONE"), F("punkt w strefie kolizji z kolumna Z"));
    return;
  }

  float j1, j2;
  if (!inverseKinematics(x, y, elbowFlag >= 0.5f, j1, j2)) {
    sendErr(F("OUT_OF_REACH"), F("punkt poza zasiegiem ramienia"));
    return;
  }
  // Bez fizycznego lokcia osiagalne sa tylko punkty z J2 = 0.
  if (!ELBOW_PRESENT && fabsf(j2) > 0.05f) {
    sendErr(F("OUT_OF_REACH"), F("lokiec wylaczony - punkt nieosiagalny"));
    return;
  }
  if (!jointsWithinLimits(j1, j2)) {
    sendErr(F("JOINT_LIMIT"), F("rozwiazanie IK poza limitami stawow"));
    return;
  }
  if (hasZ && (z < Z_MIN_MM || z > Z_MAX_MM)) {
    sendErr(F("JOINT_LIMIT"), F("Z poza zakresem"));
    return;
  }
  if (hasTool && (tool < TOOL_MIN_DEG || tool > TOOL_MAX_DEG)) {
    sendErr(F("JOINT_LIMIT"), F("TOOL poza zakresem"));
    return;
  }

  if (pathHitsCollisionZone(j1, j2)) {
    sendCollisionErr();
    return;
  }
  if (rejectBaseHit(j1, j2, hasZ ? z : zMillimeters())) return;
  if (hasTool && rejectCableTwist(lroundf(tool * STEPS_PER_DEG_TOOL))) return;
  if (hasPhi) {
    if (!toolForOrientation(phi, j1, j2, tool)) {
      sendErr(F("JOINT_LIMIT"),
              F("orientacja wymaga TOOL poza +-180 st. - najpierw obroc JOG TOOL"));
      return;
    }
    hasTool = true;
  }

  startCoordinatedMove(
      lroundf(j1 * STEPS_PER_DEG_J1),
      ELBOW_PRESENT ? lroundf(j2 * STEPS_PER_DEG_J2) : axisJ2.position(),
      hasZ ? lroundf(z * STEPS_PER_MM_Z) : axisZ.position(),
      hasTool ? lroundf(tool * STEPS_PER_DEG_TOOL) : axisTool.position());
  beginMotion();
  Serial.print(F("OK J1="));
  Serial.print(j1, 3);
  Serial.print(F(" J2="));
  Serial.print(j2, 3);
  if (hasPhi) {
    Serial.print(F(" TOOL="));
    Serial.print(tool, 3);
  }
  Serial.println();
}

void commandJog(const char* args) {
  if (!allHomed()) {
    sendErr(F("NOT_HOMED"), F("wykonaj HOME przed ruchem"));
    return;
  }
  char axisName[8];
  float value = 0.0f;
  if (parseAxisArgs(args, axisName, sizeof(axisName), value) != 2) {
    sendErr(F("BAD_CMD"), F("uzycie: JOG J1|J2|Z|TOOL <wartosc>"));
    return;
  }
  if (strcmp(axisName, "J1") == 0) {
    if (value < J1_MIN_DEG || value > J1_MAX_DEG) {
      sendErr(F("JOINT_LIMIT"), F("J1 poza zakresem"));
      return;
    }
    if (pathHitsCollisionZone(value, j2Degrees())) {
      sendCollisionErr();
      return;
    }
    if (rejectBaseHit(value, j2Degrees(), zMillimeters())) return;
    startAxisMove(axisJ1, lroundf(value * STEPS_PER_DEG_J1));
  } else if (strcmp(axisName, "J2") == 0) {
    if (!ELBOW_PRESENT) {
      sendErr(F("AXIS_DISABLED"), F("lokiec wylaczony (ELBOW_PRESENT=0)"));
      return;
    }
    if (value < J2_MIN_DEG || value > J2_MAX_DEG) {
      sendErr(F("JOINT_LIMIT"), F("J2 poza zakresem"));
      return;
    }
    if (pathHitsCollisionZone(j1Degrees(), value)) {
      sendCollisionErr();
      return;
    }
    if (rejectBaseHit(j1Degrees(), value, zMillimeters())) return;
    startAxisMove(axisJ2, lroundf(value * STEPS_PER_DEG_J2));
  } else if (strcmp(axisName, "Z") == 0) {
    if (value < Z_MIN_MM || value > Z_MAX_MM) {
      sendErr(F("JOINT_LIMIT"), F("Z poza zakresem"));
      return;
    }
    if (rejectBaseHit(j1Degrees(), j2Degrees(), value)) return;
    startAxisMove(axisZ, lroundf(value * STEPS_PER_MM_Z));
  } else if (strcmp(axisName, "TOOL") == 0) {
    if (value < TOOL_MIN_DEG || value > TOOL_MAX_DEG) {
      sendErr(F("JOINT_LIMIT"), F("TOOL poza zakresem"));
      return;
    }
    if (rejectCableTwist(lroundf(value * STEPS_PER_DEG_TOOL))) return;
    startAxisMove(axisTool, lroundf(value * STEPS_PER_DEG_TOOL));
  } else {
    sendErr(F("BAD_CMD"), F("nieznana os (J1|J2|Z|TOOL)"));
    return;
  }
  sendOk();
}

// Jog wzgledny. Dziala rowniez przed homingiem (reczne dojezdzanie do
// pozycji krancowych) - wtedy limity programowe NIE sa egzekwowane,
// bo pozycja osi jest nieznana.
void commandJogRelative(const char* args) {
  if (rejectWhenDisabled()) return;
  char axisName[8];
  float delta = 0.0f;
  if (parseAxisArgs(args, axisName, sizeof(axisName), delta) != 2) {
    sendErr(F("BAD_CMD"), F("uzycie: JOGR J1|J2|Z|TOOL <delta>"));
    return;
  }

  Axis* axis = nullptr;
  float stepsPerUnit = 0.0f;
  bool axisHomed = false;
  float minLimit = 0.0f, maxLimit = 0.0f;

  if (strcmp(axisName, "J1") == 0) {
    axis = &axisJ1; stepsPerUnit = STEPS_PER_DEG_J1; axisHomed = homedJ1;
    minLimit = J1_MIN_DEG; maxLimit = J1_MAX_DEG;
  } else if (strcmp(axisName, "J2") == 0) {
    if (!ELBOW_PRESENT) {
      sendErr(F("AXIS_DISABLED"), F("lokiec wylaczony (ELBOW_PRESENT=0)"));
      return;
    }
    axis = &axisJ2; stepsPerUnit = STEPS_PER_DEG_J2; axisHomed = homedJ2;
    minLimit = J2_MIN_DEG; maxLimit = J2_MAX_DEG;
  } else if (strcmp(axisName, "Z") == 0) {
    axis = &axisZ; stepsPerUnit = STEPS_PER_MM_Z; axisHomed = homedZ;
    minLimit = Z_MIN_MM; maxLimit = Z_MAX_MM;
  } else if (strcmp(axisName, "TOOL") == 0) {
    axis = &axisTool; stepsPerUnit = STEPS_PER_DEG_TOOL; axisHomed = true;
    minLimit = TOOL_MIN_DEG; maxLimit = TOOL_MAX_DEG;
  } else {
    sendErr(F("BAD_CMD"), F("nieznana os (J1|J2|Z|TOOL)"));
    return;
  }

  const long targetSteps = axis->position() + lroundf(delta * stepsPerUnit);
  if (axisHomed) {
    const float targetUnits = targetSteps / stepsPerUnit;
    // Zjazd z krancowki w strone zakresu jest dozwolony (po SETHOME os stoi
    // na krancowce, czyli tuz poza limitem programowym).
    if ((targetUnits < minLimit && delta < 0.0f) ||
        (targetUnits > maxLimit && delta > 0.0f)) {
      sendErr(F("JOINT_LIMIT"), F("cel poza zakresem osi"));
      return;
    }
    if (homedJ1 && homedJ2 &&
        ((axis == &axisJ1 && pathHitsCollisionZone(targetUnits, j2Degrees())) ||
         (axis == &axisJ2 && pathHitsCollisionZone(j1Degrees(), targetUnits)))) {
      sendCollisionErr();
      return;
    }
    if (allHomed() && axis != &axisTool &&
        rejectBaseHit(axis == &axisJ1 ? targetUnits : j1Degrees(),
                      axis == &axisJ2 ? targetUnits : j2Degrees(),
                      axis == &axisZ ? targetUnits : zMillimeters())) return;
  }
  if (axis == &axisTool && rejectCableTwist(targetSteps)) return;
  startAxisMove(*axis, targetSteps);
  sendOk();
}

// Homing reczny: biezaca fizyczna pozycja osi staje sie pozycja odniesienia.
// Robot nalezy najpierw recznie (JOGR) dojechac do pozycji odniesienia:
// J1 i Z na krancowkach, J2 wyprostowane (0).
void commandSetHome(const char* args) {
  if (rejectWhenDisabled()) return;
  char axisName[8] = "";
  float value = NAN;
  const int parsed = parseAxisArgs(args, axisName, sizeof(axisName), value);

  if (parsed < 0) {
    sendErr(F("BAD_CMD"), F("niepoprawna wartosc"));
    return;
  }
  if (parsed == 0) {
    axisJ1.setPosition(lroundf(J1_HOME_POS_DEG * STEPS_PER_DEG_J1));
    axisJ2.setPosition(lroundf(J2_SETHOME_ALL_DEG * STEPS_PER_DEG_J2));
    axisZ.setPosition(lroundf(Z_HOME_POS_MM * STEPS_PER_MM_Z));
    setToolPosition(0.0f);
    homedJ1 = homedZ = j1Referenced = true;
    homedJ2 = j2Referenced = true;
    sendOk();
    return;
  }

  if (strcmp(axisName, "J1") == 0) {
    const float pos = isnan(value) ? J1_HOME_POS_DEG : value;
    axisJ1.setPosition(lroundf(pos * STEPS_PER_DEG_J1));
    homedJ1 = j1Referenced = true;
  } else if (strcmp(axisName, "J2") == 0) {
    const float pos = isnan(value) ? J2_HOME_POS_DEG : value;
    axisJ2.setPosition(lroundf(pos * STEPS_PER_DEG_J2));
    homedJ2 = j2Referenced = true;
  } else if (strcmp(axisName, "Z") == 0) {
    const float pos = isnan(value) ? Z_HOME_POS_MM : value;
    axisZ.setPosition(lroundf(pos * STEPS_PER_MM_Z));
    homedZ = true;
  } else if (strcmp(axisName, "TOOL") == 0) {
    const float pos = isnan(value) ? 0.0f : value;
    setToolPosition(pos);
  } else {
    sendErr(F("BAD_CMD"), F("uzycie: SETHOME [J1|J2|Z|TOOL] [wartosc]"));
    return;
  }
  sendOk();
}

void commandIkOnly(const char* args) {
  float x = NAN, y = NAN, elbowFlag = 1.0f;
  bool invalid = false;
  const bool hasX = parseParam(args, 'X', x, invalid);
  const bool hasY = parseParam(args, 'Y', y, invalid);
  parseParam(args, 'E', elbowFlag, invalid);
  if (!hasX || !hasY || invalid) {
    sendErr(F("BAD_CMD"), F("uzycie: IK X<mm> Y<mm> [E0|E1]"));
    return;
  }
  float j1, j2;
  if (!inverseKinematics(x, y, elbowFlag >= 0.5f, j1, j2)) {
    sendErr(F("OUT_OF_REACH"), F("punkt poza zasiegiem ramienia"));
    return;
  }
  Serial.print(F("OK J1="));
  Serial.print(j1, 4);
  Serial.print(F(" J2="));
  Serial.print(j2, 4);
  Serial.print(F(" REACHABLE="));
  Serial.println(jointsWithinLimits(j1, j2) && !insideColumnExclusion(x, y) &&
                         !inCollisionZone(j1, j2)
                     ? 1 : 0);
}

void processCommand(char* cmd) {
  if (state == State::MOVING && anyAxisMoving() &&
      strncmp(cmd, "STOP", 4) != 0 && strncmp(cmd, "ESTOP", 5) != 0 &&
      strncmp(cmd, "STATUS", 6) != 0 && strncmp(cmd, "PING", 4) != 0 &&
      strncmp(cmd, "SPEED", 5) != 0 && strncmp(cmd, "GRIP", 4) != 0 &&
      strncmp(cmd, "JAW", 3) != 0) {
    sendErr(F("BUSY"), F("ruch w toku - uzyj STOP lub poczekaj na DONE"));
    return;
  }

  if (strcmp(cmd, "PING") == 0) {
    Serial.println(F("OK PONG"));
  } else if (strcmp(cmd, "VERSION") == 0) {
    Serial.print(F("OK "));
    Serial.print(F(FW_VERSION));
    Serial.print(F(" GRIPPER="));
    Serial.println(GRIPPER_MOUNTED ? 1 : 0);
  } else if (strcmp(cmd, "STATUS") == 0) {
    startStatus();
  } else if (strncmp(cmd, "SETHOME", 7) == 0) {
    const char* args = cmd + 7;
    while (*args == ' ') ++args;
    commandSetHome(args);
  } else if (strncmp(cmd, "HOME", 4) == 0) {
    const char* args = cmd + 4;
    while (*args == ' ') ++args;
    commandHome(args);
  } else if (strncmp(cmd, "MOVE ", 5) == 0) {
    commandMove(cmd + 5);
  } else if (strncmp(cmd, "JOGR ", 5) == 0) {
    commandJogRelative(cmd + 5);
  } else if (strncmp(cmd, "JOG ", 4) == 0) {
    commandJog(cmd + 4);
  } else if (strncmp(cmd, "IK ", 3) == 0) {
    commandIkOnly(cmd + 3);
  } else if (strncmp(cmd, "SPEED ", 6) == 0) {
    commandSpeed(cmd + 6);
  } else if (strncmp(cmd, "GRIP ", 5) == 0) {
    commandGrip(cmd + 5);
  } else if (strncmp(cmd, "JAW ", 4) == 0) {
    commandJaw(cmd + 4);
  } else if (strcmp(cmd, "STOP") == 0) {
    stopAllRamped();
    sendOk();
  } else if (strcmp(cmd, "ESTOP") == 0) {
    emergencyStop();
    sendOk();
  } else if (strcmp(cmd, "ENABLE") == 0) {
    enableAll();
    sendOk();
  } else if (strcmp(cmd, "DISABLE") == 0) {
    disableAll();
    homedJ1 = homedJ2 = homedZ = false;  // pozycja niepewna po odlaczeniu
    sendOk();
  } else {
    sendErr(F("BAD_CMD"), F("nieznana komenda"));
  }
}

void handleSerial() {
  while (!statusPending() && readCommandLine()) processCommand(lineBuffer);
}

// Potwierdza sygnal z przerwania: true, gdy krancowka jest wcisnieta bez przerwy
// przez LIMIT_CONFIRM_MS.
struct LimitFilter {
  bool pending;
  unsigned long since;

  bool confirmed(volatile bool& flag, uint8_t pin) {
    if (flag) {
      flag = false;  // przed odczytem pinu - nowe zbocze ustawi ja ponownie
      if (!pending) {
        pending = true;
        since = millis();
      }
    }
    if (!pending) return false;
    if (!limitPressed(pin)) {
      pending = false;
      return false;
    }
    if (millis() - since < LIMIT_CONFIRM_MS) return false;
    pending = false;
    return true;
  }
};
LimitFilter limitFilterJ1 = {}, limitFilterJ2 = {}, limitFilterZ = {};

void checkLimitFlags() {
  const bool j1 = limitFilterJ1.confirmed(limitHitJ1, LIMIT_PIN_J1);
  const bool j2 = limitFilterJ2.confirmed(limitHitJ2, LIMIT_PIN_J2);
  const bool z = limitFilterZ.confirmed(limitHitZ, LIMIT_PIN_Z);
  static bool hitJ1 = false, hitJ2 = false, hitZ = false;
  if (j1 || j2 || z) {
    emergencyStop();
    hitJ1 |= j1;
    hitJ2 |= j2;
    hitZ |= z;
  }
  // Osie juz stoja; sam komunikat czeka na koniec linii STATUS.
  if ((hitJ1 || hitJ2 || hitZ) && !statusPending()) {
    Serial.print(F("ERR LIMIT_HIT osie:"));
    if (hitJ1) Serial.print(F(" J1"));
    if (hitJ2) Serial.print(F(" J2"));
    if (hitZ) Serial.print(F(" Z"));
    Serial.println(F(" - wymagany ponowny HOME"));
    hitJ1 = hitJ2 = hitZ = false;
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);

  pinMode(LIMIT_PIN_J1, INPUT_PULLUP);
  pinMode(LIMIT_PIN_J2, INPUT_PULLUP);
  pinMode(LIMIT_PIN_Z, INPUT_PULLUP);

  attachInterrupt(digitalPinToInterrupt(LIMIT_PIN_J1), isrLimitJ1,
                  LIMIT_ACTIVE_STATE == LOW ? FALLING : RISING);
  attachInterrupt(digitalPinToInterrupt(LIMIT_PIN_J2), isrLimitJ2,
                  LIMIT_ACTIVE_STATE == LOW ? FALLING : RISING);
  attachInterrupt(digitalPinToInterrupt(LIMIT_PIN_Z), isrLimitZ,
                  LIMIT_ACTIVE_STATE == LOW ? FALLING : RISING);

  motion.begin();
  axisJ1.begin(J1_DIR_INVERTED != 0);
  axisJ2.begin(J2_DIR_INVERTED != 0);
  axisZ.begin(Z_DIR_INVERTED != 0);
  axisTool.begin(TOOL_DIR_INVERTED != 0);

  gripperServo.attach(GRIPPER_SERVO_PIN);
  setJawSpread(JAW_MAX_SPREAD_MM);

  enableAll();
  limitMonitoringEnabled = true;

  Serial.print(F("READY "));
  Serial.println(F(FW_VERSION));
}

void loop() {
  handleSerial();
  checkLimitFlags();
  pumpStatus();

  if (state == State::MOVING && !anyAxisMoving() && !motionDoneReported &&
      !statusPending()) {
    state = State::IDLE;
    motionDoneReported = true;
    Serial.println(F("DONE"));
  }
}
