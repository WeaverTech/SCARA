#ifndef SCARA_CONFIG_H
#define SCARA_CONFIG_H

// ============================================================================
//  SCARA - konfiguracja sprzetowa i geometryczna (Arduino Mega 2560).
//  Jedyne zrodlo danych mechanicznych: config/geometria_robota.yaml (wersja 5).
//  Komentarz "YAML: pole" wskazuje, skad jest wartosc. Zgodnosc pilnuje test
//  tests/firmware/test_firmware.py. Wartosci sa z modelu, NIEZMIERZONE na robocie.
//
//  Konwencja katow w firmware: J1 i J2 dodatnie = PRZECIWNIE do ruchu wskazowek
//  zegara patrzac z gory (FK liczy t1+t2). W modelu J2 ma znak odwrotny
//  (YAML: uklad.kat_dodatni_J2_w_modelu), wiec J2_firmware = -J2_model.
// ============================================================================

// --- NARZEDZIE ---
// 1 = chwytak A zalozony na kolnierz J3. Zmienia limity J2, wlacza zakaz nad
// podstawa i podnosi Z przed bazowaniem J2 (YAML: narzedzie). Panel czyta te
// wartosc z odpowiedzi na VERSION. PRZESTAW NA 1 PRZED PIERWSZYM RUCHEM Z CHWYTAKIEM.
#ifndef GRIPPER_MOUNTED
#define GRIPPER_MOUNTED 0
#endif

// --- GEOMETRIA RAMION SCARA ---
#define ARM_L1_MM 139.930f       // YAML: ramie.L1_mm (Bark -> Lokiec)
#define ARM_L2_MM 140.000f       // YAML: ramie.L2_mm (Lokiec -> Efektor)
#define MAX_REACH_MM 279.930f    // L1 + L2
#define MIN_REACH_MM 0.070f      // |L1 - L2|
// Kolowa strefa zakazana dla TCP wokol sruby Z, siega do przodu wozka.
#define Z_AXIS_OFFSET_MM 148.0f  // YAML: ramie.os_J1_do_sruby_Z_mm
// 148 - 39 (przod wozka 39 mm od osi J1, YAML: obrys_dla_TCP_mm.wozek.x).
#define Z_COL_EXCLUSION_R 109.0f

// --- PRZELICZNIKI KROKOW ---
#define MOTOR_STEPS_PER_REV 200.0f // YAML: naped.silnik.kroki_na_obrot
#define MICROSTEPS 16.0f           // YAML: naped.mikrokrok
#define J1_GEAR_RATIO 20.0f        // YAML: naped.J1.przelozenie (20 rolek, 21 platkow)
#define J2_BELT_RATIO 3.75f        // YAML: naped.J2.przelozenie (pasek GT2 60/16)
#define TOOL_BELT_RATIO 3.75f      // YAML: naped.J3.przelozenie (pasek GT2 60/16)
#define STEPS_PER_DEG(ratio) (MOTOR_STEPS_PER_REV * MICROSTEPS * (ratio) / 360.0f)
#define STEPS_PER_DEG_J1 STEPS_PER_DEG(J1_GEAR_RATIO)     // 177.7778
#define STEPS_PER_DEG_J2 STEPS_PER_DEG(J2_BELT_RATIO)     // 33.3333, YAML: naped.J2.kroki_na_stopien
#define STEPS_PER_DEG_TOOL STEPS_PER_DEG(TOOL_BELT_RATIO) // 33.3333, YAML: naped.J3.kroki_na_stopien
#define STEPS_PER_MM_Z 400.0f                             // YAML: naped.Z.kroki_na_mm (T8x8)

// --- KIERUNKI SILNIKOW ---
// 0 = dodatnie kroki maja dac dodatni ruch osi. Sprawdz PRZED pierwszym HOME:
//   JOGR J1 5, JOGR J2 5, JOGR TOOL 5  -> 5 st. PRZECIWNIE do wskazowek zegara (z gory)
//   JOGR Z 5                           -> wozek 5 mm W GORE
// Os rusza w druga strone: ustaw jej stala na 1 i wgraj firmware. To JEDYNA zmiana:
// limity, krancowki, kierunki bazowania i strefa kolizji zostaja bez zmian.
// TODO geometria P13: zadna z tych wartosci nie jest sprawdzona na robocie. J1 jest
// najmniej pewne, bo przekladnia cykloidalna odwraca obrot silnika.
#ifndef J1_DIR_INVERTED
#define J1_DIR_INVERTED 0
#endif
#ifndef J2_DIR_INVERTED  // TODO geometria P1
#define J2_DIR_INVERTED 0
#endif
#ifndef Z_DIR_INVERTED
#define Z_DIR_INVERTED 0
#endif
#ifndef TOOL_DIR_INVERTED
#define TOOL_DIR_INVERTED 0
#endif

// --- PINY KRANCOWEK (HOMING) ---
#define LIMIT_PIN_J1 2   // Opto/Hall krancowka osi 1 (przerwanie zewnetrzne)
#define LIMIT_PIN_J2 3   // Opto/Hall krancowka osi 2 (przerwanie zewnetrzne)
#define LIMIT_PIN_Z  18  // Krancowka osi Z (przerwanie zewnetrzne)

// Stan aktywny krancowek: opto szczelinowe zwykle LOW przy przeslonieciu.
#define LIMIT_ACTIVE_STATE LOW

// --- PINY STEROWNIKOW TB6600 (PUL / DIR / ENA) ---
#define PIN_Z_STEP 22
#define PIN_Z_DIR 23
#define PIN_Z_ENABLE 24

#define PIN_J1_STEP 26
#define PIN_J1_DIR 27
#define PIN_J1_ENABLE 28

#define PIN_J2_STEP 30
#define PIN_J2_DIR 31
#define PIN_J2_ENABLE 32

#define PIN_TOOL_STEP 34
#define PIN_TOOL_DIR 35
#define PIN_TOOL_ENABLE 36

// Krancowka poza homingiem musi byc wcisnieta bez przerwy przez ten czas. Krotszy
// impuls to zaklocenie z przewodow silnikow, a LIMIT_HIT odlacza wszystkie osie.
// Przez 5 ms J1 przejedzie najwyzej 0.12 st., J2 0.16 st., a Z 0.04 mm.
#define LIMIT_CONFIRM_MS 5

// --- LIMITY PROGRAMOWE OSI (po homingu) ---
// Zakres mechaniczny z YAML minus 3 st. / 2 mm, ale zawsze co najmniej 1 st. / 1 mm
// przed punktem zadzialania krancowki (inaczej dojazd do limitu = LIMIT_HIT).
#define J1_MIN_DEG -105.5f  // YAML: zakresy.J1_deg.min (-108.5) + 3
#define J1_MAX_DEG 107.0f   // YAML: zakresy.J1_deg.max (110) - 3
#define J2_MIN_DEG -114.0f  // YAML: -zakresy.J2_deg_konwencja_modelu.max (-117) + 3
#define J2_MAX_DEG 117.0f   // YAML: -zakresy.J2_deg_konwencja_modelu.min (120) - 3
// Z = 0 to pozycja 0 modelu, nie dol zakresu.
// -107 + 2 = -105 wypada dokladnie na krancowce, stad -104.
#define Z_MIN_MM -104.0f    // YAML: krancowki.Z.kontakt_mm (-105) + 1
#define Z_MAX_MM 162.0f     // YAML: zakresy.Z_mm_wzgledem_pozycji_0_modelu.max (164) - 2
// Ten sam zakres liczony od polozenia J3 przy starcie Arduino: przewod serwa idzie
// osia J3 i nie znosi wiekszego skretu (YAML: przewody.max_obrot_od_zera_deg.J3).
#define TOOL_CABLE_MAX_DEG 180.0f
#define TOOL_MIN_DEG -180.0f // YAML: zakresy.J3_deg.min
#define TOOL_MAX_DEG 180.0f  // YAML: zakresy.J3_deg.max

// --- STREFA KOLIZJI J1-J2 (czlon 2 uderza w slupek ramy) --- YAML: kolizje[1]
// Najwieksze |J2| przy danym |J1|, gdy J2 ma TEN SAM znak co J1; miedzy wierszami
// liniowo. Ponizej pierwszego wiersza obowiazuje zwykly limit J2. Limit nie moze
// rosnac z |J1| - na tym opiera sie pathHitsCollisionZone() w main.ino.
struct CollisionRow {
  float j1Abs;
  float j2Max;
};
#if GRIPPER_MOUNTED
const CollisionRow COLLISION_TABLE[] = {  // YAML: narzedzie.limit_J2_deg
    {50.0f, 116.0f}, {55.0f, 112.0f}, {60.0f, 109.0f}, {65.0f, 106.0f}, {70.0f, 103.0f},
    {75.0f, 101.0f}, {80.0f, 99.0f},  {85.0f, 97.0f},  {90.0f, 89.0f},  {95.0f, 82.0f},
    {100.0f, 76.0f}, {105.0f, 70.0f}, {110.0f, 64.0f},
};
#else
const CollisionRow COLLISION_TABLE[] = {  // YAML: kolizje[1].limit_J2_deg
    {50.0f, 120.0f}, {55.0f, 116.0f}, {60.0f, 113.0f}, {65.0f, 110.0f}, {70.0f, 107.0f},
    {75.0f, 104.0f}, {80.0f, 101.0f}, {85.0f, 97.0f},  {90.0f, 93.0f},  {95.0f, 86.0f},
    {100.0f, 80.0f}, {105.0f, 74.0f}, {110.0f, 67.0f},
};
#endif
#define COLLISION_ROWS (sizeof(COLLISION_TABLE) / sizeof(COLLISION_TABLE[0]))
#define COLLISION_EPS_DEG 0.02f          // zaokraglenie do krokow (1 krok J2 = 0.03 st.)

// --- CHWYTAK NISKO NAD PODSTAWA --- YAML: narzedzie.nisko_nad_podstawa
// Ponizej tego Z palce sa nizej niz gorna krawedz podstawy, wiec TCP nie moze byc
// w prostokacie x <= X_MAX, |y| <= Y_MAX (mm wzgledem osi J1).
#define TOOL_LOW_Z_MM -88.0f
#define TOOL_LOW_X_MAX_MM 84.0f
#define TOOL_LOW_Y_MAX_MM 178.0f

// --- HOMING ---
// Kolejnosc: Z -> J2 -> J2 na 0 -> J1 (YAML: bazowanie.kolejnosc), a z chwytakiem
// Z -> Z na 0 -> J2 -> J2 na 0 -> J1 (YAML: narzedzie.bazowanie.kolejnosc).
#define TOOL_HOMING_Z_MM 0.0f
// Z zjezdza na dol, zanim znane sa J1 i J2. Przy obu katach w tym zakresie TCP jest
// poza prostokatem powyzej (YAML: narzedzie.bazowanie.warunek_startu).
#define TOOL_HOMING_MAX_ABS_J1_DEG 45.0f
#define TOOL_HOMING_MAX_ABS_J2_DEG 45.0f
// Kierunek najazdu na krancowke (+1 / -1, w krokach silnika).
// J2 rusza do krancowki tylko przy |J1| nie wiekszym niz ten kat.
#define HOMING_MAX_ABS_J1_DEG 45.0f  // YAML: bazowanie.warunek_startu.max_abs_J1_deg
#define HOMING_DIR_Z  -1  // YAML: krancowki.Z.kierunek_bazowania
#define HOMING_DIR_J1 -1  // YAML: krancowki.J1.kierunek_bazowania
#define HOMING_DIR_J2 -1  // kontakt w modelu +115 -> w firmware -115 (YAML: krancowki.J2)
// Pozycja osi w chwili zadzialania krancowki (ustawiana po homingu).
#define Z_HOME_POS_MM   -105.0f // YAML: krancowki.Z.kontakt_mm
#define J1_HOME_POS_DEG -106.5f // YAML: krancowki.J1.kontakt_deg
#define J2_HOME_POS_DEG -115.0f // YAML: -krancowki.J2.kontakt_deg_konwencja_modelu
#define J2_AFTER_HOMING_DEG 0.0f // YAML: bazowanie.kolejnosc (J2_na_0)
// SETHOME bez argumentow: J1 i Z na krancowkach, ale J2 WYPROSTOWANE. J1 i J2 nie
// moga stac na krancowkach jednoczesnie - to srodek strefy kolizji.
#define J2_SETHOME_ALL_DEG 0.0f
// Najdluzszy najazd: caly zakres osi + 10 st. / 10 mm. Gdy krancowka nie zadziala
// albo J2 kreci w zla strone (P1), silnik nie dociska oporu bez konca.
#define HOMING_TRAVEL_J1 ((long)(228.5f * STEPS_PER_DEG_J1)) // YAML: zakresy.J1_deg + 10
#define HOMING_TRAVEL_J2 ((long)(247.0f * STEPS_PER_DEG_J2)) // YAML: zakresy.J2_deg_konwencja_modelu + 10
#define HOMING_TRAVEL_Z  ((long)(281.0f * STEPS_PER_MM_Z))   // YAML: zakresy.Z_mm...skok_mm + 10
// Odjazd od krancowki.
#define HOMING_BACKOFF_J1 ((long)(4.5f * STEPS_PER_DEG_J1))
#define HOMING_BACKOFF_J2 ((long)(6.0f * STEPS_PER_DEG_J2))
#define HOMING_BACKOFF_Z  ((long)(2.0f * STEPS_PER_MM_Z))
// Predkosci najazdu [kroki/s]. J2 ma ok. 3.7x mniej krokow na stopien niz przy 14:1,
// wiec predkosc jest podana w stopniach, zeby os nie przyspieszyla.
#define HOMING_SEEK_SPEED 800.0f
#define HOMING_LATCH_SPEED 150.0f
#define HOMING_SEEK_SPEED_J2 (6.4f * STEPS_PER_DEG_J2)
#define HOMING_LATCH_SPEED_J2 (1.2f * STEPS_PER_DEG_J2)

// Czas na zadzialanie sterownikow po ponownym zalaczeniu (HOME po ESTOP).
#define DRIVER_ENABLE_DELAY_MS 200

// --- DYNAMIKA RUCHU (kroki/s, kroki/s^2) ---
#define J1_MAX_SPEED 4000.0f
#define J1_ACCEL 2000.0f
// TODO geometria P4: 32 st./s i 16 st./s^2 na start. Po probach na robocie mozna
// podniesc do 60 st./s i 120 st./s^2 (szacunek, nie pomiar), najwyzej 120 st./s.
#define J2_MAX_SPEED (32.0f * STEPS_PER_DEG_J2)
#define J2_ACCEL (16.0f * STEPS_PER_DEG_J2)
#define Z_MAX_SPEED 3000.0f
#define Z_ACCEL 1500.0f
#define TOOL_MAX_SPEED 1200.0f  // 36 st./s przy 60/16
#define TOOL_ACCEL 600.0f

// --- CHWYTAK: SZCZEKI (serwo MG90S, sygnal PWM) --- YAML: narzedzie
#define GRIPPER_SERVO_PIN 44
#define JAW_MAX_SPREAD_MM 40.0f  // YAML: narzedzie.szczeka_X_mm.max (20) * 2 szczeki
#define JAW_MM_PER_DEG 0.1396f   // YAML: narzedzie.serwo.mm_na_stopien (jedna szczeka)
// DO USTAWIENIA NA ROBOCIE (YAML: narzedzie.serwo.uwaga): kat serwa przy szczekach
// zamknietych i kierunek otwierania (+1 / -1). Zakres 143.2 st. jest tu ustawiony
// symetrycznie w 0-180 st. Zanim zalozysz zebatke, sprawdz JAW 0 i JAW 40.
#define JAW_SERVO_CLOSED_DEG 18.4f
#define JAW_SERVO_DIR 1
// Impulsy biblioteki Servo dla 0 i 180 st.
#define SERVO_US_AT_0 544.0f
#define SERVO_US_AT_180 2400.0f

// --- PREDKOSC GLOBALNA ---
#define SPEED_PERCENT_MIN 10
#define SPEED_PERCENT_MAX 100
#define SPEED_PERCENT_DEFAULT 100

// --- KOMUNIKACJA ---
#define SERIAL_BAUD 115200
#define FW_VERSION "SCARA-FW 2.6"

// Prototyp bez napedu lokcia: ustaw 0, aby pominac J2.
#define ELBOW_PRESENT 1

#endif  // SCARA_CONFIG_H
